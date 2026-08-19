import os
import asyncio
import json
import argparse
import httpx
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import WebSocket
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from dotenv import load_dotenv
from mcp.client.sse import sse_client
from mcp import ClientSession

import permission_bridge as pb
from config import load_mcp_servers

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

FUSE_API_URL = os.getenv("FUSE_API_URL", "")
FUSE_APP_KEY = os.getenv("FUSE_APP_KEY", "")
FUSE_MODEL   = os.getenv("FUSE_MODEL", "Qwen/Qwen3.5-35B")
FUSE_CLIENT_ID = os.getenv("FUSE_CLIENT_ID", "")
FUSE_CLIENT_SECRET = os.getenv("FUSE_CLIENT_SECRET", "")
FUSE_PAT_FILE = Path(os.getenv("FUSE_PAT_FILE", Path(__file__).parent / ".fuse_pat.json"))

MCP_SERVERS = load_mcp_servers()
MCP_URL = MCP_SERVERS["questa-visualizer-service"]["url"]

_SIEMENS_CA = "/etc/pki/tls/certs/ca-bundle.crt"
_SKILLS_DIR = (Path.cwd().parent / "skills").resolve()


def _fuse_token_endpoint() -> str:
    configured_url = os.getenv("FUSE_AUTH_TOKEN_URL", "")
    if configured_url:
        return configured_url
    parts = urlsplit(FUSE_API_URL)
    if not parts.scheme or not parts.netloc:
        raise RuntimeError("Set FUSE_AUTH_TOKEN_URL or a valid FUSE_API_URL before creating a PAT.")
    return f"{parts.scheme}://{parts.netloc}/auth/api/signin/v1/token"


def _load_personal_access_token() -> str:
    try:
        payload = json.loads(FUSE_PAT_FILE.read_text(encoding="utf-8"))
        token = payload.get("access_token", "").strip()
        if token:
            return token
    except FileNotFoundError:
        pass
    except (OSError, json.JSONDecodeError) as error:
        print(f"[fuse] Cannot load PAT from '{FUSE_PAT_FILE}': {error}", flush=True)
    return ""


async def create_personal_access_token(lifetime_days: int) -> dict:
    """Exchange the configured access token for a Fuse personal access token."""
    if not 1 <= lifetime_days <= 180:
        raise ValueError("PAT lifetime must be between 1 and 180 days.")
    if not FUSE_APP_KEY or not FUSE_CLIENT_ID or not FUSE_CLIENT_SECRET:
        raise RuntimeError(
            "Creating a PAT requires FUSE_APP_KEY (current access token), "
            "FUSE_CLIENT_ID, and FUSE_CLIENT_SECRET (registered app key)."
        )

    async with httpx.AsyncClient() as client:
        response = await client.post(
            _fuse_token_endpoint(),
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                "client_id": FUSE_CLIENT_ID,
                "client_secret": FUSE_CLIENT_SECRET,
                "subject_token": FUSE_APP_KEY.strip(),
                "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
                "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
                "scope": os.getenv("FUSE_SCOPE", "all"),
                "expires_in": str(lifetime_days * 86400),
            },
        )
    response.raise_for_status()
    token_response = response.json()
    if not token_response.get("access_token"):
        raise RuntimeError("Fuse token exchange succeeded without returning an access_token.")

    FUSE_PAT_FILE.parent.mkdir(parents=True, exist_ok=True)
    FUSE_PAT_FILE.write_text(json.dumps(token_response, indent=2) + "\n", encoding="utf-8")
    FUSE_PAT_FILE.chmod(0o600)
    return token_response


def _load_skills(skills_dir: Path) -> str:
    if not skills_dir.is_dir():
        return ""
    sections = []
    for skill_dir in sorted(skills_dir.iterdir()):
        if not skill_dir.is_dir():
            continue
        parts = []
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

