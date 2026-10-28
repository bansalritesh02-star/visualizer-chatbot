"""Codex Python SDK route with a persistent multi-turn thread.

Mirrors the Copilot / Claude SDK agents: one long-lived ``AsyncCodex`` +
``AsyncThread`` per GUI session, streamed turn notifications, and interactive
approvals via ``permission_bridge``.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import WebSocket
from openai_codex import AsyncCodex, CodexConfig
from openai_codex.api import AsyncThread, AsyncTurnHandle
from openai_codex.generated.v2_all import (
    AgentMessageDeltaNotification,
    AgentMessageThreadItem,
    ApprovalsReviewer,
    AskForApproval,
    AskForApprovalValue,
    CommandExecutionOutputDeltaNotification,
    CommandExecutionThreadItem,
    DynamicToolCallThreadItem,
    ErrorNotification,
    FileChangeThreadItem,
    ItemCompletedNotification,
    ItemStartedNotification,
    ListMcpServerStatusResponse,
    McpToolCallThreadItem,
    ReasoningSummaryTextDeltaNotification,
    ReasoningTextDeltaNotification,
    ReasoningThreadItem,
    SandboxMode,
    SkillsExtraRootsSetResponse,
    SkillsListResponse,
    ThreadStartParams,
    TurnCompletedNotification,
    WebSearchThreadItem,
)
from openai_codex.models import Notification, UnknownNotification

from .. import config
from .. import custom_agents
from .. import permission_bridge as pb
from .. import user_question_prompts as uq
from .ask_codex_cli_persistent import SYSTEM_PROMPT, _mcp_servers_for_codex
from ..tool_events import extract_tool_output, parse_json_arguments, tool_call_event, tool_result_event

_PROMPT_TIMEOUT_SECONDS = 1800.0
_APPROVAL_TIMEOUT_SECONDS = 600.0

# session_id -> {"agent", "queue", "turn_task", "done"} while a permission
# decision is pending. Resumed via invoke_codex_sdk_resume_stream.
_suspended_codex_sdk_streams: dict[str, dict[str, Any]] = {}


def _resolve_model(
    custom_agent: custom_agents.CustomAgentProfile | None,
) -> str | None:
    if custom_agent is not None and custom_agent.model:
        return custom_agent.model
    return (
        os.environ.get("CODEX_SDK_MODEL", "").strip()
        or os.environ.get("CODEX_CLI_MODEL", "").strip()
        or None
    )


def _resolve_sandbox() -> SandboxMode:
    raw = os.environ.get("CODEX_SDK_SANDBOX", "").strip() or os.environ.get(
        "CODEX_CLI_SANDBOX", "workspace-write"
    ).strip()
    mapping = {
        "read-only": SandboxMode.read_only,
        "workspace-write": SandboxMode.workspace_write,
        "danger-full-access": SandboxMode.danger_full_access,
        "full-access": SandboxMode.danger_full_access,
    }
    if raw not in mapping:
        raise ValueError(
            f"CODEX_SDK_SANDBOX/CODEX_CLI_SANDBOX={raw!r} is invalid; "
            f"expected one of {sorted(mapping)}"
        )
    return mapping[raw]


def _resolve_codex_bin() -> str | None:
    for key in ("CODEX_SDK_PATH", "CODEX_CLI_PATH"):
        explicit = os.environ.get(key, "").strip()
        if explicit:
            return explicit
    return None


def _unwrap_item(item: Any) -> Any:
    root = getattr(item, "root", None)
    return root if root is not None else item


def _item_as_dict(item: Any) -> dict[str, Any]:
    item = _unwrap_item(item)
    if hasattr(item, "model_dump"):
        data = item.model_dump(mode="python", by_alias=False)
        return data if isinstance(data, dict) else {"value": data}
    if isinstance(item, dict):
        return item
    return {"type": type(item).__name__}


def _approval_decision(action: str) -> str:
    if action == "approve_all":
        return "acceptForSession"
    if action in {"approve_once", "approve"}:
        return "accept"
    return "decline"


def _cleanup_suspended_codex_sdk_stream(session_id: str) -> None:
    state = _suspended_codex_sdk_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)
    agent: PersistentCodexSdkAgent | None = state.get("agent")
    if agent is not None and agent._prompt_lock.locked():
        agent._prompt_lock.release()


class PersistentCodexSdkAgent:
    """Owns an ``AsyncCodex`` client and one conversation thread."""

    def __init__(
        self,
        codex: AsyncCodex,
        thread: AsyncThread,
        *,
        gui_session_id: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        self.codex = codex
        self.thread = thread
        self.gui_session_id = gui_session_id
        self.custom_agent = custom_agent
        self._closed = False
        self._prompt_lock = asyncio.Lock()
        self._active_turn: AsyncTurnHandle | None = None
        self._custom_agent_turn_count = 0
        self._event_queue: asyncio.Queue[dict[str, Any] | None] | None = None
        self._turn_done: asyncio.Future[dict[str, Any]] | None = None
        self._tool_items: dict[str, dict[str, Any]] = {}
        # Codex can emit multiple agentMessage items per turn (commentary /
        # partial_answer / final_answer). Track which one we stream so the UI
        # does not concatenate duplicate drafts.
        self._active_agent_message_id: str | None = None
        self._agent_message_delta_ids: set[str] = set()
        self._agent_message_phases: dict[str, str | None] = {}

    @property
    def running(self) -> bool:
        return not self._closed

    def _prepare_prompt(self, prompt: str) -> str:
        if self.custom_agent is None:
            return prompt
        self._custom_agent_turn_count += 1
        return custom_agents.apply_prompt_context(
            self.custom_agent,
            prompt,
            turn_index=self._custom_agent_turn_count,
        )

    def _reset_agent_message_stream_state(self) -> None:
        self._active_agent_message_id = None
        self._agent_message_delta_ids.clear()
        self._agent_message_phases.clear()

    def _normalize_message_phase(self, phase: Any) -> str | None:
        if phase is None:
            return None
        value = getattr(phase, "value", None)
        if value is not None:
            return str(value)
        text = str(phase).strip()
        return text or None

    def _remember_agent_message_phase(
        self, item_id: str, phase: Any = None
    ) -> str | None:
        if not item_id:
            return None
        if phase is not None:
            self._agent_message_phases[item_id] = self._normalize_message_phase(
                phase
            )
        return self._agent_message_phases.get(item_id)

    def _should_stream_agent_message(
        self, item_id: str, phase: Any = None
    ) -> bool:
        """Return True for the single agentMessage we should show this turn."""
        if not item_id:
            return False
        normalized = self._remember_agent_message_phase(item_id, phase)
        if normalized in {"commentary", "partial_answer"}:
            return False
        if self._active_agent_message_id is None:
            self._active_agent_message_id = item_id
            return True
        return self._active_agent_message_id == item_id

    def _queue_event(self, event: dict[str, Any]) -> None:
        queue = self._event_queue
        if queue is not None:
            queue.put_nowait(event)

    def _emit_tool_from_item(self, item: Any, *, status: str) -> None:
        data = _item_as_dict(item)
        item_type = str(data.get("type") or "")
        item_id = str(data.get("id") or "")
        if item_type == "commandExecution":
            command = data.get("command")
            if isinstance(command, list):
                title = " ".join(str(part) for part in command)
            else:
                title = str(command or "command")
            name = "commandExecution"
            arguments: Any = {
                "command": command,
                "cwd": data.get("cwd"),
                "commandActions": data.get("command_actions") or data.get("commandActions"),
            }
        elif item_type == "fileChange":
            name = "fileChange"
            changes = data.get("changes") or []
            paths = [
                str(change.get("path"))
                for change in changes
                if isinstance(change, dict) and change.get("path")
            ]
            title = f"fileChange ({', '.join(paths)})" if paths else "fileChange"
            arguments = {"changes": changes}
        elif item_type == "mcpToolCall":
            server = str(data.get("server") or "")
            tool = str(data.get("tool") or "tool")
            name = f"{server}/{tool}" if server else tool
            title = name
            arguments = parse_json_arguments(data.get("arguments"))
        elif item_type == "dynamicToolCall":
            name = str(data.get("tool") or "tool")
            title = name
            arguments = parse_json_arguments(data.get("arguments"))
        elif item_type == "webSearch":
            name = "webSearch"
            title = f"webSearch ({data.get('query') or ''})".strip()
            arguments = {"query": data.get("query"), "action": data.get("action")}
        else:
            return
        if item_id:
            self._tool_items[item_id] = data
        self._queue_event(
            tool_call_event(
                tool_call_id=item_id,
                name=name,
                title=title,
                arguments=arguments,
                status=status,
            )
        )

    def _emit_tool_result_from_item(self, item: Any) -> None:
        data = _item_as_dict(item)
        item_type = str(data.get("type") or "")
        item_id = str(data.get("id") or "")
        provider_status = str(data.get("status") or "").lower()
        status = (
            "error"
            if provider_status in {"failed", "error", "declined"}
            else "completed"
            if provider_status in {"completed", "success"}
            else "running"
        )
        if item_type == "commandExecution":
            output = data.get("aggregated_output") or data.get("aggregatedOutput")
            if output is None:
                output = {
                    "exitCode": data.get("exit_code") or data.get("exitCode"),
                    "durationMs": data.get("duration_ms") or data.get("durationMs"),
                }
        elif item_type == "fileChange":
            output = {"changes": data.get("changes"), "status": data.get("status")}
        elif item_type == "mcpToolCall":
            output = extract_tool_output(data.get("result"), data.get("error"))
            if data.get("error"):
                status = "error"
        elif item_type == "dynamicToolCall":
            output = extract_tool_output(
                data.get("content_items") or data.get("contentItems"),
                data.get("success"),
            )
            if data.get("success") is False:
                status = "error"
        elif item_type == "webSearch":
            output = {"query": data.get("query"), "action": data.get("action")}
        else:
            return
        self._queue_event(
            tool_result_event(
                tool_call_id=item_id,
                output=output,
                error=output if status == "error" else None,
                status=status,
            )
        )
        if status in {"completed", "error"} and item_id:
            self._tool_items.pop(item_id, None)

    def _handle_notification(self, event: Notification) -> None:
        payload = event.payload
        method = event.method

        if isinstance(payload, AgentMessageDeltaNotification):
            item_id = str(getattr(payload, "item_id", "") or "")
            if not self._should_stream_agent_message(item_id):
                return
            delta = payload.delta
            if delta:
                self._agent_message_delta_ids.add(item_id)
                self._queue_event({"type": "text", "content": str(delta)})
            return

        if isinstance(
            payload,
            (ReasoningSummaryTextDeltaNotification, ReasoningTextDeltaNotification),
        ):
            delta = getattr(payload, "delta", None)
            if delta:
                self._queue_event({"type": "reasoning", "content": str(delta)})
            return

        if isinstance(payload, CommandExecutionOutputDeltaNotification):
            delta = getattr(payload, "delta", None)
            item_id = str(getattr(payload, "item_id", "") or "")
            if delta and item_id:
                self._queue_event(
                    {
                        "type": "tool_progress",
                        "tool_call_id": item_id,
                        "content": str(delta),
                    }
                )
            return

        if isinstance(payload, ItemStartedNotification):
            item = _unwrap_item(payload.item)
            if isinstance(item, AgentMessageThreadItem):
                item_id = str(getattr(item, "id", "") or "")
                self._remember_agent_message_phase(
                    item_id, getattr(item, "phase", None)
                )
            elif isinstance(
                item,
                (
                    CommandExecutionThreadItem,
                    FileChangeThreadItem,
                    McpToolCallThreadItem,
                    DynamicToolCallThreadItem,
                    WebSearchThreadItem,
                ),
            ):
                self._emit_tool_from_item(item, status="running")
            elif isinstance(item, ReasoningThreadItem):
                summary = getattr(item, "summary", None)
                if isinstance(summary, str) and summary:
                    self._queue_event({"type": "reasoning", "content": summary})
            return

        if isinstance(payload, ItemCompletedNotification):
            item = _unwrap_item(payload.item)
            if isinstance(item, AgentMessageThreadItem):
                item_id = str(getattr(item, "id", "") or "")
                if not self._should_stream_agent_message(
                    item_id, getattr(item, "phase", None)
                ):
                    return
                if item_id in self._agent_message_delta_ids:
                    return
                text = getattr(item, "text", None)
                if text:
                    self._queue_event({"type": "text", "content": str(text)})
            elif isinstance(item, ReasoningThreadItem):
                summary = getattr(item, "summary", None)
                if isinstance(summary, str) and summary:
                    self._queue_event({"type": "reasoning", "content": summary})
            elif isinstance(
                item,
                (
                    CommandExecutionThreadItem,
                    FileChangeThreadItem,
                    McpToolCallThreadItem,
                    DynamicToolCallThreadItem,
                    WebSearchThreadItem,
                ),
            ):
                self._emit_tool_result_from_item(item)
            return

        if isinstance(payload, TurnCompletedNotification):
            turn = payload.turn
            status = str(getattr(turn, "status", "") or "")
            if status == "failed":
                error = getattr(turn, "error", None)
                message = (
                    getattr(error, "message", None)
                    or getattr(error, "additional_details", None)
                    or "Codex turn failed"
                )
                self._queue_event({"type": "error", "content": str(message)})
            elif status == "interrupted":
                self._queue_event({"type": "interrupted", "content": ""})
            done = self._turn_done
            if done is not None and not done.done():
                done.set_result({"status": status})
            return

        if isinstance(payload, ErrorNotification):
            error = getattr(payload, "error", None)
            message = (
                getattr(error, "message", None)
                if error is not None
                else getattr(payload, "message", None)
            )
            self._queue_event(
                {"type": "error", "content": str(message or "Codex error")}
            )
            return

        if isinstance(payload, UnknownNotification) and method.startswith("warning"):
            print(f"[codex-sdk] {method}: {payload.params}", flush=True)

    async def _drain_turn(
        self,
        queue: asyncio.Queue[dict[str, Any] | None],
        done: asyncio.Future[dict[str, Any]],
    ):
        while not done.done() or not queue.empty():
            if not queue.empty():
                item = queue.get_nowait()
                if item is not None:
                    yield item
                continue
            queue_task = asyncio.create_task(queue.get())
            completed, _ = await asyncio.wait(
                (done, queue_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if queue_task in completed:
                item = queue_task.result()
                if item is not None:
                    yield item
            else:
                queue_task.cancel()
                with suppress(asyncio.CancelledError):
                    await queue_task

    async def stream_prompt(self, prompt: str):
        if self._closed:
            raise RuntimeError("Persistent Codex SDK session is closed")

        _cleanup_suspended_codex_sdk_stream(self.gui_session_id)
        effective_prompt = self._prepare_prompt(prompt)

        await self._prompt_lock.acquire()
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._event_queue = queue
        self._turn_done = asyncio.get_running_loop().create_future()
        self._reset_agent_message_stream_state()
        self._tool_items.clear()
        pb.register_stream_queue(self.gui_session_id, queue)
        done = self._turn_done
        suspended = False

        async def _consume_turn() -> None:
            try:
                turn = await self.thread.turn(effective_prompt)
                self._active_turn = turn
                async for event in turn.stream():
                    self._handle_notification(event)
            except Exception as exc:
                self._queue_event({"type": "error", "content": str(exc)})
                if not done.done():
                    done.set_exception(exc)
            finally:
                self._active_turn = None
                if not done.done():
                    done.set_result({"status": "completed"})
                queue.put_nowait(None)

        turn_task = asyncio.create_task(_consume_turn())
        try:
            async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
                async for event in self._drain_turn(queue, done):
                    if event.get("type") == "_stream_end":
                        suspended = True
                        _suspended_codex_sdk_streams[self.gui_session_id] = {
                            "agent": self,
                            "queue": queue,
                            "done": done,
                            "turn_task": turn_task,
                        }
                        print(
                            "[codex-sdk] stream suspended for permission "
                            f"approval (session {self.gui_session_id})",
                            flush=True,
                        )
                        return
                    yield event
            if not done.done():
                await done
        finally:
            if not suspended:
                if not turn_task.done():
                    with suppress(Exception):
                        await self.cancel()
                    turn_task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await turn_task
                pb.unregister_stream_queue(self.gui_session_id, queue)
                if self._event_queue is queue:
                    self._event_queue = None
                self._turn_done = None
                self._prompt_lock.release()

    async def cancel(self) -> None:
        turn = self._active_turn
        if turn is None:
            return
        with suppress(Exception):
            await turn.interrupt()
        done = self._turn_done
        if done is not None and not done.done():
            done.set_result({"status": "interrupted"})
        self._queue_event({"type": "interrupted", "content": ""})
        print("[codex-sdk] turn interrupted; thread remains open", flush=True)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with suppress(Exception):
            await self.cancel()
        with suppress(Exception):
            await self.codex.close()


def _make_approval_handler(
    session_id: str, loop: asyncio.AbstractEventLoop
):
    """Bridge Codex's sync approval callback into the async permission UI."""

    def _run(coro: Any) -> dict[str, Any]:
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result(timeout=_APPROVAL_TIMEOUT_SECONDS)

    async def _command_approval(params: dict[str, Any]) -> dict[str, Any]:
        command = params.get("command")
        if isinstance(command, list):
            command_text = " ".join(str(part) for part in command)
        else:
            command_text = str(command or "")
        network = params.get("networkApprovalContext") or params.get(
            "network_approval_context"
        )
        if isinstance(network, dict) and network.get("host"):
            title = (
                f"Network access: {network.get('protocol')}://{network.get('host')}"
            )
            kind = "network"
        else:
            title = command_text or "Codex command"
            kind = "shell"
        decision = await pb.request_permission(
            session_id,
            {
                "kind": kind,
                "title": title,
                "intention": params.get("reason") or title,
                "fullCommandText": command_text or None,
                "cwd": params.get("cwd"),
                "toolName": "commandExecution",
                "itemId": params.get("itemId") or params.get("item_id"),
            },
        )
        return {"decision": _approval_decision(str(decision.get("action") or "deny"))}

    async def _file_change_approval(params: dict[str, Any]) -> dict[str, Any]:
        title = str(params.get("reason") or "Apply file changes")
        decision = await pb.request_permission(
            session_id,
            {
                "kind": "write",
                "title": title,
                "intention": title,
                "path": params.get("grantRoot") or params.get("grant_root"),
                "toolName": "fileChange",
                "itemId": params.get("itemId") or params.get("item_id"),
            },
        )
        return {"decision": _approval_decision(str(decision.get("action") or "deny"))}

    async def _permissions_approval(params: dict[str, Any]) -> dict[str, Any]:
        requested = params.get("permissions")
        if not isinstance(requested, dict):
            requested = {}
        decision = await pb.request_permission(
            session_id,
            {
                "kind": "permissions",
                "title": params.get("reason") or "Grant Codex permissions",
                "intention": params.get("reason") or "Grant requested permissions",
                "toolName": "request_permissions",
                "itemId": params.get("itemId") or params.get("item_id"),
                "permissions": requested,
            },
        )
        action = str(decision.get("action") or "deny")
        if action not in {"approve_once", "approve_all"}:
            return {"permissions": {}}
        return {
            "permissions": requested,
            "scope": "session" if action == "approve_all" else "turn",
        }

    async def _mcp_elicitation(params: dict[str, Any]) -> dict[str, Any]:
        server_name = str(
            params.get("serverName") or params.get("server_name") or "mcp"
        )
        message = str(params.get("message") or "MCP server requests input")
        schema = (
            params.get("requestedSchema")
            or params.get("requested_schema")
            or params.get("schema")
        )
        if not isinstance(schema, dict):
            schema = {}
        converted = uq.questions_from_elicitation_schema(message, schema)
        if converted is not None:
            questions, field_by_question = converted
            decision = await pb.request_permission(
                session_id,
                {
                    "kind": "ask_user_question",
                    "tool_name": "mcp_elicitation",
                    "questions": questions,
                    "intention": message,
                    "serverName": server_name,
                },
            )
            if str(decision.get("action") or "deny") not in {
                "approve_once",
                "approve_all",
            }:
                return {"action": "decline", "content": None}
            content = uq.elicitation_content_from_answers(
                field_by_question, decision.get("answers"), schema
            )
            return {"action": "accept", "content": content}

        decision = await pb.request_permission(
            session_id,
            {
                "kind": "mcp_elicitation",
                "title": f"MCP ({server_name})",
                "intention": message,
                "serverName": server_name,
                "toolName": server_name,
                "url": params.get("url"),
            },
        )
        if str(decision.get("action") or "deny") in {"approve_once", "approve_all"}:
            return {"action": "accept", "content": {}}
        return {"action": "decline", "content": None}

    def handler(method: str, params: dict[str, Any] | None) -> dict[str, Any]:
        payload = params if isinstance(params, dict) else {}
        try:
            if method == "item/commandExecution/requestApproval":
                return _run(_command_approval(payload))
            if method == "item/fileChange/requestApproval":
                return _run(_file_change_approval(payload))
            if method == "item/permissions/requestApproval":
                return _run(_permissions_approval(payload))
            if method == "mcpServer/elicitation/request":
                return _run(_mcp_elicitation(payload))
        except Exception as exc:
            print(f"[codex-sdk] approval handler failed: {exc}", flush=True)
            if method in {
                "item/commandExecution/requestApproval",
                "item/fileChange/requestApproval",
            }:
                return {"decision": "decline"}
            if method == "mcpServer/elicitation/request":
                return {"action": "decline", "content": None}
            return {"permissions": {}}
        return {}

    return handler


