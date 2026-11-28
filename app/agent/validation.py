"""Strict JSON-schema-subset validation of LLM-proposed tool arguments. Unknown keys are rejected, so a tool can never receive e.g. candidate_id, SQL or URLs unless its schema declares them."""
from __future__ import annotations

import uuid


class ToolArgumentError(ValueError):
    pass


def _check(name: str, spec: dict, value):
    t = spec.get("type")
    if t == "string":
        if not isinstance(value, str):
            raise ToolArgumentError(f"'{name}' must be a string.")
        if len(value) > spec.get("maxLength", 2000):
            raise ToolArgumentError(f"'{name}' is too long.")
        if spec.get("format") == "uuid":
            try:
                uuid.UUID(value)
            except ValueError:
                raise ToolArgumentError(f"'{name}' must be a valid UUID.")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolArgumentError(f"'{name}' must be one of {spec['enum']}.")
    elif t == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ToolArgumentError(f"'{name}' must be an integer.")
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolArgumentError(f"'{name}' must be >= {spec['minimum']}.")
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolArgumentError(f"'{name}' must be <= {spec['maximum']}.")
    elif t == "boolean":
        if not isinstance(value, bool):
            raise ToolArgumentError(f"'{name}' must be a boolean.")
    elif t == "array":
        if not isinstance(value, list):
            raise ToolArgumentError(f"'{name}' must be an array.")
        if len(value) > spec.get("maxItems", 50):
            raise ToolArgumentError(f"'{name}' has too many items.")
        for i, item in enumerate(value):
            _check(f"{name}[{i}]", spec.get("items", {"type": "string"}), item)
    else:
        raise ToolArgumentError(f"'{name}' has an unsupported type in the tool schema.")


def validate_arguments(schema: dict, arguments) -> dict:
    if not isinstance(arguments, dict):
        raise ToolArgumentError("Arguments must be a JSON object.")
    props = schema.get("properties", {})
    unknown = sorted(set(arguments) - set(props))
    if unknown:
        raise ToolArgumentError(f"Unknown argument(s): {', '.join(unknown)}.")
    for req in schema.get("required", []):
        if req not in arguments:
            raise ToolArgumentError(f"Missing required argument '{req}'.")
    for key, value in arguments.items():
        _check(key, props[key], value)
    return dict(arguments)
