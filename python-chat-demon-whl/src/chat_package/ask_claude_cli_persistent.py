"""Persistent Claude CLI backend using Claude Code's stream-json protocol.

This provider talks directly to one long-lived ``claude`` subprocess.  It does
not import or instantiate ``ClaudeSDKClient``; stdin/stdout carry the same
bidirectional JSON-lines protocol used by the Agent SDK.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from contextlib import suppress
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import WebSocket

from . import permission_bridge as pb
from . import config
from . import custom_agents
from .jsonl_stream import STREAM_LIMIT, read_line
from .tool_events import extract_tool_output, json_safe, tool_call_event, tool_result_event

_WORK_DIR = Path(__file__).resolve().parent
_PLUGIN_ROOT = _WORK_DIR / ".claude_cli_skills_plugin"
_CONTROL_TIMEOUT_SECONDS = 60.0
_PROMPT_TIMEOUT_SECONDS = 1800.0
# Delegated agent/workflow tasks outlive the parent turn's first ``result``.
# Background shells are not tracked: they may never emit a terminal status.
_DEFERRING_TASK_TYPES = frozenset({"local_agent", "local_workflow"})
_TERMINAL_TASK_STATUSES = frozenset({"completed", "failed", "stopped", "killed"})
# Claude Code retries a rejected credential ~10 times with backoff (minutes of
# silence). Surface it and end the turn instead of looking hung.
_AUTH_ERROR_STATUSES = frozenset({401, 403})
_MAX_AUTH_RETRIES = 2

load_dotenv(dotenv_path=_WORK_DIR / ".env")

SYSTEM_PROMPT = (
    "You are Claude, an AI assistant made by Anthropic, acting as the Visualizer assistant. "
    "You have access to MCP tools that let you interact with the Questa/ModelSim Visualizer "
    "waveform viewer. Use those tools to help users inspect signals, waveforms, design "
    "hierarchy, and run Tcl commands in the Visualizer. "
    "Use Skills when you need detailed Tcl command reference or window-specific workflows."
)


def _resolve_cli_path() -> str:
    explicit = os.environ.get("CLAUDE_CLI_PATH", "").strip()
    if explicit:
        if os.path.isfile(explicit) and os.access(explicit, os.X_OK):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(
            f"CLAUDE_CLI_PATH={explicit!r} is not an executable Claude CLI"
        )

    found = shutil.which("claude")
    if found:
        return found
    raise FileNotFoundError(
        "Claude CLI not found on PATH. Install Claude Code, or set "
        "CLAUDE_CLI_PATH to the executable."
    )


def _ensure_skills_plugin(
    plugin_root: Path = _PLUGIN_ROOT,
    skills_dirs: list[Path] | Path | None = None,
) -> Path:
    """Expose one or more skill trees in Claude Code's plugin layout.

    For multiple trees, each skill package is linked separately. Later trees
    win duplicate package names, which gives workspace skills precedence over
    bundled Visualizer skills.
    """
    if skills_dirs is None:
        targets = config.get_claude_skills_dirs()
    elif isinstance(skills_dirs, Path):
        targets = [skills_dirs]
    else:
        targets = skills_dirs
    targets = [path.resolve() for path in targets if path.is_dir()]
    if not targets:
        raise FileNotFoundError("No Claude skill directories were found")

    plugin_root.mkdir(parents=True, exist_ok=True)
    skills_link = plugin_root / "skills"
    if skills_link.is_symlink() or skills_link.exists():
        if skills_link.is_symlink() or skills_link.is_file():
            skills_link.unlink()
        else:
            shutil.rmtree(skills_link)

    if len(targets) == 1:
        skills_link.symlink_to(targets[0], target_is_directory=True)
    else:
        skills_link.mkdir()
        for source in targets:
            for package in sorted(source.iterdir()):
                if not package.is_dir() or not (package / "SKILL.md").is_file():
                    continue
                destination = skills_link / package.name
                if destination.is_symlink():
                    destination.unlink()
                destination.symlink_to(package.resolve(), target_is_directory=True)

    manifest_dir = plugin_root / ".claude-plugin"
    manifest_dir.mkdir(exist_ok=True)
    manifest = manifest_dir / "plugin.json"
    manifest.write_text(
        '{\n  "name": "visualizer-cli-skills",\n'
        '  "description": "Questa Visualizer Tcl command skills"\n}\n',
        encoding="utf-8",
    )
    return plugin_root


def _mcp_config_json(
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> str:
    """Return the shape expected by Claude CLI's --mcp-config option."""
    servers = custom_agents.merge_agent_mcp_servers(
        config.load_claude_mcp_servers(), custom_agent
    )
    return json.dumps(
        {"mcpServers": servers},
        separators=(",", ":"),
    )


