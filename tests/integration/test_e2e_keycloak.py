"""End-to-end authorization checks against the local Compose stack."""

import json
import urllib.parse
import urllib.request

import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

OIDC_ENDPOINT = "http://localhost:8080/realms/taskflow/protocol/openid-connect/token"
MCP_URL = "http://localhost:8000/mcp"


def token(client_id: str) -> str:
    data = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
    request = urllib.request.Request(
        OIDC_ENDPOINT,
        data=data,
        headers={
            "Authorization": "Basic "
            + __import__("base64").b64encode(f"{client_id}:{client_id}-secret".encode()).decode()
        },
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310 - fixed localhost OIDC endpoint
        return json.loads(response.read())["access_token"]


async def call(client_id: str, name: str, arguments: dict[str, object] | None = None):
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token(client_id)}"})
    async with http:
        async with streamable_http_client(MCP_URL, http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                return await session.call_tool(name, arguments or {})


@pytest.mark.integration
async def test_taskflow_access_control() -> None:
    async with httpx2.AsyncClient() as anonymous:
        unauthenticated = await anonymous.post(MCP_URL, json={})
        assert unauthenticated.status_code == 401
        assert "resource_metadata=" in unauthenticated.headers["www-authenticate"]
    reader_tools = await call("taskflow-reader", "list_tasks")
    assert not reader_tools.isError
    assert (await call("taskflow-reader", "create_task", {"title": "blocked"})).isError

    created = await call("taskflow-writer", "create_task", {"title": "owned by writer"})
    task = json.loads(created.content[0].text)
    task_id = task["id"]
    assert not (
        await call("taskflow-writer", "update_task_status", {"task_id": task_id, "status": "doing"})
    ).isError
    assert (await call("taskflow-writer", "delete_task", {"task_id": task_id})).isError
    assert (await call("taskflow-writer2", "get_task", {"task_id": task_id})).content[
        0
    ].text == "task not found"
    listed = await call("taskflow-writer2", "list_tasks")
    assert str(task_id) not in listed.content[0].text
    assert not (await call("taskflow-admin", "delete_task", {"task_id": task_id})).isError
    identity = await call("taskflow-reader", "whoami")
    assert json.loads(identity.content[0].text)["client_id"] == "taskflow-reader"
