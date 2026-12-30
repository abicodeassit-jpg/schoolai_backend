"""Official MCP SDK server for database-registered GET connectors."""
from typing import Any
from mcp.server.fastmcp import FastMCP

from .api_connector import execute_connector
from .repository import database_connection, get_tool_config, list_active_tool_configs
from .tool_registry import input_schema_from_config, synchronize_all_tools

mcp = FastMCP("School AI Dynamic API Registry")


def _register_tool(row: dict[str, Any]) -> None:
    name = row["tool_name"]
    description = row.get("tool_description") or "Retrieve live JSON data from a registered GET API."

    async def handler(**arguments: Any) -> dict[str, Any]:
        with database_connection() as conn:
            current = get_tool_config(conn, row["tool_id"])
        if not current or not current["tool_active"] or not current["api_active"] or current["http_method"] != "GET":
            return {"success": False, "error": "MCP tool or connector is inactive."}
        allowed = set((current.get("input_schema") or {}).get("properties", {}))
        if any(key not in allowed for key in arguments):
            return {"success": False, "error": "Unsupported tool parameter."}
        # Phase 4 owns URL, credentials, method, allowlist, response, and logging controls.
        result = await execute_connector(current["api_id"], "mcp", test_only=False, query_override=arguments)
        return result

    mcp.add_tool(handler, name=name, description=description)


def rebuild_tools() -> int:
    rows = synchronize_all_tools()
    for row in rows:
        _register_tool(row)
    return len(rows)


def streamable_http_app():
    """Return the official SDK Streamable HTTP ASGI application."""
    rebuild_tools()
    return mcp.streamable_http_app()
