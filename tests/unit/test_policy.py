import pytest
from mcp.server.mcpserver.exceptions import ToolError

from taskflow_mcp.policy import TOOL_SCOPES, is_admin, require_scope
from taskflow_mcp.tools import Principal


@pytest.mark.parametrize(
    ("scopes", "tool", "allowed"),
    [
        (frozenset({"tasks.read"}), name, scope == "tasks.read")
        for name, scope in TOOL_SCOPES.items()
    ]
    + [
        (frozenset({"tasks.read", "tasks.write"}), name, scope != "tasks.admin")
        for name, scope in TOOL_SCOPES.items()
    ]
    + [(frozenset(TOOL_SCOPES.values()), name, True) for name in TOOL_SCOPES],
)
def test_scope_matrix(scopes: frozenset[str], tool: str, allowed: bool) -> None:
    principal = Principal("user", "client", scopes)
    if allowed:
        require_scope(principal, tool)
    else:
        with pytest.raises(ToolError, match="forbidden"):
            require_scope(principal, tool)


def test_unknown_tool_denied_by_default() -> None:
    with pytest.raises(ToolError, match="forbidden"):
        require_scope(Principal("u", "c", frozenset(TOOL_SCOPES.values())), "unknown")


def test_admin_detection() -> None:
    assert is_admin(Principal("u", "c", frozenset({"tasks.admin"})))
