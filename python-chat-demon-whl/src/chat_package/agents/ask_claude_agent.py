import os
import re
import asyncio
import anthropic
from collections import OrderedDict
from fastapi import WebSocket
from dotenv import load_dotenv
from pathlib import Path
from typing import Any
from mcp.client.sse import sse_client
from mcp import ClientSession

from .. import permission_bridge as pb
from .. import config
from .agent_base import AgentSession, StreamingAgentBase

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

MODEL = os.getenv("CLAUDE_MODEL", config.DEFAULT_CLAUDE_MODEL)
MCP_URL = config.load_mcp_url()

_SKILLS_DIR = config.SKILLS_DIR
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
_mcp_disabled = False

# Per-session cancel events — set by cancel_claude_stream() to interrupt an
# in-flight _invoke_model_stream() call gracefully.
_cancel_events: dict[str, asyncio.Event] = {}

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


def cancel_claude_stream(session_id: str) -> None:
    """Signal the running stream for session_id to stop after the current chunk."""
    event = _cancel_events.get(session_id)
    if event:
        event.set()
        print(f"[claude] Interrupt requested for session '{session_id}'", flush=True)


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Return (frontmatter_fields, body) from a SKILL.md-style document."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    fields: dict[str, str] = {}
    current_key: str | None = None
    current_parts: list[str] = []

    def _flush() -> None:
        nonlocal current_key, current_parts
        if current_key is not None:
            fields[current_key] = " ".join(part.strip() for part in current_parts).strip()
        current_key = None
        current_parts = []

    for raw_line in match.group(1).splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            if current_key is not None:
                current_parts.append("")
            continue
        if current_key is not None and (line.startswith("  ") or line.startswith("\t")):
            current_parts.append(line.strip().lstrip(">-").strip())
            continue
        if ":" in line:
            _flush()
            key, value = line.split(":", 1)
            current_key = key.strip()
            value = value.strip()
            if value in (">", ">-", "|", "|-"):
                current_parts = []
            else:
                current_parts = [value] if value else []
            continue
        if current_key is not None:
            current_parts.append(line.strip())
    _flush()
    return fields, text[match.end():]


def _load_skill_catalog(skills_dir: Path) -> list[dict[str, str]]:
    """Load only name/description metadata for progressive skill disclosure."""
    catalog: list[dict[str, str]] = []
    if not skills_dir.is_dir():
        return catalog

    for skill_dir in sorted(skills_dir.iterdir()):
        if not skill_dir.is_dir():
            continue
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            continue
        text = skill_md.read_text(encoding="utf-8")
        fields, _ = _parse_frontmatter(text)
        name = fields.get("name") or skill_dir.name
        description = fields.get("description") or f"Visualizer skill: {skill_dir.name}"
        catalog.append({
            "name": name,
            "description": description,
            "dir_name": skill_dir.name,
        })
    return catalog


def _build_skills_catalog_section(catalog: list[dict[str, str]]) -> str:
    if not catalog:
        return ""
    lines = [
        "",
        "## Available Skills (progressive disclosure)",
        "",
        "Only skill names and short descriptions are listed below to save context.",
        "When you need Tcl command details or workflow steps for a skill, call the "
        "`read_skill` tool with that skill's name before answering or running tools.",
        "Set `include_references=true` when you also need the longer reference docs "
        "bundled beside SKILL.md.",
        "",
    ]
    for entry in catalog:
        lines.append(f"- **{entry['name']}**: {entry['description']}")
    return "\n".join(lines)


_skill_catalog = _load_skill_catalog(_SKILLS_DIR)
_skill_index = {
    entry["name"]: entry["dir_name"]
    for entry in _skill_catalog
}
# Also allow lookup by directory name for convenience.
_skill_index.update({entry["dir_name"]: entry["dir_name"] for entry in _skill_catalog})

