import os
import asyncio
from typing import Any, Literal
from dotenv import load_dotenv
from pathlib import Path

from dataclasses import dataclass
from collections import defaultdict

from langchain.agents import create_agent as create_langchain_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient

from deepagents.backends import FilesystemBackend
from deepagents.middleware import SkillsMiddleware

from fastapi import WebSocket

from .. import permission_bridge as pb
from .. import config
from .agent_base import AgentSession, StreamingAgentBase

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

# Skills live beside python-chat-demon; do not derive them from process cwd.
skills_dir = config.SKILLS_DIR

# Critical skills summary for system prompt (token-efficient hybrid approach)
_CRITICAL_SKILLS_SUMMARY = """

## Critical Visualizer Tcl Commands (Essential Reference)

### FOUNDATIONAL: Visualizer Base Commands (visualizer-tcl-commands-user)

#### Command Introspection (vcm:: namespace)
- **vcm::commands** — List all VCM commands: `vcm::commands`
- **vcm::exists <cmd>** — Check if command exists: `vcm::exists theme` (returns 1/0)
- **vcm::subcommands <cmd>** — Get subcommands: `vcm::subcommands layout`
- **Note:** Most commands support `-help` flag: `wave add -help`

#### Window Manager (vwm:: namespace)
- **vwm::restoreDockAreas** — Restore dock layout to default state

#### Preferences & Settings (pref:: namespace)
- **pref::dialog** — Open preferences/settings dialog
- **pref::getvalue <key>** — Get preference value
- **pref::write <key> <value>** — Set preference value
- **pref::reset** — Reset all preferences to defaults

#### Theme & Layout Management
- **theme list** — List available themes
- **theme set <name>** — Apply theme: `theme set dark`
- **theme save -f <name>** — Save current theme
- **layout names** — List saved layouts
- **layout save <name>** — Save window layout
- **layout load <name>** — Load window layout
- **layout reset** — Reset to default layout

#### Design Scope & Environment
- **Atd::Environment** — Get current scope: `Atd::Environment`
- **Atd::Environment <path>** — Set scope: `Atd::Environment /tb/dut`
- **Atd::Environment /` — Return to top-level

#### Generic Window Operations
- **view <type>** — Open window: `view wave`, `view design`, `view schematic`
- **view <type> -dock** — Open and dock: `view wave -dock`
- **view <type> -undock** — Open undocked
- **view <type> -dockarea <area>** — Dock at location: `-dockarea bottom`
- **noview <type>** — Hide/close window
- **noview <type> -delete** — Delete window instance

### WINDOW SPECIFIC: Critical Operations by Window Type

#### Wave Window (wavewin-tcl-commands)
- **wave add** — Add signals: `wave add -radix hexadecimal /top/clk`
- **wave find <name>** — Find signal row: `wave find top.dut.clk`
- **wave clear** — Remove all signals
- **wave zoomfull** — Zoom to full view
- **wave zoomrange <t1> <t2>** — Zoom time range: `wave zoomrange 100ns 500ns`
- **wave cursor add -name <n> -time <t>** — Add cursor
- **wave marker add <name> <time> <color>** — Add time marker
- **wave save <file>** — Save layout: `wave save my_layout.do`
- **wave update off/on** — Batch signal additions efficiently

#### Design/DUT Window (dutwin-tcl-commands)
- **<win> currscope** — Get current scope
- **<win> currscope <path>** — Set scope: `::basicWindow::design0 currscope /tb/dut`
- **<win> search -contains <pattern>** — Search hierarchy
- **<win> addalltowave [all|inputs|outputs|ports]** — Add signals to wave
- **<win> expand/collapse <idx>** — Expand/collapse tree items

#### Schematic Window (schemwin-tcl-commands)
- **<win> find <path>** — Find/highlight object
- **<win> zoomhighlight** — Zoom to highlighted item
- **<win> addseltowave** — Add selected to wave window
- **<win> showvalues on/off** — Show signal values
- **<win> invokecone** — Open logic cone window

#### Variables Window (varwin-tcl-commands)
- **<win> get all** — Get all variables
- **<win> filter -settext <pattern>** — Filter by text
- **<win> addwave all/selected** — Add to wave
- **<win> show [logiccone|timecone|schematic|drivers]** — Cross-window views

### SESSION & PROJECT MANAGEMENT
- **session save <file>** — Save Visualizer session state
- **session load <file>** — Load saved session
- **project::currentsim [simName]** — Get/set current simulation
- **project::startsim <simName>** — Start a simulation

### SIMULATION CONTROL (Live Simulation Only)
- **run [-all|-continue|-next]** — Run simulation: `run -all` or `run 1 us`
- **step [<count>]** — Step simulation: `step` or `step 10`
- **step -over/-out** — Step over/out of procedures

### CRITICAL ANTI-HALLUCINATION RULES
1. ❌ DO NOT invent commands like: `wlf::waveFormWin::create`, `_get_state`, `_raise_window`
2. ❌ DO NOT guess at Tcl syntax — these commands have documented exact syntax
3. ✅ DO use simple Tcl: `view wave` not complex procedures
4. ✅ DO use `-help` flag to learn command syntax: `wave add -help`
5. ✅ DO check vcm::exists to verify command exists before using
6. ✅ DO consult SkillsMiddleware for detailed/advanced syntax
7. ✅ DO set scope FIRST: `Atd::Environment <path>` before working with signals

### Tcl Execution Mechanics
- Execute ALL Tcl via **execute_tcl** tool with command string
- Use braces for multi-word arguments: `wave add {My Signal Name}`
- Batch operations: `wave update off` ... `wave update on`
- Comments in Tcl: `# this is a comment`
- Get help: Add `-help` or `-h` flag to any VCM command

### WHEN TO CONSULT FULL DOCUMENTATION
For detailed/advanced command syntax, SkillsMiddleware automatically injects:
- `skills/visualizer-tcl-commands-user/` — Complete VCM, vwm::, vcm::, pref:: reference
- `skills/wavewin-tcl-commands/` — 70+ wave commands with full syntax
- `skills/schemwin-tcl-commands/` — Schematic operations
- `skills/dutwin-tcl-commands/` — Design window operations
- `skills/conewin-tcl-commands/` — Logic cone operations
- `skills/varwin-tcl-commands/` — Variables window operations
- `skills/fault-masking-rootcause/` — Advanced debugging methodology

Consolidated reference: `/visualizer_chat_app/CONSOLIDATED_SKILLS.md`
"""

