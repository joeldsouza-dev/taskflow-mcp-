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


async def test_non_owner_is_hidden_and_admin_can_list(tool_context) -> None:  # type: ignore[no-untyped-def]
    store, _ = tool_context
    writer_a = Principal("alice", "writer", frozenset({"tasks.read", "tasks.write"}))
    writer_b = Principal("bob", "writer2", frozenset({"tasks.read", "tasks.write"}))
    admin = Principal("root", "admin", frozenset({"tasks.read", "tasks.admin"}))
    owned = await create_task(writer_a, store, "Alice task")
    with pytest.raises(ToolError, match="task not found"):
        await get_task(writer_b, store, owned.id)
    with pytest.raises(ToolError, match="task not found"):
        await update_task_status(writer_b, store, owned.id, "done")
    assert (await get_task(admin, store, owned.id)).id == owned.id
    assert [item.id for item in await list_tasks(writer_b, store)] == []
    assert [item.id for item in await list_tasks(admin, store)] == [owned.id]
