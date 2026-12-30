import pytest
from mcp_module.mcp_client import MCPClientError, _validate, server_url


def test_server_url_does_not_double_mount(monkeypatch):
    monkeypatch.setenv("MCP_SERVER_URL", "http://localhost:8000/mcp/mcp")
    assert server_url() == "http://localhost:8000/mcp"


def test_tool_arguments_are_validated():
    class Tool:
        inputSchema = {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}
    _validate(Tool(), {"city": "London"})
    with pytest.raises(MCPClientError): _validate(Tool(), {"secret": "x"})
