import json
import asyncio
import os
import uuid
from contextlib import suppress
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse

from .agents.agent_factory import agent_factory
from .agents.agent_base import StreamingAgentBase

# NOTE: The provider agent modules (ask_githubcopilot_sdk_agent, ask_claude_agent,
# ask_claude_sdk_agent, ask_fuse_agent) each pull in heavyweight SDKs
# (anthropic, mcp, langchain, jsonschema, opentelemetry, ...) that together
# take several seconds to import. They used to be imported eagerly here at
# module load time, which delayed uvicorn from binding the port / answering
# /health until every provider SDK had been imported - even for lm_types the
# user never selects. They are now imported lazily, on first use, per
# lm_type, inside the functions below.

agent_sessions: dict[tuple[str, str], StreamingAgentBase] = {}

# --- Stream delivery tuning ---------------------------------------------------
# How often the client-disconnect check runs while a stream is flowing.
_DISCONNECT_POLL_INTERVAL_S = 0.25
# Set CHAT_STREAM_DEBUG=1 to trace raw provider events and outgoing SSE frames.
_STREAM_DEBUG = os.getenv("CHAT_STREAM_DEBUG", "0").strip().lower() not in ("", "0", "false", "no")
# Truncation limit so a debug line never dumps a whole answer.
_STREAM_DEBUG_MAX_CHARS = 300
# -----------------------------------------------------------------------------


def _debug_stream(label: str, payload: Any) -> None:
    if not _STREAM_DEBUG:
        return
    text = payload if isinstance(payload, str) else repr(payload)
    if len(text) > _STREAM_DEBUG_MAX_CHARS:
        text = f"{text[:_STREAM_DEBUG_MAX_CHARS]}... (+{len(text) - _STREAM_DEBUG_MAX_CHARS} chars)"
    print(f"[stream-debug] {label}: {text}", flush=True)
# -----------------------------------------------------------------------------

# --- Vercel AI SDK Data Stream Protocol converter ----------------------------

async def _data_stream_protocol(source):
    """Convert raw provider events into Vercel AI SDK Data Stream Protocol.

    Wraps the provider event stream with proper start/end boundaries,
    content part lifecycle (text-start/delta/end, reasoning-start/delta/end),
    and tool call events.
    """
    message_id = f"msg_{uuid.uuid4().hex[:12]}"
    text_part_id = None
    reasoning_part_id = None

    yield {"type": "start", "messageId": message_id}

    try:
        async for event in source:
            event_type = event.get("type")

            if event_type == "text":
                if reasoning_part_id is not None:
                    yield {"type": "reasoning-end", "id": reasoning_part_id}
                    reasoning_part_id = None
                if text_part_id is None:
                    text_part_id = f"text_{uuid.uuid4().hex[:12]}"
                    yield {"type": "text-start", "id": text_part_id}
                yield {"type": "text-delta", "id": text_part_id, "delta": event.get("content", "")}

            elif event_type == "reasoning":
                if text_part_id is not None:
                    yield {"type": "text-end", "id": text_part_id}
                    text_part_id = None
                if reasoning_part_id is None:
                    reasoning_part_id = f"reasoning_{uuid.uuid4().hex[:12]}"
                    yield {"type": "reasoning-start", "id": reasoning_part_id}
                yield {"type": "reasoning-delta", "id": reasoning_part_id, "delta": event.get("content", "")}

            elif event_type == "tool_call":
                if text_part_id is not None:
                    yield {"type": "text-end", "id": text_part_id}
                    text_part_id = None
                if reasoning_part_id is not None:
                    yield {"type": "reasoning-end", "id": reasoning_part_id}
                    reasoning_part_id = None
                tool_call_id = (
                    event.get("tool_call_id")
                    or event.get("toolCallId")
                    or f"tool_{uuid.uuid4().hex[:12]}"
                )
                yield {
                    "type": "tool-input-available",
                    "toolCallId": tool_call_id,
                    "toolName": (
                        event.get("name")
                        or event.get("toolName")
                        or event.get("content", "unknown")
                    ),
                    "title": event.get("title") or event.get("content"),
                    "input": event.get("arguments", {}),
                    "status": event.get("status", "running"),
                }

            elif event_type == "tool_result":
                tool_call_id = (
                    event.get("tool_call_id")
                    or event.get("toolCallId")
                    or f"tool_{uuid.uuid4().hex[:12]}"
                )
                error = event.get("error")
                output = event.get("output")
                if output is None and "result" in event:
                    output = event.get("result")
                yield {
                    "type": "tool-output-available",
                    "toolCallId": tool_call_id,
                    "output": output,
                    "error": error,
                    "status": event.get("status") or ("error" if error else "completed"),
                }

            elif event_type == "tool_progress":
                yield {
                    "type": "data-tool_progress",
                    "data": {
                        "toolCallId": (
                            event.get("tool_call_id")
                            or event.get("toolCallId")
                            or ""
                        ),
                        "content": event.get("content", ""),
                    },
                    "transient": True,
                }

            elif event_type == "permission_request":
                # "data-*" prefix so UIMessageStreamDecoder routes this to the
                # frontend's onData callback instead of silently dropping it.
                yield {
                    "type": "data-permission_request",
                    "data": event.get("content", {}),
                    "transient": True,
                }

            elif event_type == "error":
                yield {"type": "error", "errorText": event.get("content", "Unknown error")}

            elif event_type == "interrupted":
                yield {
                    "type": "data-interrupted",
                    "data": {"content": event.get("content", "")},
                    "transient": True,
                }

            else:
                yield event

    except Exception as e:
        yield {"type": "error", "errorText": str(e)}

    finally:
        if text_part_id is not None:
            yield {"type": "text-end", "id": text_part_id}
        if reasoning_part_id is not None:
            yield {"type": "reasoning-end", "id": reasoning_part_id}
        yield {"type": "finish"}


