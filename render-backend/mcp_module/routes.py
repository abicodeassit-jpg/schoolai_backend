"""MCP health and administrator-only connector registry routes."""
import os
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query
from .repository import add_api_header, check_database_ready, create_api_registry, database_connection, delete_or_deactivate_connector, get_connector, list_connectors, update_connector, update_response_schema
from .schemas import APIRegistryCreate, APIRegistryUpdate, MCPHealthResponse
from .api_connector import execute_connector
from .schema_detector import discover_schema
from .repository import list_active_tool_configs, get_tool_config
from .tool_registry import synchronize_api_tool
from .mcp_client import client_status, discover_tools, execute_tool, MCPClientError, server_url
from .gemini_service import chat as gemini_chat, GeminiServiceError
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/mcp", tags=["mcp"])
class MCPClientExecuteRequest(BaseModel):
    tool_name: str = Field(min_length=1, max_length=200)
    arguments: dict = Field(default_factory=dict)

class MCPChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=120)

@router.get("/health", response_model=MCPHealthResponse)
async def mcp_health() -> MCPHealthResponse:
    ready = check_database_ready()
    return MCPHealthResponse(status="ok" if ready else "degraded", service="mcp-connector", sdk="mcp", database_ready=ready)

def make_router(auth_dependency):
    secured = APIRouter(prefix="/api/mcp", tags=["mcp"])
    def admin(user: str = Depends(auth_dependency)):
        if not os.getenv("MASTER_ADMIN_USERNAME") or user != os.getenv("MASTER_ADMIN_USERNAME"):
            raise HTTPException(403, "Administrator permission required.")
        return user
    def valid_url(value: str):
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(422, "api_url must be an absolute HTTP(S) URL.")
    @secured.get("/connectors")
    def connectors(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), search: str | None = None, _user=Depends(admin)):
        with database_connection() as conn:
            rows, total = list_connectors(conn, limit=page_size, offset=(page - 1) * page_size, search=search)
        return {"items": rows, "page": page, "page_size": page_size, "total": total}
    @secured.get("/connectors/{api_id}")
    def connector(api_id: int, _user=Depends(admin)):
        with database_connection() as conn: row = get_connector(conn, api_id)
        if not row: raise HTTPException(404, "Connector not found.")
        return row
    @secured.post("/connectors", status_code=201)
    def create(body: APIRegistryCreate, _user=Depends(admin)):
        valid_url(body.api_url)
        if body.http_method.upper() != "GET": raise HTTPException(422, "Only GET connectors are supported.")
        with database_connection() as conn:
            try:
                row = create_api_registry(conn, body.model_dump(exclude={"http_method", "headers"}))
                for header in body.headers: add_api_header(conn, row["id"], header.model_dump())
                conn.commit()
            except Exception as error:
                conn.rollback()
                if "unique" in str(error).lower(): raise HTTPException(409, "A connector with this name already exists.")
                raise
        return row
    @secured.put("/connectors/{api_id}")
    def update(api_id: int, body: APIRegistryUpdate, _user=Depends(admin)):
        if body.api_url: valid_url(body.api_url)
        with database_connection() as conn:
            row = update_connector(conn, api_id, body.model_dump(exclude_unset=True, exclude={"headers"}))
            if not row: raise HTTPException(404, "Connector not found.")
            if body.headers is not None:
                conn.execute("DELETE FROM mcp.api_headers WHERE api_id = %s", (api_id,))
                for header in body.headers: add_api_header(conn, api_id, header.model_dump())
                row = get_connector(conn, api_id)
            conn.commit()
        return row
    @secured.delete("/connectors/{api_id}")
    def delete(api_id: int, _user=Depends(admin)):
        with database_connection() as conn:
            action = delete_or_deactivate_connector(conn, api_id)
            if not action: raise HTTPException(404, "Connector not found.")
            conn.commit()
        return {"id": api_id, "action": action}
    @secured.patch("/connectors/{api_id}/status")
    def status(api_id: int, is_active: bool = Query(...), _user=Depends(admin)):
        with database_connection() as conn:
            row = update_connector(conn, api_id, {"is_active": is_active})
            if not row: raise HTTPException(404, "Connector not found.")
            conn.commit()
        return row
    @secured.post("/connectors/{api_id}/test")
    async def test_connector(api_id: int, _user=Depends(admin)):
        return await execute_connector(api_id, _user, test_only=True)
    @secured.post("/connectors/{api_id}/discover")
    async def discover(api_id: int, _user=Depends(admin)):
        result = await execute_connector(api_id, _user, test_only=True)
        if not result.get("success"):
            raise HTTPException(status_code=result.get("http_status") or 502, detail=result.get("error", "API discovery failed."))
        metadata = discover_schema(result.get("data"))
        with database_connection() as conn:
            if not update_response_schema(conn, api_id, metadata["json_schema"]):
                raise HTTPException(404, "Connector not found.")
            conn.commit()
        return {"connector_id": api_id, **metadata}
    @secured.get("/tools")
    def tools(_user=Depends(admin)):
        with database_connection() as conn: rows = list_active_tool_configs(conn)
        return [{"id": row["tool_id"], "api_id": row["api_id"], "tool_name": row["tool_name"], "description": row["tool_description"], "input_schema": row["input_schema"]} for row in rows]
    @secured.post("/tools/{tool_id}/refresh")
    def refresh_tool(tool_id: int, _user=Depends(admin)):
        with database_connection() as conn: row = get_tool_config(conn, tool_id)
        if not row: raise HTTPException(404, "Tool not found.")
        result = synchronize_api_tool(row["api_id"])
        return result or {"id": tool_id, "is_active": False}
    @secured.get("/client/status")
    async def client_connection_status(token=Depends(auth_dependency), _user=Depends(admin)):
        try: return await client_status(token)
        except MCPClientError as error: raise HTTPException(503, {"code": error.code, "detail": str(error)})
    @secured.get("/client/tools")
    async def client_tools(token=Depends(auth_dependency), _user=Depends(admin)):
        try: return {"server_url": server_url(), "tools": await discover_tools(token)}
        except MCPClientError as error: raise HTTPException(503, {"code": error.code, "detail": str(error)})
    @secured.post("/client/execute")
    async def client_execute(body: MCPClientExecuteRequest, token=Depends(auth_dependency), _user=Depends(admin)):
        try: return await execute_tool(body.tool_name, body.arguments, token)
        except MCPClientError as error: raise HTTPException(400 if error.code in {"invalid_arguments", "tool_not_found"} else 503, {"code": error.code, "detail": str(error)})
    @secured.post("/chat")
    async def mcp_chat(body: MCPChatRequest, token=Depends(auth_dependency), _user=Depends(admin)):
        try: return await gemini_chat(body.message, _user, token, body.conversation_id)
        except (GeminiServiceError, MCPClientError) as error: raise HTTPException(503, "MCP chat is temporarily unavailable.") from error
    return secured
