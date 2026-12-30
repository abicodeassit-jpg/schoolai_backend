"""Secure asynchronous execution of registered GET connectors."""
import ipaddress
import os
import socket
import time
from urllib.parse import urlparse
import httpx

from .repository import database_connection, get_connector_for_execution, write_execution_log

MAX_RESPONSE_BYTES = int(os.getenv("MCP_MAX_RESPONSE_BYTES", str(2 * 1024 * 1024)))
TIMEOUT_SECONDS = float(os.getenv("MCP_REQUEST_TIMEOUT_SECONDS", "15"))
BLOCKED_HOSTS = {"metadata.google.internal", "metadata", "169.254.169.254", "100.100.100.200"}
SAFE_HEADER_NAMES = {"accept", "content-type", "user-agent", "x-api-key", "authorization", "api-key"}


class ConnectorExecutionError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _host_allowed(host: str) -> bool:
    allowed = {item.strip().lower() for item in os.getenv("MCP_ALLOWED_HOSTS", "").split(",") if item.strip()}
    if host.lower() in {"localhost", "127.0.0.1", "::1"}:
        return True
    return host.lower() in allowed


def validate_destination(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        raise ConnectorExecutionError("Connector URL must be an absolute HTTP(S) URL without embedded credentials.")
    if host in BLOCKED_HOSTS or not _host_allowed(host):
        raise ConnectorExecutionError("Connector destination is not on the approved allowlist.")
    try:
        addresses = {item[4][0].split("%", 1)[0] for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_link_local or ip.is_loopback and host not in {"localhost", "127.0.0.1", "::1"}:
                raise ConnectorExecutionError("Connector destination resolves to a blocked network address.")
            if ip.is_private and host not in {"localhost", "127.0.0.1", "::1"} and host not in {x.lower() for x in os.getenv("MCP_ALLOWED_HOSTS", "").split(",")}:
                raise ConnectorExecutionError("Private connector destinations require explicit allowlisting.")
    except socket.gaierror as error:
        raise ConnectorExecutionError("Connector hostname could not be resolved.") from error
    return url


def _credential(reference: str | None, connector_id: int) -> str | None:
    if not reference:
        return None
    prefix = f"MCP_CREDENTIAL_{connector_id}_"
    if not reference.startswith("env:") or not reference[4:].startswith(prefix):
        raise ConnectorExecutionError("Credential reference is not approved for this connector.")
    value = os.getenv(reference[4:])
    if not value:
        raise ConnectorExecutionError("Approved credential is missing.")
    return value


def _headers(row: dict, connector_id: int) -> tuple[dict[str, str], httpx.BasicAuth | None]:
    headers = {"Accept": "application/json"}
    auth = (row.get("auth_type") or "none").lower()
    if auth == "bearer": headers["Authorization"] = f"Bearer {_credential(row.get('credential_ref'), connector_id)}"
    elif auth == "api_key": headers["X-API-Key"] = _credential(row.get("credential_ref"), connector_id) or ""
    elif auth == "custom": headers["Authorization"] = _credential(row.get("credential_ref"), connector_id) or ""
    elif auth == "basic":
        value = _credential(row.get("credential_ref"), connector_id)
        if not value or ":" not in value: raise ConnectorExecutionError("Basic credential must be username:password in the approved secret store.")
        user, password = value.split(":", 1)
        return headers, httpx.BasicAuth(user, password)
    elif auth not in {"none", ""}: raise ConnectorExecutionError("Unsupported authentication type.")
    for item in row.get("headers", []):
        name = item["header_name"]
        if name.lower() not in SAFE_HEADER_NAMES or name.lower() in {"host", "cookie"}:
            raise ConnectorExecutionError("Header is not approved for outbound requests.")
        value = _credential(item.get("credential_ref"), connector_id) if item.get("is_sensitive") else item.get("header_value")
        if value is not None: headers[name] = value
    return headers, None


def _preview(data):
    if isinstance(data, list): return {"record_count": len(data), "data": data}
    if isinstance(data, dict): return {"record_count": len(data), "data": data}
    return {"record_count": None, "data": data}


async def execute_connector(api_id: int, executed_by: str, *, test_only: bool = False, query_override: dict | None = None) -> dict:
    started = time.perf_counter()
    status_code = None
    try:
        with database_connection() as conn: row = get_connector_for_execution(conn, api_id)
        if not row: raise ConnectorExecutionError("Connector not found.")
        if not row["is_active"]: raise ConnectorExecutionError("Connector is inactive.")
        if row["http_method"] != "GET": raise ConnectorExecutionError("Only GET connectors can be executed.")
        validate_destination(row["api_url"])
        headers, auth = _headers(row, api_id)
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, verify=True, follow_redirects=False) as client:
            params = row.get("query_params") or {}
            if query_override is not None:
                if any(key not in params for key in query_override):
                    raise ConnectorExecutionError("Unsupported query parameter.")
                params = {**params, **query_override}
            response = await client.get(row["api_url"], params=params, headers=headers, auth=auth)
        status_code = response.status_code
        raw = response.content
        if len(raw) > MAX_RESPONSE_BYTES: raise ConnectorExecutionError("Response size limit exceeded.", status_code)
        if response.is_error: raise ConnectorExecutionError(f"Remote API returned HTTP {status_code}.", status_code)
        try: data = response.json()
        except ValueError as error: raise ConnectorExecutionError("Remote response was not valid JSON.", status_code) from error
        result = {"success": True, "http_status": status_code, "execution_time_ms": round((time.perf_counter()-started)*1000), "content_type": response.headers.get("content-type", "").split(";", 1)[0], **_preview(data)}
        error_message = None
    except (httpx.TimeoutException, httpx.ConnectError, httpx.RequestError, ConnectorExecutionError) as error:
        result = {"success": False, "http_status": status_code, "execution_time_ms": round((time.perf_counter()-started)*1000), "error": str(error)}
        error_message = str(error)
    with database_connection() as conn:
        write_execution_log(conn, {"api_id": api_id, "tool_id": None, "executed_by": executed_by, "http_status": status_code, "execution_time_ms": result["execution_time_ms"], "success": result["success"], "error_message": error_message})
        conn.commit()
    return result
