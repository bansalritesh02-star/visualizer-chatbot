import traceback
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from .agents.agent_base import agent_log_lifespan
#from ask import invoke_model, invoke_model_stream
#from ask_langraph import invoke_model_stream
from .agents.ask_githubcopilot_sdk_agent import (
    create_gh_agent,
    invoke_gh_model_websocket,
    register_gh_websocket,
    unregister_gh_websocket,
)
app = FastAPI(lifespan=agent_log_lifespan)

@app.websocket("/chat/{session_id}")
async def chat(websocket: WebSocket, session_id: str):
    await websocket.accept()
    print("WebSocket connection accepted for session:", session_id)
    lm_type = (websocket.query_params.get("lm_type") or "github_copilot").strip().lower()
    use_dvt_llm = lm_type == "dvt_llms"

    if use_dvt_llm:
        from .agents.ask_agent import create_my_agent, invoke_model_websocket

        print(f"Session {session_id} using DVT_LLMs")
        agent = await create_my_agent()
    else:
        print(f"Session {session_id} using GitHub Copilot")
        agent = await create_gh_agent(session_id)
        # Lets the session's permission handler ask/answer permission
        # requests in-band on this same websocket.
        register_gh_websocket(session_id, websocket)

    try:
        while True:
            try:
                user_message = await websocket.receive_text()
                if user_message == 'bye':
                    print(f"Session {session_id} sent 'bye'. Closing connection.")
                    await websocket.close()
                    break
                print(f"Received from session {session_id}: {user_message}")
                #await invoke_model_stream(websocket, user_message, session_id)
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
    finally:
        if not use_dvt_llm:
            unregister_gh_websocket(session_id)

def run():
    uvicorn.run(app, host="0.0.0.0", port=8765)

if __name__ == "__main__":
    run()
