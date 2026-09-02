import asyncio
from contextlib import suppress
from fastapi import WebSocket

from pathlib import Path
import os

from copilot import CopilotClient, SessionEvent, SessionEventType
from copilot.session import PermissionDecisionApproveOnce
from copilot.generated.rpc import PermissionDecisionReject
from copilot.session_events import (
    AssistantMessageData,
)

import permission_bridge as pb
from config import DEFAULT_GH_MODEL, SKILLS_DIR, count_skill_packages, load_mcp_servers

mcpServers = load_mcp_servers(include_tools=True)


def _workspace_cwd() -> str:
    """Directory Copilot should treat as the project (Read/Bash default).

    Visualizer starts this backend with the design directory as process cwd.
    Override with ``COPILOT_SDK_CWD`` when that is not true.
    """
    explicit = os.environ.get("COPILOT_SDK_CWD", "").strip()
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"COPILOT_SDK_CWD={explicit!r} is not a directory")
        return str(path)
    return str(Path.cwd().resolve())


def _resolve_model() -> str:
    return os.environ.get("COPILOT_SDK_MODEL") or os.environ.get(
        "COPILOT_CLI_MODEL", DEFAULT_GH_MODEL
    )


class PersistentCopilotSdkAgent:
    """Owns both the Copilot SDK client (CLI process) and its session.

    ``create_session`` returns a session whose ``close()`` is a canvas API, not
    process teardown. Backend cache cleanup looks for ``close()`` first, so this
    wrapper maps that to ``session.disconnect()`` + ``client.stop()``.
    """

    def __init__(self, client: CopilotClient, session) -> None:
        self.client = client
        self.session = session
        self._closed = False

    @property
    def running(self) -> bool:
        return not self._closed

    def on(self, handler):
        return self.session.on(handler)

    async def send(self, prompt: str):
        return await self.session.send(prompt)

    async def send_and_wait(self, prompt: str):
        return await self.session.send_and_wait(prompt)

    async def abort(self) -> None:
        await self.session.abort()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with suppress(Exception):
            await self.session.disconnect()
        with suppress(Exception):
            await self.client.stop()

# ============================================================================
# Interactive permission handling
# ============================================================================
#
# By default the SDK requires a decision for every tool invocation that can
# affect the user's machine (shell commands, file writes, etc). Instead of
# silently approving everything (PermissionHandler.approve_all), we surface
# each request to the connected front-end (via permission_bridge) and block
# the agent until the user responds. The user can approve/deny a single
# request, or opt to bypass all further prompts for the rest of the session
# ("Allow all").


def _describe_permission_request(request) -> dict:
    """Serialize an SDK PermissionRequest* variant into a JSON-safe dict for the UI."""
    try:
        details = request.to_dict()
    except Exception:
        details = {"kind": getattr(request, "kind", "unknown")}
    return details


def resolve_gh_permission(session_id: str, request_id: str, action: str, feedback: str | None = None) -> bool:
    """Resolve a pending permission request (called from the /permission endpoint)."""
    return pb.resolve_permission(session_id, request_id, action, feedback)


def reset_gh_permission_bypass(session_id: str) -> None:
    """Clear the "allow all" bypass for a session (e.g. on new/cleared chat)."""
    pb.reset_bypass(session_id)


def _make_permission_handler(session_id: str):
    async def _permission_handler(request, invocation):
        payload = _describe_permission_request(request)
        # Visualizer MCP tool calls (payload["kind"] == "mcp") are scoped to
        # the running Visualizer app, not arbitrary shell/file access, so
        # they're exempt from the interactive prompt - see
        # permission_bridge.EXEMPT_MCP_SERVERS.
        if payload.get("kind") == "mcp" and pb.is_exempt_tool(
            payload.get("toolName", ""), server_name=payload.get("serverName")
        ):
            return PermissionDecisionApproveOnce()
        decision = await pb.request_permission(session_id, payload)
        if pb.is_approved(decision):
            return PermissionDecisionApproveOnce()
        return PermissionDecisionReject(feedback=decision.get("feedback") or "User denied the request.")

    return _permission_handler


def register_gh_websocket(session_id: str, websocket: WebSocket) -> None:
    """Register the live websocket for a session so permission requests can be
    asked/answered in-band (legacy websocket transport)."""
    pb.register_websocket(session_id, websocket)


def unregister_gh_websocket(session_id: str) -> None:
    pb.unregister_websocket(session_id)


async def create_gh_agent(session_id: str = "default") -> PersistentCopilotSdkAgent:
    workspace = _workspace_cwd()
    model = _resolve_model()
    if SKILLS_DIR.is_dir():
        print(
            f"[copilot-sdk] skills: {count_skill_packages()} packages from {SKILLS_DIR}",
            flush=True,
        )
    else:
        print(f"[copilot-sdk] WARNING: skills directory not found: {SKILLS_DIR}", flush=True)
    print(f"[copilot-sdk] cwd={workspace} model={model}", flush=True)

    client = CopilotClient()
    await client.start()
    session = await client.create_session(
        on_permission_request=_make_permission_handler(session_id),
        model=model,
        streaming=True,
        working_directory=workspace,
        mcp_servers=mcpServers,
        skill_directories=[str(SKILLS_DIR)] if SKILLS_DIR.is_dir() else None,
    )
    return PersistentCopilotSdkAgent(client, session)

