from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp_types import CancelTaskRequest, GetTaskPayloadRequest, GetTaskRequest, ListTasksRequest

from patchfort.tasks import TasksExtension, create_task, get_tasks_extension


def _request(request_type: Any, task_id: str) -> Any:
    return request_type(params={"taskId": task_id})


@pytest.mark.asyncio
async def test_task_lifecycle_and_payload() -> None:
    extension = TasksExtension(ttl_ms=60_000)
    created = await extension._create_task_tool()
    task_id = created.task.task_id

    listed = await extension._handle_list_tasks(None, ListTasksRequest())
    assert [task.task_id for task in listed.tasks] == [task_id]

    fetched = await extension._handle_get_task(None, _request(GetTaskRequest, task_id))
    assert fetched.task_id == task_id
    assert fetched.status == "working"
    assert fetched.created_at == created.task.created_at

    assert await extension.update_task(
        task_id, "completed", status_message="done", payload={"content": []}
    )
    fetched = await extension._handle_get_task(None, _request(GetTaskRequest, task_id))
    assert fetched.status == "completed"
    assert fetched.status_message == "done"
    result = await extension._handle_get_payload(None, _request(GetTaskPayloadRequest, task_id))
    assert result == {"content": []}


@pytest.mark.asyncio
async def test_task_cancel_is_terminal_and_missing_task_fails() -> None:
    extension = TasksExtension()
    created = await extension._create_task_tool()
    task_id = created.task.task_id

    await extension._handle_cancel_task(None, _request(CancelTaskRequest, task_id))
    fetched = await extension._handle_get_task(None, _request(GetTaskRequest, task_id))
    assert fetched.status == "cancelled"
    assert await extension.update_task(task_id, "completed") is False
    assert await extension.update_task("missing", "completed") is False

    with pytest.raises(Exception, match="Task not found"):
        await extension._handle_get_payload(None, _request(GetTaskPayloadRequest, "missing"))
    with pytest.raises(Exception, match="Task not found"):
        await extension._handle_get_task(None, _request(GetTaskRequest, "missing"))
    with pytest.raises(Exception, match="Task not found"):
        await extension._handle_cancel_task(None, _request(CancelTaskRequest, "missing"))


@pytest.mark.asyncio
async def test_task_ttl_hides_expired_task() -> None:
    extension = TasksExtension(ttl_ms=60_000)
    created = await extension._create_task_tool()
    entry = extension._tasks[created.task.task_id]
    entry.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    listed = await extension._handle_list_tasks(None, ListTasksRequest())
    assert listed.tasks == []


@pytest.mark.asyncio
async def test_task_extension_helpers() -> None:
    extension = TasksExtension()
    server = MCPServer("test", extensions=[extension])
    assert get_tasks_extension(server) is extension
    created = await create_task(server, "triage")
    assert created.task.status == "working"
