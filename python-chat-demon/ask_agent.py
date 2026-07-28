from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from deepagents.backends import FilesystemBackend
from deepagents.middleware import SkillsMiddleware

from dataclasses import dataclass
from collections import defaultdict
from typing import Literal
from fastapi import Path, WebSocket

import asyncio

from tools import create_tool_list
from dotenv import load_dotenv
from pathlib import Path
import os

# Per-session cancel events.  Set by cancel_stream() to interrupt an
# in-flight _invoke_model_stream() call gracefully.
_cancel_events: dict[str, asyncio.Event] = {}


def cancel_stream(session_id: str) -> None:
    """Signal the running stream for session_id to stop after the current chunk."""
    event = _cancel_events.get(session_id)
    if event:
        event.set()
        print(f"[{session_id}] Interrupt requested", flush=True)

# Explicitly load .env from the script's directory
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

# Access variables
openai_api_key = os.getenv('OPENAI_API_KEY')
endpoint_url = os.getenv('ENDPOINT_URL')

print(openai_api_key, endpoint_url)

#get skills directory. This is in the parent directory of the current working directory, named "skills".
skills_dir = (Path.cwd().parent / "skills").resolve()

model_qwen = "qwen3_coder"
model_qwen_36 = "qwen3.6-35B-A3B"
model_gpt_oss = "gpt-oss:120b"

@dataclass
class Context:
    user_id: str

async def create_my_agent():
    model = init_chat_model(
        model=model_qwen_36,
        model_provider="openai",
        temperature=0.0,
        base_url=endpoint_url,
        api_key=openai_api_key,
    )
    tools = await create_tool_list()
    backend = FilesystemBackend(virtual_mode=False)
    agent = create_agent(model=model, 
                        tools=tools,
                        system_prompt='''
                        You are an agent—keep going until the user's query is completely resolved before ending your turn. ONLY stop if solved or genuinely blocked.
                        Take action when possible; the user expects you to do useful work without unnecessary questions.
                        After any parallel, read-only context gathering, give a concise progress update and what's next.
                        Avoid repetition across turns: don't restate unchanged plans or sections (like the todo list) verbatim; provide delta updates or only the parts that changed.
                        Tool batches: You MUST preface each batch with a one-sentence why/what/outcome preamble.
                        Progress cadence: After 3 to 5 tool calls, or when you create/edit > ~3 files in a burst, report progress.
                        Requirements coverage: Read the user's ask in full and think carefully. Do not omit a requirement. If something cannot be done with available tools, note why briefly and propose a viable alternative.
                        ''',
                        context_schema=Context,
                        middleware=[
                            SkillsMiddleware(backend=backend, sources=[str(skills_dir)]),
                        ],
                        checkpointer=InMemorySaver())
    return agent


async def _invoke_model_stream(agent, prompt: str, session_id: str):
    print(f"\n[User]: {prompt}", flush=True)

    cancel_event = asyncio.Event()
    _cancel_events[session_id] = cancel_event

    # Tracks whether we have already printed the "[Assistant]: " prefix for the
    # current assistant turn so that streaming text tokens run on one line.
    in_assistant_turn = False

    stream = agent.astream(
        {"messages": [HumanMessage(content=prompt)]},
        config={"configurable": {"thread_id": session_id}},
        context=Context(user_id="user-123"),
        stream_mode="messages",
    )
    try:
        async for chunk, _metadata in stream:
            if cancel_event.is_set():
                print(f"\n[{session_id}] Stream interrupted", flush=True)
                yield {"type": "interrupted", "content": ""}
                break

            content = getattr(chunk, "content", None)

            # --- text / thinking blocks ---------------------------------------
            text_tokens: list[str] = []
            thinking_tokens: list[str] = []

            if isinstance(content, str) and content:
                text_tokens.append(content)
            elif isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "thinking" and block.get("thinking"):
                        thinking_tokens.append(block["thinking"])
                    elif block.get("type") == "text" and block.get("text"):
                        text_tokens.append(block["text"])

            if thinking_tokens:
                if in_assistant_turn:
                    print()  # close previous assistant line
                    in_assistant_turn = False
                for t in thinking_tokens:
                    print(f"[Reasoning]: {t}", flush=True)
                yield {"type": "reasoning", "content": "".join(thinking_tokens)}

            if text_tokens:
                if not in_assistant_turn:
                    print("[Assistant]: ", end="", flush=True)
                    in_assistant_turn = True
                for t in text_tokens:
                    print(t, end="", flush=True)
                yield {"type": "text", "content": "".join(text_tokens)}

            # --- tool calls ---------------------------------------------------
            tool_calls = getattr(chunk, "tool_calls", None)
            if tool_calls:
                if in_assistant_turn:
                    print()  # close current assistant line before tool label
                    in_assistant_turn = False
                for tc in tool_calls:
                    name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                    if name:
                        print(f"[Tool call]: {name}", flush=True)
                        yield {"type": "tool_call", "content": name}

        # Close the last assistant line if still open
        if in_assistant_turn:
            print(flush=True)

    except asyncio.CancelledError:
        print(f"\n[{session_id}] Stream task cancelled", flush=True)
        yield {"type": "interrupted", "content": ""}
        # Don't re-raise here to avoid cancel scope conflicts with StreamingResponse
    finally:
        try:
            await stream.aclose()
        except Exception:
            pass  # Suppress exceptions during cleanup
        _cancel_events.pop(session_id, None)

async def _invoke_model(agent, prompt: str, session_id: str):
    result = await agent.ainvoke(
        {"messages": [HumanMessage(content=prompt)]},
        config={"configurable": {"thread_id": session_id}},
        context=Context(user_id="user-123"),
    )
    final_content = result["messages"][-1].content
    #print(final_content)
    return final_content


# This function should be used only with SSE
async def invoke_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token

# This function can be called with WebSockets (non-streaming — sends full response at once).
async def invoke_model_websocket(websocket: WebSocket, agent, prompt: str, session_id: str):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})
    
async def main():
    agent = await create_my_agent()
    session_id = "cli-session"
    print("Chat started. Type 'exit' or 'quit' to stop.")

    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            print("Bye")
            break

        async for _ in invoke_model_stream(agent, prompt, session_id):
            pass

if __name__ == "__main__":
    asyncio.run(main())
    print("Agent invoked successfully.")