async def _invoke_model_stream(agent, prompt: str, session_id: str):
    token_queue = asyncio.Queue()
    idle_event = asyncio.Event()
    error_event = None
    saw_delta = False
    saw_reasoning_delta = False

    # Tracks whether we have already printed the "[Assistant]: " prefix for the
    # current assistant turn so that streaming text tokens run on one line.
    in_assistant_turn = False
    # Tracks whether we are mid-reasoning-stream so deltas continue on the same line.
    in_reasoning_turn = False

    print(f"\n\033[33m[User]:\033[0m {prompt}", flush=True)

    def handler(event):
        nonlocal error_event, saw_delta, saw_reasoning_delta, in_assistant_turn, in_reasoning_turn
        if event.type == SessionEventType.ASSISTANT_MESSAGE_DELTA:
            if event.data.delta_content:
                saw_delta = True
                if in_reasoning_turn:
                    print(flush=True)
                    in_reasoning_turn = False
                if not in_assistant_turn:
                    print("\033[33m[Assistant]:\033[0m ", end="", flush=True)
                    in_assistant_turn = True
                print(event.data.delta_content, end="", flush=True)
                token_queue.put_nowait({"type": "text", "content": event.data.delta_content})
        elif event.type == SessionEventType.ASSISTANT_MESSAGE:
            # Fallback for providers/sessions that don't emit delta events.
            if (not saw_delta) and event.data.content:
                if in_reasoning_turn:
                    print(flush=True)
                    in_reasoning_turn = False
                if not in_assistant_turn:
                    print("\033[33m[Assistant]:\033[0m ", end="", flush=True)
                    in_assistant_turn = True
                print(event.data.content, end="", flush=True)
                token_queue.put_nowait({"type": "text", "content": event.data.content})
        elif event.type == SessionEventType.ASSISTANT_REASONING_DELTA:
            if event.data.delta_content:
                saw_reasoning_delta = True
                if in_assistant_turn:
                    print()
                    in_assistant_turn = False
                if not in_reasoning_turn:
                    print("\033[33m[Reasoning]:\033[0m ", end="", flush=True)
                    in_reasoning_turn = True
                print(event.data.delta_content, end="", flush=True)
                token_queue.put_nowait({"type": "reasoning", "content": event.data.delta_content})
        elif event.type == SessionEventType.ASSISTANT_REASONING:
            # Fallback for providers/sessions that don't emit reasoning deltas.
            if (not saw_reasoning_delta) and event.data.content:
                if in_assistant_turn:
                    print()
                    in_assistant_turn = False
                print(f"\033[33m[Reasoning]:\033[0m {event.data.content}", flush=True)
                token_queue.put_nowait({"type": "reasoning", "content": event.data.content})
        elif event.type == SessionEventType.TOOL_EXECUTION_START:
            if in_assistant_turn:
                print()
                in_assistant_turn = False
            if in_reasoning_turn:
                print(flush=True)
                in_reasoning_turn = False
            # If this is execute_tcl, also display the command
            tool_display = event.data.tool_name
            # Check if this is _execute_tcl and extract the command from arguments
            mcp_tool_name = getattr(event.data, "mcp_tool_name", "")
            arguments = getattr(event.data, "arguments", {}) or {}
            if mcp_tool_name in ("execute_tcl", "_execute_tcl") and isinstance(arguments, dict) and "command" in arguments:
                tcl_cmd = arguments["command"]
                tool_display = f"{event.data.tool_name} (Tcl: {tcl_cmd})"
            print(f"\033[33m[Tool call]:\033[0m {tool_display}", flush=True)
            token_queue.put_nowait({"type": "tool_call", "content": tool_display})
        elif event.type == SessionEventType.SESSION_ERROR:
            error_event = Exception(f"Session error: {event.data.message or str(event.data)}")
            idle_event.set()
        elif event.type == SessionEventType.SESSION_IDLE:
            if in_assistant_turn or in_reasoning_turn:
                print(flush=True)
            idle_event.set()

    unsubscribe = agent.on(handler)
    # Registering the queue lets the session's permission handler (see
    # _make_permission_handler) push "permission_request" events into this
    # stream so the front-end can prompt the user for approval.
    pb.register_stream_queue(session_id, token_queue)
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
        pb.unregister_stream_queue(session_id, token_queue)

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

    try:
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
            print()
    finally:
        await agent.close()

if __name__ == "__main__":
    asyncio.run(main())
    print("Agent invoked successfully.")
