import json
import asyncio
import os
from contextlib import suppress
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse

# NOTE: The provider agent modules (ask_githubcopilot, ask_claude_agent,
# ask_claude_sdk_agent, ask_fuse_agent) each pull in heavyweight SDKs
# (anthropic, mcp, langchain, jsonschema, opentelemetry, ...) that together
# take several seconds to import. They used to be imported eagerly here at
# module load time, which delayed uvicorn from binding the port / answering
# /health until every provider SDK had been imported - even for lm_types the
# user never selects. They are now imported lazily, on first use, per
# lm_type, inside the functions below.

agents: dict[tuple[str, str, str | None], Any] = {}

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
    value = (raw or "github copilot").strip().lower().replace("_", " ")
    return " ".join(value.split())


async def _get_session_lock(session_id: str) -> asyncio.Lock:
    """Return the lock for *session_id*, creating it if necessary."""
    async with _session_locks_lock:
        if session_id not in _session_locks:
            _session_locks[session_id] = asyncio.Lock()
        return _session_locks[session_id]


def _find_session_agent(lm_type: str, session_id: str) -> Any | None:
    """Find a cached agent for *session_id* and *lm_type* regardless of custom_agent slug."""
    for key, agent in agents.items():
        if key[0] == lm_type and key[1] == session_id:
            return agent
    return None


def _cached_agent_is_alive(agent: Any) -> bool:
    """Persistent CLI agents expose ``running``; other providers are always kept."""
    running = getattr(agent, "running", None)
    if running is None:
        return True
    return bool(running)


async def _close_cached_agent(agent: Any) -> None:
    """Best-effort teardown for CLI ``close()`` or SDK ``disconnect()``.

    Copilot Session.close() is a canvas API that requires extra arguments.
    Fall through to ``disconnect()`` when a no-arg ``close()`` raises TypeError.
    """
    close = getattr(agent, "close", None)
    if callable(close):
        try:
            await close()
            return
        except TypeError:
            pass
        except Exception:
            return
    disconnect = getattr(agent, "disconnect", None)
    if callable(disconnect):
        with suppress(Exception):
            await disconnect()


async def _retire_other_session_agents(
    session_id: str, keep_lm_type: str, keep_custom_agent: str | None,
) -> None:
    """Close cached agents for *session_id* that don't match the selected config.

    The GUI keeps one session id when the user changes the agent dropdown.
    Persistent Copilot ACP / Claude CLI children would otherwise stay alive
    until Visualizer shutdown.
    """
    keep_key = (keep_lm_type, session_id, keep_custom_agent)
    stale_keys = [
        key
        for key in tuple(agents)
        if key[1] == session_id and key != keep_key
    ]
    for key in stale_keys:
        agent = agents.pop(key, None)
        if agent is None:
            continue
        print(
            f"[backend] closing {key[0]!r} (custom_agent={key[2]!r}) after switch to "
            f"{keep_lm_type!r}/{keep_custom_agent!r} for session {session_id!r}",
            flush=True,
        )
        await _close_cached_agent(agent)


async def get_agent(lm_type: str, session_id: str, custom_agent: str | None = None) -> Any:
    agent_key = (lm_type, session_id, custom_agent)

    # Fast path: a live agent already exists — no locking needed.
    agent = agents.get(agent_key)
    if agent is not None and _cached_agent_is_alive(agent):
        return agent

    # Slow path: first request for this session/provider, a dead child, or an
    # agent switch.  The session lock makes switch+create atomic.
    session_lock = await _get_session_lock(session_id)
    async with session_lock:
        # Re-check after acquiring the lock (another coroutine may have created
        # the agent while we were waiting).
        agent = agents.get(agent_key)
        if agent is not None and _cached_agent_is_alive(agent):
            return agent
        await _retire_other_session_agents(session_id, lm_type, custom_agent)
        if agent is not None:
            print(
                f"[backend] replacing dead {lm_type!r} agent for session {session_id!r}",
                flush=True,
            )
            await _close_cached_agent(agent)
            agents.pop(agent_key, None)
        if agent is None or not _cached_agent_is_alive(agent):
            if lm_type == "dvt llms":
                from ask_agent import create_my_agent
                agent = await create_my_agent(session_id)
            elif lm_type == "claude agent":
                from ask_claude_agent import create_claude_agent
                agent = await create_claude_agent()
            elif lm_type == "claude sdk agent":
                from ask_claude_sdk_agent import create_claude_sdk_agent
                agent = await create_claude_sdk_agent(session_id, agent_slug=custom_agent)
            elif lm_type == "claude cli persistent":
                from ask_claude_cli_persistent import create_claude_cli_persistent_agent
                agent = await create_claude_cli_persistent_agent(session_id, agent_slug=custom_agent)
            elif lm_type == "fuse ai":
                from ask_fuse_agent import create_fuse_agent
                agent = await create_fuse_agent()
            elif lm_type == "github copilot cli":
                from ask_githubcopilot_cli import create_gh_cli_agent
                agent = await create_gh_cli_agent(session_id)
            elif lm_type == "github copilot cli persistent":
                from ask_githubcopilot_cli_persistent import create_gh_cli_persistent_agent
                agent = await create_gh_cli_persistent_agent(session_id, agent_slug=custom_agent)
            else:
                from ask_githubcopilot import create_gh_agent
                agent = await create_gh_agent(session_id, agent_slug=custom_agent)
            agents[agent_key] = agent
        return agent