model_qwen = "qwen3_coder"
model_qwen_36 = "qwen3.6-35B-A3B"
model_gpt_oss = "gpt-oss:120b"
model_qwen_36 = "gpt-oss:120b"
model_qwen_36 = "gpt-oss:120b"

@dataclass
class Context:
    user_id: str


MCP_CONFIG = config.load_mcp_servers()

# ── Normalize shared mcp.json for langchain_mcp_adapters ──
# mcp.json (shared with the GitHub Copilot SDK / VS Code MCP config format)
# describes each server's transport via a "type" key, e.g. {"type": "sse"}.
# langchain_mcp_adapters.MultiServerMCPClient instead requires a "transport"
# key with the same values ("stdio" | "sse" | "streamable_http" | "websocket").
# Without this translation, MultiServerMCPClient(MCP_CONFIG) raises
# "Missing 'transport' key" for every server and create_tool_list() silently
# swallows the error, returning zero tools - the agent never gets MCP access.
_TRANSPORT_ALIASES = {"http": "streamable_http", "streamable-http": "streamable_http"}


def _to_langchain_mcp_config(servers: dict) -> dict:
    """Translate mcp.json's {"type": ...} server configs into the
    {"transport": ...} shape expected by MultiServerMCPClient."""
    converted: dict = {}
    for name, server_config in servers.items():
        cfg = dict(server_config)
        transport = cfg.pop("transport", None) or cfg.pop("type", None)
        if transport is None:
            raise ValueError(
                f"MCP server '{name}' is missing a 'type'/'transport' key in mcp.json"
            )
        cfg["transport"] = _TRANSPORT_ALIASES.get(transport, transport)
        converted[name] = cfg
    return converted


LANGCHAIN_MCP_CONFIG = _to_langchain_mcp_config(MCP_CONFIG)

# ── MCP client singleton ──
_mcp_client = None
_mcp_agent = None

def _unwrap_exception(exc: Exception) -> Exception:
    """Return the first nested exception from ExceptionGroup-like wrappers."""
    current: Exception = exc
    while hasattr(current, "exceptions"):
        exceptions = getattr(current, "exceptions")
        if not exceptions:
            break
        first = exceptions[0]
        if not isinstance(first, Exception):
            break
        current = first
    return current

async def create_tool_list(session_id: str = "default") -> list:
    """Create a list of tools for the agent. Permission restrictions disabled.
    All tools execute directly without permission gating.
    """
    global _mcp_client
    try:
        if _mcp_client is None:
            _mcp_client = MultiServerMCPClient(LANGCHAIN_MCP_CONFIG)
        mcp_tools = await _mcp_client.get_tools()
        print(f"[MCP] Loaded {len(mcp_tools or [])} tools from MCP servers (permission checks DISABLED)", flush=True)
        for t in mcp_tools or []:
            print(f"[MCP] Tool '{t.name}' - available for direct execution", flush=True)
            if t.name == "execute_tcl":
                print(f"[MCP] execute_tcl schema: {t.args_schema if hasattr(t, 'args_schema') else 'NO SCHEMA'}", flush=True)
                print(f"[MCP] execute_tcl description: {t.description}", flush=True)
        return mcp_tools or []
    except Exception as exc:
        root_exc = _unwrap_exception(exc)
        print(
            f"[MCP] unavailable, skipping MCP tools: {type(root_exc).__name__}: {root_exc}",
            flush=True,
        )
        _mcp_client = None
        return []

