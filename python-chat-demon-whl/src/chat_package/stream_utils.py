"""Shared adapters for provider event streams."""

from collections.abc import AsyncIterable
from typing import Any

from fastapi import WebSocket


async def send_text_stream_over_websocket(
    websocket: WebSocket, events: AsyncIterable[dict[str, Any]]
) -> None:
    parts: list[str] = []
    async for event in events:
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})