# --- Per-session agent creation locks ----------------------------------------
# A GUI session uses one agent at a time.  Serializing create/retire per
# session_id lets us kill the previous persistent child on switch without
# deadlocking two lm_types for the same session.  Unrelated sessions still
# proceed concurrently.
# -----------------------------------------------------------------------------
_session_locks: dict[str, asyncio.Lock] = {}
_session_locks_lock = asyncio.Lock()  # guards the dict itself


def _normalize_lm_type(raw: str | None) -> str:
    """Normalize model selector labels from UI/API variants."""
    value = (raw or "github_copilot").strip().lower().replace(" ", "_")
    return "_".join(value.split())


async def _get_session_lock(session_id: str) -> asyncio.Lock:
    """Return the lock for *session_id*, creating it if necessary."""
    async with _session_locks_lock:
        if session_id not in _session_locks:
            _session_locks[session_id] = asyncio.Lock()
        return _session_locks[session_id]


def _cached_agent_session_is_alive(agent_session: StreamingAgentBase) -> bool:
    return agent_session.running


async def _close_cached_agent_session(
    agent_session: StreamingAgentBase,
) -> None:
    with suppress(Exception):
        await agent_session.close()


async def _retire_other_agent_sessions(session_id: str, keep_lm_type: str) -> None:
    """Close cached agents for *session_id* that are not the selected provider.

    The GUI keeps one session id when the user changes the agent dropdown.
    Persistent Copilot ACP / Claude CLI children would otherwise stay alive
    until Visualizer shutdown.
    """
    stale_keys = [
        key
        for key in tuple(agent_sessions)
        if key[1] == session_id and key[0] != keep_lm_type
    ]
    for key in stale_keys:
        agent_session = agent_sessions.pop(key, None)
        if agent_session is None:
            continue
        print(
            f"[backend] closing {key[0]!r} after switch to {keep_lm_type!r} "
            f"for session {session_id!r}",
            flush=True,
        )
        await _close_cached_agent_session(agent_session)


