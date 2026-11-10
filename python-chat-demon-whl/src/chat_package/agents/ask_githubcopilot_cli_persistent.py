"""Persistent GitHub Copilot CLI backend using Agent Client Protocol (ACP).

This provider starts one ``copilot --acp --stdio`` child process when the GUI
session is created and reuses that same process and ACP session for every chat
turn.

ACP support in Copilot CLI is currently public preview.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import WebSocket

from .. import config
from .. import custom_agents
from .. import permission_bridge as pb
from .. import user_question_prompts as uq
from .agent_base import AgentSession, StreamingAgentBase
from .acp_agent import (
    RPC_TIMEOUT_SECONDS,
    PROMPT_TIMEOUT_SECONDS,
    _headers_as_acp,
    _mcp_servers_as_acp,
    _permission_option,
    _skill_add_dirs,
)
from ..jsonl_stream import STREAM_LIMIT, read_line
from ..stream_utils import send_text_stream_over_websocket
from ..tool_events import extract_tool_output, parse_json_arguments

_STANDARD_PERMISSION_KINDS = frozenset(
    {"allow_once", "allow_always", "reject_once", "reject_always"}
)


def _resolve_cli_path() -> str:
    explicit = os.environ.get("COPILOT_CLI_PATH", "").strip()
    if explicit:
        if os.path.isfile(explicit) and os.access(explicit, os.X_OK):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(
            f"COPILOT_CLI_PATH={explicit!r} is not an executable Copilot CLI"
        )

    found = shutil.which("copilot")
    if found:
        return found
    raise FileNotFoundError(
        "Copilot CLI not found on PATH. Install GitHub Copilot CLI, or set "
        "COPILOT_CLI_PATH to the executable."
    )


def _build_cli_argv(
    cli_path: str,
    model: str,
    workspace: Path,
    mcp_servers: dict[str, dict[str, Any]],
    custom_agent: custom_agents.CustomAgentProfile | None = None,
    extra_dirs: list[Path] | None = None,
) -> list[str]:
    """Build the persistent ``copilot --acp`` command line."""
    argv = [
        cli_path,
        "--acp",
        "--stdio",
        "--model",
        model,
        "--no-auto-update",
        # ACP session/new's mcpServers param is not reliably honored by the
        # CLI; --additional-mcp-config is the documented way to make this
        # session use mcp.json instead of only ~/.copilot/mcp-config.json.
        "--additional-mcp-config",
        json.dumps({"mcpServers": mcp_servers}),
        # Trust the design workspace so Copilot loads .github/skills and
        # .github/agents from the repository root.
        "--add-dir",
        str(workspace),
    ]
    seen = {str(Path(workspace).resolve())}
    for directory in extra_dirs or []:
        resolved = str(Path(directory).resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        argv.extend(["--add-dir", resolved])
    if custom_agent is not None:
        argv.extend(["--agent", custom_agent.slug])
        # ``None`` means all tools (omit the flag). ``[]`` means no tools and
        # must still be passed; a truthiness check would drop it and the CLI
        # would default to every tool. Use the equals form so an empty value
        # cannot consume a later option.
        if custom_agent.tools is not None:
            if custom_agent.tools:
                argv.extend(["--available-tools", *custom_agent.tools])
            else:
                argv.append("--available-tools=")
    return argv


# ---------------------------------------------------------------------------
# Legacy aliases — external code may still import these names.
# ---------------------------------------------------------------------------

def _cleanup_suspended_cli_stream(session_id: str) -> None:
    StreamingAgentBase.cleanup_suspended_stream(session_id)


async def invoke_gh_cli_persistent_resume_stream(session_id: str):
    async for event in StreamingAgentBase.resume_stream(session_id):
        yield event


# ---------------------------------------------------------------------------
# Copilot CLI agent
# ---------------------------------------------------------------------------


class PersistentCopilotCliAgent(StreamingAgentBase):
    """One persistent Copilot ACP process and conversation session."""

    log_tag: str = "copilot-cli-persistent"

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        model: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        super().__init__(AgentSession(
            gui_session_id=session_id,
            lm_type="github_copilot_cli_persistent",
            custom_agent=custom_agent,
        ))
        self.process: asyncio.subprocess.Process | None = None
        self._next_request_id = 0
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._write_lock = asyncio.Lock()
        self._server_request_tasks: dict[int, asyncio.Task[None]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self.cli_path = cli_path
        self.model = model
        self.acp_session_id: str | None = None
        self._tool_calls: dict[str, dict[str, Any]] = {}
        self._custom_agent_turn_count = 0

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    # -- Startup ---------------------------------------------------------------

    async def start(self) -> None:
        if self.running:
            return
        if self.session._closed:
            raise RuntimeError("Persistent Copilot CLI session is closed")

        workspace = Path(config.get_workspace_cwd())
        skills_dirs = config.get_skills_dirs()
        mcp_config_files = config.get_mcp_config_files()
        mcp_servers = custom_agents.merge_agent_mcp_servers(
            config.load_mcp_servers(), self.custom_agent
        )
        model = self.model
        if self.custom_agent and self.custom_agent.model:
            model = self.custom_agent.model

        argv = _build_cli_argv(
            self.cli_path,
            model,
            workspace,
            mcp_servers,
            custom_agent=self.custom_agent,
            extra_dirs=_skill_add_dirs(workspace, skills_dirs),
        )

        env = config.apply_copilot_skills_env(os.environ.copy(), skills_dirs=skills_dirs)
        skills_label = ", ".join(str(path) for path in skills_dirs) or "(none)"
        mcp_label = ", ".join(str(path) for path in mcp_config_files)
        present_skills = [path for path in skills_dirs if path.is_dir()]
        if present_skills:
            print(
                f"[copilot-cli-persistent] cwd={workspace}; skills: "
                f"{config.count_skill_packages()} packages from {skills_label}; "
                f"mcp={mcp_label}",
                flush=True,
            )
        else:
            print(
                f"[copilot-cli-persistent] cwd={workspace}; WARNING: skills directory "
                f"not found: {skills_label}; mcp={mcp_label}",
                flush=True,
            )
        if self.custom_agent is not None:
            print(
                f"[copilot-cli-persistent] custom agent: {self.custom_agent.slug} "
                f"({self.custom_agent.name}) from {self.custom_agent.source_path}",
                flush=True,
            )
        else:
            discovered = custom_agents.discover_custom_agents()
            if discovered:
                available = ", ".join(sorted(discovered))
                print(
                    f"[copilot-cli-persistent] no custom agent selected; "
                    f"available: {available}",
                    flush=True,
                )

        self.process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(workspace),
            env=env,
            limit=STREAM_LIMIT,
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._stderr_loop())

        try:
            initialized = await self._request(
                "initialize",
                {
                    "protocolVersion": 1,
                    "clientCapabilities": {},
                    "clientInfo": {
                        "name": "visualizer-chatbot",
                        "version": "0.1.0",
                    },
                },
                timeout=RPC_TIMEOUT_SECONDS,
            )
            protocol_version = initialized.get("protocolVersion")
            if protocol_version != 1:
                raise RuntimeError(
                    f"Copilot CLI negotiated unsupported ACP version {protocol_version!r}"
                )

            session = await self._request(
                "session/new",
                {
                    "cwd": str(workspace),
                    "mcpServers": _mcp_servers_as_acp(self.custom_agent),
                },
                timeout=RPC_TIMEOUT_SECONDS,
            )
            acp_session_id = session.get("sessionId")
            if not isinstance(acp_session_id, str) or not acp_session_id:
                raise RuntimeError("Copilot ACP session/new returned no sessionId")
            self.acp_session_id = acp_session_id
            print(
                f"[copilot-cli-persistent] started pid={self.process.pid} "
                f"acp_session={self.acp_session_id} cwd={workspace}",
                flush=True,
            )
        except BaseException:
            await self.close()
            raise

    async def _write(self, message: dict[str, Any]) -> None:
        process = self.process
        if process is None or process.returncode is not None or process.stdin is None:
            raise RuntimeError("Persistent Copilot CLI process is not running")
        encoded = (json.dumps(message, separators=(",", ":")) + "\n").encode()
        async with self._write_lock:
            process.stdin.write(encoded)
            await process.stdin.drain()

    async def _request(
        self, method: str, params: dict[str, Any], *, timeout: float
    ) -> dict[str, Any]:
        self._next_request_id += 1
        request_id = self._next_request_id
        future: asyncio.Future[dict[str, Any]] = (
            asyncio.get_running_loop().create_future()
        )
        self._pending[request_id] = future
        message = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params,
        }
        try:
            await self._write(message)
            response = await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending.pop(request_id, None)

        error = response.get("error")
        if error is not None:
            detail = error.get("message", str(error)) if isinstance(error, dict) else str(error)
            raise RuntimeError(f"Copilot CLI {method} failed: {detail}")
        result = response.get("result")
        return result if isinstance(result, dict) else {}

    async def _notify(self, method: str, params: dict[str, Any]) -> None:
        await self._write(
            {"jsonrpc": "2.0", "method": method, "params": params}
        )

    async def _read_loop(self) -> None:
        process = self.process
        assert process is not None and process.stdout is not None
        failure: BaseException | None = None
        try:
            while True:
                raw = await read_line(process.stdout)
                if not raw:
                    break
                try:
                    message = json.loads(raw.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    print(
                        f"[copilot-cli-persistent] ignored non-JSON stdout: "
                        f"{raw.decode(errors='replace').rstrip()}",
                        flush=True,
                    )
                    continue
                if not isinstance(message, dict):
                    continue

                request_id = message.get("id")
                method = message.get("method")
                if request_id is not None and method is None:
                    if isinstance(request_id, int):
                        future = self._pending.get(request_id)
                        if future is not None and not future.done():
                            future.set_result(message)
                elif request_id is not None and isinstance(method, str):
                    task = asyncio.create_task(self._handle_server_request(message))
                    self._server_request_tasks[request_id] = task
                    task.add_done_callback(
                        lambda _task, rid=request_id: self._server_request_tasks.pop(
                            rid, None
                        )
                    )
                elif isinstance(method, str):
                    self._dispatch_notification(method, message.get("params"))
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            failure = exc
        finally:
            if failure is not None:
                self._fail_pending(failure)
                if process.returncode is None:
                    with suppress(Exception):
                        process.kill()
            else:
                if process.returncode is None:
                    with suppress(Exception):
                        await process.wait()
                if not self.session._closed:
                    self._fail_pending(
                        RuntimeError(
                            "Persistent Copilot CLI process exited unexpectedly "
                            f"(code {process.returncode})"
                        )
                    )

    async def _stderr_loop(self) -> None:
        process = self.process
        assert process is not None and process.stderr is not None
        try:
            while True:
                raw = await read_line(process.stderr)
                if not raw:
                    return
                print(
                    f"[copilot-cli-persistent] {raw.decode(errors='replace').rstrip()}",
                    flush=True,
                )
        except asyncio.CancelledError:
            raise

    def _fail_pending(self, error: BaseException) -> None:
        for future in tuple(self._pending.values()):
            if not future.done():
                future.set_exception(error)
        if self._event_queue is not None:
            self.emit_error(str(error))

    async def cancel(self) -> None:
        if not self.running:
            return
        tasks = tuple(self._server_request_tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task
        await self._cancel_rpc()

    async def close(self) -> None:
        if not self.session.mark_closed():
            return
        process = self.process
        if process is None:
            return

        if process.returncode is None:
            await self._close_rpc()
        if process.stdin is not None and not process.stdin.is_closing():
            process.stdin.close()
            with suppress(Exception):
                await process.stdin.wait_closed()
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()

        current = asyncio.current_task()
        for task in tuple(self._server_request_tasks.values()):
            if task is not current and not task.done():
                task.cancel()
        for task in (self._reader_task, self._stderr_task):
            if task is not None and task is not current and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self.process = None
        self._on_close_cleanup()

    def _dispatch_notification(self, method: str, params: Any) -> None:
        if method == "session/update":
            self._handle_session_update(params)

    async def _cancel_rpc(self) -> None:
        if self.acp_session_id is not None:
            await self._notify(
                "session/cancel", {"sessionId": self.acp_session_id}
            )

    async def _close_rpc(self) -> None:
        if self.acp_session_id is not None:
            with suppress(Exception):
                await self._request(
                    "session/close",
                    {"sessionId": self.acp_session_id},
                    timeout=5.0,
                )

    def _on_close_cleanup(self) -> None:
        self.acp_session_id = None

    # -- Session update parsing ------------------------------------------------

    def _handle_session_update(self, params: Any) -> None:
        if not isinstance(params, dict):
            return
        update = params.get("update")
        if not isinstance(update, dict):
            return
        update_type = update.get("sessionUpdate")

        if update_type == "agent_message_chunk":
            content = update.get("content")
            if isinstance(content, dict) and content.get("type") == "text":
                text = content.get("text")
                if text:
                    self.emit_text(str(text))
            return

        if update_type == "agent_thought_chunk":
            content = update.get("content")
            if isinstance(content, dict) and content.get("type") == "text":
                text = content.get("text")
                if text:
                    self.emit_reasoning(str(text))
            return

        if update_type == "tool_call":
            tool_call_id = str(update.get("toolCallId") or "")
            if tool_call_id:
                self._tool_calls[tool_call_id] = dict(update)
            title = str(update.get("title") or "tool")
            raw_input = (
                update.get("rawInput")
                if "rawInput" in update
                else update.get("input", update.get("arguments", {}))
            )
            self.emit_tool_call(
                tool_call_id=tool_call_id,
                name=str(update.get("name") or update.get("kind") or title),
                title=title,
                arguments=parse_json_arguments(raw_input),
                status=str(update.get("status") or "running").lower(),
            )
            output = extract_tool_output(update.get("rawOutput"), update.get("content"))
            if output is not None:
                self.emit_tool_result(
                    tool_call_id=tool_call_id,
                    output=output,
                    status=str(update.get("status") or "running").lower(),
                )
            return

        if update_type == "tool_call_update":
            tool_call_id = str(update.get("toolCallId") or "")
            known = self._tool_calls.setdefault(tool_call_id, {}) if tool_call_id else {}
            known.update(update)
            if any(key in update for key in ("rawInput", "input", "arguments", "title", "status")):
                raw_input = (
                    known.get("rawInput")
                    if "rawInput" in known
                    else known.get("input", known.get("arguments", {}))
                )
                title = str(known.get("title") or "tool")
                self.emit_tool_call(
                    tool_call_id=tool_call_id,
                    name=str(known.get("name") or known.get("kind") or title),
                    title=title,
                    arguments=parse_json_arguments(raw_input),
                    status=str(known.get("status") or "running").lower(),
                )
            output = extract_tool_output(
                update.get("rawOutput"), update.get("content"),
                known.get("rawOutput"), known.get("content"),
            )
            provider_status = str(update.get("status") or known.get("status") or "").lower()
            if provider_status == "in_progress":
                provider_status = "running"
            if output is not None or provider_status in {"completed", "failed", "error"}:
                status = (
                    "error" if provider_status in {"failed", "error"}
                    else "completed" if provider_status == "completed"
                    else "running"
                )
                self.emit_tool_result(
                    tool_call_id=tool_call_id,
                    output=output,
                    error=output if status == "error" else None,
                    status=status,
                )
                if status in {"completed", "error"} and tool_call_id:
                    self._tool_calls.pop(tool_call_id, None)

    # -- Server-initiated requests ---------------------------------------------

    async def _handle_server_request(self, message: dict[str, Any]) -> None:
        request_id = message["id"]
        method = message["method"]
        try:
            if method == "session/request_permission":
                result = await self._handle_permission(message.get("params"))
            else:
                await self._write(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {
                            "code": -32601,
                            "message": f"Unsupported ACP client method: {method}",
                        },
                    }
                )
                return
            await self._write(
                {"jsonrpc": "2.0", "id": request_id, "result": result}
            )
        except asyncio.CancelledError:
            if method == "session/request_permission":
                with suppress(Exception):
                    await self._write(
                        {
                            "jsonrpc": "2.0",
                            "id": request_id,
                            "result": {"outcome": {"outcome": "cancelled"}},
                        }
                    )
            raise
        except BaseException as exc:
            with suppress(Exception):
                await self._write(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {"code": -32603, "message": str(exc)},
                    }
                )

    async def _handle_permission(self, params: Any) -> dict[str, Any]:
        request = params if isinstance(params, dict) else {}
        options = [
            option
            for option in request.get("options", [])
            if isinstance(option, dict)
        ]
        subject = request.get("subject")
        if not isinstance(subject, dict):
            subject = {}
        tool_call = subject.get("toolCall") or request.get("toolCall")
        if not isinstance(tool_call, dict):
            tool_call = {}
        tool_call_id = str(tool_call.get("toolCallId") or "")
        known_tool = self._tool_calls.get(tool_call_id, {})
        title = str(
            tool_call.get("title")
            or known_tool.get("title")
            or request.get("title")
            or "Copilot CLI action"
        )

        if title.startswith("questa_visualizer_service_"):
            option = _permission_option(options, "approve_once")
            if option is None:
                return {"outcome": {"outcome": "cancelled"}}
            return {
                "outcome": {
                    "outcome": "selected",
                    "optionId": option["optionId"],
                }
            }

        is_ask_user = "ask_user" in title.lower().replace("-", "_")
        has_standard = any(
            option.get("kind") in _STANDARD_PERMISSION_KINDS for option in options
        )
        if is_ask_user or (options and not has_standard):
            labels = [
                str(
                    option.get("name")
                    or option.get("label")
                    or option.get("kind")
                    or option.get("optionId")
                    or f"Option {index + 1}"
                )
                for index, option in enumerate(options)
            ]
            question = str(
                request.get("description")
                or request.get("title")
                or title
                or "Please choose an option"
            )
            questions = uq.questions_from_choices(question, labels)
            decision = await StreamingAgentBase.request_permission_for_session(
                self.gui_session_id,
                {
                    "kind": "ask_user_question",
                    "tool_name": "ask_user",
                    "questions": questions,
                    "intention": "Copilot needs your input to continue",
                    "toolCallId": tool_call_id or None,
                },
            )
            if not StreamingAgentBase.is_permission_approved(decision):
                return {"outcome": {"outcome": "cancelled"}}
            answer = uq.first_answer_text(
                decision.get("answers"), questions[0]["question"]
            )
            for index, option in enumerate(options):
                label = labels[index]
                if label == answer or str(option.get("optionId")) == answer:
                    return {
                        "outcome": {
                            "outcome": "selected",
                            "optionId": option["optionId"],
                        }
                    }
            return {"outcome": {"outcome": "cancelled"}}

        payload = {
            "kind": "acp",
            "title": request.get("title") or title,
            "description": request.get("description"),
            "toolName": title,
            "toolCallId": tool_call_id or None,
            "options": options,
            "subject": subject or None,
        }
        decision = await self.request_permission_for_session(
            self.gui_session_id, payload
        )
        decision_action = str(decision.get("action") or "deny")

        option = _permission_option(options, decision_action)
        if option is None:
            return {"outcome": {"outcome": "cancelled"}}
        return {
            "outcome": {
                "outcome": "selected",
                "optionId": option["optionId"],
            }
        }

    # -- Prompt transformation -------------------------------------------------

    def _prepare_prompt(self, prompt: str) -> str:
        """Apply custom-agent instructions when ACP ignores ``--agent``."""
        if self.custom_agent is None:
            return prompt
        self._custom_agent_turn_count += 1
        return custom_agents.apply_prompt_context(
            self.custom_agent,
            prompt,
            turn_index=self._custom_agent_turn_count,
        )

    # -- Streaming -------------------------------------------------------------

    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        if not self.running or self.acp_session_id is None:
            raise RuntimeError("Persistent Copilot CLI process is not running")
        self.__class__.cleanup_suspended_stream(self.gui_session_id)
        effective_prompt = self._prepare_prompt(prompt)
        response = await self._request(
            "session/prompt",
            {
                "sessionId": self.acp_session_id,
                "prompt": [{"type": "text", "text": effective_prompt}],
            },
            timeout=PROMPT_TIMEOUT_SECONDS,
        )
        stop_reason = response.get("stopReason")
        if stop_reason not in (None, "end_turn", "cancelled"):
            raise RuntimeError(
                f"Copilot CLI turn stopped with reason {stop_reason}"
            )
        done.set_result(None)


# ---------------------------------------------------------------------------
# Factory and helpers
# ---------------------------------------------------------------------------


async def create_gh_cli_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCopilotCliAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_custom_agent()
    )
    model = os.environ.get("COPILOT_CLI_MODEL", config.DEFAULT_GH_MODEL)
    if selected_agent and selected_agent.model:
        model = selected_agent.model
    agent = PersistentCopilotCliAgent(
        session_id=session_id,
        cli_path=_resolve_cli_path(),
        model=model,
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_gh_cli_persistent_model_stream(
    agent: PersistentCopilotCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_gh_cli_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentCopilotCliAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    await send_text_stream_over_websocket(websocket, agent.stream_prompt(prompt))


async def cancel_gh_cli_persistent_stream(
    agent: PersistentCopilotCliAgent,
) -> None:
    await agent.cancel()


def resolve_gh_cli_persistent_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
) -> bool:
    return StreamingAgentBase.resolve_permission_for_session(
        session_id, request_id, action, feedback
    )


from .agent_factory import register_agent_type

async def create_agent(session_id: str) -> PersistentCopilotCliAgent:
    return await create_gh_cli_persistent_agent(session_id)


register_agent_type("github_copilot_cli_persistent", create_agent)
