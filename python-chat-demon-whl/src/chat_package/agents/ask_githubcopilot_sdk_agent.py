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
from .agent_base import AgentSession, StreamingAgentBase
from ..tool_events import extract_tool_output, json_safe, tool_call_event, tool_result_event


def _resolve_model() -> str:
    return os.environ.get("COPILOT_SDK_MODEL") or os.environ.get(
        "COPILOT_CLI_MODEL", config.DEFAULT_GH_MODEL
    )


class PersistentCopilotSdkAgent(StreamingAgentBase):
    """Owns both the Copilot SDK client (CLI process) and its session.

    ``create_session`` returns a session whose ``close()`` is a canvas API, not
    process teardown. Backend cache cleanup looks for ``close()`` first, so this
    wrapper maps that to ``session.disconnect()`` + ``client.stop()``.
    """

    console_stream_logging = True

    def __init__(
        self,
        client: CopilotClient,
        copilot_session,
        *,
        gui_session_id: str = "default",
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        session = AgentSession(
            gui_session_id=gui_session_id,
            lm_type="github_copilot_sdk_agent",
            custom_agent=custom_agent,
        )
        super().__init__(session)
        self.client = client
        self.copilot_session = copilot_session
        self._mcp_status_unsubscribe = copilot_session.on(
            _make_mcp_status_handler(gui_session_id, self._write_init_log)
        )

    def on(self, handler):
        return self.copilot_session.on(handler)

    async def send(self, prompt: str):
        return await self.copilot_session.send(prompt)

    async def send_and_wait(self, prompt: str):
        return await self.copilot_session.send_and_wait(prompt)

    async def abort(self) -> None:
        await self.copilot_session.abort()

    async def cancel(self) -> None:
        try:
            await self.abort()
            self._write_init_log("Session aborted\n")
        except Exception as e:
            self._write_init_log(f"abort() failed: {e}\n")

    async def close(self) -> None:
        if not self.session.mark_closed():
            return
        with suppress(Exception):
            self._mcp_status_unsubscribe()
        with suppress(Exception):
            await self.copilot_session.disconnect()
        with suppress(Exception):
            await self.client.stop()

    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        self.__class__.cleanup_suspended_stream(self.gui_session_id)

        idle_event = asyncio.Event()
        error_holder: list[Exception | None] = [None]
        saw_delta = False
        saw_reasoning_delta = False
        _tool_call_ids: dict[str, str] = {}
        _tool_call_counter = 0
        session_id = self.gui_session_id

        def handler(event):
            nonlocal saw_delta, saw_reasoning_delta, _tool_call_counter
            if event.type == SessionEventType.ASSISTANT_MESSAGE_DELTA:
                if event.data.delta_content:
                    saw_delta = True
                    self.emit_text(event.data.delta_content)
            elif event.type == SessionEventType.ASSISTANT_MESSAGE:
                if (not saw_delta) and event.data.content:
                    self.emit_text(event.data.content)
            elif event.type == SessionEventType.ASSISTANT_REASONING_DELTA:
                if event.data.delta_content:
                    saw_reasoning_delta = True
                    self.emit_reasoning(event.data.delta_content)
            elif event.type == SessionEventType.ASSISTANT_REASONING:
                if (not saw_reasoning_delta) and event.data.content:
                    self.emit_reasoning(event.data.content)
            elif event.type == SessionEventType.TOOL_EXECUTION_START:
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
                self.emit_tool_call(
                    tool_call_id=tool_call_id,
                    name=str(tool_name),
                    title=tool_display,
                    arguments=arguments,
                )
            elif event.type == SessionEventType.TOOL_EXECUTION_PARTIAL_RESULT:
                self.emit_tool_result(
                    tool_call_id=str(event.data.tool_call_id),
                    output=event.data.partial_output,
                    status="running",
                )
            elif event.type == SessionEventType.TOOL_EXECUTION_PROGRESS:
                self.emit_tool_progress(
                    tool_call_id=str(event.data.tool_call_id),
                    content=str(event.data.progress_message),
                )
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
                self.emit_tool_result(
                    tool_call_id=tool_call_id,
                    output=output,
                    error=error,
                )
            elif event.type == SessionEventType.SESSION_ERROR:
                error_holder[0] = Exception(f"Session error: {event.data.message or str(event.data)}")
                idle_event.set()
            elif event.type == SessionEventType.SESSION_IDLE:
                idle_event.set()

        unsubscribe = self.on(handler)
        try:
            await self.send(prompt)
            await idle_event.wait()
            if error_holder[0] is not None:
                if not done.done():
                    done.set_exception(error_holder[0])
        finally:
            unsubscribe()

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


def resolve_gh_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
    answers: dict | None = None,
) -> bool:
    """Resolve a pending permission request (called from the /permission endpoint)."""
    return StreamingAgentBase.resolve_permission_for_session(
        session_id, request_id, action, feedback, answers=answers
    )


def reset_gh_permission_bypass(session_id: str) -> None:
    """Clear the "allow all" bypass for a session (e.g. on new/cleared chat)."""
    StreamingAgentBase.reset_permission_bypass(session_id)