async def create_codex_sdk_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCodexSdkAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_codex_custom_agent()
    )
    workspace = Path(config.get_workspace_cwd())
    model = _resolve_model(selected_agent)
    sandbox = _resolve_sandbox()
    mcp_servers = _mcp_servers_for_codex(selected_agent)
    skills_dirs = [
        path for path in config.get_codex_skills_dirs() if path.is_dir()
    ]
    mcp_files = config.get_codex_mcp_config_files()
    developer_instructions = custom_agents.build_claude_system_prompt(
        SYSTEM_PROMPT, selected_agent
    )
    skill_count = sum(config.count_skill_packages(path) for path in skills_dirs)

    print(
        f"[codex-sdk] cwd={workspace}; model={model or '(config default)'}; "
        f"sandbox={sandbox}; merge="
        f"{'on' if config.merge_workspace_resources() else 'off'}; "
        f"skills={skill_count} from "
        f"{', '.join(str(path) for path in skills_dirs) or '(none)'}; "
        f"MCP={', '.join(str(path) for path in mcp_files)}; "
        f"custom_agent={selected_agent.slug if selected_agent else 'none'}",
        flush=True,
    )

    codex_config = CodexConfig(
        codex_bin=_resolve_codex_bin(),
        cwd=str(workspace),
        client_name="visualizer-chatbot",
        client_title="Visualizer Chatbot",
        client_version="0.1.0",
    )
    codex = AsyncCodex(config=codex_config)
    await codex.__aenter__()
    try:
        loop = asyncio.get_running_loop()
        codex._client._sync._approval_handler = _make_approval_handler(
            session_id, loop
        )

        thread_params = ThreadStartParams(
            approval_policy=AskForApproval(root=AskForApprovalValue.on_request),
            approvals_reviewer=ApprovalsReviewer.user,
            cwd=str(workspace),
            developer_instructions=developer_instructions,
            ephemeral=True,
            model=model,
            sandbox=sandbox,
            service_name="visualizer-chatbot",
            config={"mcp_servers": mcp_servers} if mcp_servers else None,
        )
        started = await codex._client.thread_start(thread_params)
        thread_id = started.thread.id
        if not isinstance(thread_id, str) or not thread_id:
            raise RuntimeError("Codex SDK thread/start returned no thread id")
        thread = AsyncThread(codex, thread_id)

        if mcp_servers:
            try:
                # Give the Visualizer SSE bridge a moment to finish starting.
                for _ in range(20):
                    status = await codex._client.request(
                        "mcpServerStatus/list",
                        {"threadId": thread_id, "detail": "full"},
                        response_model=ListMcpServerStatusResponse,
                    )
                    rows = status.data or []
                    parts: list[str] = []
                    visualizer_ready = False
                    still_starting = False
                    for row in rows:
                        name = getattr(row, "name", "?")
                        runtime = str(getattr(row, "runtime_status", None) or "?")
                        tools = getattr(row, "tools", None) or {}
                        if isinstance(tools, dict):
                            tool_names = sorted(str(key) for key in tools)
                        else:
                            tool_names = []
                        parts.append(
                            f"{name}[{runtime}]:{','.join(tool_names) or '(no tools)'}"
                        )
                        if "visualizer" in str(name).lower() and runtime.lower() in {
                            "connected",
                            "ready",
                            "ok",
                        }:
                            visualizer_ready = True
                        if runtime.lower() == "starting":
                            still_starting = True
                    if parts:
                        print(
                            f"[codex-sdk] MCP status: {' | '.join(parts)}",
                            flush=True,
                        )
                    if visualizer_ready or (parts and not still_starting):
                        if not any("visualizer" in part for part in parts):
                            print(
                                "[codex-sdk] WARNING: questa_visualizer_service "
                                "not in MCP status — Visualizer Tcl tools will "
                                "be unavailable",
                                flush=True,
                            )
                        break
                    await asyncio.sleep(0.5)
            except Exception as exc:
                print(
                    f"[codex-sdk] WARNING: mcpServerStatus/list failed: {exc}",
                    flush=True,
                )

        if skills_dirs:
            extra_roots = [str(path.resolve()) for path in skills_dirs]
            try:
                await codex._client.request(
                    "skills/extraRoots/set",
                    {"extraRoots": extra_roots},
                    response_model=SkillsExtraRootsSetResponse,
                )
                listed = await codex._client.request(
                    "skills/list",
                    {
                        "cwds": [str(workspace.resolve())],
                        "forceReload": True,
                    },
                    response_model=SkillsListResponse,
                )
                listed_count: int | str = "?"
                if listed.data is not None:
                    listed_count = sum(
                        len(entry.skills or []) for entry in listed.data
                    )
                print(
                    f"[codex-sdk] skills/extraRoots/set roots={extra_roots}; "
                    f"listed={listed_count}",
                    flush=True,
                )
            except Exception as exc:
                print(
                    f"[codex-sdk] WARNING: failed to load skills roots "
                    f"{extra_roots}: {exc}",
                    flush=True,
                )

        print(
            f"[codex-sdk] started thread={thread_id} cwd={workspace}",
            flush=True,
        )
        return PersistentCodexSdkAgent(
            codex,
            thread,
            gui_session_id=session_id,
            custom_agent=selected_agent,
        )
    except BaseException:
        with suppress(Exception):
            await codex.close()
        raise


