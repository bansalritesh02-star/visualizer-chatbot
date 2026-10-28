import asyncio
import json
from contextlib import suppress
from fastapi import WebSocket

import os

from copilot import CopilotClient, SessionEvent, SessionEventType
from copilot.session import PermissionDecisionApproveOnce
from copilot.generated.rpc import PermissionDecisionReject
from copilot.session_events import (
    AssistantMessageData,
)

from .. import permission_bridge as pb
from .. import config
from .. import custom_agents
from .. import user_question_prompts as uq
from ..tool_events import extract_tool_output, json_safe, tool_call_event, tool_result_event


def _resolve_model() -> str:
    return os.environ.get("COPILOT_SDK_MODEL") or os.environ.get(
        "COPILOT_CLI_MODEL", config.DEFAULT_GH_MODEL
    )


class PersistentCopilotSdkAgent:
    """Owns both the Copilot SDK client (CLI process) and its session.

    ``create_session`` returns a session whose ``close()`` is a canvas API, not
    process teardown. Backend cache cleanup looks for ``close()`` first, so this
    wrapper maps that to ``session.disconnect()`` + ``client.stop()``.
    """

    def __init__(
        self,
        client: CopilotClient,
        session,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
        session_id: str = "default",
    ) -> None:
        self.client = client
        self.session = session
        self.custom_agent = custom_agent
        self._closed = False
        self._mcp_status_unsubscribe = session.on(_make_mcp_status_handler(session_id))

    @property
    def running(self) -> bool:
        return not self._closed

    def on(self, handler):
        return self.session.on(handler)

    async def send(self, prompt: str):
        # Custom-agent instructions live on the registered session agent
        # (``custom_agents`` + ``agent=``), so user prompts are sent as-is.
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
            self._mcp_status_unsubscribe()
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


_suspended_streams: dict[str, dict] = {}


def _describe_permission_request(request) -> dict:
    """Serialize an SDK PermissionRequest* variant into a JSON-safe dict for the UI."""
    try:
        details = request.to_dict()
    except Exception:
        details = {"kind": getattr(request, "kind", "unknown")}
    return details


def resolve_gh_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
    answers: dict | None = None,
) -> bool:
    """Resolve a pending permission request (called from the /permission endpoint)."""
    return pb.resolve_permission(
        session_id, request_id, action, feedback, answers=answers
    )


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


def _make_user_input_handler(session_id: str):
    """Surface Copilot ``ask_user`` as the shared MCQ prompt (not Deny/Allow)."""

    async def _user_input_handler(request, _invocation):
        question = str(request.get("question") or "Please choose an option")
        choices = request.get("choices") or []
        if not isinstance(choices, list):
            choices = []
        choice_labels = [str(c) for c in choices]
        questions = uq.questions_from_choices(question, choice_labels)
        decision = await pb.request_permission(
            session_id,
            {
                "kind": "ask_user_question",
                "tool_name": "ask_user",
                "questions": questions,
                "intention": "Copilot needs your input to continue",
            },
        )
        if not pb.is_approved(decision):
            return {"answer": "", "wasFreeform": False}
        answer = uq.first_answer_text(decision.get("answers"), questions[0]["question"])
        return {
            "answer": answer,
            "wasFreeform": bool(answer) and answer not in set(choice_labels),
        }

    return _user_input_handler


def _make_elicitation_handler(session_id: str):
    """Answer Copilot/MCP elicitation forms via the shared MCQ UI when possible."""

    async def _elicitation_handler(context):
        message = str(context.get("message") or "Additional input required")
        schema = context.get("requestedSchema")
        if not isinstance(schema, dict):
            schema = {}
        converted = uq.questions_from_elicitation_schema(message, schema)
        if converted is None:
            decision = await pb.request_permission(
                session_id,
                {
                    "kind": "mcp_elicitation",
                    "title": context.get("elicitationSource") or "Elicitation",
                    "intention": message,
                    "url": context.get("url"),
                },
            )
            if pb.is_approved(decision):
                return {"action": "accept", "content": {}}
            return {"action": "decline"}

        questions, field_by_question = converted
        decision = await pb.request_permission(
            session_id,
            {
                "kind": "ask_user_question",
                "tool_name": "ask_user",
                "questions": questions,
                "intention": message,
            },
        )
        if not pb.is_approved(decision):
            return {"action": "decline"}
        content = uq.elicitation_content_from_answers(
            field_by_question, decision.get("answers"), schema
        )
        return {"action": "accept", "content": content}

    return _elicitation_handler


