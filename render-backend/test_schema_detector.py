from mcp_module.schema_detector import discover_schema


def test_nested_arrays_nullable_and_paths():
    result = discover_schema({"items": [{"id": 1, "profile": {"name": "A", "note": None}}]})
    assert result["root_type"] == "object"
    assert "items[].profile.name" in result["nested_field_paths"]
    assert result["json_schema"]["properties"]["items"]["type"] == "array"


def test_mixed_types_and_empty_list():
    result = discover_schema([{"value": 1}, {"value": "two"}])
    assert result["json_schema"]["items"]["properties"]["value"]["type"] == ["integer", "string"]
    assert result["record_collection_path_candidates"] == ["$"]


def test_sample_and_depth_limits():
    result = discover_schema([{"deep": {"x": {"y": 1}}}] * 3, sample_size=2, max_depth=1)
    assert "Sample-size limit reached." in result["warnings"]
    assert "Nesting depth limit reached." in result["warnings"]
