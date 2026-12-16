"""Per-tool authorization and task visibility policy."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

from mcp.server.mcpserver.exceptions import ToolError

from taskflow_mcp.store import Task

if TYPE_CHECKING:
    from taskflow_mcp.tools import Principal

TOOL_SCOPES: Final[Mapping[str, str]] = {
    "whoami": "tasks.read",
    "list_tasks": "tasks.read",
    "get_task": "tasks.read",
    "create_task": "tasks.write",
    "update_task_status": "tasks.write",
    "delete_task": "tasks.admin",
}


def require_scope(principal: Principal, tool_name: str) -> None:
    scope = TOOL_SCOPES.get(tool_name)
    if scope is None or scope not in principal.scopes:
        raise ToolError("forbidden" if scope is None else f"forbidden: requires scope {scope}")


def is_admin(principal: Principal) -> bool:
    return "tasks.admin" in principal.scopes


def visible(principal: Principal, task: Task) -> bool:
    return is_admin(principal) or task.owner_sub == principal.subject
