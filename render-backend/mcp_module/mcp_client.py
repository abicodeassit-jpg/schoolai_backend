"""Reusable official-SDK Streamable HTTP MCP client."""
import asyncio
import os
from typing import Any
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TIMEOUT = float(os.getenv("MCP_CLIENT_TIMEOUT_SECONDS", "20"))
RETRIES = int(os.getenv("MCP_CLIENT_RETRIES", "2"))
MAX_RESULT_CHARS = int(os.getenv("MCP_CLIENT_MAX_RESULT_CHARS", "200000"))

class MCPClientError(RuntimeError):
    def __init__(self, message: str, code: str = "mcp_client_error"):
        super().__init__(message); self.code = code

def server_url() -> str:
    value = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8000/mcp").rstrip("/")
    if value.endswith("/mcp/mcp"): value = value[:-4]
    if not value.endswith("/mcp"): value += "/mcp"
    return value

def _validate(tool: Any, arguments: dict[str, Any]) -> None:
    schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None) or {}
    allowed = set(schema.get("properties", {})); required = set(schema.get("required", []))
    if set(arguments) - allowed: raise MCPClientError("Unsupported tool argument.", "invalid_arguments")
    if required - set(arguments): raise MCPClientError("Required tool arguments are missing.", "invalid_arguments")

def _parse(result: Any) -> dict[str, Any]:
    content = []
    for item in getattr(result, "content", []) or []:
        content.append(getattr(item, "text", "") if getattr(item, "type", None) == "text" else {"type": getattr(item, "type", "unknown")})
    payload = {"is_error": bool(getattr(result, "isError", False) or getattr(result, "is_error", False)), "content": content}
    structured = getattr(result, "structuredContent", None) or getattr(result, "structured_content", None)
    if structured is not None: payload["structured_content"] = structured
    if len(str(payload)) > MAX_RESULT_CHARS: raise MCPClientError("MCP result exceeds configured limit.", "result_too_large")
    return payload

async def _run(operation, bearer_token: str | None = None):
    headers = {"Authorization": f"Bearer {bearer_token}"} if bearer_token else {}; last = None
    for attempt in range(RETRIES + 1):
        try:
            async with streamable_http_client(server_url(), headers=headers) as (read, write, _session_id):
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), TIMEOUT)
                    return await asyncio.wait_for(operation(session), TIMEOUT)
        except Exception as error:
            last = error
            if attempt < RETRIES: await asyncio.sleep(0.1 * (attempt + 1))
    raise MCPClientError("MCP server connection or operation failed.", "connection_failed") from last

async def discover_tools(bearer_token: str | None = None) -> list[dict[str, Any]]:
    async def operation(session):
        result = await session.list_tools()
        return [{"name": t.name, "description": t.description, "input_schema": getattr(t, "inputSchema", None) or getattr(t, "input_schema", {})} for t in result.tools]
    return await _run(operation, bearer_token)

async def execute_tool(name: str, arguments: dict[str, Any], bearer_token: str | None = None) -> dict[str, Any]:
    async def operation(session):
        result = await session.list_tools(); tool = next((t for t in result.tools if t.name == name), None)
        if tool is None: raise MCPClientError("MCP tool was not found.", "tool_not_found")
        _validate(tool, arguments)
        return _parse(await session.call_tool(name, arguments))
    return await _run(operation, bearer_token)

async def client_status(bearer_token: str | None = None) -> dict[str, Any]:
    tools = await discover_tools(bearer_token)
    return {"connected": True, "server_url": server_url(), "tool_count": len(tools)}
