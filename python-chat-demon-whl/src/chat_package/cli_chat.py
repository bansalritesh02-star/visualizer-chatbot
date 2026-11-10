"""Interactive terminal chat client built on top of backend.py.

Reuses backend.py's per-(lm_type, session_id) agent cache and provider event
streams, so this exercises the exact same code path the FastAPI /chat route
uses. Switch providers at runtime with ``/agent <lm_type>``; each switch
starts a brand new session (fresh conversation, new cached agent) rather than
replacing the agent under the old session_id.
"""

import asyncio
import uuid

from .backend import (
    _close_cached_agent_session,
    _normalize_lm_type,
    agent_sessions,
    get_agent_session,
)

DEFAULT_LM_TYPE = "github_copilot"
KNOWN_LM_TYPES = (
    "github_copilot",
    "github_copilot_cli_persistent",
    "claude_agent",
    "claude_sdk_agent",
    "codex_sdk_agent",
    "cursor_sdk_agent",
    "claude_cli_persistent",
    "codex_cli_persistent",
    "cursor_cli_persistent",
    "fuse_ai",
    "dvt_llms",
)


def _new_session_id() -> str:
    return f"cli-{uuid.uuid4().hex[:8]}"


async def _stream_reply(agent_session, prompt: str) -> None:
    async for event in agent_session.stream_prompt(prompt):
        event_type = event.get("type")
        if event_type in ("text", "reasoning"):
            print(event.get("content", ""), end="", flush=True)
        elif event_type == "tool_call":
            print(f"\n[tool call] {event.get('toolName') or event.get('content')}", flush=True)
        elif event_type == "tool_result":
            error = event.get("error")
            print(f"[tool error] {error}" if error else "[tool result] (received)", flush=True)
        elif event_type == "error":
            print(f"\n[error] {event.get('content')}", flush=True)
    print()


async def main(default_lm_type: str = DEFAULT_LM_TYPE) -> None:
    lm_type = _normalize_lm_type(default_lm_type)
    session_id = _new_session_id()
    # Keys created during this run, so we can tear them down on exit instead
    # of leaking them in backend.agent_sessions (which is keyed for the long-lived
    # FastAPI process, not a one-shot CLI run).
    agent_session_keys: set[tuple[str, str]] = set()
    print(f"Chat started with agent '{lm_type}'. Use /agent <name> to switch, exit/quit to stop.")

    try:
        while True:
            prompt = input("You: ").strip()
            if not prompt:
                continue
            if prompt.lower() in {"exit", "quit"}:
                print("Bye")
                break

            if prompt.startswith("/agent"):
                requested = prompt[len("/agent"):].strip()
                if not requested:
                    print(f"Current agent: {lm_type}\nKnown agents: {', '.join(KNOWN_LM_TYPES)}")
                    continue
                lm_type = _normalize_lm_type(requested)
                session_id = _new_session_id()
                print(f"Switched to agent '{lm_type}' (new session {session_id}).")
                continue

            try:
                agent_session = await get_agent_session(lm_type, session_id)
            except Exception as e:
                print(f"[error] failed to create agent '{lm_type}': {e}")
                continue
            agent_session_keys.add((lm_type, session_id))

            print("Assistant: ", end="", flush=True)
            await _stream_reply(agent_session, prompt)
    finally:
        for key in agent_session_keys:
            agent_session = agent_sessions.pop(key, None)
            if agent_session is not None:
                await _close_cached_agent_session(agent_session)


if __name__ == "__main__":
    asyncio.run(main())
