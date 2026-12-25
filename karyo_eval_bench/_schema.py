"""Validate the subset of JSON Schema used by the bundled contracts."""

from __future__ import annotations

import math
import re


def _number(value):
    return type(value) is int or type(value) is float and math.isfinite(value)


_TYPES = {
    "array": lambda value: isinstance(value, list),
    "boolean": lambda value: type(value) is bool,
    "integer": lambda value: type(value) is int,
    "null": lambda value: value is None,
    "number": _number,
    "object": lambda value: isinstance(value, dict),
    "string": lambda value: isinstance(value, str),
}


def schema_violations(value, schema, path="$"):
    """Yield structural violations with JSON field locations."""
    kinds = schema.get("type", [])
    if isinstance(kinds, str):
        kinds = [kinds]
    if kinds and not any(_TYPES[kind](value) for kind in kinds):
        yield f"schema_type:{path}:{'|'.join(kinds)}"
        return
    if "const" in schema and (type(value) is not type(schema["const"]) or value != schema["const"]):
        yield f"schema_const:{path}"
    if "enum" in schema and not any(type(value) is type(item) and value == item for item in schema["enum"]):
        yield f"schema_enum:{path}"
    for nested in schema.get("allOf", []):
        yield from schema_violations(value, nested, path)
    if "if" in schema and not tuple(schema_violations(value, schema["if"], path)):
        yield from schema_violations(value, schema.get("then", {}), path)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for field in schema.get("required", []):
            if field not in value:
                yield f"schema_required:{path}.{field}"
        for field, item in value.items():
            if field in props:
                yield from schema_violations(item, props[field], f"{path}.{field}")
            elif schema.get("additionalProperties") is False:
                yield f"schema_extra:{path}.{field}"
    elif isinstance(value, list):
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", math.inf):
            yield f"schema_item_count:{path}"
        if "items" in schema:
            for i, item in enumerate(value):
                yield from schema_violations(item, schema["items"], f"{path}[{i}]")
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            yield f"schema_min_length:{path}"
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            yield f"schema_pattern:{path}"
    elif _number(value):
        if value < schema.get("minimum", -math.inf) or value > schema.get("maximum", math.inf):
            yield f"schema_range:{path}"
