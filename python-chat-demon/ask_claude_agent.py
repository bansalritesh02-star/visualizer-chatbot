import os
import json
import asyncio
import anthropic
from collections import OrderedDict
from fastapi import WebSocket
from dotenv import load_dotenv
from pathlib import Path
from mcp.client.sse import sse_client
from mcp import ClientSession

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

MODEL = "claude-opus-4-8"
MCP_URL = "http://localhost:8080/sse/"

_SKILLS_DIR = (Path.cwd().parent / "skills").resolve()

# --- Persistent MCP session ---------------------------------------------------
# We keep a single ClientSession alive for the process lifetime instead of
# opening a new SSE connection + MCP handshake (two round-trips) on every
# user message.  _mcp_session is initialised lazily on the first request and
# reused for all subsequent ones; if the connection drops we transparently
# reconnect via _get_mcp_session().
# -----------------------------------------------------------------------------
_mcp_session: ClientSession | None = None
_mcp_ctx_stack: tuple | None = None  # (sse_ctx, session_ctx) kept alive
_mcp_tools: list[dict] = []          # cached once after connect; never rebuilt unless we reconnect
_mcp_reconnect_lock = asyncio.Lock()  # prevents concurrent reconnect storms

# Per-session cancel events — set by cancel_claude_stream() to interrupt an
# in-flight _invoke_model_stream() call gracefully.
_cancel_events: dict[str, asyncio.Event] = {}


def cancel_claude_stream(session_id: str) -> None:
    """Signal the running stream for session_id to stop after the current chunk."""
    event = _cancel_events.get(session_id)
    if event:
        event.set()
        print(f"[claude] Interrupt requested for session '{session_id}'", flush=True)


def _load_skills(skills_dir: Path) -> str:
    """Read all markdown files from each skill sub-directory and return combined text."""
    if not skills_dir.is_dir():
        return ""
    sections = []
    for skill_dir in sorted(skills_dir.iterdir()):
        if not skill_dir.is_dir():
            continue
        parts = []
        # Load SKILL.md first (summary/description), then any other .md files
        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists():
            parts.append(skill_md.read_text(encoding="utf-8"))
        for md_file in sorted(skill_dir.glob("*.md")):
            if md_file.name == "SKILL.md":
                continue
            parts.append(md_file.read_text(encoding="utf-8"))
        if parts:
            sections.append(f"### Skill: {skill_dir.name}\n\n" + "\n\n".join(parts))
    return "\n\n---\n\n".join(sections)


_skills_content = _load_skills(_SKILLS_DIR)

_SKILLS_SECTION = (
    "\n\n## Skills & Reference Documentation\n\n"
    "The following skills provide detailed reference for Visualizer Tcl commands and workflows. "
    "Use them to answer questions accurately and to choose the right Tcl commands when executing tools.\n\n"
    + _skills_content
) if _skills_content else ""

SYSTEM_PROMPT = (
    "You are Claude, an AI assistant made by Anthropic, acting as the Visualizer assistant. "
    "You have access to tools that let you interact with the Questa/ModelSim Visualizer waveform viewer. "
    "Use those tools to help users inspect signals, waveforms, design hierarchy, and run Tcl commands in the Visualizer."
    + _SKILLS_SECTION
)

_base_url = os.getenv("ANTHROPIC_BASE_URL")

# Maximum number of concurrent session histories to keep in memory.
# When the cap is exceeded the oldest session is evicted (LRU policy).
_MAX_SESSIONS = int(os.getenv("CHAT_MAX_SESSIONS", "500"))


