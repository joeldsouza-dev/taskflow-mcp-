"""Run TaskFlow MCP with Uvicorn."""

import uvicorn

from taskflow_mcp.config import get_settings
from taskflow_mcp.observability import setup_logging, setup_tracing
from taskflow_mcp.server import build_app


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    provider = setup_tracing(settings)
    uvicorn.run(build_app(settings, provider), host="0.0.0.0", port=8000, log_config=None)  # noqa: S104


if __name__ == "__main__":
    main()