READ_SKILL_TOOL = {
    "name": "read_skill",
    "description": (
        "Load the full instructions for a Visualizer skill by name. "
        "Call this when the skill catalog description is not enough and you need "
        "detailed Tcl commands or workflows. Use include_references=true to also "
        "load companion reference markdown files in the skill directory."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "skill_name": {
                "type": "string",
                "description": "Skill name from the catalog (or its directory name).",
            },
            "include_references": {
                "type": "boolean",
                "description": (
                    "If true, also load non-SKILL.md reference files in the skill "
                    "directory. Defaults to false."
                ),
            },
        },
        "required": ["skill_name"],
    },
}


def _read_skill(skill_name: str, include_references: bool = False) -> str:
    """Return skill content on demand (progressive disclosure)."""
    dir_name = _skill_index.get(skill_name)
    if dir_name is None:
        available = ", ".join(sorted({e["name"] for e in _skill_catalog})) or "(none)"
        return f"Unknown skill '{skill_name}'. Available skills: {available}"

    skill_dir = _SKILLS_DIR / dir_name
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return f"Skill '{skill_name}' is missing SKILL.md at {skill_md}"

    parts = [f"# Skill: {skill_name}\n", skill_md.read_text(encoding="utf-8")]
    if include_references:
        for md_file in sorted(skill_dir.glob("*.md")):
            if md_file.name == "SKILL.md":
                continue
            parts.append(f"\n\n---\n\n# Reference: {md_file.name}\n\n")
            parts.append(md_file.read_text(encoding="utf-8"))
    return "".join(parts)


_SKILLS_SECTION = _build_skills_catalog_section(_skill_catalog)

