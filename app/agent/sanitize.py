"""Tool results are untrusted data when fed back to the model: cap sizes/depth so a huge or adversarial value (e.g. a job description) can't flood the context."""
from __future__ import annotations

import json

MAX_STRING = 600
MAX_ITEMS = 25
MAX_DEPTH = 6
MAX_SERIALIZED = 8000


def sanitize_tool_result(value, depth: int = 0):
    if depth > MAX_DEPTH:
        return "[truncated: too deep]"
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING else value[:MAX_STRING] + "…[truncated]"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k)[:80]: sanitize_tool_result(v, depth + 1) for k, v in list(value.items())[:MAX_ITEMS * 2]}
    if isinstance(value, (list, tuple, set)):
        return [sanitize_tool_result(v, depth + 1) for v in list(value)[:MAX_ITEMS]]
    return sanitize_tool_result(str(value), depth + 1)


def serialize_for_model(value) -> str:
    text = json.dumps(sanitize_tool_result(value), default=str)
    if len(text) <= MAX_SERIALIZED:
        return text
    return json.dumps({"truncated": True, "preview": text[:MAX_SERIALIZED // 2]})
