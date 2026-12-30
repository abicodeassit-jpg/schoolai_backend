-- Phase 2 MCP registry storage. Safe to rerun; no existing schemas are changed.
CREATE SCHEMA IF NOT EXISTS mcp;

CREATE TABLE IF NOT EXISTS mcp.api_registry (
    id BIGSERIAL PRIMARY KEY,
    api_name VARCHAR(200) NOT NULL,
    description TEXT,
    api_url TEXT NOT NULL,
    http_method VARCHAR(10) NOT NULL DEFAULT 'GET',
    auth_type VARCHAR(50),
    credential_ref VARCHAR(500),
    query_params JSONB NOT NULL DEFAULT '{}'::jsonb,
    response_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by VARCHAR(200),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT api_registry_get_only CHECK (http_method = 'GET'),
    CONSTRAINT api_registry_name_unique UNIQUE (api_name)
);

CREATE TABLE IF NOT EXISTS mcp.api_headers (
    id BIGSERIAL PRIMARY KEY,
    api_id BIGINT NOT NULL REFERENCES mcp.api_registry(id) ON DELETE CASCADE,
    header_name VARCHAR(200) NOT NULL,
    header_value TEXT,
    credential_ref VARCHAR(500),
    is_sensitive BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT api_headers_name_unique UNIQUE (api_id, header_name),
    CONSTRAINT api_headers_secret_reference CHECK (
        (is_sensitive = FALSE AND header_value IS NOT NULL AND credential_ref IS NULL)
        OR (is_sensitive = TRUE AND header_value IS NULL AND credential_ref IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS mcp.tool_registry (
    id BIGSERIAL PRIMARY KEY,
    api_id BIGINT NOT NULL REFERENCES mcp.api_registry(id) ON DELETE CASCADE,
    tool_name VARCHAR(200) NOT NULL,
    tool_description TEXT,
    input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT tool_registry_name_unique UNIQUE (tool_name)
);

CREATE TABLE IF NOT EXISTS mcp.execution_logs (
    id BIGSERIAL PRIMARY KEY,
    api_id BIGINT NOT NULL REFERENCES mcp.api_registry(id) ON DELETE RESTRICT,
    tool_id BIGINT REFERENCES mcp.tool_registry(id) ON DELETE SET NULL,
    executed_by VARCHAR(200),
    http_status INTEGER,
    execution_time_ms INTEGER CHECK (execution_time_ms IS NULL OR execution_time_ms >= 0),
    success BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS api_registry_active_idx ON mcp.api_registry (is_active);
CREATE INDEX IF NOT EXISTS api_headers_api_id_idx ON mcp.api_headers (api_id);
CREATE INDEX IF NOT EXISTS tool_registry_api_id_active_idx ON mcp.tool_registry (api_id, is_active);
CREATE INDEX IF NOT EXISTS execution_logs_api_created_idx ON mcp.execution_logs (api_id, created_at DESC);
CREATE INDEX IF NOT EXISTS execution_logs_tool_created_idx ON mcp.execution_logs (tool_id, created_at DESC);