# Claude Code 2.1+ can suppress stream-json when it thinks it is in CI.
# CLAUDECODE makes a nested `claude` refuse to start.
_CHILD_ENV_DROP = frozenset({"CLAUDECODE", "CI", "CONTINUOUS_INTEGRATION"})


def _cli_env(source: dict[str, str] | None = None) -> dict[str, str]:
    inherited = os.environ if source is None else source
    env = {key: value for key, value in inherited.items() if key not in _CHILD_ENV_DROP}
    # Required by the same Siemens/proxy setup used by ask_claude_sdk_agent.py.
    env["CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS"] = "1"
    env.setdefault("CLAUDE_CODE_ENTRYPOINT", "sdk-py")
    return env


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _extra_add_dirs(
    workspace: Path, skills_dirs: list[Path] | Path | None = None
) -> list[Path]:
    """Allow Read on the shared skill tree when it is outside the design cwd."""
    if skills_dirs is None:
        targets = config.get_claude_skills_dirs()
    elif isinstance(skills_dirs, Path):
        targets = [skills_dirs]
    else:
        targets = skills_dirs
    result: list[Path] = []
    seen: set[Path] = set()
    for skills_dir in targets:
        resolved = skills_dir.resolve()
        if not skills_dir.is_dir() or resolved in seen or _is_under(resolved, workspace):
            continue
        seen.add(resolved)
        result.append(resolved)
    return result


