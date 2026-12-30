"""Small, parameterized PostgreSQL repository for the MCP registry.

The repository intentionally has no HTTP CRUD surface in Phase 2. Secrets are
never selected by these helpers; sensitive headers are represented by a
credential reference instead of a plaintext value.
"""

from contextlib import contextmanager
import json
import os
from typing import Any, Iterator


@contextmanager
def database_connection() -> Iterator[Any]:
    """Open the same DATABASE_URL used by the existing master module."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured.")
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(url, connect_timeout=5, row_factory=dict_row) as conn:
        yield conn


def check_database_ready() -> bool:
    try:
        with database_connection() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def create_api_registry(conn: Any, values: dict[str, Any]) -> dict[str, Any]:
    """Insert a GET-only API registry row; return non-secret fields only."""
    query = """
        INSERT INTO mcp.api_registry
          (api_name, description, api_url, http_method, auth_type, credential_ref,
           query_params, response_schema, is_active, created_by)
        VALUES (%(api_name)s, %(description)s, %(api_url)s, 'GET', %(auth_type)s,
                %(credential_ref)s, %(query_params)s::jsonb, %(response_schema)s::jsonb,
                %(is_active)s, %(created_by)s)
        RETURNING id, api_name, description, api_url, http_method, auth_type,
                  credential_ref, query_params, response_schema, is_active,
                  created_by, created_at, updated_at
    """
    params = {**values, "query_params": json.dumps(values.get("query_params", {})), "response_schema": json.dumps(values.get("response_schema", {}))}
    return conn.execute(query, params).fetchone()


def add_api_header(conn: Any, api_id: int, values: dict[str, Any]) -> dict[str, Any]:
    """Insert a header while enforcing secret-by-reference at the database layer."""
    query = """
        INSERT INTO mcp.api_headers
          (api_id, header_name, header_value, credential_ref, is_sensitive)
        VALUES (%(api_id)s, %(header_name)s,
                CASE WHEN %(is_sensitive)s THEN NULL ELSE %(header_value)s END,
                %(credential_ref)s, %(is_sensitive)s)
        RETURNING id, api_id, header_name, is_sensitive, created_at
    """
    return conn.execute(query, {"api_id": api_id, **values}).fetchone()


def create_tool_registry(conn: Any, api_id: int, values: dict[str, Any]) -> dict[str, Any]:
    query = """
        INSERT INTO mcp.tool_registry
          (api_id, tool_name, tool_description, input_schema, is_active)
        VALUES (%(api_id)s, %(tool_name)s, %(tool_description)s,
                %(input_schema)s::jsonb, %(is_active)s)
        RETURNING id, api_id, tool_name, tool_description, input_schema,
                  is_active, created_at, updated_at
    """
    params = {"api_id": api_id, **values, "input_schema": json.dumps(values.get("input_schema", {}))}
    return conn.execute(query, params).fetchone()


def write_execution_log(conn: Any, values: dict[str, Any]) -> int:
    query = """
        INSERT INTO mcp.execution_logs
          (api_id, tool_id, executed_by, http_status, execution_time_ms,
           success, error_message)
        VALUES (%(api_id)s, %(tool_id)s, %(executed_by)s, %(http_status)s,
                %(execution_time_ms)s, %(success)s, %(error_message)s)
        RETURNING id
    """
    safe_values = {**values, "error_message": _safe_error(values.get("error_message"))}
    return conn.execute(query, safe_values).fetchone()["id"]


def _safe_error(value: Any) -> str | None:
    """Keep credentials out of persisted execution errors."""
    if value is None:
        return None
    text = str(value)
    for key in ("authorization", "x-api-key", "api_key", "token", "password", "secret"):
        text = text.replace(key, "[redacted]")
    return text[:4000]


_PUBLIC_API_FIELDS = "id, api_name, description, api_url, http_method, auth_type, credential_ref, query_params, response_schema, is_active, created_by, created_at, updated_at"


def list_connectors(conn: Any, *, limit: int, offset: int, search: str | None):
    where = "WHERE 1=1"
    params = {"limit": limit, "offset": offset}
    if search:
        where += " AND (api_name ILIKE %(search)s OR description ILIKE %(search)s)"
        params["search"] = f"%{search}%"
    total = conn.execute(f"SELECT COUNT(*) AS count FROM mcp.api_registry {where}", params).fetchone()["count"]
    rows = conn.execute(f"SELECT {_PUBLIC_API_FIELDS} FROM mcp.api_registry {where} ORDER BY id DESC LIMIT %(limit)s OFFSET %(offset)s", params).fetchall()
    return rows, total


def get_connector(conn: Any, api_id: int):
    row = conn.execute(f"SELECT {_PUBLIC_API_FIELDS} FROM mcp.api_registry WHERE id = %s", (api_id,)).fetchone()
    if not row:
        return None
    row["headers"] = conn.execute("SELECT id, api_id, header_name, credential_ref, is_sensitive, created_at FROM mcp.api_headers WHERE api_id = %s ORDER BY id", (api_id,)).fetchall()
    return row


def get_connector_for_execution(conn: Any, api_id: int):
    row = conn.execute("SELECT id, api_url, http_method, auth_type, credential_ref, query_params, is_active FROM mcp.api_registry WHERE id = %s", (api_id,)).fetchone()
    if row:
        row["headers"] = conn.execute("SELECT header_name, header_value, credential_ref, is_sensitive FROM mcp.api_headers WHERE api_id = %s ORDER BY id", (api_id,)).fetchall()
    return row


def update_connector(conn: Any, api_id: int, values: dict[str, Any]):
    allowed = {k: v for k, v in values.items() if k in {"api_name", "description", "api_url", "auth_type", "credential_ref", "query_params", "is_active"} and v is not None}
    if allowed:
        assignments, params = [], {"id": api_id}
        for key, value in allowed.items():
            assignments.append(f"{key} = %({key})s::jsonb" if key == "query_params" else f"{key} = %({key})s")
            params[key] = json.dumps(value) if key == "query_params" else value
        assignments.append("updated_at = NOW()")
        conn.execute(f"UPDATE mcp.api_registry SET {', '.join(assignments)} WHERE id = %(id)s", params)
    return get_connector(conn, api_id)


def delete_or_deactivate_connector(conn: Any, api_id: int):
    exists = conn.execute("SELECT EXISTS (SELECT 1 FROM mcp.api_registry WHERE id = %s) AS present", (api_id,)).fetchone()["present"]
    if not exists:
        return None
    logs = conn.execute("SELECT EXISTS (SELECT 1 FROM mcp.execution_logs WHERE api_id = %s) AS present", (api_id,)).fetchone()["present"]
    if logs:
        conn.execute("UPDATE mcp.api_registry SET is_active = FALSE, updated_at = NOW() WHERE id = %s", (api_id,))
        return "deactivated"
    conn.execute("DELETE FROM mcp.api_registry WHERE id = %s", (api_id,))
    return "deleted"


def update_response_schema(conn: Any, api_id: int, schema: dict[str, Any]) -> bool:
    row = conn.execute("UPDATE mcp.api_registry SET response_schema = %s::jsonb, updated_at = NOW() WHERE id = %s RETURNING id", (json.dumps(schema), api_id)).fetchone()
    return bool(row)


def list_active_tool_configs(conn: Any):
    return conn.execute("""
        SELECT a.id AS api_id, a.api_name, a.description, a.is_active AS api_active,
               a.query_params, a.response_schema, t.id AS tool_id, t.tool_name,
               t.tool_description, t.input_schema, t.is_active AS tool_active
        FROM mcp.api_registry a JOIN mcp.tool_registry t ON t.api_id = a.id
        WHERE a.is_active = TRUE AND t.is_active = TRUE AND a.http_method = 'GET'
        ORDER BY t.id
    """).fetchall()


def get_tool_config(conn: Any, tool_id: int):
    return conn.execute("""
        SELECT t.id AS tool_id, t.api_id, t.tool_name, t.tool_description,
               t.input_schema, t.is_active AS tool_active, a.is_active AS api_active,
               a.http_method FROM mcp.tool_registry t
        JOIN mcp.api_registry a ON a.id = t.api_id WHERE t.id = %s
    """, (tool_id,)).fetchone()


def upsert_tool(conn: Any, api_id: int, name: str, description: str, schema: dict[str, Any]) -> dict[str, Any]:
    row = conn.execute("""
        INSERT INTO mcp.tool_registry (api_id, tool_name, tool_description, input_schema, is_active)
        VALUES (%s, %s, %s, %s::jsonb, TRUE)
        ON CONFLICT (tool_name) DO UPDATE SET api_id = EXCLUDED.api_id,
          tool_description = EXCLUDED.tool_description, input_schema = EXCLUDED.input_schema,
          is_active = TRUE, updated_at = NOW()
        RETURNING id, api_id, tool_name, tool_description, input_schema, is_active
    """, (api_id, name, description, json.dumps(schema))).fetchone()
    return row


def deactivate_tools_for_api(conn: Any, api_id: int) -> None:
    conn.execute("UPDATE mcp.tool_registry SET is_active = FALSE, updated_at = NOW() WHERE api_id = %s", (api_id,))