SYSTEM_PROMPT = SystemMessage(content=(
    "You are FuSe AI, a Siemens EDA assistant integrated into the Visualizer waveform viewer. "
    "You have access to tools that let you interact with the Questa/ModelSim Visualizer waveform viewer. "
    "Use those tools to help users inspect signals, waveforms, design hierarchy, and run Tcl commands in the Visualizer. "
    "Help users with HDL debugging, signal analysis, and waveform inspection. "
    "Format responses in Markdown where appropriate."
    + _SKILLS_SECTION
))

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
            print(f"[fuse] Evicted history for session '{evicted_key}' (LRU cap={self._maxsize})")
        self._store[key] = default
        return default

    def __contains__(self, key: str) -> bool:
        return key in self._store

    def pop(self, key: str, *args):
        return self._store.pop(key, *args)


_histories: _LRUHistoryDict = _LRUHistoryDict(_MAX_SESSIONS)

# --- Persistent MCP session ---------------------------------------------------
# We keep a single ClientSession alive for the process lifetime instead of
# opening a new SSE connection + MCP handshake (two round-trips) on every
# user message.  _mcp_session is initialised lazily on the first request and
# reused for all subsequent ones; if the connection drops we transparently
# reconnect via _get_mcp_session().
# -----------------------------------------------------------------------------
_mcp_session: ClientSession | None = None
_mcp_ctx_stack: tuple | None = None  # (sse_ctx, session_ctx) kept alive
_mcp_tools: list = []                # cached once after connect; never rebuilt unless we reconnect
_mcp_reconnect_lock = asyncio.Lock()  # prevents concurrent reconnect storms

# Per-session cancel events — set by cancel_fuse_stream() to interrupt an
# in-flight _invoke_fuse_stream() call gracefully.
_cancel_events: dict[str, asyncio.Event] = {}


def cancel_fuse_stream(session_id: str) -> None:
    """Signal the running stream for session_id to stop after the current chunk."""
    event = _cancel_events.get(session_id)
    if event:
        event.set()
        print(f"[fuse] Interrupt requested for session '{session_id}'", flush=True)


async def create_fuse_agent():
    if not FUSE_API_URL:
        raise RuntimeError(
            "FUSE_API_URL is not set in .env. "
            "Add FUSE_API_URL=<endpoint> and FUSE_APP_KEY=<key> to enable FuSe AI."
        )
    ca_bundle = _SIEMENS_CA if Path(_SIEMENS_CA).exists() else True
    http_client = httpx.AsyncClient(verify=ca_bundle)
    personal_access_token = _load_personal_access_token()
    actual_key = personal_access_token or FUSE_APP_KEY.strip()
    if not actual_key:
        raise RuntimeError(
            "No Fuse access token found. Set FUSE_APP_KEY or create a PAT with "
            "'python ask_fuse_agent.py --create-pat'."
        )
    credential_source = f"stored PAT ({FUSE_PAT_FILE})" if personal_access_token else "FUSE_APP_KEY"
    print(f"[fuse] Using {credential_source}.", flush=True)
    model = init_chat_model(
        model=FUSE_MODEL,
        model_provider="openai",
        temperature=0.0,
        base_url=FUSE_API_URL,
        api_key=actual_key,
        http_async_client=http_client,
    )
    return model


async def _connect_mcp() -> tuple[list, ClientSession | None]:
    """Open a fresh SSE connection, initialise the MCP session, and cache both.

    The tool list is fetched here and stored in _mcp_tools so that
    _get_mcp_session() can return it in O(1) on every subsequent request
    with zero additional network calls.  Returns ([], None) if the MCP
    server is unavailable so callers can proceed without tools.
    """
    global _mcp_session, _mcp_ctx_stack, _mcp_tools
    try:
        ctx = sse_client(MCP_URL)
        read, write = await ctx.__aenter__()
        session_ctx = ClientSession(read, write)
        session = await session_ctx.__aenter__()
        await session.initialize()
        tools_result = await session.list_tools()

        # Build and cache the tool list once; reused until the next reconnect.
        _mcp_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.inputSchema if t.inputSchema else {"type": "object", "properties": {}},
                },
            }
            for t in tools_result.tools
        ]

        # Persist the session and context managers so the connection stays open.
        _mcp_session = session
        _mcp_ctx_stack = (ctx, session_ctx)
        return _mcp_tools, session
    except Exception as e:
        print(f"[FuSe] MCP unavailable, proceeding without tools: {e}")
        return [], None