def _build_cli_argv(
    cli_path: str,
    model: str,
    plugin_root: Path,
    extra_dirs: list[Path] | None = None,
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> list[str]:
    system_prompt = custom_agents.build_claude_system_prompt(
        SYSTEM_PROMPT, custom_agent
    )
    mcp_config = (
        _mcp_config_json(custom_agent)
        if custom_agent is not None
        else _mcp_config_json()
    )
    argv = [
        cli_path,
        "--output-format",
        "stream-json",
        "--verbose",
        "--input-format",
        "stream-json",
        "--include-partial-messages",
        "--model",
        model,
        "--system-prompt",
        system_prompt,
        "--permission-prompt-tool",
        "stdio",
        # Do not inherit unrelated user/project permissions or agents.
        "--setting-sources=",
        "--plugin-dir",
        str(plugin_root),
        # Skill loading itself is safe and should not show a permission dialog.
        "--allowedTools",
        "Skill",
        "--mcp-config",
        mcp_config,
        "--strict-mcp-config",
    ]
    if custom_agent is not None and custom_agent.tools is not None:
        argv.extend(["--tools", ",".join(custom_agent.tools)])
    seen: set[str] = set()
    for directory in extra_dirs or []:
        resolved = str(Path(directory).resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        argv.extend(["--add-dir", resolved])
    return argv


def _user_message(prompt: str, session_id: str) -> dict[str, Any]:
    return {
        "type": "user",
        "message": {"role": "user", "content": prompt},
        "parent_tool_use_id": None,
        "session_id": session_id,
    }


# session_id -> {"agent", "queue", "done"} for a turn that was suspended (see
# permission_bridge's "_stream_end" sentinel) while a permission decision was
# pending. Resumed via invoke_claude_cli_persistent_resume_stream.
_suspended_claude_cli_streams: dict[str, dict[str, Any]] = {}


def _cleanup_suspended_claude_cli_stream(session_id: str) -> None:
    """Clean up any stale suspended stream state for a session."""
    state = _suspended_claude_cli_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)
    agent: "PersistentClaudeCliAgent | None" = state.get("agent")
    if agent is not None and agent._prompt_lock.locked():
        agent._prompt_lock.release()


class PersistentClaudeCliAgent:
    """One persistent Claude Code process and multi-turn conversation."""

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        model: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        self.gui_session_id = session_id
        self.cli_path = cli_path
        self.model = model
        self.custom_agent = custom_agent
        self.process: asyncio.subprocess.Process | None = None
        self.claude_session_id: str | None = None

        self._next_request_id = 0
        self._pending_control: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._write_lock = asyncio.Lock()
        self._prompt_lock = asyncio.Lock()
        self._event_queue: asyncio.Queue[dict[str, Any]] | None = None
        self._turn_done: asyncio.Future[dict[str, Any]] | None = None
        self._permission_tasks: dict[str, asyncio.Task[None]] = {}
        self._seen_tool_ids: set[str] = set()
        self._tool_arguments: dict[str, Any] = {}
        self._inflight_tasks: set[str] = set()
        self._auth_failures = 0
        self._saw_text_delta = False
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._closed = False

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    async def start(self) -> None:
        if self.running:
            return
        if self._closed:
            raise RuntimeError("Persistent Claude CLI session is closed")

        workspace = Path(config.get_workspace_cwd())
        skills_dirs = config.get_claude_skills_dirs()
        plugin_root = _ensure_skills_plugin(skills_dirs=skills_dirs)
        extra_dirs = _extra_add_dirs(workspace, skills_dirs)
        model = (
            self.custom_agent.model
            if self.custom_agent is not None and self.custom_agent.model
            else self.model
        )
        argv = _build_cli_argv(
            self.cli_path,
            model,
            plugin_root,
            extra_dirs=extra_dirs,
            custom_agent=self.custom_agent,
        )
        self.process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(workspace),
            env=_cli_env(),
            limit=STREAM_LIMIT,
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._stderr_loop())

        try:
            initialized = await self._control_request(
                {"subtype": "initialize", "hooks": None},
                timeout=_CONTROL_TIMEOUT_SECONDS,
            )
            if initialized.get("subtype") != "success":
                raise RuntimeError(
                    f"Claude CLI initialization returned {initialized!r}"
                )
            print(
                f"[claude-cli-persistent] started pid={self.process.pid}; "
                f"cwd={workspace}; skills="
                f"{sum(config.count_skill_packages(path) for path in skills_dirs)} from "
                f"{', '.join(str(path) for path in skills_dirs)}; MCP="
                f"{', '.join(str(path) for path in config.get_claude_mcp_config_files())}; "
                f"custom_agent={self.custom_agent.slug if self.custom_agent else 'none'}",
                flush=True,
            )
        except BaseException:
            await self.close()
            raise

    async def _write(self, message: dict[str, Any]) -> None:
        process = self.process
        if process is None or process.returncode is not None or process.stdin is None:
            raise RuntimeError("Persistent Claude CLI process is not running")
        encoded = (json.dumps(message, separators=(",", ":")) + "\n").encode()
        async with self._write_lock:
            process.stdin.write(encoded)
            await process.stdin.drain()

    async def _control_request(
        self, request: dict[str, Any], *, timeout: float
    ) -> dict[str, Any]:
        self._next_request_id += 1
        request_id = f"visualizer_{self._next_request_id}"
        future: asyncio.Future[dict[str, Any]] = (
            asyncio.get_running_loop().create_future()
        )
        self._pending_control[request_id] = future
        try:
            await self._write(
                {
                    "type": "control_request",
                    "request_id": request_id,
                    "request": request,
                }
            )
            message = await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending_control.pop(request_id, None)

        response = message.get("response")
        if not isinstance(response, dict):
            raise RuntimeError("Claude CLI returned an invalid control response")
        if response.get("subtype") == "error":
            raise RuntimeError(
                f"Claude CLI {request.get('subtype')} failed: "
                f"{response.get('error') or 'unknown error'}"
            )
        return response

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
                        "[claude-cli-persistent] ignored non-JSON stdout: "
                        f"{raw.decode(errors='replace').rstrip()}",
                        flush=True,
                    )
                    continue
                if not isinstance(message, dict):
                    continue
                message_type = message.get("type")
                if message_type == "control_response":
                    self._handle_control_response(message)
                elif message_type == "control_request":
                    self._start_permission_request(message)
                elif message_type == "control_cancel_request":
                    self._cancel_permission_request(message)
                else:
                    self._handle_provider_message(message)
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            failure = exc
        finally:
            if failure is not None:
                # The child is normally still alive here, so the failure has to
                # be reported without awaiting an exit that will never come.
                print(
                    f"[claude-cli-persistent] stdout reader failed: "
                    f"{type(failure).__name__}: {failure}",
                    flush=True,
                )
                self._fail_pending(failure)
                # Nobody drains stdout any more, so the session is dead weight;
                # drop it so the next turn starts a fresh process.
                if process.returncode is None:
                    with suppress(Exception):
                        process.kill()
            else:
                # Clean EOF on stdout means the child is already on its way out.
                if process.returncode is None:
                    with suppress(Exception):
                        await process.wait()
                if not self._closed:
                    self._fail_pending(
                        RuntimeError(
                            "Persistent Claude CLI process exited unexpectedly "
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
                    f"[claude-cli-persistent] "
                    f"{raw.decode(errors='replace').rstrip()}",
                    flush=True,
                )
        except asyncio.CancelledError:
            raise

    def _handle_control_response(self, message: dict[str, Any]) -> None:
        response = message.get("response")
        if not isinstance(response, dict):
            return
        request_id = response.get("request_id")
        if not isinstance(request_id, str):
            return
        future = self._pending_control.get(request_id)
        if future is not None and not future.done():
            future.set_result(message)

    def _start_permission_request(self, message: dict[str, Any]) -> None:
        request_id = message.get("request_id")
        request = message.get("request")
        if not isinstance(request_id, str) or not isinstance(request, dict):
            return
        if request.get("subtype") != "can_use_tool":
            task = asyncio.create_task(
                self._send_control_error(
                    request_id,
                    f"Unsupported Claude CLI control request: {request.get('subtype')}",
                )
            )
        else:
            task = asyncio.create_task(self._handle_permission(request_id, request))
        self._permission_tasks[request_id] = task
        task.add_done_callback(
            lambda _task, rid=request_id: self._permission_tasks.pop(rid, None)
        )

    def _cancel_permission_request(self, message: dict[str, Any]) -> None:
        request_id = message.get("request_id")
        if isinstance(request_id, str):
            task = self._permission_tasks.get(request_id)
            if task is not None and not task.done():
                task.cancel()

    async def _send_control_error(self, request_id: str, error: str) -> None:
        await self._write(
            {
                "type": "control_response",
                "response": {
                    "subtype": "error",
                    "request_id": request_id,
                    "error": error,
                },
            }
        )

    async def _handle_ask_user_question(
        self, tool_input: dict[str, Any]
    ) -> dict[str, Any]:
        """Surface AskUserQuestion as an MCQ prompt (not Deny/Allow/Approve)."""
        questions = tool_input.get("questions")
        if not isinstance(questions, list):
            questions = []
        decision = await pb.request_permission(
            self.gui_session_id,
            {
                "kind": "ask_user_question",
                "tool_name": "AskUserQuestion",
                "tool_input": tool_input,
                "questions": questions,
                "intention": "Claude needs your input to continue",
            },
        )
        action = str(decision.get("action") or "deny")
        if action not in {"approve_once", "approve_all"}:
            return {
                "behavior": "deny",
                "message": decision.get("feedback")
                or "User dismissed the question.",
            }
        answers = decision.get("answers")
        if not isinstance(answers, dict):
            answers = {}
        return {
            "behavior": "allow",
            "updatedInput": {
                "questions": questions,
                "answers": answers,
            },
        }

    async def _handle_permission(
        self, request_id: str, request: dict[str, Any]
    ) -> None:
        tool_name = str(request.get("tool_name") or "Claude CLI action")
        tool_input = request.get("input")
        if not isinstance(tool_input, dict):
            tool_input = {}

        try:
            if tool_name == "AskUserQuestion":
                response_data = await self._handle_ask_user_question(
                    tool_input
                )
            elif pb.is_exempt_tool(tool_name):
                response_data = {
                    "behavior": "allow",
                    "updatedInput": tool_input,
                }
            else:
                payload = {
                    "kind": "tool",
                    "tool_name": tool_name,
                    "tool_input": tool_input,
                    "intention": (
                        request.get("title")
                        or request.get("display_name")
                        or f"Use tool: {tool_name}"
                    ),
                }
                if request.get("description"):
                    payload["description"] = request["description"]
                decision = await pb.request_permission(
                    self.gui_session_id, payload
                )
                action = str(decision.get("action") or "deny")
                feedback = decision.get("feedback")

                if action in {"approve_once", "approve_all"}:
                    response_data = {
                        "behavior": "allow",
                        "updatedInput": tool_input,
                    }
                    suggestions = request.get("permission_suggestions")
                    if action == "approve_all" and isinstance(suggestions, list):
                        response_data["updatedPermissions"] = suggestions
                else:
                    response_data = {
                        "behavior": "deny",
                        "message": feedback or "User denied the request.",
                    }
            await self._write(
                {
                    "type": "control_response",
                    "response": {
                        "subtype": "success",
                        "request_id": request_id,
                        "response": response_data,
                    },
                }
            )
        except asyncio.CancelledError:
            with suppress(Exception):
                await self._write(
                    {
                        "type": "control_response",
                        "response": {
                            "subtype": "success",
                            "request_id": request_id,
                            "response": {
                                "behavior": "deny",
                                "message": "Request interrupted.",
                                "interrupt": True,
                            },
                        },
                    }
                )
            raise
        except BaseException as exc:
            with suppress(Exception):
                await self._send_control_error(request_id, str(exc))

    def _queue_event(self, event_type: str, content: str) -> None:
        queue = self._event_queue
        if queue is None:
            return
        # ``interrupted`` is a signal, not a text payload; empty content is valid.
        if content or event_type == "interrupted":
            queue.put_nowait({"type": event_type, "content": content})

    def _emit_tool(self, block: dict[str, Any]) -> None:
        tool_id = str(block.get("id") or "")
        tool_input = json_safe(block.get("input") or {})
        if tool_id and tool_id in self._seen_tool_ids:
            if self._tool_arguments.get(tool_id) == tool_input:
                return
        if tool_id:
            self._seen_tool_ids.add(tool_id)
            self._tool_arguments[tool_id] = tool_input
        name = str(block.get("name") or "tool")
        title = name
        if (
            isinstance(tool_input, dict)
            and "execute_tcl" in name
            and "command" in tool_input
        ):
            title = f"{name} (Tcl: {tool_input['command']})"
        elif name == "Skill" and isinstance(tool_input, dict) and tool_input.get("skill"):
            title = f"Skill ({tool_input['skill']})"
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                tool_call_event(
                    tool_call_id=tool_id,
                    name=name,
                    title=title,
                    arguments=tool_input,
                )
            )

    def _emit_tool_results(self, message: dict[str, Any]) -> None:
        body = message.get("message")
        blocks = body.get("content") if isinstance(body, dict) else None
        if not isinstance(blocks, list) or self._event_queue is None:
            return
        for block in blocks:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                continue
            output = extract_tool_output(
                block.get("content"),
                message.get("tool_use_result"),
            )
            is_error = bool(block.get("is_error"))
            self._event_queue.put_nowait(
                tool_result_event(
                    tool_call_id=str(block.get("tool_use_id") or ""),
                    output=output,
                    error=output if is_error else None,
                )
            )

    def _track_task_lifecycle(self, message: dict[str, Any]) -> None:
        """Keep the GUI turn open while delegated Claude tasks are still running."""
        subtype = message.get("subtype")
        task_id = message.get("task_id")
        if not task_id:
            return
        task_id = str(task_id)
        if subtype == "task_started":
            if message.get("task_type") in _DEFERRING_TASK_TYPES:
                self._inflight_tasks.add(task_id)
        elif subtype == "task_notification":
            self._inflight_tasks.discard(task_id)
        elif subtype == "task_updated":
            patch = message.get("patch")
            status = patch.get("status") if isinstance(patch, dict) else None
            if status in _TERMINAL_TASK_STATUSES:
                self._inflight_tasks.discard(task_id)

    def _handle_api_retry(self, message: dict[str, Any]) -> None:
        """Report gateway retries; stop the turn when the credential is refused."""
        try:
            status = int(message.get("error_status"))
        except (TypeError, ValueError):
            status = 0
        detail = str(message.get("error") or "api error")
        print(
            f"[claude-cli-persistent] API retry {message.get('attempt')}/"
            f"{message.get('max_retries')} status={status or '?'} ({detail})",
            flush=True,
        )
        if status not in _AUTH_ERROR_STATUSES:
            return

        self._auth_failures += 1
        if self._auth_failures != _MAX_AUTH_RETRIES:
            return

        self._queue_event(
            "error",
            f"Claude endpoint rejected the credentials (HTTP {status}: {detail}). "
            "Check ANTHROPIC_API_KEY / ANTHROPIC_BASE_URL for this agent.",
        )
        done = self._turn_done
        if done is not None and not done.done():
            done.set_result({"type": "result", "subtype": "auth_failed"})
        if self.running:
            # Stop the CLI's remaining backoff retries for this turn.
            asyncio.create_task(self.cancel())

    def _handle_provider_message(self, message: dict[str, Any]) -> None:
        message_type = message.get("type")
        if message_type == "stream_event":
            event = message.get("event")
            if not isinstance(event, dict):
                return
            if event.get("type") == "content_block_delta":
                delta = event.get("delta")
                if not isinstance(delta, dict):
                    return
                if delta.get("type") == "text_delta":
                    text = str(delta.get("text") or "")
                    if text:
                        self._saw_text_delta = True
                        self._queue_event("text", text)
                elif delta.get("type") == "thinking_delta":
                    self._queue_event(
                        "reasoning", str(delta.get("thinking") or "")
                    )
            elif event.get("type") == "content_block_start":
                block = event.get("content_block")
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    self._emit_tool(block)
            return

        if message_type == "assistant":
            body = message.get("message")
            blocks = body.get("content") if isinstance(body, dict) else None
            if not isinstance(blocks, list):
                return
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    self._emit_tool(block)
                elif block.get("type") == "text" and not self._saw_text_delta:
                    self._queue_event("text", str(block.get("text") or ""))
            return

        if message_type == "user":
            self._emit_tool_results(message)
            return

        if message_type == "system":
            self._track_task_lifecycle(message)
            if message.get("subtype") == "api_retry":
                self._handle_api_retry(message)
                return
            if message.get("subtype") == "init":
                session_id = message.get("session_id")
                if isinstance(session_id, str) and session_id:
                    self.claude_session_id = session_id
                mcp_servers = message.get("mcp_servers")
                print(
                    f"[claude-cli-persistent] session={self.claude_session_id}; "
                    f"auth={message.get('apiKeySource')}; MCP={mcp_servers}",
                    flush=True,
                )
            return

        if message_type == "result":
            if message.get("is_error"):
                errors = message.get("errors")
                content = (
                    "; ".join(str(item) for item in errors)
                    if isinstance(errors, list)
                    else str(message.get("result") or message.get("subtype") or "Claude CLI error")
                )
                self._queue_event("error", content)
            elif self._inflight_tasks:
                print(
                    "[claude-cli-persistent] result received with "
                    f"{len(self._inflight_tasks)} delegated task(s) still running; "
                    "keeping the GUI turn open",
                    flush=True,
                )
                return
            done = self._turn_done
            if done is not None and not done.done():
                done.set_result(message)
            return

        if message_type == "error":
            content = str(message.get("error") or "Claude CLI protocol error")
            self._queue_event("error", content)
            done = self._turn_done
            if done is not None and not done.done():
                done.set_exception(RuntimeError(content))

    def _fail_pending(self, error: BaseException) -> None:
        for future in tuple(self._pending_control.values()):
            if not future.done():
                future.set_exception(error)
        done = self._turn_done
        if done is not None and not done.done():
            done.set_exception(error)
        self._queue_event("error", str(error))

    async def _drain_turn(
        self,
        queue: "asyncio.Queue[dict[str, Any]]",
        done: "asyncio.Future[dict[str, Any]]",
    ):
        """Yield raw queue events until the turn's ``result`` message arrives."""
        while not done.done() or not queue.empty():
            if not queue.empty():
                yield queue.get_nowait()
                continue
            queue_task = asyncio.create_task(queue.get())
            completed, _ = await asyncio.wait(
                (done, queue_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if queue_task in completed:
                yield queue_task.result()
            else:
                queue_task.cancel()
                with suppress(asyncio.CancelledError):
                    await queue_task

    async def stream_prompt(self, prompt: str):
        if not self.running:
            raise RuntimeError("Persistent Claude CLI process is not running")

        _cleanup_suspended_claude_cli_stream(self.gui_session_id)

        await self._prompt_lock.acquire()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._event_queue = queue
        self._turn_done = asyncio.get_running_loop().create_future()
        self._seen_tool_ids.clear()
        self._tool_arguments.clear()
        self._auth_failures = 0
        self._saw_text_delta = False
        pb.register_stream_queue(self.gui_session_id, queue)
        done = self._turn_done
        suspended = False
        try:
            await self._write(_user_message(prompt, self.gui_session_id))
            async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
                async for event in self._drain_turn(queue, done):
                    if event.get("type") == "_stream_end":
                        suspended = True
                        _suspended_claude_cli_streams[self.gui_session_id] = {
                            "agent": self,
                            "queue": queue,
                            "done": done,
                        }
                        print(
                            f"[claude-cli-persistent] stream suspended for permission "
                            f"approval (session {self.gui_session_id})",
                            flush=True,
                        )
                        return
                    yield event
            await done
        finally:
            if not suspended:
                if not done.done():
                    with suppress(Exception):
                        await self.cancel()
                pb.unregister_stream_queue(self.gui_session_id, queue)
                if self._event_queue is queue:
                    self._event_queue = None
                self._turn_done = None
                self._prompt_lock.release()

    async def cancel(self) -> None:
        if not self.running:
            return
        tasks = tuple(self._permission_tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task
        with suppress(Exception):
            await self._control_request(
                {"subtype": "interrupt"}, timeout=5.0
            )
        self._inflight_tasks.clear()
        done = self._turn_done
        if done is not None and not done.done():
            done.set_result({"type": "result", "subtype": "interrupted"})
        self._queue_event("interrupted", "")
        print(
            f"[claude-cli-persistent] interrupted turn; "
            f"pid={self.process.pid} remains running",
            flush=True,
        )

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        process = self.process
        if process is None:
            return

        if process.stdin is not None and not process.stdin.is_closing():
            process.stdin.close()
            with suppress(Exception):
                await process.stdin.wait_closed()
        if process.returncode is None:
            try:
                await asyncio.wait_for(process.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    process.kill()
                    await process.wait()

        current = asyncio.current_task()
        for task in tuple(self._permission_tasks.values()):
            if task is not current and not task.done():
                task.cancel()
        for task in (self._reader_task, self._stderr_task):
            if task is not None and task is not current and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self._fail_pending(RuntimeError("Persistent Claude CLI session closed"))
        self.process = None
        self.claude_session_id = None


async def create_claude_cli_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentClaudeCliAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_claude_custom_agent()
    )
    model = os.environ.get(
        "CLAUDE_CLI_MODEL",
        os.environ.get("CLAUDE_MODEL", config.DEFAULT_CLAUDE_MODEL),
    )
    if selected_agent is not None and selected_agent.model:
        model = selected_agent.model
    agent = PersistentClaudeCliAgent(
        session_id=session_id,
        cli_path=_resolve_cli_path(),
        model=model,
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_claude_cli_persistent_model_stream(
    agent: PersistentClaudeCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def _resume_claude_cli_stream(session_id: str):
    """Resume yielding events after a permission decision for the given session."""
    state = _suspended_claude_cli_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")

    agent: PersistentClaudeCliAgent = state["agent"]
    queue = state["queue"]
    done = state["done"]
    suspended = False
    try:
        async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
            async for event in agent._drain_turn(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    _suspended_claude_cli_streams[session_id] = state
                    return
                yield event
        await done
    finally:
        if not suspended:
            if not done.done():
                with suppress(Exception):
                    await agent.cancel()
            pb.unregister_stream_queue(session_id, queue)
            if agent._event_queue is queue:
                agent._event_queue = None
            agent._turn_done = None
            agent._prompt_lock.release()


async def invoke_claude_cli_persistent_resume_stream(session_id: str):
    async for event in _resume_claude_cli_stream(session_id):
        yield event


async def invoke_claude_cli_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentClaudeCliAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    parts: list[str] = []
    async for event in agent.stream_prompt(prompt):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})


async def cancel_claude_cli_persistent_stream(
    agent: PersistentClaudeCliAgent,
) -> None:
    await agent.cancel()