async def invoke_codex_sdk_model_stream(
    agent: PersistentCodexSdkAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def _resume_codex_sdk_stream(session_id: str):
    state = _suspended_codex_sdk_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")

    agent: PersistentCodexSdkAgent = state["agent"]
    queue = state["queue"]
    done = state["done"]
    turn_task = state["turn_task"]
    suspended = False
    try:
        async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
            async for event in agent._drain_turn(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    _suspended_codex_sdk_streams[session_id] = state
                    return
                yield event
        if not done.done():
            await done
    finally:
        if not suspended:
            if not turn_task.done():
                with suppress(Exception):
                    await agent.cancel()
                turn_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await turn_task
            pb.unregister_stream_queue(session_id, queue)
            if agent._event_queue is queue:
                agent._event_queue = None
            agent._turn_done = None
            agent._prompt_lock.release()


async def invoke_codex_sdk_resume_stream(session_id: str):
    async for event in _resume_codex_sdk_stream(session_id):
        yield event


async def invoke_codex_sdk_model_websocket(
    websocket: WebSocket,
    agent: PersistentCodexSdkAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    parts: list[str] = []
    async for event in agent.stream_prompt(prompt):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})


async def cancel_codex_sdk_stream(agent: PersistentCodexSdkAgent) -> None:
    await agent.cancel()


def resolve_codex_sdk_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
) -> bool:
    return pb.resolve_permission(session_id, request_id, action, feedback)
