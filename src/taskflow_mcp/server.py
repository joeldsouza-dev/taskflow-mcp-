"""MCP server and Starlette application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from opentelemetry.sdk.trace import TracerProvider
from pydantic import AnyHttpUrl
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from taskflow_mcp.auth import JwtTokenVerifier
from taskflow_mcp.config import Settings
from taskflow_mcp.policy import TOOL_SCOPES
from taskflow_mcp.store import TaskStore
from taskflow_mcp.tools import (
    create_task,
    current_principal,
    delete_task,
    get_task,
    list_tasks,
    update_task_status,
    whoami,
)


def build_mcp(settings: Settings, store: TaskStore) -> MCPServer:
    server = MCPServer(
        name="taskflow",
        token_verifier=JwtTokenVerifier(settings),
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(settings.oidc_issuer),
            resource_server_url=settings.mcp_public_url,
            required_scopes=["tasks.read"],
            validate_token_resource=True,
        ),
    )

    @server.tool(name="whoami", description="Show the authenticated caller and its granted scopes.")
    async def whoami_tool() -> dict[str, object]:
        return await whoami(current_principal())

    @server.tool(name="list_tasks", description="List tasks visible to the caller.")
    async def list_tasks_tool(
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, object]]:
        tasks = await list_tasks(current_principal(), store, status, limit)  # type: ignore[arg-type]
        return [task.model_dump() for task in tasks]

    @server.tool(name="get_task", description="Get a task by its numeric ID.")
    async def get_task_tool(task_id: int) -> dict[str, object]:
        return (await get_task(current_principal(), store, task_id)).model_dump()

    @server.tool(name="create_task", description="Create a task owned by the caller.")
    async def create_task_tool(title: str, description: str = "") -> dict[str, object]:
        return (await create_task(current_principal(), store, title, description)).model_dump()

    @server.tool(name="update_task_status", description="Change a task's status.")
    async def update_task_status_tool(task_id: int, status: str) -> dict[str, object]:
        return (await update_task_status(current_principal(), store, task_id, status)).model_dump()  # type: ignore[arg-type]

    @server.tool(name="delete_task", description="Delete a task by its numeric ID.")
    async def delete_task_tool(task_id: int) -> dict[str, bool]:
        return await delete_task(current_principal(), store, task_id)

    actual_names = {tool.name for tool in server._tool_manager.list_tools()}
    if actual_names != set(TOOL_SCOPES):
        raise RuntimeError("registered MCP tools do not match the authorization policy")
    return server


def build_app(settings: Settings, tracer_provider: TracerProvider | None = None) -> Starlette:
    store = TaskStore(settings.database_path)
    mcp = build_mcp(settings, store)
    mcp_app = mcp.streamable_http_app(streamable_http_path="/mcp")

    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        await store.init()
        async with mcp.session_manager.run():
            try:
                yield
            finally:
                if tracer_provider is not None:
                    tracer_provider.shutdown()

    return Starlette(
        routes=[Route("/healthz", healthz), Mount("/", app=mcp_app)],
        middleware=[Middleware(OpenTelemetryMiddleware, excluded_urls="healthz")],
        lifespan=lifespan,
    )
