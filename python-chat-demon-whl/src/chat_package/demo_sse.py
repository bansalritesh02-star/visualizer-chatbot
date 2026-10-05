import asyncio
import json

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI()
DUMMY_REPLY = ("This is a comprehensive demonstration of a streaming server-sent events response that showcases how tokens can be transmitted word by word over an HTTP connection using FastAPI and the StreamingResponse class, which is particularly useful for real-time applications such as chatbots, live updates, progress notifications, and interactive AI assistants where you want to provide immediate feedback to users rather than making them wait for the complete response to be generated, thereby creating a more engaging and responsive user experience that feels natural and conversational, much like how humans communicate in real-time conversations where thoughts are expressed progressively rather than all at once.")


async def token_stream(user_message: str, request: Request):
    text = f'You said: {user_message} ' + DUMMY_REPLY
    words = text.split()  # Split into words instead of iterating characters

    for word in words:
        if await request.is_disconnected():
            print(f"Client disconnected - stopping stream for message: {user_message}")
            break
        payload = json.dumps({"token": word})
        yield f"data: {payload}\n\n"
        await asyncio.sleep(0.08)

    yield f"data: {json.dumps({'done': True})}\n\n"

@app.post("/chat")
async def chat(request: Request):
    message  = await request.json()
    user_message = message.get("message", "")
    return StreamingResponse(
        token_stream(user_message, request),
        media_type="text/event-stream"
    )

@app.get("/health")
async def health():
    return {"status": "ok"}