class _LRUHistoryDict:
    """Dict-like container that evicts the least-recently-used entry when full.

    Backed by an OrderedDict so move-to-end on access and popitem(last=False)
    for eviction are both O(1).
    """

    def __init__(self, maxsize: int) -> None:
        self._maxsize = maxsize
        self._store: OrderedDict[str, list] = OrderedDict()

    def setdefault(self, key: str, default: list) -> list:
        if key in self._store:
            self._store.move_to_end(key)
            return self._store[key]
        if len(self._store) >= self._maxsize:
            evicted_key, _ = self._store.popitem(last=False)
            print(f"[claude] Evicted history for session '{evicted_key}' (LRU cap={self._maxsize})")
        self._store[key] = default
        return default

    def __contains__(self, key: str) -> bool:
        return key in self._store

    def pop(self, key: str, *args):
        return self._store.pop(key, *args)


_histories: _LRUHistoryDict = _LRUHistoryDict(_MAX_SESSIONS)


async def create_claude_agent():
    kwargs = {}
    if _base_url:
        kwargs["base_url"] = _base_url
    return anthropic.AsyncAnthropic(**kwargs)


async def _connect_mcp() -> tuple[list[dict], ClientSession]:
    """Open a fresh SSE connection, initialise the MCP session, and cache both.

    The tool list is fetched here and stored in _mcp_tools so that
    _get_mcp_session() can return it in O(1) on every subsequent request
    with zero additional network calls.
    """
    global _mcp_session, _mcp_ctx_stack, _mcp_tools

    ctx = sse_client(MCP_URL)
    read, write = await ctx.__aenter__()
    session_ctx = ClientSession(read, write)
    session = await session_ctx.__aenter__()
    await session.initialize()
    tools_result = await session.list_tools()

    # Build and cache the tool list once; reused until the next reconnect.
    _mcp_tools = [
        {
            "name": t.name,
            "description": t.description or "",
            "input_schema": t.inputSchema if t.inputSchema else {"type": "object", "properties": {}},
        }
        for t in tools_result.tools
    ]

    # Persist the session and the context managers so the connection stays open.
    _mcp_session = session
    _mcp_ctx_stack = (ctx, session_ctx)
    return _mcp_tools, session


async def _get_mcp_session() -> tuple[list[dict], ClientSession]:
    """Return the cached tool list and MCP session — no network call on hot path.

    _mcp_tools was populated once by _connect_mcp() and is reused for every
    request.  When _run_tool() detects a broken session it clears _mcp_session;
    the next call here will reconnect and refresh _mcp_tools as a side-effect.
    Serialised through _mcp_reconnect_lock so only one coroutine reconnects at a time.
    """
    if _mcp_session is not None:
        return _mcp_tools, _mcp_session
    async with _mcp_reconnect_lock:
        # Re-check after acquiring the lock — another coroutine may have reconnected.
        if _mcp_session is not None:
            return _mcp_tools, _mcp_session
        return await _connect_mcp()


async def _run_tool(session: ClientSession, tool_name: str, tool_input: dict) -> str:
    """Call a tool, transparently reconnecting and retrying once on session failure."""
    global _mcp_session

    async def _call(s: ClientSession) -> str:
        result = await s.call_tool(tool_name, tool_input)
        parts = []
        for c in result.content:
            if hasattr(c, "text"):
                parts.append(c.text)
            else:
                parts.append(str(c))
        return "\n".join(parts) if parts else "(no output)"

    try:
        return await _call(session)
    except Exception as first_err:
        # Session is broken — mark it dead and reconnect once before giving up.
        print(f"[claude] MCP tool '{tool_name}' failed ({first_err}); reconnecting …")
        _mcp_session = None
        try:
            _, new_session = await _get_mcp_session()
            return await _call(new_session)
        except Exception as retry_err:
            raise RuntimeError(f"MCP tool '{tool_name}' failed after reconnect: {retry_err}") from retry_err


