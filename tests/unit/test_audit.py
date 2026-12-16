import pytest
import structlog

from taskflow_mcp.observability import redact_secrets
from taskflow_mcp.store import TaskStore
from taskflow_mcp.tools import Principal, create_task, get_task


async def test_success_and_not_found_are_audited(tmp_path) -> None:  # type: ignore[no-untyped-def]
    store = TaskStore(tmp_path / "audit.db")
    await store.init()
    principal = Principal("alice", "writer", frozenset({"tasks.read", "tasks.write"}))
    with structlog.testing.capture_logs() as logs:
        task = await create_task(principal, store, "Private title", "Private description")
        with pytest.raises(Exception, match="task not found"):
            await get_task(principal, store, 999)
    events = [event for event in logs if event.get("event") == "tool_call"]
    assert [event["outcome"] for event in events] == ["success", "not_found"]
    assert events[0]["arg_names"] == ["description", "title"]
    assert "Private title" not in str(events)
    assert task.title == "Private title"


def test_nested_secret_fields_are_redacted() -> None:
    event = redact_secrets(
        None,
        "info",
        {"authorization": "Bearer secret-token", "nested": {"access_token": "hidden"}},
    )
    assert event == {"authorization": "[REDACTED]", "nested": {"access_token": "[REDACTED]"}}
