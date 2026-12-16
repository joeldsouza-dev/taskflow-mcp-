import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from pytest_httpserver import HTTPServer

from taskflow_mcp.config import Settings
from taskflow_mcp.server import build_app


@pytest.fixture
def settings(httpserver: HTTPServer) -> Settings:
    return Settings(
        mcp_public_url="http://localhost:8000/mcp",
        oidc_issuer=httpserver.url_for("/realms/taskflow"),
        oidc_jwks_url=httpserver.url_for("/jwks"),
        oidc_audience=["http://localhost:8000/mcp"],
        database_path=":memory:",
    )


async def test_http_auth_and_discovery(settings: Settings) -> None:
    app = build_app(settings)
    async with LifespanManager(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            missing = await client.post("/mcp", json={})
            assert missing.status_code == 401
            assert "resource_metadata=" in missing.headers["www-authenticate"]
            invalid = await client.post(
                "/mcp", json={}, headers={"Authorization": "Bearer garbage"}
            )
            assert invalid.status_code == 401
            metadata = await client.get("/.well-known/oauth-protected-resource/mcp")
            assert metadata.status_code == 200
            assert metadata.json()["resource"] == "http://localhost:8000/mcp"
            assert settings.oidc_issuer in metadata.json()["authorization_servers"]
            assert (await client.get("/healthz")).status_code == 200