async def _invoke_model_stream(client, prompt: str, session_id: str):
    history = _histories.setdefault(session_id, [])
    history.append({"role": "user", "content": prompt})

    cancel_event = asyncio.Event()
    _cancel_events[session_id] = cancel_event

    # Offload the entire streaming loop into a background task so that the
    # Anthropic/httpx AnyIO cancel scopes are always entered and exited within
    # the same asyncio Task.
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def _run() -> None:
        try:
            while True:
                if cancel_event.is_set():
                    print(f"[claude] Stream interrupted for session '{session_id}'", flush=True)
                    await queue.put({"type": "interrupted", "content": ""})
                    break

                # Refresh tools/session each iteration so a reconnect in _run_tool is
                # visible here — avoids using a stale local reference after a reset.
                tools, mcp_session = await _get_mcp_session()

                async with client.messages.stream(
                    model=MODEL,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    tools=tools,
                    messages=history,
                ) as stream:
                    async for event in stream:
                        if cancel_event.is_set():
                            print(f"[claude] Stream interrupted mid-response for session '{session_id}'", flush=True)
                            await queue.put({"type": "interrupted", "content": ""})
                            return
                        if event.type == "content_block_delta":
                            if event.delta.type == "text_delta":
                                await queue.put({"type": "text", "content": event.delta.text})

                    final = await stream.get_final_message()

                # Collect tool_use blocks from final message
                tool_use_blocks = [b for b in final.content if b.type == "tool_use"]

                if final.stop_reason != "tool_use" or not tool_use_blocks:
                    history.append({"role": "assistant", "content": final.content})
                    break

                # Announce each tool call to the UI
                for block in tool_use_blocks:
                    # If this is execute_tcl, also display the command
                    tool_display = block.name
                    if block.name in ("execute_tcl", "_execute_tcl") and "command" in block.input:
                        tcl_cmd = block.input["command"]
                        tool_display = f"{block.name} (Tcl: {tcl_cmd})"
                    await queue.put({"type": "tool_call", "content": tool_display})

                # Append assistant turn (with tool_use blocks)
                history.append({"role": "assistant", "content": final.content})

                # Execute all tool calls and collect results
                tool_results = []
                for block in tool_use_blocks:
                    try:
                        result_text = await _run_tool(mcp_session, block.name, block.input)
                    except Exception as e:
                        result_text = f"Error: {e}"
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_text,
                    })

                history.append({"role": "user", "content": tool_results})
        except Exception as e:
            await queue.put({"type": "error", "content": str(e)})
        finally:
            await queue.put(None)  # sentinel — signals the generator to stop

    task = asyncio.create_task(_run())
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        _cancel_events.pop(session_id, None)
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass


async def _invoke_model(client, prompt: str, session_id: str) -> str:
    history = _histories.setdefault(session_id, [])
    history.append({"role": "user", "content": prompt})

    while True:
        # Refresh each iteration so reconnects in _run_tool are picked up.
        tools, mcp_session = await _get_mcp_session()

        response = await client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=tools,
            messages=history,
        )

        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]

        if response.stop_reason != "tool_use" or not tool_use_blocks:
            history.append({"role": "assistant", "content": response.content})
            break

        history.append({"role": "assistant", "content": response.content})

        tool_results = []
        for block in tool_use_blocks:
            try:
                result_text = await _run_tool(mcp_session, block.name, block.input)
            except Exception as e:
                result_text = f"Error: {e}"
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_text,
            })

        history.append({"role": "user", "content": tool_results})

    text = next((b.text for b in response.content if b.type == "text"), "")
    return text


async def invoke_claude_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token


async def invoke_claude_model_websocket(websocket: WebSocket, agent, prompt: str, session_id: str):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})


async def main():
    client = await create_claude_agent()
    session_id = "cli-session"
    print("Claude agent with MCP tools. Type 'exit' to quit.")
    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            break
        print("Assistant: ", end="", flush=True)
        async for event in invoke_claude_model_stream(client, prompt, session_id):
            if event["type"] == "text":
                print(event["content"], end="", flush=True)
            elif event["type"] == "tool_call":
                print(f"\n[calling tool: {event['content']}]", flush=True)
        print()


if __name__ == "__main__":
    asyncio.run(main())