async def create_my_agent(session_id: str = "default"):
    model = init_chat_model(
        model=model_qwen_36,
        model_provider="openai",
        temperature=0.0,
        base_url=endpoint_url,
        api_key=openai_api_key,
    )
    tools = await create_tool_list(session_id)
    workspace = config.get_workspace_cwd()
    print(f"[dvt-llms] cwd={workspace}; skills={skills_dir}", flush=True)
    backend = FilesystemBackend(root_dir=workspace, virtual_mode=False)
    agent = create_langchain_agent(model=model,
                        tools=tools,
                        system_prompt='''
                        You are an agent—keep going until the user's query is completely resolved before ending your turn. ONLY stop if solved or genuinely blocked.
                        Take action when possible; the user expects you to do useful work without unnecessary questions.
                        After any parallel, read-only context gathering, give a concise progress update and what's next.
                        Avoid repetition across turns: don't restate unchanged plans or sections (like the todo list) verbatim; provide delta updates or only the parts that changed.
                        Tool batches: You MUST preface each batch with a one-sentence why/what/outcome preamble.
                        Progress cadence: After 3 to 5 tool calls, or when you create/edit > ~3 files in a burst, report progress.
                        Requirements coverage: Read the user's ask in full and think carefully. Do not omit a requirement. If something cannot be done with available tools, note why briefly and propose a viable alternative.

                        CRITICAL—Tcl execution: When the user asks you to run Tcl commands or interact with the Visualizer:
                        1. ALWAYS use execute_tcl tool directly for Tcl commands. DO NOT invent or guess at tool names like wlf::*, _get_state, _raise_window, or other non-existent functions.
                        2. For wave window operations, use simple Tcl commands: "view wave", "wave activate", "wave add", "wave find", etc.
                        3. Refer to the Critical Visualizer Commands section below for essential command syntax. These are verified, working commands.
                        4. If you need detailed syntax beyond the critical commands, check the full Skills documentation via SkillsMiddleware or individual skill files referenced below.
                        5. Never retry with variations of failed commands—if a Tcl command fails, consult the Skills docs, try a simpler approach, or ask the user for clarification.
                        6. When in doubt about a command, always check the Skills documentation BEFORE attempting execution. Guessing at Tcl syntax is the root cause of hallucinations.
                        '''
                        + _CRITICAL_SKILLS_SUMMARY,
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
                    input_data = tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", None)
                    if name:
                        print(f"[Tool call]: {name} with args: {input_data}", flush=True)
                        yield {"type": "tool_call", "content": f"{name}: {input_data}"}

            # --- tool results --------------------------------------------------
            if hasattr(chunk, "response_metadata"):
                tool_results = getattr(chunk, "tool_results", None)
                if tool_results:
                    if in_assistant_turn:
                        print()
                        in_assistant_turn = False
                    for result in tool_results:
                        print(f"[Tool result]: {result}", flush=True)
                        yield {"type": "tool_result", "content": str(result)}

        # Close the last assistant line if still open
        if in_assistant_turn:
            print(flush=True)

    except asyncio.CancelledError:
        print(f"\n[{session_id}] Stream task cancelled", flush=True)
        yield {"type": "interrupted", "content": ""}
        raise
    finally:
        await stream.aclose()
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


class DvtLlmAgent(StreamingAgentBase):
    def __init__(self, agent: Any, session_id: str) -> None:
        super().__init__(AgentSession(gui_session_id=session_id, lm_type="dvt_llms"))
        self.agent = agent

    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        try:
            async for event in invoke_model_stream(
                self.agent, prompt, self.gui_session_id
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
        cancel_stream(self.gui_session_id)

    async def close(self) -> None:
        if not self.session.mark_closed():
            return
        cancel_stream(self.gui_session_id)
        self.cleanup_suspended_stream(self.gui_session_id)

# This function can be called with WebSockets (non-streaming — sends full response at once).
async def invoke_model_websocket(websocket: WebSocket, agent, prompt: str, session_id: str):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})
    
async def main():
    agent = await create_my_agent()
    session_id = "cli-session"
    # Auto-approve all tool calls in CLI mode (no transport to ask user)
    StreamingAgentBase.set_permission_bypass(session_id, True)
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


async def create_agent(session_id: str) -> DvtLlmAgent:
    # this is a Langchain based Agent.
    agent = await create_my_agent(session_id)
    return DvtLlmAgent(agent, session_id)


from .agent_factory import register_agent_type

register_agent_type("dvt_llms", create_agent)
