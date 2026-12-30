"""Bounded, data-driven JSON schema discovery."""
from collections import defaultdict
from typing import Any


def _kind(value: Any) -> str:
    if value is None: return "null"
    if isinstance(value, bool): return "boolean"
    if isinstance(value, int) and not isinstance(value, bool): return "integer"
    if isinstance(value, float): return "number"
    if isinstance(value, str): return "string"
    if isinstance(value, list): return "array"
    if isinstance(value, dict): return "object"
    return "string"


def _merge(values: list[Any], depth: int, max_depth: int, warnings: list[str]) -> dict:
    types = {_kind(value) for value in values}
    nullable = "null" in types
    non_null = [value for value in values if value is not None]
    if not non_null: return {"type": "null"}
    types.discard("null")
    if len(types) > 1:
        warnings.append("Mixed data types observed at one or more fields.")
        return {"type": sorted(types)}
    kind = next(iter(types))
    result: dict[str, Any] = {"type": kind}
    if nullable: result["nullable"] = True
    if kind == "object":
        if depth >= max_depth:
            warnings.append("Nesting depth limit reached.")
            result["truncated"] = True
            return result
        keys = sorted({key for value in non_null for key in value.keys()})
        properties = {}
        required = []
        for key in keys:
            observed = [value[key] for value in non_null if key in value]
            properties[key] = _merge(observed, depth + 1, max_depth, warnings)
            if all(key in value and value[key] is not None for value in non_null): required.append(key)
        result["properties"] = properties
        result["required"] = required
    elif kind == "array":
        items = [item for value in non_null for item in value[:100]]
        result["items"] = _merge(items, depth + 1, max_depth, warnings) if items else {"type": "unknown"}
        result["observed_item_count"] = len(items)
    return result


def _paths(schema: dict, prefix: str = "") -> list[str]:
    paths = []
    for name, value in schema.get("properties", {}).items():
        path = f"{prefix}.{name}" if prefix else name
        paths.append(path)
        paths.extend(_paths(value, path))
        if value.get("type") == "array" and isinstance(value.get("items"), dict): paths.extend(_paths(value["items"], f"{path}[]"))
    return paths


def _collections(value: Any, path: str = "") -> list[str]:
    result = []
    if isinstance(value, list):
        result.append(path or "$")
        for item in value[:100]: result.extend(_collections(item, f"{path}[]"))
    elif isinstance(value, dict):
        for key, item in value.items(): result.extend(_collections(item, f"{path}.{key}" if path else key))
    return result


def discover_schema(data: Any, *, sample_size: int = 100, max_depth: int = 8) -> dict[str, Any]:
    warnings: list[str] = []
    sample = data[:sample_size] if isinstance(data, list) else data
    if isinstance(data, list) and len(data) > sample_size: warnings.append("Sample-size limit reached.")
    schema = _merge([sample], 0, max_depth, warnings)
    return {
        "root_type": _kind(data),
        "observed_record_count": len(data) if isinstance(data, list) else (len(data) if isinstance(data, dict) else 0),
        "fields": sorted(_paths(schema)),
        "nested_field_paths": sorted(path for path in _paths(schema) if "." in path or "[]" in path),
        "json_schema": schema,
        "record_collection_path_candidates": _collections(data)[:100],
        "warnings": sorted(set(warnings)),
    }
