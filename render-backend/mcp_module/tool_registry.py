"""Synchronization and safe naming for database-backed MCP tools."""
import re
from .repository import database_connection, list_active_tool_configs, upsert_tool, deactivate_tools_for_api


def tool_name(api_id: int, api_name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_]+", "_", api_name).strip("_").lower() or "api"
    return f"get_{clean}_{api_id}"


def input_schema_from_config(config: dict) -> dict:
    # Query parameters are the only caller-controlled values; URL/auth/method remain server-side.
    configured = config.get("query_params") or {}
    return {"type": "object", "properties": {str(key): {"type": "string"} for key in configured}, "additionalProperties": False}


def synchronize_api_tool(api_id: int) -> dict | None:
    with database_connection() as conn:
        row = conn.execute("SELECT id, api_name, description, is_active, query_params, http_method FROM mcp.api_registry WHERE id = %s", (api_id,)).fetchone()
        if not row: return None
        if not row["is_active"] or row["http_method"] != "GET":
            deactivate_tools_for_api(conn, api_id); conn.commit(); return None
        result = upsert_tool(conn, api_id, tool_name(api_id, row["api_name"]), row["description"] or f"GET data from {row['api_name']}", input_schema_from_config(row))
        conn.commit(); return result


def synchronize_all_tools() -> list[dict]:
    with database_connection() as conn: rows = list(list_active_tool_configs(conn))
    for row in rows: synchronize_api_tool(row["api_id"])
    return rows
