"""Task tool business operations exposed through MCP."""

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps
from time import perf_counter
from typing import Annotated, ParamSpec, TypeVar

from opentelemetry import trace
from opentelemetry.trace import SpanKind, StatusCode
from opentelemetry.trace import Status as SpanStatus
from pydantic import Field

from taskflow_mcp.observability import audit
from taskflow_mcp.policy import is_admin, require_scope, visible
from taskflow_mcp.store import Status, Task, TaskStore

P = ParamSpec("P")
R = TypeVar("R")


def secured_tool(name: str) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorate(function: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(function)
        async def wrapper(principal: Principal, *args: object, **kwargs: object) -> object:
            started = perf_counter()
            outcome = "success"
            error_type: str | None = None
            bound = inspect.signature(function).bind_partial(principal, *args, **kwargs)
            arg_names = sorted(key for key in bound.arguments if key not in {"principal", "store"})
            task_value = bound.arguments.get("task_id")
            tracer = trace.get_tracer("taskflow_mcp.tools")
            with tracer.start_as_current_span(f"tools/call {name}", kind=SpanKind.INTERNAL) as span:
                span.set_attribute("mcp.method.name", "tools/call")
                span.set_attribute("gen_ai.tool.name", name)
                span.set_attribute("taskflow.client_id", principal.client_id)
                if isinstance(task_value, int):
                    span.set_attribute("taskflow.task_id", task_value)
                try:
                    require_scope(principal, name)
                    result = await function(principal, *args, **kwargs)  # type: ignore[arg-type]
                    return result
                except Exception as exc:
                    from mcp.server.mcpserver.exceptions import ToolError

                    message = str(exc)
                    if isinstance(exc, ToolError) and message.startswith("forbidden"):
                        outcome = "denied"
                        raise
                    if isinstance(exc, ToolError) and message == "task not found":
                        outcome = "not_found"
                        raise
                    outcome = "error"
                    error_type = type(exc).__name__
                    span.record_exception(exc)
                    span.set_status(SpanStatus(StatusCode.ERROR))
                    raise ToolError("internal error") from exc
                finally:
                    span.set_attribute("taskflow.outcome", outcome)
                    audit(
                        tool=name,
                        outcome=outcome,
                        subject=principal.subject,
                        client_id=principal.client_id,
                        scopes=sorted(principal.scopes),
                        duration_ms=round((perf_counter() - started) * 1000, 1),
                        arg_names=arg_names,
                        task_id=task_value if isinstance(task_value, int) else None,
                        exception_type=error_type,
                    )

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