async def _get_mcp_session() -> tuple[list, ClientSession | None]:
    """Return the cached tool list and MCP session — no network call on hot path.

    _mcp_tools was populated once by _connect_mcp() and is reused for every
    request.  When _run_tool() detects a broken session it clears _mcp_session;
    the next call here will reconnect and refresh _mcp_tools as a side-effect.
    Serialised through _mcp_reconnect_lock so only one coroutine reconnects at a time.
    """
    if _mcp_session is not None:
        return _mcp_tools, _mcp_session
    async with _mcp_reconnect_lock:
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
        print(f"[fuse] MCP tool '{tool_name}' failed ({first_err}); reconnecting …")
        _mcp_session = None
        try:
            _, new_session = await _get_mcp_session()
            if new_session is None:
                raise RuntimeError("MCP unavailable after reconnect attempt")
            return await _call(new_session)
        except Exception as retry_err:
            raise RuntimeError(f"MCP tool '{tool_name}' failed after reconnect: {retry_err}") from retry_err


def _fuse_tool_display(name: str, args: dict) -> str:
    if name in ("execute_tcl", "_execute_tcl") and isinstance(args, dict) and "command" in args:
        return f"{name} (Tcl: {args['command']})"
    return name


async def _run_tool_with_permission(session_id: str, session: ClientSession, tool_name: str, tool_input: dict) -> str:
    """Ask the user for permission before executing an MCP tool call.

    Tools from the Visualizer MCP server are exempt from the prompt (scoped
    to the running Visualizer app, not arbitrary shell/file access) - see
    permission_bridge.EXEMPT_MCP_SERVERS.
    """
    if pb.is_exempt_tool(tool_name, server_name="questa-visualizer-service"):
        return await _run_tool(session, tool_name, tool_input)

    payload = {
        "kind": "tool",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "intention": _fuse_tool_display(tool_name, tool_input),
    }
    decision = await pb.request_permission(session_id, payload)
    if not pb.is_approved(decision):
        feedback = decision.get("feedback") or "User denied the request."
        return f"Permission denied: {feedback}"

    return await _run_tool(session, tool_name, tool_input)


async def _invoke_fuse_stream(model, prompt: str, session_id: str):
    history = _histories.setdefault(session_id, [SYSTEM_PROMPT])
    history.append(HumanMessage(content=prompt))

    cancel_event = asyncio.Event()
    _cancel_events[session_id] = cancel_event

    # Offload the entire streaming loop into a background task so that the
    # LangChain/httpx AnyIO cancel scopes are always entered and exited within
    # the same asyncio Task.  If we yield inside model.astream() directly,
    # Starlette's StreamingResponse task-group machinery resumes the generator
    # in a different context, causing a cancel-scope mismatch:
    #   RuntimeError: Attempted to exit a cancel scope that isn't the
    #                 current tasks's current cancel scope
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    # Lets _run_tool_with_permission push "permission_request" events into
    # this same stream so the front-end can prompt for approval mid-turn.
    pb.register_stream_queue(session_id, queue)

    async def _run() -> None:
        try:
            while True:
                if cancel_event.is_set():
                    print(f"[fuse] Stream interrupted for session '{session_id}'", flush=True)
                    await queue.put({"type": "interrupted", "content": ""})
                    break

                # Refresh each iteration so reconnects in _run_tool are picked up.
                tools, mcp_session = await _get_mcp_session()
                invoke_kwargs = {"tools": tools} if tools else {}
                gathered = None
                async for chunk in model.astream(history, **invoke_kwargs):
                    if cancel_event.is_set():
                        print(f"[fuse] Stream interrupted mid-response for session '{session_id}'", flush=True)
                        await queue.put({"type": "interrupted", "content": ""})
                        return
                    gathered = chunk if gathered is None else (gathered + chunk)
                    if chunk.content:
                        await queue.put({"type": "text", "content": chunk.content})

                if gathered is None:
                    await queue.put({"type": "error", "content": "FuSe AI returned no response. Please try again."})
                    break

                # Check for tool calls in the accumulated response
                tool_calls = getattr(gathered, "tool_calls", None)
                if not tool_calls:
                    history.append(gathered)
                    break

                # Announce tool calls to UI with TCL command if applicable
                for tc in tool_calls:
                    tool_display = tc["name"]
                    args = tc.get("args", {})
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except:
                            pass
                    if tc["name"] in ("execute_tcl", "_execute_tcl") and isinstance(args, dict) and "command" in args:
                        tcl_cmd = args["command"]
                        tool_display = f"{tc['name']} (Tcl: {tcl_cmd})"
                    await queue.put({"type": "tool_call", "content": tool_display})

                history.append(gathered)

                # Execute each tool call and collect results
                for tc in tool_calls:
                    try:
                        args = tc.get("args", {})
                        if isinstance(args, str):
                            args = json.loads(args)
                        result_text = await _run_tool_with_permission(session_id, mcp_session, tc["name"], args)
                    except Exception as e:
                        result_text = f"Error: {e}"
                    history.append(ToolMessage(content=result_text, tool_call_id=tc["id"]))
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
        pb.unregister_stream_queue(session_id, queue)
        _cancel_events.pop(session_id, None)
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass


