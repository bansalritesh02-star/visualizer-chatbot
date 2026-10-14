"""Persistent Codex CLI backend using ``codex app-server`` over stdio.

Starts one long-lived ``codex app-server --stdio`` child when the GUI session
is created and reuses that process + thread for every chat turn.

Wire format is JSON-RPC 2.0 *without* the ``"jsonrpc":"2.0"`` header (Codex
app-server convention). See https://developers.openai.com/codex/app-server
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

from . import config
from . import custom_agents
from . import permission_bridge as pb
from . import user_question_prompts as uq
from .jsonl_stream import STREAM_LIMIT, read_line
from .tool_events import extract_tool_output, parse_json_arguments, tool_call_event, tool_result_event

_RPC_TIMEOUT_SECONDS = 60.0
_PROMPT_TIMEOUT_SECONDS = 1800.0
_DEFAULT_SANDBOX = "workspace-write"
_DEFAULT_APPROVAL_POLICY = "on-request"


def _is_sse_mcp(server_config: dict[str, Any], transport: str) -> bool:
    """True when the entry is (or clearly is) a legacy SSE MCP endpoint."""
    if transport == "sse":
        return True
    url = server_config.get("url")
    if isinstance(url, str) and url.split("?", 1)[0].rstrip("/").lower().endswith("/sse"):
        return True
    return False


def _canonical_transport(server_config: dict[str, Any], transport: str) -> str:
    if transport in {"streamable-http", "streamable_http"}:
        transport = "http"
    if _is_sse_mcp(server_config, transport):
        return "sse"
    return transport


SYSTEM_PROMPT = (
    "You are Codex, an AI coding agent made by OpenAI, acting as the Visualizer "
    "assistant. You have access to MCP tools that let you interact with the "
    "Questa/ModelSim Visualizer waveform viewer. The Visualizer MCP server is "
    "the one whose key contains `visualizer` (for example "
    "`questa_visualizer_server`). Its tools keep their upstream names "
    "`_execute_tcl`, `_get_state`, and `_apply_window_command`, so in Codex "
    "they appear as `mcp__<server>___execute_tcl`, "
    "`mcp__<server>___get_state`, and "
    "`mcp__<server>___apply_window_command`. Use those tools "
    "to inspect signals, waveforms, design hierarchy, and run Tcl. Use Skills "
    "when you need detailed Tcl command reference or window-specific workflows."
)

# session_id -> {"agent", "queue", "turn_done"} for a turn suspended while a
# permission decision was pending. Resumed via invoke_codex_cli_persistent_resume_stream.
_suspended_codex_streams: dict[str, dict[str, Any]] = {}


def _resolve_cli_path() -> str:
    explicit = os.environ.get("CODEX_CLI_PATH", "").strip()
    if explicit:
        if os.path.isfile(explicit) and os.access(explicit, os.X_OK):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(
            f"CODEX_CLI_PATH={explicit!r} is not an executable Codex CLI"
        )

    found = shutil.which("codex")
    if found:
        return found
    raise FileNotFoundError(
        "Codex CLI not found on PATH. Install OpenAI Codex CLI, or set "
        "CODEX_CLI_PATH to the executable."
    )


def _sandbox_mode() -> str:
    raw = os.environ.get("CODEX_CLI_SANDBOX", _DEFAULT_SANDBOX).strip()
    allowed = {"read-only", "workspace-write", "danger-full-access"}
    if raw not in allowed:
        raise ValueError(
            f"CODEX_CLI_SANDBOX={raw!r} is invalid; expected one of {sorted(allowed)}"
        )
    return raw


def _approval_policy() -> str:
    raw = os.environ.get("CODEX_CLI_APPROVAL_POLICY", _DEFAULT_APPROVAL_POLICY).strip()
    allowed = {"untrusted", "on-request", "never"}
    if raw not in allowed:
        raise ValueError(
            f"CODEX_CLI_APPROVAL_POLICY={raw!r} is invalid; "
            f"expected one of {sorted(allowed)}"
        )
    return raw


def _codex_mcp_server_key(name: str) -> str:
    """Codex drops callable tools when the MCP server key contains hyphens.

    See openai/codex#15565 / #33063: hyphenated keys load/list but never
    appear as ``mcp__…`` tools. Normalize to underscores for Codex only.
    """
    sanitized = "".join(
        ch if (ch.isalnum() or ch == "_") else "_" for ch in name.strip()
    )
    while "__" in sanitized:
        sanitized = sanitized.replace("__", "_")
    return sanitized.strip("_") or "mcp_server"


def _mcp_servers_for_codex(
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> dict[str, dict[str, Any]]:
    """Convert ``.codex/config.toml`` / bundled mcp.json into ``mcp_servers``.

    Codex project MCP lives in ``<cwd>/.codex/config.toml`` (not
    ``.vscode/mcp.json``) when that file exists; otherwise the bundled
    Visualizer ``mcp.json`` is used alone. Codex app-server speaks stdio and
    streamable-HTTP. Servers are launched from their own ``command``/``args``
    or ``url``. Legacy SSE entries are rejected.
    """
    if os.environ.get("CODEX_CLI_SKIP_MCP", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        return {}

    mcp_files = config.get_codex_mcp_config_files()
    print(
        "[codex] MCP source: "
        f"{', '.join(str(path) for path in mcp_files) or '(none)'}",
        flush=True,
    )

    servers = custom_agents.merge_agent_mcp_servers(
        config.load_codex_mcp_servers(), custom_agent
    )
    result: dict[str, dict[str, Any]] = {}
    renamed: list[str] = []
    for name, server_config in servers.items():
        transport = _canonical_transport(
            server_config,
            str(
                server_config.get("type") or server_config.get("transport") or "http"
            ).lower(),
        )

        entry: dict[str, Any] = {}
        if transport == "sse":
            raise ValueError(
                f"MCP server {name!r} uses SSE, which Codex does not speak. "
                "Configure it as stdio or streamable HTTP."
            )
        elif transport == "http":
            url = server_config.get("url")
            if not isinstance(url, str) or not url:
                raise ValueError(f"MCP server {name!r} requires a URL")
            entry["url"] = url
            headers = server_config.get("headers")
            if isinstance(headers, dict) and headers:
                entry["http_headers"] = {
                    str(key): str(value) for key, value in headers.items()
                }
        elif transport == "stdio":
            command = server_config.get("command")
            if not isinstance(command, str) or not command:
                raise ValueError(f"MCP server {name!r} requires a command")
            entry["command"] = command
            if server_config.get("args"):
                entry["args"] = [str(arg) for arg in server_config["args"]]
            env = server_config.get("env") or {}
            if isinstance(env, dict) and env:
                entry["env"] = {str(key): str(value) for key, value in env.items()}
        else:
            raise ValueError(
                f"Unsupported MCP transport {transport!r} for server {name!r}"
            )

        if "enabled" in server_config:
            entry["enabled"] = bool(server_config["enabled"])
        entry.setdefault("startup_timeout_sec", 15)

        codex_name = _codex_mcp_server_key(name)
        if codex_name != name:
            renamed.append(f"{name} -> {codex_name}")
        if codex_name in result:
            print(
                f"[codex] WARNING: MCP server key {codex_name!r} already set; "
                f"overriding with {name!r}",
                flush=True,
            )
        result[codex_name] = entry

    if renamed:
        print(
            "[codex] sanitized hyphenated MCP server keys for callable tools: "
            f"{', '.join(renamed)}",
            flush=True,
        )
    return result


def _build_cli_argv(cli_path: str) -> list[str]:
    # Model is selected on thread/start (and optionally via -c); app-server
    # itself does not take a top-level --model flag.
    return [cli_path, "app-server", "--stdio"]


def _approval_decision(action: str) -> str:
    if action == "approve_all":
        return "acceptForSession"
    if action in {"approve_once", "approve"}:
        return "accept"
    return "decline"


def _cleanup_suspended_codex_stream(session_id: str) -> None:
    state = _suspended_codex_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)
    agent: PersistentCodexCliAgent | None = state.get("agent")
    if agent is not None and agent._prompt_lock.locked():
        agent._prompt_lock.release()


class PersistentCodexCliAgent:
    """One persistent Codex app-server process and conversation thread."""

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        model: str | None,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        self.gui_session_id = session_id
        self.cli_path = cli_path
        self.model = model
        self.custom_agent = custom_agent
        self.process: asyncio.subprocess.Process | None = None
        self.thread_id: str | None = None
        self._active_turn_id: str | None = None

        self._next_request_id = 0
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._write_lock = asyncio.Lock()
        self._prompt_lock = asyncio.Lock()
        self._event_queue: asyncio.Queue[dict[str, Any]] | None = None
        self._turn_done: asyncio.Future[dict[str, Any]] | None = None
        self._tool_items: dict[str, dict[str, Any]] = {}
        self._server_request_tasks: dict[Any, asyncio.Task[None]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._closed = False
        self._custom_agent_turn_count = 0
        # Codex can emit multiple agentMessage items per turn (commentary /
        # partial_answer / final_answer). Track which one we stream so the UI
        # does not concatenate duplicate drafts.
        self._active_agent_message_id: str | None = None
        self._agent_message_delta_ids: set[str] = set()
        self._agent_message_phases: dict[str, str | None] = {}

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    async def start(self) -> None:
        if self.running:
            return
        if self._closed:
            raise RuntimeError("Persistent Codex CLI session is closed")

        workspace = Path(config.get_workspace_cwd())
        skills_dirs = [
            path for path in config.get_codex_skills_dirs() if path.is_dir()
        ]
        mcp_config_files = config.get_codex_mcp_config_files()
        mcp_servers = _mcp_servers_for_codex(self.custom_agent)
        model = self.model
        if self.custom_agent and self.custom_agent.model:
            model = self.custom_agent.model

        argv = _build_cli_argv(self.cli_path)
        developer_instructions = custom_agents.build_claude_system_prompt(
            SYSTEM_PROMPT, self.custom_agent
        )

        skills_label = ", ".join(str(path) for path in skills_dirs) or "(none)"
        mcp_label = ", ".join(str(path) for path in mcp_config_files)
        skill_count = sum(
            config.count_skill_packages(path) for path in skills_dirs
        )
        print(
            f"[codex-cli-persistent] cwd={workspace}; merge="
            f"{'on' if config.merge_workspace_resources() else 'off'}; "
            f"skills: {skill_count} packages from {skills_label}; "
            f"mcp={mcp_label}; sandbox={_sandbox_mode()}; "
            f"approval={_approval_policy()}",
            flush=True,
        )
        if self.custom_agent is not None:
            print(
                f"[codex-cli-persistent] custom agent: {self.custom_agent.slug} "
                f"({self.custom_agent.name}) from {self.custom_agent.source_path}",
                flush=True,
            )

        self.process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(workspace),
            env=os.environ.copy(),
            limit=STREAM_LIMIT,
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._stderr_loop())

        try:
            await self._request(
                "initialize",
                {
                    "clientInfo": {
                        "name": "visualizer-chatbot",
                        "title": "Visualizer Chatbot",
                        "version": "0.1.0",
                    }
                },
                timeout=_RPC_TIMEOUT_SECONDS,
            )
            await self._notify("initialized", {})

            thread_params: dict[str, Any] = {
                "cwd": str(workspace),
                "approvalPolicy": _approval_policy(),
                "sandbox": _sandbox_mode(),
                "ephemeral": True,
                "serviceName": "visualizer-chatbot",
                "developerInstructions": developer_instructions,
            }
            if model:
                thread_params["model"] = model
            if mcp_servers:
                thread_params["config"] = {"mcp_servers": mcp_servers}

            # Bridge connects to Visualizer SSE during MCP startup; allow extra time.
            thread = await self._request(
                "thread/start",
                thread_params,
                timeout=max(_RPC_TIMEOUT_SECONDS, 90.0),
            )
            thread_obj = thread.get("thread")
            if not isinstance(thread_obj, dict):
                raise RuntimeError("Codex thread/start returned no thread")
            thread_id = thread_obj.get("id")
            if not isinstance(thread_id, str) or not thread_id:
                raise RuntimeError("Codex thread/start returned no thread id")
            self.thread_id = thread_id

            if mcp_servers:
                await self._log_mcp_status(thread_id)

            if skills_dirs:
                extra_roots = [
                    str(path.resolve()) for path in skills_dirs
                ]
                try:
                    await self._request(
                        "skills/extraRoots/set",
                        {"extraRoots": extra_roots},
                        timeout=_RPC_TIMEOUT_SECONDS,
                    )
                    listed = await self._request(
                        "skills/list",
                        {
                            "cwds": [str(workspace.resolve())],
                            "forceReload": True,
                        },
                        timeout=_RPC_TIMEOUT_SECONDS,
                    )
                    count: int | str = "?"
                    if isinstance(listed, dict):
                        entries = listed.get("data")
                        if isinstance(entries, list):
                            count = sum(
                                len(entry.get("skills") or [])
                                for entry in entries
                                if isinstance(entry, dict)
                            )
                    print(
                        f"[codex-cli-persistent] skills/extraRoots/set "
                        f"roots={extra_roots}; listed={count}",
                        flush=True,
                    )
                except Exception as exc:
                    print(
                        f"[codex-cli-persistent] WARNING: failed to load "
                        f"skills roots {extra_roots}: {exc}",
                        flush=True,
                    )

            print(
                f"[codex-cli-persistent] started pid={self.process.pid} "
                f"thread={self.thread_id} cwd={workspace}",
                flush=True,
            )
        except BaseException:
            await self.close()
            raise

    async def _log_mcp_status(self, thread_id: str) -> None:
        """Poll Codex MCP inventory so Visualizer bridge failures show in logs."""
        deadline = asyncio.get_running_loop().time() + 45.0
        last_summary = ""
        while asyncio.get_running_loop().time() < deadline:
            try:
                status = await self._request(
                    "mcpServerStatus/list",
                    {"threadId": thread_id, "detail": "full"},
                    timeout=15.0,
                )
            except Exception as exc:
                print(
                    f"[codex-cli-persistent] WARNING: mcpServerStatus/list "
                    f"failed: {exc}",
                    flush=True,
                )
                return

            rows = status.get("data") if isinstance(status, dict) else None
            if not isinstance(rows, list):
                await asyncio.sleep(0.5)
                continue

            parts: list[str] = []
            visualizer_ready = False
            for row in rows:
                if not isinstance(row, dict):
                    continue
                name = str(row.get("name") or "?")
                runtime = str(row.get("runtimeStatus") or row.get("status") or "?")
                tools = row.get("tools")
                tool_names: list[str] = []
                if isinstance(tools, dict):
                    tool_names = sorted(str(key) for key in tools)
                elif isinstance(tools, list):
                    tool_names = sorted(
                        str(item.get("name") or item)
                        for item in tools
                        if isinstance(item, (dict, str))
                    )
                parts.append(
                    f"{name}[{runtime}]:{','.join(tool_names) or '(no tools)'}"
                )
                if "visualizer" in name and runtime.lower() in {
                    "connected",
                    "ready",
                    "ok",
                }:
                    visualizer_ready = True

            summary = " | ".join(parts) if parts else "(none yet)"
            if summary != last_summary:
                print(
                    f"[codex-cli-persistent] MCP status: {summary}",
                    flush=True,
                )
                last_summary = summary

            if visualizer_ready or (
                parts
                and all(
                    "starting" not in part.lower() for part in parts
                )
            ):
                if not any("visualizer" in part for part in parts):
                    print(
                        "[codex-cli-persistent] WARNING: "
                        "questa_visualizer_service not in MCP status — "
                        "Visualizer Tcl tools will be unavailable",
                        flush=True,
                    )
                return
            await asyncio.sleep(0.5)

        print(
            f"[codex-cli-persistent] WARNING: timed out waiting for MCP ready; "
            f"last status: {last_summary or '(empty)'}",
            flush=True,
        )

    async def _write(self, message: dict[str, Any]) -> None:
        process = self.process
        if process is None or process.returncode is not None or process.stdin is None:
            raise RuntimeError("Persistent Codex CLI process is not running")
        # Codex app-server omits the jsonrpc header on the wire.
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
        try:
            await self._write(
                {"id": request_id, "method": method, "params": params}
            )
            try:
                message = await asyncio.wait_for(future, timeout=timeout)
            except asyncio.TimeoutError as exc:
                raise RuntimeError(
                    f"Codex app-server {method} timed out after {timeout:.0f}s. "
                    "If this was thread/start, check MCP config (Codex does not "
                    "support SSE MCP URLs) and Codex auth/model settings."
                ) from exc
        finally:
            self._pending.pop(request_id, None)

        error = message.get("error")
        if error is not None:
            if isinstance(error, dict):
                detail = error.get("message") or str(error)
                if error.get("data"):
                    detail = f"{detail}: {error['data']}"
            else:
                detail = str(error)
            raise RuntimeError(f"Codex app-server {method} failed: {detail}")
        result = message.get("result")
        return result if isinstance(result, dict) else {}

    async def _notify(self, method: str, params: dict[str, Any]) -> None:
        await self._write({"method": method, "params": params})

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
                        "[codex-cli-persistent] ignored non-JSON stdout: "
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
                elif method and request_id is not None:
                    task = asyncio.create_task(self._handle_server_request(message))
                    self._server_request_tasks[request_id] = task
                    task.add_done_callback(
                        lambda _task, rid=request_id: self._server_request_tasks.pop(
                            rid, None
                        )
                    )
                elif isinstance(method, str):
                    self._handle_notification(method, message.get("params"))
        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            failure = exc
        finally:
            if failure is not None:
                print(
                    f"[codex-cli-persistent] stdout reader failed: "
                    f"{type(failure).__name__}: {failure}",
                    flush=True,
                )
                self._fail_pending(failure)
                if process.returncode is None:
                    with suppress(Exception):
                        process.kill()
            else:
                if process.returncode is None:
                    with suppress(Exception):
                        await process.wait()
                if not self._closed:
                    self._fail_pending(
                        RuntimeError(
                            "Persistent Codex CLI process exited unexpectedly "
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
                    f"[codex-cli-persistent] {raw.decode(errors='replace').rstrip()}",
                    flush=True,
                )
        except asyncio.CancelledError:
            raise

    def _fail_pending(self, error: BaseException) -> None:
        for future in tuple(self._pending.values()):
            if not future.done():
                future.set_exception(error)
        done = self._turn_done
        if done is not None and not done.done():
            done.set_exception(error)
        queue = self._event_queue
        if queue is not None:
            queue.put_nowait({"type": "error", "content": str(error)})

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

    def _queue_event(self, event_type: str, content: str) -> None:
        queue = self._event_queue
        if queue is None:
            return
        if content or event_type == "interrupted":
            queue.put_nowait({"type": event_type, "content": content})

    def _emit_tool_from_item(self, item: dict[str, Any], *, status: str) -> None:
        queue = self._event_queue
        if queue is None:
            return
        item_id = str(item.get("id") or "")
        item_type = str(item.get("type") or "")
        if item_type == "commandExecution":
            command = item.get("command")
            if isinstance(command, list):
                title = " ".join(str(part) for part in command)
            else:
                title = str(command or "command")
            name = "commandExecution"
            arguments = {
                "command": command,
                "cwd": item.get("cwd"),
                "commandActions": item.get("commandActions"),
            }
        elif item_type == "fileChange":
            name = "fileChange"
            changes = item.get("changes") or []
            paths = []
            if isinstance(changes, list):
                for change in changes:
                    if isinstance(change, dict) and change.get("path"):
                        paths.append(str(change["path"]))
            title = f"fileChange ({', '.join(paths)})" if paths else "fileChange"
            arguments = {"changes": changes}
        elif item_type == "mcpToolCall":
            server = str(item.get("server") or "")
            tool = str(item.get("tool") or "tool")
            name = f"{server}/{tool}" if server else tool
            title = name
            arguments = parse_json_arguments(item.get("arguments"))
            if server and pb.is_exempt_tool(f"mcp__{server}__{tool}", server):
                # Still surface the call in the UI; approval is skipped elsewhere.
                pass
        elif item_type == "dynamicToolCall":
            name = str(item.get("tool") or "tool")
            title = name
            arguments = parse_json_arguments(item.get("arguments"))
        elif item_type == "webSearch":
            name = "webSearch"
            title = f"webSearch ({item.get('query') or ''})".strip()
            arguments = {"query": item.get("query"), "action": item.get("action")}
        else:
            return

        if item_id:
            self._tool_items[item_id] = dict(item)
        queue.put_nowait(
            tool_call_event(
                tool_call_id=item_id,
                name=name,
                title=title,
                arguments=arguments,
                status=status,
            )
        )

    def _emit_tool_result_from_item(self, item: dict[str, Any]) -> None:
        queue = self._event_queue
        if queue is None:
            return
        item_id = str(item.get("id") or "")
        item_type = str(item.get("type") or "")
        provider_status = str(item.get("status") or "").lower()
        status = (
            "error"
            if provider_status in {"failed", "error", "declined"}
            else "completed"
            if provider_status in {"completed", "success"}
            else "running"
        )
        if item_type == "commandExecution":
            output = item.get("aggregatedOutput")
            if output is None:
                output = {
                    "exitCode": item.get("exitCode"),
                    "durationMs": item.get("durationMs"),
                }
        elif item_type == "fileChange":
            output = {"changes": item.get("changes"), "status": item.get("status")}
        elif item_type == "mcpToolCall":
            output = extract_tool_output(item.get("result"), item.get("error"))
            if item.get("error"):
                status = "error"
        elif item_type == "dynamicToolCall":
            output = extract_tool_output(
                item.get("contentItems"), item.get("success")
            )
            if item.get("success") is False:
                status = "error"
        elif item_type == "webSearch":
            output = {"query": item.get("query"), "action": item.get("action")}
        else:
            return

        queue.put_nowait(
            tool_result_event(
                tool_call_id=item_id,
                output=output,
                error=output if status == "error" else None,
                status=status,
            )
        )
        if status in {"completed", "error"} and item_id:
            self._tool_items.pop(item_id, None)

    def _handle_notification(self, method: str, params: Any) -> None:
        if not isinstance(params, dict):
            params = {}

        if method == "item/agentMessage/delta":
            item_id = str(params.get("itemId") or "")
            if not self._should_stream_agent_message(item_id):
                return
            delta = params.get("delta")
            if delta:
                self._agent_message_delta_ids.add(item_id)
                self._queue_event("text", str(delta))
            return

        if method in {
            "item/reasoning/summaryTextDelta",
            "item/reasoning/textDelta",
        }:
            delta = params.get("delta")
            if delta:
                self._queue_event("reasoning", str(delta))
            return

        if method == "item/commandExecution/outputDelta":
            delta = params.get("delta")
            item_id = str(params.get("itemId") or "")
            if delta and self._event_queue is not None and item_id:
                self._event_queue.put_nowait(
                    {
                        "type": "tool_progress",
                        "tool_call_id": item_id,
                        "content": str(delta),
                    }
                )
            return

        if method == "item/started":
            item = params.get("item")
            if isinstance(item, dict):
                item_type = item.get("type")
                if item_type == "agentMessage":
                    item_id = str(item.get("id") or "")
                    self._remember_agent_message_phase(item_id, item.get("phase"))
                elif item_type in {
                    "commandExecution",
                    "fileChange",
                    "mcpToolCall",
                    "dynamicToolCall",
                    "webSearch",
                }:
                    self._emit_tool_from_item(item, status="running")
                elif item_type == "reasoning":
                    summary = item.get("summary")
                    if isinstance(summary, str) and summary:
                        self._queue_event("reasoning", summary)
            return

        if method == "item/completed":
            item = params.get("item")
            if not isinstance(item, dict):
                return
            item_type = item.get("type")
            if item_type == "agentMessage":
                item_id = str(item.get("id") or "")
                if not self._should_stream_agent_message(
                    item_id, item.get("phase")
                ):
                    return
                if item_id in self._agent_message_delta_ids:
                    return
                text = item.get("text")
                if text:
                    self._queue_event("text", str(text))
            elif item_type == "reasoning":
                summary = item.get("summary")
                if isinstance(summary, str) and summary:
                    self._queue_event("reasoning", summary)
            elif item_type in {
                "commandExecution",
                "fileChange",
                "mcpToolCall",
                "dynamicToolCall",
                "webSearch",
            }:
                self._emit_tool_result_from_item(item)
            return

        if method == "turn/started":
            turn = params.get("turn")
            if isinstance(turn, dict) and isinstance(turn.get("id"), str):
                self._active_turn_id = turn["id"]
            return

        if method == "turn/completed":
            turn = params.get("turn") if isinstance(params.get("turn"), dict) else {}
            status = str(turn.get("status") or "")
            if status == "failed":
                error = turn.get("error") if isinstance(turn.get("error"), dict) else {}
                message = str(
                    error.get("message")
                    or error.get("additionalDetails")
                    or "Codex turn failed"
                )
                self._queue_event("error", message)
            elif status == "interrupted":
                self._queue_event("interrupted", "")
            done = self._turn_done
            if done is not None and not done.done():
                done.set_result(turn if isinstance(turn, dict) else {})
            self._active_turn_id = None
            return

        if method == "error":
            error = params.get("error") if isinstance(params.get("error"), dict) else {}
            content = str(error.get("message") or params.get("message") or "Codex error")
            self._queue_event("error", content)
            done = self._turn_done
            if done is not None and not done.done():
                done.set_exception(RuntimeError(content))
            return

        if method == "warning":
            message = params.get("message")
            if message:
                print(f"[codex-cli-persistent] warning: {message}", flush=True)

    async def _handle_server_request(self, message: dict[str, Any]) -> None:
        request_id = message["id"]
        method = message["method"]
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        try:
            if method == "item/commandExecution/requestApproval":
                result = await self._handle_command_approval(params)
            elif method == "item/fileChange/requestApproval":
                result = await self._handle_file_change_approval(params)
            elif method == "item/permissions/requestApproval":
                result = await self._handle_permissions_approval(params)
            elif method == "mcpServer/elicitation/request":
                result = await self._handle_mcp_elicitation(params)
            else:
                await self._write(
                    {
                        "id": request_id,
                        "error": {
                            "code": -32601,
                            "message": f"Unsupported Codex client method: {method}",
                        },
                    }
                )
                return
            await self._write({"id": request_id, "result": result})
        except asyncio.CancelledError:
            with suppress(Exception):
                if method in {
                    "item/commandExecution/requestApproval",
                    "item/fileChange/requestApproval",
                }:
                    await self._write(
                        {"id": request_id, "result": {"decision": "cancel"}}
                    )
                elif method == "mcpServer/elicitation/request":
                    await self._write(
                        {
                            "id": request_id,
                            "result": {"action": "cancel", "content": None},
                        }
                    )
            raise
        except BaseException as exc:
            with suppress(Exception):
                await self._write(
                    {
                        "id": request_id,
                        "error": {"code": -32603, "message": str(exc)},
                    }
                )

    async def _handle_command_approval(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        command = params.get("command")
        if isinstance(command, list):
            command_text = " ".join(str(part) for part in command)
        else:
            command_text = str(command or "")
        network = params.get("networkApprovalContext")
        if isinstance(network, dict) and network.get("host"):
            title = f"Network access: {network.get('protocol')}://{network.get('host')}"
            kind = "network"
        else:
            title = command_text or "Codex command"
            kind = "shell"
        decision = await pb.request_permission(
            self.gui_session_id,
            {
                "kind": kind,
                "title": title,
                "intention": params.get("reason") or title,
                "fullCommandText": command_text or None,
                "cwd": params.get("cwd"),
                "toolName": "commandExecution",
                "itemId": params.get("itemId"),
            },
        )
        return {"decision": _approval_decision(str(decision.get("action") or "deny"))}

    async def _handle_file_change_approval(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        item_id = str(params.get("itemId") or "")
        known = self._tool_items.get(item_id, {})
        changes = known.get("changes") if isinstance(known, dict) else None
        paths: list[str] = []
        if isinstance(changes, list):
            for change in changes:
                if isinstance(change, dict) and change.get("path"):
                    paths.append(str(change["path"]))
        title = (
            f"Apply file changes: {', '.join(paths)}"
            if paths
            else "Apply file changes"
        )
        decision = await pb.request_permission(
            self.gui_session_id,
            {
                "kind": "write",
                "title": title,
                "intention": params.get("reason") or title,
                "path": paths[0] if paths else params.get("grantRoot"),
                "toolName": "fileChange",
                "itemId": item_id,
            },
        )
        return {"decision": _approval_decision(str(decision.get("action") or "deny"))}

    async def _handle_permissions_approval(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        requested = params.get("permissions")
        if not isinstance(requested, dict):
            requested = {}
        decision = await pb.request_permission(
            self.gui_session_id,
            {
                "kind": "permissions",
                "title": params.get("reason") or "Grant Codex permissions",
                "intention": params.get("reason") or "Grant requested permissions",
                "toolName": "request_permissions",
                "itemId": params.get("itemId"),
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

    async def _handle_mcp_elicitation(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        server_name = str(params.get("serverName") or "mcp")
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
                self.gui_session_id,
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
            self.gui_session_id,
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

    def _prepare_prompt(self, prompt: str) -> str:
        if self.custom_agent is None:
            return prompt
        self._custom_agent_turn_count += 1
        return custom_agents.apply_prompt_context(
            self.custom_agent,
            prompt,
            turn_index=self._custom_agent_turn_count,
        )

    async def _drain_turn(
        self,
        queue: asyncio.Queue[dict[str, Any]],
        done: asyncio.Future[dict[str, Any]],
    ):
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
        if not self.running or self.thread_id is None:
            raise RuntimeError("Persistent Codex CLI process is not running")

        _cleanup_suspended_codex_stream(self.gui_session_id)
        effective_prompt = self._prepare_prompt(prompt)

        await self._prompt_lock.acquire()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._event_queue = queue
        self._turn_done = asyncio.get_running_loop().create_future()
        self._reset_agent_message_stream_state()
        self._tool_items.clear()
        pb.register_stream_queue(self.gui_session_id, queue)
        done = self._turn_done
        suspended = False
        try:
            turn = await self._request(
                "turn/start",
                {
                    "threadId": self.thread_id,
                    "input": [{"type": "text", "text": effective_prompt}],
                },
                timeout=_PROMPT_TIMEOUT_SECONDS,
            )
            turn_obj = turn.get("turn")
            if isinstance(turn_obj, dict) and isinstance(turn_obj.get("id"), str):
                self._active_turn_id = turn_obj["id"]

            async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
                async for event in self._drain_turn(queue, done):
                    if event.get("type") == "_stream_end":
                        suspended = True
                        _suspended_codex_streams[self.gui_session_id] = {
                            "agent": self,
                            "queue": queue,
                            "done": done,
                        }
                        print(
                            "[codex-cli-persistent] stream suspended for permission "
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
        if not self.running or self.thread_id is None:
            return
        permission_tasks = tuple(self._server_request_tasks.values())
        for task in permission_tasks:
            if not task.done():
                task.cancel()
        for task in permission_tasks:
            with suppress(asyncio.CancelledError):
                await task

        turn_id = self._active_turn_id
        if not turn_id:
            return
        with suppress(Exception):
            await self._request(
                "turn/interrupt",
                {"threadId": self.thread_id, "turnId": turn_id},
                timeout=5.0,
            )
        done = self._turn_done
        if done is not None and not done.done():
            done.set_result({"status": "interrupted"})
        self._queue_event("interrupted", "")
        print(
            f"[codex-cli-persistent] interrupted turn; "
            f"pid={self.process.pid if self.process else '?'} remains running",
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
        self._fail_pending(RuntimeError("Persistent Codex CLI session closed"))
        self.process = None
        self.thread_id = None
        self._active_turn_id = None


async def create_codex_cli_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCodexCliAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_codex_custom_agent()
    )
    model = os.environ.get("CODEX_CLI_MODEL", "").strip() or None
    if selected_agent and selected_agent.model:
        model = selected_agent.model
    agent = PersistentCodexCliAgent(
        session_id=session_id,
        cli_path=_resolve_cli_path(),
        model=model,
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_codex_cli_persistent_model_stream(
    agent: PersistentCodexCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def _resume_codex_stream(session_id: str):
    state = _suspended_codex_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")

    agent: PersistentCodexCliAgent = state["agent"]
    queue = state["queue"]
    done = state["done"]
    suspended = False
    try:
        async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
            async for event in agent._drain_turn(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    _suspended_codex_streams[session_id] = state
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


async def invoke_codex_cli_persistent_resume_stream(session_id: str):
    async for event in _resume_codex_stream(session_id):
        yield event


async def invoke_codex_cli_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentCodexCliAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    parts: list[str] = []
    async for event in agent.stream_prompt(prompt):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})


async def cancel_codex_cli_persistent_stream(
    agent: PersistentCodexCliAgent,
) -> None:
    await agent.cancel()


def resolve_codex_cli_persistent_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
) -> bool:
    return pb.resolve_permission(session_id, request_id, action, feedback)
