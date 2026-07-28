import asyncio
from fastapi import WebSocket

from pathlib import Path
import os

from copilot import CopilotClient, SessionEvent, SessionEventType
from copilot.session import PermissionHandler
from copilot.session_events import (
    AssistantMessageData,
)

#get skills directory. This is in the parent directory of the current working directory, named "skills".
skills_dir = (Path.cwd().parent / "skills").resolve()
mcpServers = {
    "questa-visualizer-service": {
        "url": "http://localhost:8080/sse/",
        "type": "sse",
        "tools":["*"]
    }
}

async def create_gh_agent():
    client = CopilotClient()
    await client.start()
    session = await client.create_session(
        on_permission_request=PermissionHandler.approve_all,
        model="claude-sonnet-4.6",
        streaming=True,
        #mcp_servers=mcpServers,
        skill_directories=[str(skills_dir)],)

    # Filter by event type in your handler
    def handle_event(event: SessionEvent) -> None:
        if event.type == SessionEventType.SESSION_IDLE:
            print("Session is idle")
        elif event.type == SessionEventType.ASSISTANT_MESSAGE:
            print(f"Message: {event.data.content}")
        elif event.type == SessionEventType.ASSISTANT_REASONING:
            print(f"Assistant reasoning: {event.data.content}")
        elif event.type == SessionEventType.TOOL_EXECUTION_START:
            print(f"Tool execution started: {event.data.tool_name}, args: {event.data.arguments}")
        #elif event.type == SessionEventType.TOOL_EXECUTION_COMPLETE:
        #    print(f"Tool execution completed: {event.data.tool_call_id}, result: {event.data.result}")
        elif event.type == SessionEventType.SESSION_ERROR:
            print(f"Error: {event.data.message}")

    unsubscribe = session.on(handle_event)
    #unsubscribe = session.on(lambda event: print(f"GitHub Copilot Event: {event.type}"))
    return session

async def _invoke_model_stream(agent, prompt: str, session_id: str):
    token_queue = asyncio.Queue()
    idle_event = asyncio.Event()
    error_event = None
    saw_delta = False
    saw_reasoning_delta = False

    def handler(event):
        nonlocal error_event, saw_delta, saw_reasoning_delta
        if event.type == SessionEventType.ASSISTANT_MESSAGE_DELTA:
            if event.data.delta_content:
                saw_delta = True
                token_queue.put_nowait({"type": "text", "content": event.data.delta_content})
        elif event.type == SessionEventType.ASSISTANT_MESSAGE:
            # Fallback for providers/sessions that don't emit delta events.
            if (not saw_delta) and event.data.content:
                token_queue.put_nowait({"type": "text", "content": event.data.content})
        elif event.type == SessionEventType.ASSISTANT_REASONING_DELTA:
            if event.data.delta_content:
                saw_reasoning_delta = True
                token_queue.put_nowait({"type": "reasoning", "content": event.data.delta_content})
        elif event.type == SessionEventType.ASSISTANT_REASONING:
            # Fallback for providers/sessions that don't emit reasoning deltas.
            if (not saw_reasoning_delta) and event.data.content:
                token_queue.put_nowait({"type": "reasoning", "content": event.data.content})
        elif event.type == SessionEventType.TOOL_EXECUTION_START:
            token_queue.put_nowait({"type": "tool_call", "content": event.data.tool_name})
        elif event.type == SessionEventType.SESSION_ERROR:
            error_event = Exception(f"Session error: {event.data.message or str(event.data)}")
            idle_event.set()
        elif event.type == SessionEventType.SESSION_IDLE:
            idle_event.set()

    unsubscribe = agent.on(handler)
    try:
        await agent.send(prompt)
        while True:
            while not token_queue.empty():
                yield token_queue.get_nowait()

            if idle_event.is_set():
                break

            next_token = asyncio.create_task(token_queue.get())
            became_idle = asyncio.create_task(idle_event.wait())
            done, pending = await asyncio.wait(
                [next_token, became_idle], return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()

            if next_token in done:
                yield next_token.result()

        if error_event is not None:
            raise error_event
    finally:
        unsubscribe()

async def _invoke_model(agent, prompt: str, session_id: str):
    response = await agent.send_and_wait(prompt)
    if response is None:
        raise RuntimeError("No response received from Copilot session.")
    match response.data:
        case AssistantMessageData() as data:
            return data.content
        case _:
            raise RuntimeError("Unexpected response type from Copilot session.")

async def cancel_gh_stream(agent) -> None:
    """Abort the currently processing message in the Copilot session.

    The session stays alive and can be reused for subsequent messages.
    """
    try:
        await agent.abort()
        print("[copilot] Session aborted", flush=True)
    except Exception as e:
        print(f"[copilot] abort() failed: {e}", flush=True)


#This function can be called with SSE only
async def invoke_gh_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token

#This function can be called with SSE or with Websockets.
async def invoke_gh_model_websocket(websocket: WebSocket, agent, prompt: str, session_id: str):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})

async def main():
    agent = await create_gh_agent()
    session_id = "cli-session"
    print("Chat started. Type 'exit' or 'quit' to stop.")

    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            print("Bye")
            break

        print("Assistant: ", end="", flush=True)
        result = await _invoke_model(agent, prompt, session_id)
        print(result)
        #async for token in invoke_model_stream(agent, prompt, session_id):
        #    print(token, end="", flush=True)
        print()

if __name__ == "__main__":
    asyncio.run(main())
    print("Agent invoked successfully.")