def _system_prompt() -> str:
    workspace = config.get_workspace_cwd()
    return (
        "You are Claude, an AI assistant made by Anthropic, acting as the Visualizer assistant. "
        "You have access to tools that let you interact with the Questa/ModelSim Visualizer waveform viewer. "
        "Use those tools to help users inspect signals, waveforms, design hierarchy, and run Tcl commands in the Visualizer. "
        f"The design/project working directory is {workspace}. "
        "Treat relative file paths as relative to that directory. "
        "Prefer calling `read_skill` for detailed Tcl/reference content instead of guessing command syntax."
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
    workspace = config.get_workspace_cwd()
    print(
        f"[claude] cwd={workspace}; progressive skills: {len(_skill_catalog)} "
        f"catalog entries from {_SKILLS_DIR}",
        flush=True,
    )
    kwargs = {}
    if _base_url:
        kwargs["base_url"] = _base_url
    return anthropic.AsyncAnthropic(**kwargs)


def _local_tools() -> list[dict]:
    """Tools that remain available when MCP is down."""
    return [READ_SKILL_TOOL]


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
    # Local progressive-disclosure tool is always first.
    _mcp_tools = [READ_SKILL_TOOL] + [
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


async def _get_mcp_session() -> tuple[list[dict], ClientSession | None]:
    """Return MCP tools when available, otherwise fall back to local tools."""
    global _mcp_disabled

    if _mcp_disabled:
        return _local_tools(), None

    try:
        if _mcp_session is not None:
            return _mcp_tools, _mcp_session
        async with _mcp_reconnect_lock:
            if _mcp_session is not None:
                return _mcp_tools, _mcp_session
            return await _connect_mcp()
    except Exception as exc:
        print(f"[claude] MCP unavailable, using local tools only: {exc}", flush=True)
        _mcp_disabled = True
        return _local_tools(), None


async def _run_tool(session: ClientSession | None, tool_name: str, tool_input: dict) -> str:
    """Dispatch local tools or MCP tools."""

    if tool_name == "read_skill":
        skill_name = str(tool_input.get("skill_name", "")).strip()
        include_references = bool(tool_input.get("include_references", False))
        return _read_skill(skill_name, include_references=include_references)

    if session is None:
        return "Claude-agent: MCP unavailable: tool execution is disabled."

    async def _call(s: ClientSession) -> str:
        result = await s.call_tool(tool_name, tool_input)
        parts = []
        for c in result.content:
            if hasattr(c, "text"):
                parts.append(c.text)
            else:
                parts.append(str(c))
        return "\n".join(parts) if parts else "(no output)"

    return await _call(session)


async def _run_tool_with_permission(
    session_id: str, session: ClientSession | None, tool_name: str, tool_input: dict
) -> str:
    """Ask the user for permission before executing a tool, then dispatch it.

    ``read_skill`` is a local, read-only lookup (no side effects on the user's
    machine) so it is exempt from the permission prompt. MCP tools from the
    Visualizer service (the only configured MCP server here) are also exempt
    since they're scoped to the running Visualizer app, not arbitrary shell/
    file access - see permission_bridge.EXEMPT_MCP_SERVERS.
    """
    needs_permission = tool_name != "read_skill" and not StreamingAgentBase.is_exempt_tool(
        tool_name, server_name="questa-visualizer-service"
    )
    if needs_permission:
        payload = {
            "kind": "tool",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "intention": _tool_display_name(tool_name, tool_input),
        }
        decision = await StreamingAgentBase.request_permission_for_session(
            session_id, payload
        )
        if not StreamingAgentBase.is_permission_approved(decision):
            feedback = decision.get("feedback") or "User denied the request."
            return f"Permission denied: {feedback}"

    return await _run_tool(session, tool_name, tool_input)


def _tool_display_name(name: str, tool_input: dict) -> str:
    if name == "read_skill":
        skill = tool_input.get("skill_name", "")
        refs = tool_input.get("include_references", False)
        suffix = " +refs" if refs else ""
        return f"{name} ({skill}{suffix})" if skill else name
    if name in ("execute_tcl", "_execute_tcl") and "command" in tool_input:
        return f"{name} (Tcl: {tool_input['command']})"
    return name


async def _invoke_model_stream(client, prompt: str, session_id: str):
    history = _histories.setdefault(session_id, [])
    history.append({"role": "user", "content": prompt})

    cancel_event = asyncio.Event()
    _cancel_events[session_id] = cancel_event

    # Offload the entire streaming loop into a background task so that the
    # Anthropic/httpx AnyIO cancel scopes are always entered and exited within
    # the same asyncio Task.
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    # Lets _run_tool_with_permission push "permission_request" events into
    # this same stream so the front-end can prompt for approval mid-turn.
    StreamingAgentBase.register_permission_stream_queue(session_id, queue)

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
                    system=_system_prompt(),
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
                    tool_display = _tool_display_name(block.name, block.input or {})
                    await queue.put({"type": "tool_call", "content": tool_display})

                # Append assistant turn (with tool_use blocks)
                history.append({"role": "assistant", "content": final.content})

                # Execute all tool calls and collect results
                tool_results = []
                for block in tool_use_blocks:
                    try:
                        result_text = await _run_tool_with_permission(session_id, mcp_session, block.name, block.input)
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
        StreamingAgentBase.unregister_permission_stream_queue(session_id, queue)
        _cancel_events.pop(session_id, None)


class ClaudeAgent(StreamingAgentBase):
    def __init__(self, client: anthropic.AsyncAnthropic, session_id: str) -> None:
        super().__init__(AgentSession(gui_session_id=session_id, lm_type="claude_agent"))
        self.client = client

    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        try:
            async for event in _invoke_model_stream(
                self.client, prompt, self.gui_session_id
            ):
                self._dispatch_event(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.emit_error(str(exc))
        finally:
            if not done.done():
                done.set_result(None)

    async def cancel(self) -> None:
        cancel_claude_stream(self.gui_session_id)

    async def close(self) -> None:
        if not self.session.mark_closed():
            return
        cancel_claude_stream(self.gui_session_id)
        self.cleanup_suspended_stream(self.gui_session_id)


async def _invoke_model(client, prompt: str, session_id: str) -> str:
    history = _histories.setdefault(session_id, [])
    history.append({"role": "user", "content": prompt})

    while True:
        # Refresh each iteration so reconnects in _run_tool are picked up.
        tools, mcp_session = await _get_mcp_session()

        response = await client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=_system_prompt(),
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
                result_text = await _run_tool_with_permission(session_id, mcp_session, block.name, block.input)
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
    print("Claude agent with MCP tools + progressive skills. Type 'exit' to quit.")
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


async def create_agent(session_id: str) -> ClaudeAgent:
    client = await create_claude_agent()
    return ClaudeAgent(client, session_id)


from .agent_factory import register_agent_type

register_agent_type("claude_agent", create_agent)
