import pytest
from mcp.server.mcpserver.exceptions import ToolError

from taskflow_mcp.store import TaskStore
from taskflow_mcp.tools import (
    Principal,
    create_task,
    delete_task,
    get_task,
    list_tasks,
    update_task_status,
    whoami,
)


@pytest.fixture
async def tool_context(tmp_path):  # type: ignore[no-untyped-def]
    store = TaskStore(tmp_path / "tools.db")
    await store.init()
    return store, Principal(
        "dev-user", "dev", frozenset({"tasks.read", "tasks.write", "tasks.admin"})
    )


async def test_task_tools_round_trip(tool_context) -> None:  # type: ignore[no-untyped-def]
    store, principal = tool_context
    created = await create_task(principal, store, "Task", "Desc")
    assert (await get_task(principal, store, created.id)).title == "Task"
    assert len(await list_tasks(principal, store)) == 1
    assert (await update_task_status(principal, store, created.id, "done")).status == "done"
    assert await delete_task(principal, store, created.id) == {"deleted": True}
    assert (await whoami(principal))["sub"] == "dev-user"


async def test_missing_task_raises_tool_error(tool_context) -> None:  # type: ignore[no-untyped-def]
    store, principal = tool_context
    with pytest.raises(ToolError, match="task not found"):
        await get_task(principal, store, 42)
