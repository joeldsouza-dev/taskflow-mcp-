"""Run TaskFlow MCP with Uvicorn."""

import uvicorn

from taskflow_mcp.config import get_settings
from taskflow_mcp.server import build_app


def main() -> None:
    uvicorn.run(build_app(get_settings()), host="0.0.0.0", port=8000, log_config=None)  # noqa: S104


if __name__ == "__main__":
    main()
