"""Pydantic contracts for MCP registry storage and module health."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MCPHealthResponse(BaseModel):
    status: str
    service: str
    phase: int = 2
    sdk: str
    database_ready: bool


class APIRegistryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    api_url: str = Field(min_length=1, max_length=2000)
    http_method: str = "GET"
    auth_type: str | None = Field(default=None, max_length=50)
    credential_ref: str | None = Field(default=None, max_length=500)
    query_params: dict[str, Any] = Field(default_factory=dict)
    response_schema: dict[str, Any] = Field(default_factory=dict)
    headers: list["APIHeaderCreate"] = Field(default_factory=list)
    is_active: bool = True
    created_by: str | None = Field(default=None, max_length=200)


class APIRegistryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    api_url: str | None = Field(default=None, min_length=1, max_length=2000)
    auth_type: str | None = Field(default=None, max_length=50)
    credential_ref: str | None = Field(default=None, max_length=500)
    query_params: dict[str, Any] | None = None
    headers: list["APIHeaderCreate"] | None = None
    is_active: bool | None = None


class APIHeaderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    header_name: str = Field(min_length=1, max_length=200)
    header_value: str | None = Field(default=None, max_length=4000)
    credential_ref: str | None = Field(default=None, max_length=500)
    is_sensitive: bool = False


class ToolRegistryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_name: str = Field(min_length=1, max_length=200)
    tool_description: str | None = Field(default=None, max_length=2000)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class ExecutionLogCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_id: int
    tool_id: int | None = None
    executed_by: str | None = Field(default=None, max_length=200)
    http_status: int | None = None
    execution_time_ms: int | None = Field(default=None, ge=0)
    success: bool = False
    error_message: str | None = Field(default=None, max_length=4000)


# Resolve the forward reference used by create/update payloads after all models load.
APIRegistryCreate.model_rebuild()
APIRegistryUpdate.model_rebuild()

