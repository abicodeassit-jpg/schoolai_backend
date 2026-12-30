from mcp_module.gemini_service import _declaration


def test_dynamic_tool_declaration_preserves_schema():
    result = _declaration({"name": "get_items_1", "description": "Items", "input_schema": {"type": "object", "properties": {"class": {"type": "string"}}}})
    assert result["name"] == "get_items_1"
    assert "class" in result["parameters"]["properties"]