def _make_permission_handler(session_id: str):
    async def _permission_handler(request, invocation):
        payload = _describe_permission_request(request)
        # Visualizer MCP tool calls (payload["kind"] == "mcp") are scoped to
        # the running Visualizer app, not arbitrary shell/file access, so
        # they're exempt from the interactive prompt - see
        # permission_bridge.EXEMPT_MCP_SERVERS.
        if payload.get("kind") == "mcp" and StreamingAgentBase.is_exempt_tool(
            payload.get("toolName", ""), server_name=payload.get("serverName")
        ):
            return PermissionDecisionApproveOnce()
        decision = await StreamingAgentBase.request_permission_for_session(
            session_id, payload
        )
        if StreamingAgentBase.is_permission_approved(decision):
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
        decision = await StreamingAgentBase.request_permission_for_session(
            session_id,
            {
                "kind": "ask_user_question",
                "tool_name": "ask_user",
                "questions": questions,
                "intention": "Copilot needs your input to continue",
            },
        )
        if not StreamingAgentBase.is_permission_approved(decision):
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
            decision = await StreamingAgentBase.request_permission_for_session(
                session_id,
                {
                    "kind": "mcp_elicitation",
                    "title": context.get("elicitationSource") or "Elicitation",
                    "intention": message,
                    "url": context.get("url"),
                },
            )
            if StreamingAgentBase.is_permission_approved(decision):
                return {"action": "accept", "content": {}}
            return {"action": "decline"}

        questions, field_by_question = converted
        decision = await StreamingAgentBase.request_permission_for_session(
            session_id,
            {
                "kind": "ask_user_question",
                "tool_name": "ask_user",
                "questions": questions,
                "intention": message,
            },
        )
        if not StreamingAgentBase.is_permission_approved(decision):
            return {"action": "decline"}
        content = uq.elicitation_content_from_answers(
            field_by_question, decision.get("answers"), schema
        )
        return {"action": "accept", "content": content}

    return _elicitation_handler


def register_gh_websocket(session_id: str, websocket: WebSocket) -> None:
    """Register the live websocket for a session so permission requests can be
    asked/answered in-band (legacy websocket transport)."""
    StreamingAgentBase.register_permission_websocket(session_id, websocket)


def unregister_gh_websocket(session_id: str) -> None:
    StreamingAgentBase.unregister_permission_websocket(session_id)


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


def _format_custom_agent_log(custom_agent: custom_agents.CustomAgentProfile | None) -> str:
    if custom_agent is not None:
        return f"custom agent: {custom_agent.slug} ({custom_agent.name}) from {custom_agent.source_path}\n"
    discovered = custom_agents.discover_custom_agents()
    if discovered:
        available = ", ".join(sorted(discovered))
        return f"no custom agent selected; available: {available}\n"
    return ""


def _format_mcp_status(session_id: str, name: str, status, error=None) -> str:
    status_name = getattr(status, "value", status)
    error_detail = f"; error={error}" if error else ""
    return f"session={session_id} MCP {name}: {status_name}{error_detail}\n"


def _make_mcp_status_handler(session_id: str, write_log):
    def handler(event):
        if event.type == SessionEventType.SESSION_MCP_SERVER_STATUS_CHANGED:
            write_log(_format_mcp_status(session_id, event.data.server_name, event.data.status, event.data.error))
        elif event.type == SessionEventType.SESSION_MCP_SERVERS_LOADED:
            for server in event.data.servers:
                write_log(_format_mcp_status(session_id, server.name, server.status, server.error))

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
    startup_log: list[str] = []
    if skills_dirs:
        startup_log.append(
            f"skills: {config.count_skill_packages()} packages from "
            f"{', '.join(str(path) for path in skills_dirs)}\n"
        )
    else:
        startup_log.append(f"skills directory not found: {config.get_skills_dir()}\n")
    startup_log.append(
        f"cwd={workspace} model={model}; MCP="
        f"{', '.join(str(path) for path in config.get_mcp_config_files())}\n"
    )
    startup_log.append(_format_custom_agent_log(selected_agent))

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
    startup_log.append(
        f"session configuration: {json.dumps(_session_config_for_log({
            'session_id': session_id,
            'mcp_config_files': [str(path) for path in config.get_mcp_config_files()],
            **session_options,
        }), indent=2)}\n"
    )

    client = CopilotClient()
    await client.start()
    session = await client.create_session(**session_options)
    agent = PersistentCopilotSdkAgent(
        client, session, gui_session_id=session_id, custom_agent=selected_agent,
    )
    for entry in startup_log:
        agent._write_init_log(entry)
    try:
        mcp_status = await session.rpc.mcp.list(timeout=10)
        for server in mcp_status.servers:
            agent._write_init_log(_format_mcp_status(session_id, server.name, server.status, server.error))
        if not mcp_status.servers:
            agent._write_init_log(f"session={session_id} MCP: no servers reported yet\n")
    except Exception as error:
        agent._write_init_log(f"session={session_id} MCP status unavailable: {error}\n")
    return agent

def _cleanup_suspended_stream(session_id: str) -> None:
    StreamingAgentBase.cleanup_suspended_stream(session_id)


async def _invoke_model_stream(agent: PersistentCopilotSdkAgent, prompt: str, session_id: str):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event

async def _invoke_model(agent, prompt: str, session_id: str):
    response = await agent.send_and_wait(prompt)
    if response is None:
        raise RuntimeError("No response received from Copilot session.")
    match response.data:
        case AssistantMessageData() as data:
            return data.content
        case _:
            raise RuntimeError("Unexpected response type from Copilot session.")

async def cancel_gh_stream(agent: PersistentCopilotSdkAgent) -> None:
    await agent.cancel()


#This function can be called with SSE only
async def invoke_gh_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token

async def invoke_gh_resume_stream(session_id: str):
    async for event in StreamingAgentBase.resume_stream(session_id):
        yield event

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


from .agent_factory import register_agent_type

async def create_agent(session_id: str) -> PersistentCopilotSdkAgent:
    return await create_gh_agent(session_id)


register_agent_type("github_copilot", create_agent)
register_agent_type("github_copilot_sdk_agent", create_agent)