async def get_agent_session(
    lm_type: str, session_id: str
) -> StreamingAgentBase:
    agent_session_key = (lm_type, session_id)

    # Fast path: a live agent session already exists — no locking needed.
    agent_session = agent_sessions.get(agent_session_key)
    if agent_session is not None and _cached_agent_session_is_alive(agent_session):
        return agent_session

    # Slow path: first request for this session/provider, a dead child, or an
    # agent switch.  The session lock makes switch+create atomic.
    session_lock = await _get_session_lock(session_id)
    async with session_lock:
        # Re-check after acquiring the lock (another coroutine may have created
        # the agent while we were waiting).
        agent_session = agent_sessions.get(agent_session_key)
        if agent_session is not None and _cached_agent_session_is_alive(agent_session):
            return agent_session
        await _retire_other_agent_sessions(session_id, lm_type)
        if agent_session is not None:
            print(
                f"[backend] replacing dead {lm_type!r} agent for session {session_id!r}",
                flush=True,
            )
            await _close_cached_agent_session(agent_session)
            agent_sessions.pop(agent_session_key, None)
        if agent_session is None or not _cached_agent_session_is_alive(agent_session):
            agent_session = await agent_factory.create(lm_type, session_id)
            agent_sessions[agent_session_key] = agent_session
        return agent_session


async def sse_token_stream(
    request: Request,
    agent_session: StreamingAgentBase,
    user_message: str,
    lm_type: str,
    session_id: str,
):
    loop = asyncio.get_running_loop()
    next_disconnect_check = 0.0
    raw_source = None
    try:
        raw_source = agent_session.stream_prompt(user_message)
        source = _data_stream_protocol(raw_source)
        async for event in source:
            _debug_stream("dsp-event", event)
            now = loop.time()
            if now >= next_disconnect_check:
                next_disconnect_check = now + _DISCONNECT_POLL_INTERVAL_S
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
            frame = f"data: {json.dumps(event)}\n\n"
            _debug_stream(f"sse-out[{session_id}]", frame)
            yield frame
    except Exception as e:
        error_frame = f"data: {json.dumps({'type': 'error', 'errorText': str(e)})}\n\n"
        _debug_stream(f"sse-error[{session_id}]", error_frame)
        yield error_frame
    finally:
        aclose = getattr(raw_source, "aclose", None)
        if aclose is not None:
            try:
                await aclose()
            except (asyncio.CancelledError, Exception):
                pass
    # UIMessageStreamDecoder requires this terminator or it errors with
    # "Stream ended abruptly without receiving [DONE] marker".
    yield "data: [DONE]\n\n"


def _extract_latest_user_text(messages: list[dict]) -> str:
    """Pull the text of the most recent user turn out of an AI SDK message list."""
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
    return ""


async def _stream_chat_response(
    request: Request, session_id: str, user_message: str, lm_type: str
) -> StreamingResponse | JSONResponse:
    print(
        f"\033[32mChat Request received - session:\033[0m {session_id} \033[32m- lm_type:\033[0m {lm_type} \033[32m- message:\033[0m {user_message}",
        flush=True,
    )
    try:
        agent_session = await get_agent_session(lm_type, session_id)
    except Exception as e:
        detail = str(e).strip() or f"{type(e).__name__} (no message)"
        print(
            f"\033[31mAgent creation failed for lm_type='{lm_type}' "
            f"session='{session_id}': {detail}\033[0m",
            flush=True,
        )
        return JSONResponse(
            status_code=503,
            content={"error": f"Agent initialization failed: {detail}"},
        )

    return StreamingResponse(
        sse_token_stream(request, agent_session, user_message, lm_type, session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
            "x-vercel-ai-ui-message-stream": "v1",
        },
    )