def register_gh_websocket(session_id: str, websocket: WebSocket) -> None:
    """Register the live websocket for a session so permission requests can be
    asked/answered in-band (legacy websocket transport)."""
    pb.register_websocket(session_id, websocket)


def unregister_gh_websocket(session_id: str) -> None:
    pb.unregister_websocket(session_id)


def _custom_agent_config(
    custom_agent: custom_agents.CustomAgentProfile,
) -> dict:
    """Build the SDK ``CustomAgentConfig`` for a workspace agent profile."""
    config_entry: dict = {
        "name": custom_agent.slug,
        # The runtime requires a non-empty prompt; fall back to the description
        # when a profile carries only front matter.
        "prompt": custom_agent.instructions or custom_agent.description,
        "display_name": custom_agent.name,
        "description": custom_agent.description,
        "infer": not custom_agent.disable_model_invocation,
    }
    # ``None`` means all tools, so only forward an explicit allowlist (``[]``
    # still reaches the runtime and locks the agent down).
    if custom_agent.tools is not None:
        config_entry["tools"] = list(custom_agent.tools)
    if custom_agent.model:
        config_entry["model"] = custom_agent.model
    return config_entry


def _session_kwargs_for_custom_agent(
    custom_agent: custom_agents.CustomAgentProfile | None,
) -> dict:
    """Map a workspace custom-agent profile onto Copilot SDK session options.

    The SDK does not read ``.github/agents``, so selecting the agent by name
    alone fails with "Custom agent not found". Register the parsed profile on
    the session and then select it.
    """
    if custom_agent is None:
        return {}
    return {
        "custom_agents": [_custom_agent_config(custom_agent)],
        "agent": custom_agent.slug,
    }


def _log_custom_agent(custom_agent: custom_agents.CustomAgentProfile | None) -> None:
    if custom_agent is not None:
        print(
            f"[copilot-sdk] custom agent: {custom_agent.slug} "
            f"({custom_agent.name}) from {custom_agent.source_path}",
            flush=True,
        )
        return
    discovered = custom_agents.discover_custom_agents()
    if discovered:
        available = ", ".join(sorted(discovered))
        print(
            f"[copilot-sdk] no custom agent selected; available: {available}",
            flush=True,
        )


def _log_mcp_status(session_id: str, name: str, status, error=None) -> None:
    status_name = getattr(status, "value", status)
    error_detail = f"; error={error}" if error else ""
    print(
        f"[copilot-sdk] session={session_id} MCP {name}: {status_name}{error_detail}",
        flush=True,
    )


def _make_mcp_status_handler(session_id: str):
    def handler(event):
        if event.type == SessionEventType.SESSION_MCP_SERVER_STATUS_CHANGED:
            _log_mcp_status(session_id, event.data.server_name, event.data.status, event.data.error)
        elif event.type == SessionEventType.SESSION_MCP_SERVERS_LOADED:
            for server in event.data.servers:
                _log_mcp_status(session_id, server.name, server.status, server.error)

    return handler


