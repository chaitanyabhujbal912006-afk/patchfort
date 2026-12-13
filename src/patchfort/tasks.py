"""Tasks extension for patchfort MCP server.

Provides long-running task management via MCP Tasks extension (SEP-2133).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from mcp.server.extension import Extension, MethodBinding, ToolBinding
from mcp.server.mcpserver import MCPServer
from mcp_types import (
    CancelTaskRequest,
    CancelTaskRequestParams,
    CreateTaskResult,
    GetTaskPayloadRequest,
    GetTaskPayloadRequestParams,
    GetTaskPayloadResult,
    GetTaskRequest,
    GetTaskRequestParams,
    GetTaskResult,
    ListTasksRequest,
    ListTasksResult,
    RequestParams,
    ServerTasksRequestsCapability,
    Task,
    TaskMetadata,
    TaskStatus,
)
from pydantic import BaseModel, Field


@dataclass
class TaskEntry:
    """Internal task storage entry."""

    task: Task
    payload: Any = None
    cancelled: bool = False


class TasksExtension(Extension):
    """Tasks extension for long-running operations."""

    identifier = "io.modelcontextprotocol/tasks"

    def __init__(self, ttl_seconds: int = 3600) -> None:
        self._ttl = ttl_seconds
        self._tasks: dict[str, TaskEntry] = {}
        self._lock = asyncio.Lock()

    def settings(self) -> dict[str, Any]:
        return {"ttl_seconds": self._ttl}

    def methods(self) -> Sequence[MethodBinding]:
        return [
            MethodBinding(
                method="tasks/list",
                params_type=ListTasksRequest,
                handler=self._handle_list_tasks,
            ),
            MethodBinding(
                method="tasks/get",
                params_type=GetTaskRequest,
                handler=self._handle_get_task,
            ),
            MethodBinding(
                method="tasks/result",
                params_type=GetTaskPayloadRequest,
                handler=self._handle_get_payload,
            ),
            MethodBinding(
                method="tasks/cancel",
                params_type=CancelTaskRequest,
                handler=self._handle_cancel_task,
            ),
        ]

    def tools(self) -> Sequence[ToolBinding]:
        return [
            ToolBinding(
                fn=self._create_task_tool,
                meta={"description": "Create a new long-running task"},
            ),
        ]

    async def _handle_list_tasks(
        self, ctx: Any, params: ListTasksRequest
    ) -> ListTasksResult:
        async with self._lock:
            now = time.time()
            tasks = []
            for entry in self._tasks.values():
                if entry.task.last_updated_at + (entry.task.ttl or self._ttl) > now:
                    tasks.append(entry.task)
            return ListTasksResult(tasks=tasks)

    async def _handle_get_task(
        self, ctx: Any, params: GetTaskRequest
    ) -> GetTaskResult:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            return GetTaskResult(task=entry.task)

    async def _handle_get_payload(
        self, ctx: Any, params: GetTaskPayloadRequest
    ) -> GetTaskPayloadResult:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            return GetTaskPayloadResult(payload=entry.payload)

    async def _handle_cancel_task(
        self, ctx: Any, params: CancelTaskRequest
    ) -> None:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            entry.cancelled = True
            entry.task.status = "cancelled"
            entry.task.last_updated_at = time.time()

    async def _create_task_tool(self, name: str, description: str = "") -> CreateTaskResult:
        """Create a new task."""
        task_id = uuid.uuid4().hex
        now = time.time()
        task = Task(
            task_id=task_id,
            status="working",
            status_message="Task created",
            created_at=now,
            last_updated_at=now,
            ttl=self._ttl,
        )
        async with self._lock:
            self._tasks[task_id] = TaskEntry(task=task)
        return CreateTaskResult(task=task)

    async def update_task(
        self,
        task_id: str,
        status: TaskStatus,
        status_message: str | None = None,
        payload: Any = None,
    ) -> bool:
        """Update task status and optionally payload."""
        async with self._lock:
            entry = self._tasks.get(task_id)
            if entry is None:
                return False
            if entry.cancelled:
                return False
            entry.task.status = status
            if status_message is not None:
                entry.task.status_message = status_message
            entry.task.last_updated_at = time.time()
            if payload is not None:
                entry.payload = payload
            return True


async def create_task(
    server: MCPServer,
    name: str,
    description: str = "",
) -> CreateTaskResult:
    """Helper to create a task via the extension."""
    for ext in server._extensions:
        if isinstance(ext, TasksExtension):
            return await ext._create_task_tool(name, description)
    raise RuntimeError("Tasks extension not registered")


def get_tasks_extension(server: MCPServer) -> TasksExtension | None:
    """Get the TasksExtension instance from server."""
    for ext in server._extensions:
        if isinstance(ext, TasksExtension):
            return ext
    return None