def setup_backend(app: FastAPI) -> None:
    async def close_persistent_cli_agents():
        """Terminate ACP children when the Visualizer backend shuts down.

        Best effort only: a stdio ACP server also exits on its own once its
        stdin pipe closes with the parent process.
        """
        persistent_agent_sessions = [
            agent_session
            for (lm_type, _session_id), agent_session in tuple(agent_sessions.items())
            if lm_type in {
                "github_copilot",
                "github_copilot_cli_persistent",
                "github_copilot_acp_persistent",
                "claude_cli_persistent",
                "codex_cli_persistent",
                "cursor_cli_persistent",
                "codex_acp_persistent",
                "codex_sdk_agent",
                "cursor_sdk_agent",
            }
        ]
        if persistent_agent_sessions:
            await asyncio.gather(
                *(
                    _close_cached_agent_session(agent_session)
                    for agent_session in persistent_agent_sessions
                ),
                return_exceptions=True,
            )

    # Starlette 1.x dropped app.add_event_handler(); on_shutdown is the hook
    # that exists across both the uv venv and the Visualizer interpreter.
    app.router.on_shutdown.append(close_persistent_cli_agents)

    @app.post("/chat/{session_id}")
    async def chat_sse(request: Request, session_id: str):
        body = await request.json()
        user_message = body.get("message", "")
        lm_type = _normalize_lm_type(body.get("lm_type"))
        return await _stream_chat_response(request, session_id, user_message, lm_type)

    @app.post("/api/chat")
    async def chat_ai_sdk(request: Request):
        """assistant-ui's useDataStreamRuntime posts {messages, threadId, ...} here."""
        body = await request.json()
        user_message = _extract_latest_user_text(body.get("messages") or [])
        session_id = body.get("session_id") or body.get("threadId") or "assistant-ui-default"
        lm_type = _normalize_lm_type(body.get("lm_type"))
        return await _stream_chat_response(request, session_id, user_message, lm_type)

    @app.post("/interrupt/{session_id}")
    async def interrupt(session_id: str, request: Request):
        body = await request.json()
        print(f"\033[32mInterrupt received for session:\033[0m {session_id}", flush=True)
        lm_type = _normalize_lm_type(body.get("lm_type", "dvt_llms"))
        agent_session = agent_sessions.get((lm_type, session_id))
        if isinstance(agent_session, StreamingAgentBase):
            await agent_session.cancel()
        elif lm_type == "dvt_llms":
            from .agents.ask_agent import cancel_stream as cancel_agent_stream
            cancel_agent_stream(session_id)
        elif lm_type == "claude_agent":
            from .agents.ask_claude_agent import cancel_claude_stream
            cancel_claude_stream(session_id)
        elif lm_type == "claude_cli_persistent":
            from .agents.ask_claude_cli_persistent import cancel_claude_cli_persistent_stream
            agent_session = agent_sessions.get(("claude_cli_persistent", session_id))
            if agent_session:
                await cancel_claude_cli_persistent_stream(agent_session)
        elif lm_type == "fuse_ai":
            from .agents.ask_fuse_agent import cancel_fuse_stream
            cancel_fuse_stream(session_id)
        elif lm_type == "github_copilot_cli":
            from .agents.ask_githubcopilot_cli import cancel_gh_cli_stream
            agent_session = agent_sessions.get(("github_copilot_cli", session_id))
            if agent_session:
                await cancel_gh_cli_stream(agent_session)
        elif lm_type in ("cursor_sdk_agent", "cursor_cli_persistent"):
            if agent_session and hasattr(agent_session, "cancel"):
                await agent_session.cancel()
        return {"status": "interrupted", "session_id": session_id}

    @app.post("/permission/{session_id}")
    async def permission_response(session_id: str, request: Request):
        """Resolve a pending permission request raised during a /chat stream.

        Body: {"request_id": str, "action": "approve_once"|"approve_all"|"deny",
               "feedback"?: str, "answers"?: object}
        ``answers`` is used for Claude AskUserQuestion MCQ selections.
        """
        body = await request.json()
        request_id = body.get("request_id")
        action = body.get("action")
        feedback = body.get("feedback")
        answers = body.get("answers")
        if not request_id or action not in ("approve_once", "approve_all", "deny"):
            return JSONResponse(status_code=400, content={"error": "request_id and a valid action are required"})
        if answers is not None and not isinstance(answers, dict):
            return JSONResponse(
                status_code=400,
                content={"error": "answers must be an object when provided"},
            )

        from .agents.ask_githubcopilot_sdk_agent import resolve_gh_permission
        resolved = resolve_gh_permission(
            session_id, request_id, action, feedback, answers=answers
        )
        if not resolved:
            return JSONResponse(
                status_code=404,
                content={"error": "No pending permission request found for that request_id"},
            )
        return {"status": "resolved", "request_id": request_id, "action": action}

    @app.post("/resume/{session_id}")
    async def resume_stream(session_id: str, request: Request):
        """Open a new SSE stream carrying the remaining events after a permission approval."""
        body = await request.json()
        lm_type = _normalize_lm_type(body.get("lm_type"))

        async def _resume_sse():
            loop = asyncio.get_running_loop()
            next_disconnect_check = 0.0
            raw_source = None
            try:
                agent_session = agent_sessions.get((lm_type, session_id))
                if (
                    isinstance(agent_session, StreamingAgentBase)
                    or session_id in StreamingAgentBase._suspended
                ):
                    raw_source = StreamingAgentBase.resume_stream(session_id)
                elif lm_type == "claude_cli_persistent":
                    from .agents.ask_claude_cli_persistent import invoke_claude_cli_persistent_resume_stream
                    raw_source = invoke_claude_cli_persistent_resume_stream(session_id)
                else:
                    from .agents.ask_githubcopilot_sdk_agent import invoke_gh_resume_stream
                    raw_source = invoke_gh_resume_stream(session_id)
                source = _data_stream_protocol(raw_source)
                async for event in source:
                    _debug_stream("dsp-event", event)
                    now = loop.time()
                    if now >= next_disconnect_check:
                        next_disconnect_check = now + _DISCONNECT_POLL_INTERVAL_S
                        if await request.is_disconnected():
                            print(f"Client disconnected - stopping resume stream for session: {session_id}")
                            break
                    frame = f"data: {json.dumps(event)}\n\n"
                    _debug_stream(f"sse-out[{session_id}]", frame)
                    yield frame
            except Exception as e:
                error_frame = f"data: {json.dumps({'type': 'error', 'errorText': str(e)})}\n\n"
                _debug_stream(f"sse-error[{session_id}]", error_frame)
                yield error_frame
            finally:
                aclose = getattr(raw_source, "aclose", None)
                if aclose is not None:
                    try:
                        await aclose()
                    except (asyncio.CancelledError, Exception):
                        pass
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            _resume_sse(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
                "x-vercel-ai-ui-message-stream": "v1",
            },
        )

    @app.get("/health")
    async def health():
        """Liveness plus workspace agent prefs (``.q1atk/config.yaml``).

        ``coding_agent`` is included here so the UI can use the same path that
        already works in Qt WebEngine / Vite proxy setups.
        """
        from . import config

        coding_agent = config.get_q1atk_coding_agent()
        return {"status": "ok", "coding_agent": coding_agent}

    @app.get("/api/agent-prefs")
    async def api_agent_prefs():
        """UI prefs from the design workspace (``.q1atk/config.yaml``)."""
        from . import config

        coding_agent = config.get_q1atk_coding_agent()
        workspace = config.get_workspace_cwd()
        print(
            f"[agent-prefs] GET /api/agent-prefs "
            f"workspace={workspace} coding_agent={coding_agent!r} "
            f"(from .q1atk/config.yaml; None => full agent dropdown)",
            flush=True,
        )
        return {"coding_agent": coding_agent}

    # Compat alias; prefer /api/agent-prefs or /health.
    @app.get("/workspace/agent-prefs")
    async def workspace_agent_prefs():
        return await api_agent_prefs()