def _provider_event_stream(agent, user_message: str, lm_type: str, session_id: str):
    """Return the provider-specific event generator for *lm_type*.

    The SDK imports stay inside the branches for the same reason as in
    get_agent(): only the selected provider should pay their import cost.
    """
    if lm_type == "dvt llms":
        from ask_agent import invoke_model_stream
        return invoke_model_stream(agent, user_message, session_id)
    if lm_type == "claude agent":
        from ask_claude_agent import invoke_claude_model_stream
        return invoke_claude_model_stream(agent, user_message, session_id)
    if lm_type == "claude sdk agent":
        from ask_claude_sdk_agent import invoke_claude_sdk_model_stream
        return invoke_claude_sdk_model_stream(agent, user_message, session_id)
    if lm_type == "claude cli persistent":
        from ask_claude_cli_persistent import invoke_claude_cli_persistent_model_stream
        return invoke_claude_cli_persistent_model_stream(
            agent, user_message, session_id
        )
    if lm_type == "fuse ai":
        from ask_fuse_agent import invoke_fuse_model_stream
        return invoke_fuse_model_stream(agent, user_message, session_id)
    if lm_type == "github copilot cli":
        from ask_githubcopilot_cli import invoke_gh_cli_model_stream
        return invoke_gh_cli_model_stream(agent, user_message, session_id)
    if lm_type == "github copilot cli persistent":
        from ask_githubcopilot_cli_persistent import invoke_gh_cli_persistent_model_stream
        return invoke_gh_cli_persistent_model_stream(agent, user_message, session_id)
    from ask_githubcopilot import invoke_gh_model_stream
    return invoke_gh_model_stream(agent, user_message, session_id)


async def sse_token_stream(request: Request, agent, user_message: str, lm_type: str, session_id: str):
    loop = asyncio.get_running_loop()
    next_disconnect_check = 0.0
    source = None
    try:
        source = _provider_event_stream(agent, user_message, lm_type, session_id)
        async for event in source:
            _debug_stream("provider-event", event)
            # Polling on a timer rather than once per event: each check builds an
            # anyio cancel scope and pulls from the ASGI receive channel, which
            # is wasted work at token rates.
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
        error_frame = f"data: {json.dumps({'error': str(e)})}\n\n"
        _debug_stream(f"sse-error[{session_id}]", error_frame)
        yield error_frame
    finally:
        # Close deterministically instead of waiting for GC finalization.
        aclose = getattr(source, "aclose", None)
        if aclose is not None:
            try:
                await aclose()
            except (asyncio.CancelledError, Exception):
                pass

    done_frame = f"data: {json.dumps({'done': True})}\n\n"
    _debug_stream(f"sse-done[{session_id}]", done_frame)
    yield done_frame


