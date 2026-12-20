"""Tasks extension for patchfort MCP server.

Provides long-running task management via MCP Tasks extension (SEP-2133).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp.server.extension import Extension, MethodBinding, ToolBinding
from mcp.server.mcpserver import MCPServer
from mcp_types import (
    CancelTaskRequest,
    CreateTaskResult,
    GetTaskPayloadRequest,
    GetTaskRequest,
    GetTaskResult,
    ListTasksRequest,
    ListTasksResult,
    Task,
    TaskStatus,
)


@dataclass
class TaskEntry:
    """Internal task storage entry."""

    task: Task
    payload: Any = None
    cancelled: bool = False
    expires_at: datetime | None = None


class TasksExtension(Extension):
    """Tasks extension for long-running operations."""

    identifier = "io.modelcontextprotocol/tasks"

    def __init__(self, ttl_ms: int = 3_600_000) -> None:
        self._ttl = ttl_ms
        self._tasks: dict[str, TaskEntry] = {}
        self._lock = asyncio.Lock()

    def settings(self) -> dict[str, Any]:
        return {"ttl_ms": self._ttl}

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

    async def _handle_list_tasks(self, _ctx: Any, _params: ListTasksRequest) -> ListTasksResult:
        async with self._lock:
            now = datetime.now(UTC)
            tasks = []
            for entry in self._tasks.values():
                if entry.expires_at is not None and entry.expires_at > now:
                    tasks.append(entry.task)
            return ListTasksResult(tasks=tasks)

    async def _handle_get_task(self, _ctx: Any, params: GetTaskRequest) -> GetTaskResult:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            return GetTaskResult(**entry.task.model_dump())

    async def _handle_get_payload(self, _ctx: Any, params: GetTaskPayloadRequest) -> Any:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            # tasks/result carries the original request result directly on the wire.
            return entry.payload

    async def _handle_cancel_task(self, _ctx: Any, params: CancelTaskRequest) -> None:
        async with self._lock:
            entry = self._tasks.get(params.params.task_id)
            if entry is None:
                raise Exception("Task not found")
            entry.cancelled = True
            entry.task.status = "cancelled"
            entry.task.last_updated_at = datetime.now(UTC).isoformat()

    async def _create_task_tool(self) -> CreateTaskResult:
        """Create a new task."""
        task_id = uuid.uuid4().hex
        now = datetime.now(UTC)
        task = Task(
            task_id=task_id,
            status="working",
            status_message="Task created",
            created_at=now.isoformat(),
            last_updated_at=now.isoformat(),
            ttl=self._ttl,
        )
        async with self._lock:
            self._tasks[task_id] = TaskEntry(
                task=task,
                expires_at=now + timedelta(milliseconds=self._ttl),
            )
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
            entry.task.last_updated_at = datetime.now(UTC).isoformat()
            if payload is not None:
                entry.payload = payload
            return True


async def create_task(
    server: MCPServer,
    _name: str,
    _description: str = "",
) -> CreateTaskResult:
    """Helper to create a task via the extension."""
    for ext in server._extensions:
        if isinstance(ext, TasksExtension):
            return await ext._create_task_tool()
    raise RuntimeError("Tasks extension not registered")


def get_tasks_extension(server: MCPServer) -> TasksExtension | None:
    """Get the TasksExtension instance from server."""
    for ext in server._extensions:
        if isinstance(ext, TasksExtension):
            return ext
    return None
