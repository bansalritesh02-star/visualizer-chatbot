import asyncio
import json
import traceback
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from ask_agent import create_my_agent, invoke_model_stream, invoke_model_websocket, cancel_stream as cancel_agent_stream
from ask_githubcopilot import create_gh_agent, invoke_gh_model_stream, invoke_gh_model_websocket, cancel_gh_stream
from ask_claude_agent import create_claude_agent, invoke_claude_model_stream, invoke_claude_model_websocket, cancel_claude_stream
from ask_claude_sdk_agent import (
    create_claude_sdk_agent,
    invoke_claude_sdk_model_stream,
    invoke_claude_sdk_model_websocket,
    cancel_claude_sdk_stream,
)
from ask_fuse_agent import create_fuse_agent, invoke_fuse_model_stream, invoke_fuse_model_websocket, cancel_fuse_stream

app = FastAPI()
agents: dict[tuple[str, str], Any] = {}

# --- Per-key agent creation locks --------------------------------------------
# A single global asyncio.Lock() would serialize ALL agent creation requests,
# meaning two unrelated sessions (e.g. "claude agent"+"session-A" and
# "fuse ai"+"session-B") would block each other even though they are
# completely independent.  Using a defaultdict of per-key locks means only
# requests for the *same* (lm_type, session_id) pair serialize; different
# pairs proceed concurrently.
# -----------------------------------------------------------------------------
_agent_key_locks: dict[tuple[str, str], asyncio.Lock] = {}
_agent_key_locks_lock = asyncio.Lock()  # guards the dict itself


async def _get_key_lock(key: tuple[str, str]) -> asyncio.Lock:
    """Return the per-key lock for *key*, creating it if necessary."""
    async with _agent_key_locks_lock:
        if key not in _agent_key_locks:
            _agent_key_locks[key] = asyncio.Lock()
        return _agent_key_locks[key]


async def get_agent(lm_type: str, session_id: str) -> Any:
    agent_key = (lm_type, session_id)

    # Fast path: agent already exists — no locking needed.
    agent = agents.get(agent_key)
    if agent is not None:
        return agent

    # Slow path: first request for this key — acquire only the per-key lock so
    # concurrent requests for *other* keys are not blocked.
    key_lock = await _get_key_lock(agent_key)
    async with key_lock:
        # Re-check after acquiring the lock (another coroutine may have created
        # the agent while we were waiting).
        agent = agents.get(agent_key)
        if agent is None:
            if lm_type == "dvt llms":
                agent = await create_my_agent()
            elif lm_type == "claude agent":
                agent = await create_claude_agent()
            elif lm_type == "claude sdk agent":
                agent = await create_claude_sdk_agent()
            elif lm_type == "fuse ai":
                agent = await create_fuse_agent()
            else:
                agent = await create_gh_agent()
            agents[agent_key] = agent
        return agent


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
)


async def sse_token_stream(request: Request, agent, user_message: str, lm_type: str, session_id: str):
    try:
        if lm_type == "dvt llms":
            async for event in invoke_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps(event)}\n\n"
        elif lm_type == "claude agent":
            async for event in invoke_claude_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps(event)}\n\n"
        elif lm_type == "claude sdk agent":
            async for event in invoke_claude_sdk_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps(event)}\n\n"
        elif lm_type == "fuse ai":
            async for event in invoke_fuse_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps(event)}\n\n"
        else:
            async for event in invoke_gh_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps(event)}\n\n"
    except Exception as e:
        yield f"data: {json.dumps({'error': str(e)})}\n\n"

    yield f"data: {json.dumps({'done': True})}\n\n"


@app.post("/chat/{session_id}")
async def chat_sse(request: Request, session_id: str):
    body = await request.json()
    user_message = body.get("message", "")
    lm_type = body.get("lm_type", "github copilot").strip().lower()
    print(f"\033[32mChat Request received - session:\033[0m {session_id} \033[32m- lm_type:\033[0m {lm_type} \033[32m- message:\033[0m {user_message}", flush=True)

    agent = await get_agent(lm_type, session_id)

    return StreamingResponse(
        sse_token_stream(request, agent, user_message, lm_type, session_id),
        media_type="text/event-stream"
    )

@app.post("/interrupt/{session_id}")
async def interrupt(session_id: str, request: Request):
    body = await request.json()
    print(f"\033[32mInterrupt received for session:\033[0m {session_id}", flush=True)
    lm_type = body.get("lm_type", "dvt llms").strip().lower()
    if lm_type == "dvt llms":
        cancel_agent_stream(session_id)
    elif lm_type == "claude agent":
        cancel_claude_stream(session_id)
    elif lm_type == "claude sdk agent":
        agent = agents.get(("claude sdk agent", session_id))
        cancel_claude_sdk_stream(session_id)
        if agent is not None:
            try:
                await agent.interrupt()
            except Exception as e:
                print(f"[claude-sdk] interrupt() failed: {e}", flush=True)
    elif lm_type == "fuse ai":
        cancel_fuse_stream(session_id)
    elif lm_type == "github copilot":
        agent = agents.get(("github copilot", session_id))
        if agent:
            await cancel_gh_stream(agent)
    return {"status": "interrupted", "session_id": session_id}


@app.get("/health")
async def health():
    return {"status": "ok"}


def run():
    uvicorn.run(app, host="0.0.0.0", port=8765)


def start_sse():
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")


if __name__ == "__main__":
    run()