def setup_backend(app: FastAPI) -> None:
    async def close_persistent_cli_agents():
        """Terminate ACP children when the Visualizer backend shuts down.

        Best effort only: a stdio ACP server also exits on its own once its
        stdin pipe closes with the parent process.
        """
        persistent_agents = [
            agent
            for (lm_type, _session_id, _custom_agent), agent in tuple(agents.items())
            if lm_type in {
                "github copilot",
                "github copilot cli persistent",
                "claude cli persistent",
            }
        ]
        if persistent_agents:
            await asyncio.gather(
                *(_close_cached_agent(agent) for agent in persistent_agents),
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
        custom_agent = body.get("custom_agent") or None
        print(
            f"\033[32mChat Request received - session:\033[0m {session_id} "
            f"\033[32m- lm_type:\033[0m {lm_type} "
            f"\033[32m- custom_agent:\033[0m {custom_agent} "
            f"\033[32m- message:\033[0m {user_message}",
            flush=True,
        )

        try:
            agent = await get_agent(lm_type, session_id, custom_agent)
        except Exception as e:
            print(f"\033[31mAgent creation failed for lm_type='{lm_type}' session='{session_id}': {e}\033[0m", flush=True)
            return JSONResponse(
                status_code=503,
                content={"error": f"Agent initialization failed: {e}"},
            )

        return StreamingResponse(
            sse_token_stream(request, agent, user_message, lm_type, session_id),
            media_type="text/event-stream",
            headers={
                # no-transform stops intermediaries from gzipping (and therefore
                # buffering) the stream; X-Accel-Buffering does the same for nginx.
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.post("/interrupt/{session_id}")
    async def interrupt(session_id: str, request: Request):
        body = await request.json()
        print(f"\033[32mInterrupt received for session:\033[0m {session_id}", flush=True)
        lm_type = _normalize_lm_type(body.get("lm_type", "dvt llms"))
        if lm_type == "dvt llms":
            from ask_agent import cancel_stream as cancel_agent_stream
            cancel_agent_stream(session_id)
        elif lm_type == "claude agent":
            from ask_claude_agent import cancel_claude_stream
            cancel_claude_stream(session_id)
        elif lm_type == "claude sdk agent":
            from ask_claude_sdk_agent import cancel_claude_sdk_stream
            agent = _find_session_agent("claude sdk agent", session_id)
            cancel_claude_sdk_stream(session_id)
            if agent is not None:
                try:
                    await agent.interrupt()
                except Exception as e:
                    print(f"[claude-sdk] interrupt() failed: {e}", flush=True)
        elif lm_type == "claude cli persistent":
            from ask_claude_cli_persistent import cancel_claude_cli_persistent_stream
            agent = _find_session_agent("claude cli persistent", session_id)
            if agent:
                await cancel_claude_cli_persistent_stream(agent)
        elif lm_type == "fuse ai":
            from ask_fuse_agent import cancel_fuse_stream
            cancel_fuse_stream(session_id)
        elif lm_type == "github copilot":
            from ask_githubcopilot import cancel_gh_stream
            agent = _find_session_agent("github copilot", session_id)
            if agent:
                await cancel_gh_stream(agent)
        elif lm_type == "github copilot cli":
            from ask_githubcopilot_cli import cancel_gh_cli_stream
            agent = _find_session_agent("github copilot cli", session_id)
            if agent:
                await cancel_gh_cli_stream(agent)
        elif lm_type == "github copilot cli persistent":
            from ask_githubcopilot_cli_persistent import cancel_gh_cli_persistent_stream
            agent = _find_session_agent("github copilot cli persistent", session_id)
            if agent:
                await cancel_gh_cli_persistent_stream(agent)
        return {"status": "interrupted", "session_id": session_id}

    @app.post("/permission/{session_id}")
    async def permission_response(session_id: str, request: Request):
        """Resolve a pending permission request raised during a /chat stream.

        Body: {"request_id": str, "action": "approve_once"|"approve_all"|"deny", "feedback"?: str}
        """
        body = await request.json()
        request_id = body.get("request_id")
        action = body.get("action")
        feedback = body.get("feedback")
        if not request_id or action not in ("approve_once", "approve_all", "deny"):
            return JSONResponse(status_code=400, content={"error": "request_id and a valid action are required"})

        from ask_githubcopilot import resolve_gh_permission
        resolved = resolve_gh_permission(session_id, request_id, action, feedback)
        if not resolved:
            return JSONResponse(
                status_code=404,
                content={"error": "No pending permission request found for that request_id"},
            )
        return {"status": "resolved", "request_id": request_id, "action": action}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/cwd")
    async def get_cwd():
        import config
        return {"cwd": config.get_workspace_cwd()}

    @app.get("/agents")
    async def list_agents(agent_name: str = "github"):
        import custom_agents
        agent_type = agent_name.lower()
        if agent_type not in (custom_agents.AGENT_TYPE_GITHUB, custom_agents.AGENT_TYPE_CLAUDE):
            return JSONResponse(
                status_code=400,
                content={"error": f"Invalid agent_name: {agent_name!r}. Expected 'github' or 'claude'."},
            )
        profiles = custom_agents.discover_custom_agents(agent_type=agent_type)
        return [
            {
                "slug": slug,
                "name": profile.name,
                "description": profile.description,
                "tools": profile.tools,
                "mcp_servers": profile.mcp_servers,
            }
            for slug, profile in profiles.items()
        ]
