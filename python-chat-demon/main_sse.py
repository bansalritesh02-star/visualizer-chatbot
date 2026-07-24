import asyncio
import json
import traceback
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from ask_agent import create_my_agent, invoke_model_stream, invoke_model_websocket
from ask_githubcopilot import create_gh_agent, invoke_gh_model_stream, invoke_gh_model_websocket

app = FastAPI()
agents: dict[tuple[bool, str], Any] = {}
agent_lock = asyncio.Lock()


async def get_agent(use_dvt_llm: bool, session_id: str) -> Any:
    agent_key = (use_dvt_llm, session_id)
    async with agent_lock:
        agent = agents.get(agent_key)
        if agent is None:
            agent = await (create_my_agent() if use_dvt_llm else create_gh_agent())
            agents[agent_key] = agent
        return agent


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["POST"],
    allow_headers=["Content-Type", "Accept"],
)


async def sse_token_stream(request: Request, agent, user_message: str, use_dvt_llm: bool, session_id: str):
    try:
        if use_dvt_llm:
            async for token in invoke_model_stream(agent, user_message, session_id):
                if await request.is_disconnected():
                    print(f"Client disconnected - stopping stream for message: {user_message}")
                    break
                yield f"data: {json.dumps({'token': token})}\n\n"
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
    use_dvt_llm = lm_type == "dvt llms"

    agent = await get_agent(use_dvt_llm, session_id)

    return StreamingResponse(
        sse_token_stream(request, agent, user_message, use_dvt_llm, session_id),
        media_type="text/event-stream"
    )


@app.websocket("/ws/{session_id}")
async def chat_ws(websocket: WebSocket, session_id: str):
    await websocket.accept()
    print("WebSocket connection accepted for session:", session_id)
    lm_type = (websocket.query_params.get("lm_type") or "github copilot").strip().lower()
    use_dvt_llm = lm_type == "dvt llms"

    print(f"Session {session_id} using {'DVT LLMs' if use_dvt_llm else 'GitHub Copilot'}")
    agent = await get_agent(use_dvt_llm, session_id)

    while True:
        try:
            user_message = await websocket.receive_text()
            if user_message == "bye":
                print(f"Session {session_id} sent 'bye'. Closing connection.")
                await websocket.close()
                break
            print(f"Received from session {session_id}: {user_message}")
            if use_dvt_llm:
                await invoke_model_websocket(websocket, agent, user_message, session_id)
            else:
                await invoke_gh_model_websocket(websocket, agent, user_message, session_id)
        except WebSocketDisconnect:
            print(f"WebSocket disconnected for session: {session_id}")
            break
        except Exception as e:
            print(f"Connection error or closed: {e}")
            print(traceback.format_exc())
            try:
                await websocket.send_json({"type": "error", "content": str(e)})
            except Exception:
                pass
            break


@app.get("/health")
async def health():
    return {"status": "ok"}


def run():
    uvicorn.run(app, host="0.0.0.0", port=8765)


def start_sse():
    uvicorn.run(app, host="0.0.0.0", port=8765)


if __name__ == "__main__":
    run()
