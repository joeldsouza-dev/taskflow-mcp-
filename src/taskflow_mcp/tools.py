"""Task tool business operations exposed through MCP."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps
from typing import Annotated, ParamSpec, TypeVar

from pydantic import Field

from taskflow_mcp.policy import is_admin, require_scope, visible
from taskflow_mcp.store import Status, Task, TaskStore

P = ParamSpec("P")
R = TypeVar("R")


def secured_tool(name: str) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorate(function: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(function)
        async def wrapper(principal: Principal, *args: object, **kwargs: object) -> object:
            require_scope(principal, name)
            return await function(principal, *args, **kwargs)  # type: ignore[arg-type]

        return wrapper  # type: ignore[return-value]

    return decorate


@dataclass(frozen=True)
class Principal:
    subject: str
    client_id: str
    scopes: frozenset[str]


def current_principal() -> Principal:
    from mcp.server.auth.middleware.auth_context import get_access_token
    from mcp.server.mcpserver.exceptions import ToolError

    token = get_access_token()
    if token is None:
        raise ToolError("unauthenticated")
    return Principal(token.subject or "", token.client_id, frozenset(token.scopes))


@secured_tool("whoami")
async def whoami(principal: Principal) -> dict[str, object]:
    return {
        "sub": principal.subject,
        "client_id": principal.client_id,
        "scopes": sorted(principal.scopes),
    }


@secured_tool("list_tasks")
async def list_tasks(
    principal: Principal,
    store: TaskStore,
    status: Annotated[Status | None, Field(default=None)] = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> list[Task]:
    return await store.list(None if is_admin(principal) else principal.subject, status, limit)


@secured_tool("get_task")
async def get_task(
    principal: Principal, store: TaskStore, task_id: Annotated[int, Field(ge=1)]
) -> Task:
    from mcp.server.mcpserver.exceptions import ToolError

    task = await store.get(task_id)
    if task is None or not visible(principal, task):
        raise ToolError("task not found")
    return task


@secured_tool("create_task")
async def create_task(
    principal: Principal,
    store: TaskStore,
    title: Annotated[str, Field(min_length=1, max_length=200)],
    description: Annotated[str, Field(max_length=2000)] = "",
) -> Task:
    return await store.create(title, description, principal.subject)


@secured_tool("update_task_status")
async def update_task_status(
    principal: Principal,
    store: TaskStore,
    task_id: Annotated[int, Field(ge=1)],
    status: Status,
) -> Task:
    from mcp.server.mcpserver.exceptions import ToolError

    task = await store.update_status(task_id, status)
    if task is None or not visible(principal, task):
        raise ToolError("task not found")
    return task


@secured_tool("delete_task")
async def delete_task(
    principal: Principal, store: TaskStore, task_id: Annotated[int, Field(ge=1)]
) -> dict[str, bool]:
    from mcp.server.mcpserver.exceptions import ToolError

    if not await store.delete(task_id):
        raise ToolError("task not found")
    return {"deleted": True}