def _session_config_for_log(value, key: str = ""):
    if key in {"env", "headers"} and isinstance(value, dict):
        return {name: "<redacted>" for name in value}
    if any(part in key.lower() for part in ("token", "secret", "password", "api_key", "authorization")):
        return "<redacted>"
    if key == "prompt" and isinstance(value, str):
        return f"<{len(value)} characters>"
    if callable(value):
        return getattr(value, "__name__", "<callback>")
    if isinstance(value, dict):
        return {name: _session_config_for_log(item, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [_session_config_for_log(item) for item in value]
    return json_safe(value)


async def create_gh_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCopilotSdkAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_custom_agent()
    )
    workspace = config.get_workspace_cwd()
    model = selected_agent.model if selected_agent and selected_agent.model else _resolve_model()
    mcp_servers = custom_agents.merge_agent_mcp_servers(
        config.load_mcp_servers(include_tools=True), selected_agent
    )
    skills_dirs = [path for path in config.get_skills_dirs() if path.is_dir()]
    if skills_dirs:
        print(
            f"[copilot-sdk] skills: {config.count_skill_packages()} packages from "
            f"{', '.join(str(path) for path in skills_dirs)}",
            flush=True,
        )
    else:
        print(
            f"[copilot-sdk] WARNING: skills directory not found: {config.get_skills_dir()}",
            flush=True,
        )
    print(
        f"[copilot-sdk] cwd={workspace} model={model}; "
        f"MCP={', '.join(str(path) for path in config.get_mcp_config_files())}",
        flush=True,
    )
    _log_custom_agent(selected_agent)

    session_options = {
        "on_permission_request": _make_permission_handler(session_id),
        "on_user_input_request": _make_user_input_handler(session_id),
        "on_elicitation_request": _make_elicitation_handler(session_id),
        "ask_user_variant": "legacy",
        "model": model,
        "streaming": True,
        "working_directory": workspace,
        "mcp_servers": mcp_servers,
        "skill_directories": [str(path) for path in skills_dirs] or None,
        **_session_kwargs_for_custom_agent(selected_agent),
    }
    print(
        "[copilot-sdk] session configuration: "
        + json.dumps(
            _session_config_for_log({
                "session_id": session_id,
                "mcp_config_files": [str(path) for path in config.get_mcp_config_files()],
                **session_options,
            }),
            indent=2,
        ),
        flush=True,
    )

    client = CopilotClient()
    await client.start()
    session = await client.create_session(**session_options)
    agent = PersistentCopilotSdkAgent(
        client, session, custom_agent=selected_agent, session_id=session_id,
    )
    try:
        mcp_status = await session.rpc.mcp.list(timeout=10)
        for server in mcp_status.servers:
            _log_mcp_status(session_id, server.name, server.status, server.error)
        if not mcp_status.servers:
            print(f"[copilot-sdk] session={session_id} MCP: no servers reported yet", flush=True)
    except Exception as error:
        print(
            f"[copilot-sdk] session={session_id} WARNING: MCP status unavailable: {error}",
            flush=True,
        )
    return agent

def _cleanup_suspended_stream(session_id: str) -> None:
    """Clean up any stale suspended stream state for a session."""
    state = _suspended_streams.pop(session_id, None)
    if state is None:
        return
    unsub = state.get("unsubscribe")
    if callable(unsub):
        unsub()
    queue = state.get("token_queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)


async def _invoke_model_stream(agent, prompt: str, session_id: str):
    _cleanup_suspended_stream(session_id)

    token_queue = asyncio.Queue()
    idle_event = asyncio.Event()
    error_event = None
    saw_delta = False
    saw_reasoning_delta = False
    suspended = False

    in_assistant_turn = False
    in_reasoning_turn = False
    _tool_call_ids: dict[str, str] = {}
    _tool_call_counter = 0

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
            nonlocal _tool_call_counter
            _tool_call_counter += 1
            tool_name = getattr(event.data, "mcp_tool_name", "") or getattr(event.data, "tool_name", "unknown")
            arguments = getattr(event.data, "arguments", {}) or {}
            turn_id = getattr(event.data, "turn_id", None)
            tool_call_id = str(
                getattr(event.data, "tool_call_id", "")
                or f"tool_{session_id}_{_tool_call_counter}"
            )
            if turn_id is not None:
                _tool_call_ids[turn_id] = tool_call_id
            tool_display = tool_name
            if tool_name in ("execute_tcl", "_execute_tcl") and isinstance(arguments, dict) and "command" in arguments:
                tool_display = f"{tool_name} (Tcl: {arguments['command']})"
            print(f"\033[33m[Tool call]:\033[0m {tool_display}", flush=True)
            token_queue.put_nowait(
                tool_call_event(
                    tool_call_id=tool_call_id,
                    name=str(tool_name),
                    title=tool_display,
                    arguments=arguments,
                )
            )
        elif event.type == SessionEventType.TOOL_EXECUTION_PARTIAL_RESULT:
            token_queue.put_nowait(
                tool_result_event(
                    tool_call_id=str(event.data.tool_call_id),
                    output=event.data.partial_output,
                    status="running",
                )
            )
        elif event.type == SessionEventType.TOOL_EXECUTION_PROGRESS:
            token_queue.put_nowait({
                "type": "tool_progress",
                "tool_call_id": str(event.data.tool_call_id),
                "content": str(event.data.progress_message),
            })
        elif event.type == SessionEventType.TOOL_EXECUTION_COMPLETE:
            turn_id = getattr(event.data, "turn_id", None)
            tool_call_id = str(
                getattr(event.data, "tool_call_id", "")
                or (_tool_call_ids.pop(turn_id, None) if turn_id else "")
            )
            result = getattr(event.data, "result", None)
            output = extract_tool_output(
                getattr(result, "detailed_content", None) if result is not None else None,
                getattr(result, "contents", None) if result is not None else None,
                getattr(result, "content", None) if result is not None else None,
                getattr(result, "structured_content", None) if result is not None else None,
                getattr(result, "mcp_meta", None) if result is not None else None,
                result,
            )
            raw_error = getattr(event.data, "error", None)
            error = (
                getattr(raw_error, "message", None) or json_safe(raw_error)
                if raw_error is not None
                else None
            )
            if error:
                print(f"\033[31m[Tool error]:\033[0m {error}", flush=True)
            else:
                print(f"\033[33m[Tool result]:\033[0m (received)", flush=True)
            token_queue.put_nowait(
                tool_result_event(
                    tool_call_id=tool_call_id,
                    output=output,
                    error=error,
                )
            )
        elif event.type == SessionEventType.SESSION_ERROR:
            error_event = Exception(f"Session error: {event.data.message or str(event.data)}")
            idle_event.set()
        elif event.type == SessionEventType.SESSION_IDLE:
            if in_assistant_turn or in_reasoning_turn:
                print(flush=True)
            idle_event.set()

    unsubscribe = agent.on(handler)
    pb.register_stream_queue(session_id, token_queue)
    try:
        await agent.send(prompt)
        while True:
            while not token_queue.empty():
                item = token_queue.get_nowait()
                if item.get("type") == "_stream_end":
                    suspended = True
                    _suspended_streams[session_id] = {
                        "token_queue": token_queue,
                        "idle_event": idle_event,
                        "error_event": error_event,
                        "unsubscribe": unsubscribe,
                    }
                    print(f"[copilot] Stream suspended for permission approval (session {session_id})", flush=True)
                    return
                yield item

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
                item = next_token.result()
                if item.get("type") == "_stream_end":
                    suspended = True
                    _suspended_streams[session_id] = {
                        "token_queue": token_queue,
                        "idle_event": idle_event,
                        "error_event": error_event,
                        "unsubscribe": unsubscribe,
                    }
                    print(f"[copilot] Stream suspended for permission approval (session {session_id})", flush=True)
                    return
                yield item

        if error_event is not None:
            raise error_event
    finally:
        if not suspended:
            unsubscribe()
            pb.unregister_stream_queue(session_id, token_queue)


async def _resume_model_stream(session_id: str):
    """Resume yielding events after a permission decision for the given session."""
    state = _suspended_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")

    token_queue: asyncio.Queue = state["token_queue"]
    idle_event: asyncio.Event = state["idle_event"]
    error_event = state["error_event"]
    unsubscribe = state["unsubscribe"]

    try:
        while True:
            while not token_queue.empty():
                item = token_queue.get_nowait()
                if item.get("type") == "_stream_end":
                    continue
                yield item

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
                item = next_token.result()
                if item.get("type") == "_stream_end":
                    continue
                yield item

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

async def invoke_gh_resume_stream(session_id: str):
    async for token in _resume_model_stream(session_id):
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


async def main_stream():
    """Streaming CLI variant of ``main()``.

    Uses ``invoke_gh_model_stream`` instead of ``_invoke_model``, so tokens
    (assistant text, reasoning, tool calls/results) print as they arrive
    rather than only after the full response is ready.
    """
    agent = await create_gh_agent()
    session_id = "cli-session-stream"
    print("Chat started (streaming). Type 'exit' or 'quit' to stop.")

    try:
        while True:
            prompt = input("You: ").strip()
            if not prompt:
                continue
            if prompt.lower() in {"exit", "quit"}:
                print("Bye")
                break

            # The handler inside invoke_gh_model_stream already prints each
            # token as it arrives; just drain the generator to drive it.
            async for _ in invoke_gh_model_stream(agent, prompt, session_id):
                pass
            print()
    finally:
        await agent.close()

if __name__ == "__main__":
    import sys

    if "--stream" in sys.argv:
        asyncio.run(main_stream())
    else:
        asyncio.run(main())
    print("Agent invoked successfully.")
