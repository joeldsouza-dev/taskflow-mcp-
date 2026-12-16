"""Task tool business operations exposed through MCP."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from taskflow_mcp.store import Status, Task, TaskStore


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


async def whoami(principal: Principal) -> dict[str, object]:
    return {
        "sub": principal.subject,
        "client_id": principal.client_id,
        "scopes": sorted(principal.scopes),
    }


async def list_tasks(
    principal: Principal,
    store: TaskStore,
    status: Annotated[Status | None, Field(default=None)] = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> list[Task]:
    return await store.list(principal.subject, status, limit)


async def get_task(
    principal: Principal, store: TaskStore, task_id: Annotated[int, Field(ge=1)]
) -> Task:
    from mcp.server.mcpserver.exceptions import ToolError

    task = await store.get(task_id)
    if task is None:
        raise ToolError("task not found")
    return task


async def create_task(
    principal: Principal,
    store: TaskStore,
    title: Annotated[str, Field(min_length=1, max_length=200)],
    description: Annotated[str, Field(max_length=2000)] = "",
) -> Task:
    return await store.create(title, description, principal.subject)


async def update_task_status(
    principal: Principal,
    store: TaskStore,
    task_id: Annotated[int, Field(ge=1)],
    status: Status,
) -> Task:
    from mcp.server.mcpserver.exceptions import ToolError

    task = await store.update_status(task_id, status)
    if task is None:
        raise ToolError("task not found")
    return task


async def delete_task(
    principal: Principal, store: TaskStore, task_id: Annotated[int, Field(ge=1)]
) -> dict[str, bool]:
    from mcp.server.mcpserver.exceptions import ToolError

    if not await store.delete(task_id):
        raise ToolError("task not found")
    return {"deleted": True}
