import sqlite3

import pytest

from taskflow_mcp.store import TaskStore


@pytest.fixture
async def store(tmp_path):  # type: ignore[no-untyped-def]
    result = TaskStore(tmp_path / "tasks.db")
    await result.init()
    return result


async def test_create_get_round_trip(store: TaskStore) -> None:
    created = await store.create("One", "Description", "alice")
    assert await store.get(created.id) == created


async def test_list_filters_owner_status_and_limit(store: TaskStore) -> None:
    first = await store.create("One", "", "alice")
    await store.update_status(first.id, "done")
    await store.create("Two", "", "bob")
    await store.create("Three", "", "alice")

    assert [task.title for task in await store.list("alice", "done", 20)] == ["One"]
    assert len(await store.list("alice", None, 1)) == 1


async def test_update_missing_and_delete_missing(store: TaskStore) -> None:
    assert await store.update_status(999, "done") is None
    assert await store.delete(999) is False


async def test_invalid_status_rejected_by_database(store: TaskStore) -> None:
    await store.create("One", "", "alice")
    with pytest.raises(sqlite3.IntegrityError):
        await store.update_status(1, "invalid")  # type: ignore[arg-type]