async def _invoke_fuse(model, prompt: str, session_id: str) -> str:
    history = _histories.setdefault(session_id, [SYSTEM_PROMPT])
    history.append(HumanMessage(content=prompt))

    while True:
        # Refresh each iteration so reconnects in _run_tool are picked up.
        tools, mcp_session = await _get_mcp_session()
        invoke_kwargs = {"tools": tools} if tools else {}
        response = await model.ainvoke(history, **invoke_kwargs)
        tool_calls = getattr(response, "tool_calls", None)

        if not tool_calls:
            history.append(response)
            break

        history.append(response)

        for tc in tool_calls:
            try:
                args = tc.get("args", {})
                if isinstance(args, str):
                    args = json.loads(args)
                result_text = await _run_tool_with_permission(session_id, mcp_session, tc["name"], args)
            except Exception as e:
                result_text = f"Error: {e}"
            history.append(ToolMessage(content=result_text, tool_call_id=tc["id"]))

    return response.content


async def invoke_fuse_model_stream(model, prompt: str, session_id: str):
    async for event in _invoke_fuse_stream(model, prompt, session_id):
        yield event


async def invoke_fuse_model_websocket(websocket: WebSocket, model, prompt: str, session_id: str):
    result = await _invoke_fuse(model, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})


async def main():
    model = await create_fuse_agent()
    session_id = "cli-session"
    print("FuSe AI agent with MCP tools. Type 'exit' to quit.")
    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            break
        print("FuSe: ", end="", flush=True)
        async for event in invoke_fuse_model_stream(model, prompt, session_id):
            if event["type"] == "text":
                print(event["content"], end="", flush=True)
            elif event["type"] == "tool_call":
                print(f"\n[calling tool: {event['content']}]", flush=True)
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FuSe AI chat agent")
    parser.add_argument(
        "--create-pat",
        action="store_true",
        help="exchange FUSE_APP_KEY for a stored personal access token",
    )
    parser.add_argument(
        "--pat-lifetime-days",
        type=int,
        default=int(os.getenv("FUSE_PAT_LIFETIME_DAYS", "90")),
        help="PAT lifetime in days (1-180; default: 90)",
    )
    args = parser.parse_args()
    if args.create_pat:
        token_response = asyncio.run(create_personal_access_token(args.pat_lifetime_days))
        print(
            f"Stored Fuse PAT in {FUSE_PAT_FILE} "
            f"(expires in {token_response.get('expires_in', 'unknown')} seconds)."
        )
    else:
        asyncio.run(main())
