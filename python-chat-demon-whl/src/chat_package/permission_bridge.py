"""Shared interactive permission bridge used by every agent backend
(ask_githubcopilot.py, ask_claude_sdk_agent.py, ask_claude_agent.py,
ask_fuse_agent.py).

Each agent's tool-execution loop calls :func:`request_permission` before
running a tool that can affect the user's machine (shell commands, file
writes, MCP tool calls, etc). The request is surfaced to the connected
front-end as a "permission_request" event and blocks until the user
responds - approve once, approve for the rest of the session ("Allow all"),
or deny - via one of two transports:

* SSE (``/chat/{session_id}``): the request is pushed into the session's
  active token queue and the decision arrives via a POST to
  ``/permission/{session_id}``.
* Legacy websocket (``/chat/{session_id}`` in main.py): the request/response
  round-trips in-band on the same websocket.

If neither transport is currently attached to the session, the request is
denied (fail safe) rather than silently auto-approved.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import asyncio
from fastapi import WebSocket

# session_id -> queue used to push a "permission_request" event into the
# in-flight SSE stream for that session.
_active_stream_queues: dict[str, asyncio.Queue] = {}

# session_id -> live websocket connection (legacy in-band transport).
_active_websockets: dict[str, WebSocket] = {}

# session_id -> {request_id: Future[dict]} awaiting a decision from the
# front-end via the /permission/{session_id} endpoint (SSE transport).
_pending_permissions: dict[str, dict[str, "asyncio.Future"]] = {}

# session_id -> True once the user has chosen "Allow all" for the session.
_session_bypass_all: dict[str, bool] = {}

# MCP servers whose tools are exempt from the interactive permission prompt.
# These are scoped/sandboxed calls into the running Visualizer application
# itself (queries + UI commands inside the tool), not arbitrary shell/file
# access on the user's machine, so prompting on every call is just noise.
EXEMPT_MCP_SERVERS = frozenset({"questa_visualizer_service"})


def is_exempt_tool(tool_name: str, server_name: str | None = None) -> bool:
    """Return True if a tool call should skip the permission prompt entirely
    because it belongs to an exempt MCP server (see ``EXEMPT_MCP_SERVERS``).

    ``server_name`` can be passed explicitly when the caller already knows
    which MCP server a tool came from (e.g. agents that only ever talk to a
    single configured server). Otherwise this falls back to pattern-matching
    the Claude Agent SDK's ``mcp__<server>__<tool>`` naming convention.
    """
    if server_name and server_name in EXEMPT_MCP_SERVERS:
        return True
    if not tool_name:
        return False
    for server in EXEMPT_MCP_SERVERS:
        if tool_name == f"mcp__{server}" or tool_name.startswith(f"mcp__{server}__"):
            return True
    return False


def register_stream_queue(session_id: str, queue: "asyncio.Queue") -> None:
    _active_stream_queues[session_id] = queue


def unregister_stream_queue(session_id: str, queue: "asyncio.Queue") -> None:
    if _active_stream_queues.get(session_id) is queue:
        _active_stream_queues.pop(session_id, None)


def register_websocket(session_id: str, websocket: WebSocket) -> None:
    _active_websockets[session_id] = websocket


def unregister_websocket(session_id: str) -> None:
    _active_websockets.pop(session_id, None)


def is_bypassed(session_id: str) -> bool:
    return _session_bypass_all.get(session_id, False)


def reset_bypass(session_id: str) -> None:
    """Clear the "allow all" bypass for a session (e.g. on new/cleared chat)."""
    _session_bypass_all.pop(session_id, None)


def resolve_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
    answers: dict[str, Any] | None = None,
) -> bool:
    """Resolve a pending permission request (called from the /permission endpoint).

    Returns True if a matching pending request was found and resolved.
    ``answers`` is used for Claude ``AskUserQuestion`` MCQ responses.
    """
    future = _pending_permissions.get(session_id, {}).get(request_id)
    if future is None or future.done():
        return False
    result: dict[str, Any] = {"action": action, "feedback": feedback}
    if answers is not None:
        result["answers"] = answers
    future.set_result(result)
    return True


def is_approved(decision: dict) -> bool:
    return (decision or {}).get("action") in ("approve_once", "approve_all")


async def request_permission(session_id: str, payload: dict[str, Any], *, timeout: float = 600.0) -> dict:
    """Ask the connected client for a permission decision.

    ``payload`` must be JSON-serializable and should include a "kind" field
    describing the action (e.g. "shell", "write", "tool"); a "request_id" is
    added automatically. Returns ``{"action": "approve_once"|"approve_all"|"deny", "feedback"?: str}``.

    If the user already chose "Allow all" for this session, the request is
    approved immediately without contacting the client. If no live transport
    is attached to the session, the request is denied (fail safe).
    """
    # "Allow all" must not swallow clarifying questions — those need real answers.
    if (
        _session_bypass_all.get(session_id)
        and payload.get("kind") != "ask_user_question"
    ):
        return {"action": "approve_once"}

    request_id = str(uuid.uuid4())
    payload = dict(payload)
    payload["request_id"] = request_id

    # SSE transport: push the request into the active stream and wait for
    # the client to POST a decision to /permission/{session_id}.
    queue = _active_stream_queues.get(session_id)
    if queue is not None:
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        _pending_permissions.setdefault(session_id, {})[request_id] = future
        queue.put_nowait({"type": "permission_request", "content": payload})
        queue.put_nowait({"type": "_stream_end"})
        try:
            decision = await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            return {"action": "deny", "feedback": "Permission request timed out waiting for user response."}
        finally:
            _pending_permissions.get(session_id, {}).pop(request_id, None)
        if decision.get("action") == "approve_all":
            _session_bypass_all[session_id] = True
        return decision

    # Legacy websocket transport: ask/answer in-band on the same socket.
    websocket = _active_websockets.get(session_id)
    if websocket is not None:
        try:
            await websocket.send_json({"type": "permission_request", "content": payload})
            while True:
                raw = await websocket.receive_text()
                try:
                    parsed = json.loads(raw)
                except ValueError:
                    continue
                if (
                    isinstance(parsed, dict)
                    and parsed.get("type") == "permission_response"
                    and parsed.get("request_id") == request_id
                ):
                    if parsed.get("action") == "approve_all":
                        _session_bypass_all[session_id] = True
                    return parsed
                # Ignore anything else while we wait for this decision.
        except Exception:
            return {"action": "deny", "feedback": "Lost connection to client while awaiting permission decision."}

    # No live client channel available to ask - fail safe and deny.
    return {"action": "deny", "feedback": "No active client connection to request permission."}
