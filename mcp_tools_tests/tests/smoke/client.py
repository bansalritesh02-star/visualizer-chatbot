"""Thin MCP SSE client used by the smoke suite."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator

from mcp import ClientSession
from mcp.client.sse import sse_client


@dataclass
class ToolResult:
    name: str
    text: str
    is_error: bool
    raw: Any = None

    @property
    def ok(self) -> bool:
        return not self.is_error


class McpSmokeClient:
    """Call tools on a running Visualizer MCP SSE server."""

    def __init__(self, session: ClientSession):
        self._session = session
        self.tool_names: set[str] = set()

    @classmethod
    @asynccontextmanager
    async def connect(cls, url: str) -> AsyncIterator["McpSmokeClient"]:
        async with sse_client(url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                client = cls(session)
                tools = await session.list_tools()
                client.tool_names = {t.name for t in tools.tools}
                yield client

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        result = await self._session.call_tool(name, arguments or {})
        parts: list[str] = []
        for content in result.content:
            text = getattr(content, "text", None)
            parts.append(text if text is not None else str(content))
        text = "\n".join(parts).strip()
        is_error = bool(getattr(result, "isError", False))
        # Some servers encode failures only in the text payload.
        if not is_error and _looks_like_error(text):
            is_error = True
        return ToolResult(name=name, text=text, is_error=is_error, raw=result)


def _looks_like_error(text: str) -> bool:
    if not text:
        return False
    lower = text.lower()
    needles = (
        "traceback",
        "exception:",
        "error:",
        "failed",
        "application context not set",
        "not found",
        "invalid argument",
    )
    # Soft heuristic: treat obvious tool failures as errors for reporting,
    # but individual cases can still accept expected failures.
    if any(n in lower for n in ("traceback (most recent call last)", "exception:")):
        return True
    if lower.startswith("error:") or lower.startswith("failed:"):
        return True
    # JSON error objects
    try:
        data = json.loads(text)
    except Exception:
        return False
    if isinstance(data, dict) and data.get("error"):
        return True
    return False
