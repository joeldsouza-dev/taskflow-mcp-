"""End-to-end authorization checks against the local Compose stack."""

import json
import urllib.parse
import urllib.request

import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

OIDC_ENDPOINT = "http://localhost:8081/realms/taskflow/protocol/openid-connect/token"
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


def result_data(response):  # type: ignore[no-untyped-def]
    payload = response.structured_content
    return payload.get("result", payload)


@pytest.mark.integration
async def test_taskflow_access_control() -> None:
    async with httpx2.AsyncClient() as anonymous:
        unauthenticated = await anonymous.post(MCP_URL, json={})
        assert unauthenticated.status_code == 401
        assert "resource_metadata=" in unauthenticated.headers["www-authenticate"]
    reader_tools = await call("taskflow-reader", "list_tasks")
    assert not reader_tools.is_error
    assert (await call("taskflow-reader", "create_task", {"title": "blocked"})).is_error

    created = await call("taskflow-writer", "create_task", {"title": "owned by writer"})
    task = result_data(created)
    task_id = task["id"]
    assert not (
        await call("taskflow-writer", "update_task_status", {"task_id": task_id, "status": "doing"})
    ).is_error
    assert (await call("taskflow-writer", "delete_task", {"task_id": task_id})).is_error
    hidden = await call("taskflow-writer2", "get_task", {"task_id": task_id})
    assert hidden.is_error
    assert hidden.content[0].text.endswith("task not found")
    listed = await call("taskflow-writer2", "list_tasks")
    assert all(item["id"] != task_id for item in result_data(listed))
    assert not (await call("taskflow-admin", "delete_task", {"task_id": task_id})).is_error
    identity = await call("taskflow-reader", "whoami")
    assert result_data(identity)["client_id"] == "taskflow-reader"
