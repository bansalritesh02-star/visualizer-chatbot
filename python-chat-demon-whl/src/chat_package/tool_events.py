"""JSON-safe, provider-neutral events for rendering agent tool activity."""

from __future__ import annotations

import dataclasses
import json
from typing import Any


def json_safe(value: Any) -> Any:
    """Preserve complete tool payloads while making them safe for SSE JSON."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    if dataclasses.is_dataclass(value):
        return json_safe(dataclasses.asdict(value))
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return json_safe(to_dict())
        except Exception:
            pass
    attributes = getattr(value, "__dict__", None)
    if isinstance(attributes, dict):
        return json_safe(
            {key: item for key, item in attributes.items() if not key.startswith("_")}
        )
    return str(value)


def tool_call_event(
    *,
    tool_call_id: str,
    name: str,
    arguments: Any = None,
    title: str | None = None,
    status: str = "running",
) -> dict[str, Any]:
    safe_arguments = json_safe(arguments if arguments is not None else {})
    return {
        "type": "tool_call",
        "content": title or name,
        "tool_call_id": tool_call_id,
        "name": name,
        "title": title or name,
        "arguments": safe_arguments,
        "status": status,
    }


def tool_result_event(
    *,
    tool_call_id: str,
    output: Any = None,
    error: Any = None,
    status: str | None = None,
) -> dict[str, Any]:
    failed = error not in (None, "", False)
    return {
        "type": "tool_result",
        "tool_call_id": tool_call_id,
        "status": status or ("error" if failed else "completed"),
        "output": json_safe(output),
        "error": json_safe(error) if failed else None,
    }


def parse_json_arguments(value: Any) -> Any:
    """Decode providers that expose arguments as a JSON string."""
    if not isinstance(value, str):
        return json_safe(value if value is not None else {})
    try:
        return json_safe(json.loads(value))
    except (json.JSONDecodeError, TypeError):
        return value


def extract_tool_output(*candidates: Any) -> Any:
    """Pick and unwrap the first displayable provider-specific tool output."""
    for candidate in candidates:
        extracted = _unwrap_tool_output(candidate)
        if extracted not in (None, "", [], {}):
            return extracted
    return None


def _unwrap_tool_output(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            parsed = parse_json_arguments(value)
            if parsed != value:
                unwrapped = _unwrap_tool_output(parsed)
                if unwrapped not in (None, "", [], {}):
                    return unwrapped
        return value
    if isinstance(value, (int, float, bool)):
        return value
    if dataclasses.is_dataclass(value) or (
        not isinstance(value, (dict, list, tuple, set))
        and (hasattr(value, "__dict__") or hasattr(value, "to_dict"))
    ):
        value = json_safe(value)
    if isinstance(value, (list, tuple, set)):
        pieces = [_unwrap_tool_output(item) for item in value]
        pieces = [item for item in pieces if item not in (None, "", [], {})]
        if all(isinstance(item, str) for item in pieces):
            return "\n".join(pieces)
        return pieces[0] if len(pieces) == 1 else pieces
    if isinstance(value, dict):
        item_type = value.get("type")
        if item_type == "content" and "content" in value:
            return _unwrap_tool_output(value["content"])
        if item_type in {"text", "input_text", "output_text"} and "text" in value:
            return _unwrap_tool_output(value["text"])
        if item_type == "diff":
            path = str(value.get("path") or "")
            return (
                f"--- {path}\n{value.get('oldText') or ''}\n"
                f"+++ {path}\n{value.get('newText') or ''}"
            ).strip()
        for key in (
            "text", "rawOutput", "output", "result", "stdout", "contents",
            "structuredContent", "structured_content", "detailed_content",
            "content", "tool_use_result", "mcp_meta",
        ):
            if key in value:
                unwrapped = _unwrap_tool_output(value[key])
                if unwrapped not in (None, "", [], {}):
                    return unwrapped
        return json_safe(value)
    return json_safe(value)
