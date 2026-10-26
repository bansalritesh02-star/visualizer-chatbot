"""Persistent Cursor CLI backend.

Each GUI session keeps one Cursor chat id. Turns are separate ``agent -p``
processes so the CLI's print-mode ``stream-json`` protocol can be parsed
without a TTY. Follow-ups pass ``--resume <chatId>`` and keep the same
conversation. MCP comes from ``<workspace>/.cursor/mcp.json``; skills are
exposed through a local plugin directory.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import threading
from contextlib import suppress
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import WebSocket

from . import config
from . import custom_agents
from . import permission_bridge as pb
from .jsonl_stream import STREAM_LIMIT, read_line
from .stream_utils import send_text_stream_over_websocket
from .tool_events import extract_tool_output, parse_json_arguments, tool_call_event, tool_result_event

_WORK_DIR = Path(__file__).resolve().parent
_PLUGIN_DIR_NAME = ".cursor_skills_plugin"
_PROMPT_TIMEOUT_SECONDS = 1800.0
_PLUGIN_LOCK = threading.Lock()

load_dotenv(dotenv_path=_WORK_DIR / ".env")

SYSTEM_PROMPT = (
    "You are Cursor, acting as the Visualizer assistant. "
    "You have access to MCP tools that let you interact with the Questa/ModelSim Visualizer "
    "waveform viewer. Use those tools to help users inspect signals, waveforms, design "
    "hierarchy, and run Tcl commands in the Visualizer. "
    "Use Skills when you need detailed Tcl command reference or window-specific workflows."
)

# session_id -> {"agent", "queue", "done"} if a turn is ever suspended for a
# permission decision. The print-mode CLI has no stdio permission callback, so
# this stays empty unless a future event path calls permission_bridge.
_suspended_cursor_cli_streams: dict[str, dict[str, Any]] = {}


def _env_flag(name: str, *, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def resolve_cursor_model(
    custom_agent: custom_agents.CustomAgentProfile | None,
    env_keys: tuple[str, ...],
) -> str:
    """Pick a model id. ``inherit`` / ``auto`` fall through to the env, then the default."""
    if custom_agent is not None and custom_agent.model:
        model = custom_agent.model.strip()
        if model and model.lower() not in {"inherit", "auto"}:
            return model
    for key in env_keys:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return config.DEFAULT_CURSOR_MODEL


def prepare_cursor_prompt(
    prompt: str,
    *,
    turn_index: int,
    custom_agent: custom_agents.CustomAgentProfile | None,
) -> str:
    """Attach the Visualizer persona on the first turn and later agent reminders."""
    text = prompt.strip()
    if turn_index <= 0:
        raise ValueError("turn_index must be positive")
    if turn_index == 1:
        persona = custom_agents.build_claude_system_prompt(SYSTEM_PROMPT, custom_agent)
        return f"{persona}\n\n---\n\n{text}"
    if custom_agent is not None:
        return custom_agents.apply_prompt_context(
            custom_agent, text, turn_index=turn_index
        )
    return text


def _resolve_cli_path() -> str:
    explicit = os.environ.get("CURSOR_CLI_PATH", "").strip()
    if explicit:
        if os.path.isfile(explicit) and os.access(explicit, os.X_OK):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(
            f"CURSOR_CLI_PATH={explicit!r} is not an executable Cursor CLI"
        )
    for name in ("agent", "cursor-agent"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError(
        "Cursor CLI not found on PATH. Install the Cursor agent CLI, or set "
        "CURSOR_CLI_PATH to the executable."
    )


def _skill_targets(
    skills_dirs: list[Path] | Path | None = None,
) -> list[Path]:
    if skills_dirs is None:
        targets = config.get_cursor_skills_dirs()
    elif isinstance(skills_dirs, Path):
        targets = [skills_dirs]
    else:
        targets = skills_dirs
    return [path.resolve() for path in targets if path.is_dir()]


def _reset_dir(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _link_skill_tree(link_root: Path, targets: list[Path]) -> None:
    """Expose skill packages at ``link_root/<name>/SKILL.md``."""
    _reset_dir(link_root)
    link_root.parent.mkdir(parents=True, exist_ok=True)
    if len(targets) == 1:
        link_root.symlink_to(targets[0], target_is_directory=True)
        return
    link_root.mkdir()
    for source in targets:
        for package in sorted(source.iterdir()):
            if not package.is_dir() or not (package / "SKILL.md").is_file():
                continue
            destination = link_root / package.name
            if destination.is_symlink() or destination.exists():
                _reset_dir(destination)
            destination.symlink_to(package.resolve(), target_is_directory=True)


def load_cursor_mcp_servers(
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> dict[str, dict[str, Any]]:
    """Load ``.cursor/mcp.json`` and overlay a custom agent's MCP servers."""
    try:
        base = config.load_cursor_mcp_servers()
    except FileNotFoundError as exc:
        print(f"[cursor] {exc}; continuing without MCP servers", flush=True)
        base = {}
    return custom_agents.merge_agent_mcp_servers(base, custom_agent)


def cursor_sdk_mcp_servers(
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> dict[str, dict[str, Any]]:
    """Convert workspace MCP config into the flat dicts the Cursor SDK accepts."""
    if _env_flag("CURSOR_SDK_SKIP_MCP"):
        return {}
    servers = load_cursor_mcp_servers(custom_agent)
    converted: dict[str, dict[str, Any]] = {}
    for name, server_config in servers.items():
        if server_config.get("enabled") is False:
            continue
        converted[name] = _sdk_mcp_entry(name, server_config)
    return converted


def _sdk_mcp_entry(name: str, server_config: dict[str, Any]) -> dict[str, Any]:
    transport = _mcp_transport(name, server_config)
    if transport == "stdio":
        command = server_config.get("command")
        if not isinstance(command, str) or not command:
            raise ValueError(f"MCP server {name!r} requires a command")
        entry: dict[str, Any] = {"type": "stdio", "command": command}
        args = server_config.get("args")
        if isinstance(args, list) and args:
            entry["args"] = [str(arg) for arg in args]
        env = server_config.get("env")
        if isinstance(env, dict) and env:
            entry["env"] = {str(key): str(value) for key, value in env.items()}
        return entry

    url = server_config.get("url")
    if not isinstance(url, str) or not url:
        raise ValueError(f"MCP server {name!r} requires a URL")
    entry = {"type": transport, "url": url}
    headers = server_config.get("headers")
    if isinstance(headers, dict) and headers:
        entry["headers"] = {str(key): str(value) for key, value in headers.items()}
    return entry


def _mcp_transport(name: str, server_config: dict[str, Any]) -> str:
    raw = str(
        server_config.get("type") or server_config.get("transport") or ""
    ).strip().lower()
    if raw in {"streamable-http", "streamable_http"}:
        return "http"
    if raw in {"http", "sse", "stdio"}:
        return raw
    if server_config.get("command"):
        return "stdio"
    url = server_config.get("url")
    if isinstance(url, str) and url:
        if url.rstrip("/").endswith("/sse"):
            return "sse"
        return "http"
    raise ValueError(f"MCP server {name!r} has no supported transport")


def _plugin_mcp_payload(
    custom_agent: custom_agents.CustomAgentProfile | None,
) -> dict[str, Any] | None:
    """MCP servers the CLI will not already read from ``.cursor/mcp.json``.

    The CLI loads the workspace file on its own. The plugin file carries that
    config only when the workspace file is absent, plus any custom-agent servers.
    """
    if _env_flag("CURSOR_CLI_SKIP_MCP"):
        return None
    workspace_file = config.get_cursor_mcp_config_files()[0]
    if workspace_file.is_file():
        extras = custom_agents.merge_agent_mcp_servers({}, custom_agent)
        if not extras:
            return None
        return {"mcpServers": extras}
    servers = load_cursor_mcp_servers(custom_agent)
    if not servers:
        return None
    return {"mcpServers": servers}


def ensure_cursor_plugin(
    custom_agent: custom_agents.CustomAgentProfile | None = None,
    skills_dirs: list[Path] | Path | None = None,
) -> Path | None:
    """Build the local Cursor plugin used by both the CLI and the SDK."""
    targets = _skill_targets(skills_dirs)
    mcp_payload = _plugin_mcp_payload(custom_agent)
    if not targets and mcp_payload is None:
        print("[cursor] no skill directories or MCP servers to bundle", flush=True)
        return None

    with _PLUGIN_LOCK:
        plugin_root = config.get_plugin_root(_PLUGIN_DIR_NAME)
        plugin_root.mkdir(parents=True, exist_ok=True)
        if targets:
            _link_skill_tree(plugin_root / "skills", targets)
            _link_skill_tree(plugin_root / ".cursor" / "skills", targets)
        manifest_dir = plugin_root / ".cursor-plugin"
        manifest_dir.mkdir(parents=True, exist_ok=True)
        (manifest_dir / "plugin.json").write_text(
            json.dumps(
                {
                    "name": "visualizer-cursor-skills",
                    "description": "Questa Visualizer Tcl command skills",
                    "version": "0.1.0",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        mcp_path = plugin_root / "mcp.json"
        if mcp_payload is None:
            if mcp_path.exists():
                mcp_path.unlink()
        else:
            mcp_path.write_text(
                json.dumps(mcp_payload, indent=2) + "\n",
                encoding="utf-8",
            )
        return plugin_root


def assistant_delta_text(
    event: dict[str, Any], *, saw_streaming_delta: bool
) -> tuple[str | None, bool]:
    """Return ``(text, saw_streaming_delta)`` for one stream-json assistant event.

    With ``--stream-partial-output`` the CLI emits three assistant shapes.
    Only the streaming delta (``timestamp_ms`` set, ``model_call_id`` absent)
    contains new text. The pre-tool flush and the final flush repeat it.
    """
    text = _assistant_text(event)
    has_timestamp = "timestamp_ms" in event
    has_model_call = "model_call_id" in event
    if has_timestamp and has_model_call:
        return None, saw_streaming_delta
    if has_timestamp and not has_model_call:
        return (text or None), True
    if saw_streaming_delta:
        return None, True
    return (text or None), False


def _assistant_text(event: dict[str, Any]) -> str:
    message = event.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    parts: list[str] = []
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in {None, "text"}:
            text = block.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def _tool_name_from_key(key: str) -> str:
    known = {
        "read": "Read",
        "write": "Write",
        "edit": "Edit",
        "strreplace": "Edit",
        "shell": "Shell",
        "grep": "Grep",
        "glob": "Glob",
        "ls": "List",
        "delete": "Delete",
        "mcp": "MCP",
        "task": "Task",
        "websearch": "WebSearch",
        "webfetch": "WebFetch",
        "semsearch": "SemanticSearch",
    }
    base = key[:-8] if key.endswith("ToolCall") else key
    return known.get(base.lower(), base[:1].upper() + base[1:] if base else "Tool")


def parse_cli_tool_call(tool_call: Any) -> tuple[str, Any, Any]:
    """Return ``(name, arguments, result)`` from one stream-json tool_call body."""
    if not isinstance(tool_call, dict):
        return "tool", {}, None
    function = tool_call.get("function")
    if isinstance(function, dict):
        name = str(function.get("name") or "function")
        args = parse_json_arguments(function.get("arguments"))
        return name, {} if args is None else args, function.get("result")
    for key, value in tool_call.items():
        if not isinstance(value, dict):
            continue
        name = _tool_name_from_key(str(key))
        nested_name = value.get("name") or value.get("toolName")
        if isinstance(nested_name, str) and nested_name.strip():
            name = nested_name.strip()
        args = value.get("args")
        if args is None:
            args = {
                item_key: item_value
                for item_key, item_value in value.items()
                if item_key != "result"
            }
        return name, args, value.get("result")
    return "tool", tool_call, None


def tool_result_failure(result: Any) -> Any:
    """Return the provider error payload when a tool result reports failure."""
    if not isinstance(result, dict):
        return None
    for key in ("error", "failure", "errorMessage"):
        if result.get(key) not in (None, "", False):
            return result[key]
    for value in result.values():
        if isinstance(value, dict):
            nested = tool_result_failure(value)
            if nested not in (None, "", False):
                return nested
    return None


def _tool_title(name: str, arguments: Any) -> str:
    if not isinstance(arguments, dict):
        return name
    command = arguments.get("command") or arguments.get("cmd")
    path = arguments.get("path") or arguments.get("file") or arguments.get("target_file")
    server = arguments.get("server") or arguments.get("serverName")
    tool_name = arguments.get("toolName") or arguments.get("tool_name")
    if isinstance(command, str) and command:
        return f"{name} ({command})"
    if isinstance(path, str) and path:
        return f"{name} ({path})"
    if isinstance(server, str) and isinstance(tool_name, str) and server and tool_name:
        return f"{name} ({server}/{tool_name})"
    return name


def _cleanup_suspended_cursor_cli_stream(session_id: str) -> None:
    state = _suspended_cursor_cli_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)
    agent: PersistentCursorCliAgent | None = state.get("agent")
    if agent is not None and agent._prompt_lock.locked():
        agent._prompt_lock.release()


class PersistentCursorCliAgent:
    """One multi-turn Cursor chat, resumed across print-mode CLI processes."""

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
        self.chat_id: str | None = None
        self._closed = False
        self._turn_count = 0
        self._prompt_lock = asyncio.Lock()
        self._cancel_event = asyncio.Event()
        self._process: asyncio.subprocess.Process | None = None
        self._saw_text_delta = False
        self._saw_result = False
        self._stderr_tail = ""
        self._tool_seq = 0
        self._seen_tool_ids: set[str] = set()

    @property
    def running(self) -> bool:
        # True between turns so the backend cache keeps this chat id.
        return not self._closed

    def _prepare_prompt(self, prompt: str) -> str:
        self._turn_count += 1
        return prepare_cursor_prompt(
            prompt,
            turn_index=self._turn_count,
            custom_agent=self.custom_agent,
        )

    def _build_argv(self, prompt: str, plugin_root: Path | None) -> list[str]:
        workspace = config.get_workspace_cwd()
        argv = [
            self.cli_path,
            "-p",
            "--output-format",
            "stream-json",
            "--stream-partial-output",
            "--trust",
            "--workspace",
            workspace,
            "--model",
            self.model,
        ]
        if self.chat_id:
            argv.extend(["--resume", self.chat_id])
        if plugin_root is not None:
            argv.extend(["--plugin-dir", str(plugin_root)])
        if not _env_flag("CURSOR_CLI_SKIP_MCP"):
            argv.append("--approve-mcps")
        # Print mode cannot show the GUI permission dialog. --force keeps shell
        # and write from blocking on a TTY prompt; .cursor/cli.json deny rules
        # still apply. Set CURSOR_CLI_FORCE=0 to leave approval to the CLI.
        if _env_flag("CURSOR_CLI_FORCE", default=True):
            argv.append("--force")
        sandbox = os.environ.get("CURSOR_CLI_SANDBOX", "").strip().lower()
        if sandbox in {"enabled", "disabled"}:
            argv.extend(["--sandbox", sandbox])
        mode = os.environ.get("CURSOR_CLI_MODE", "").strip().lower()
        if mode in {"plan", "ask"}:
            argv.extend(["--mode", mode])
        # Keep a prompt that starts with "-" from being parsed as a CLI flag.
        argv.extend(["--", prompt])
        return argv

    async def stream_prompt(self, prompt: str):
        if self._closed:
            raise RuntimeError("Persistent Cursor CLI session is closed")
        _cleanup_suspended_cursor_cli_stream(self.gui_session_id)
        async with self._prompt_lock:
            self._cancel_event.clear()
            self._saw_text_delta = False
            self._saw_result = False
            self._stderr_tail = ""
            self._seen_tool_ids.clear()
            prepared = self._prepare_prompt(prompt)
            async for event in self._run_turn(prepared):
                yield event

    async def _run_turn(self, prompt: str):
        plugin_root = ensure_cursor_plugin(self.custom_agent)
        workspace = Path(config.get_workspace_cwd())
        argv = self._build_argv(prompt, plugin_root)
        skills_dirs = config.get_cursor_skills_dirs()
        print(
            f"[cursor-cli] starting cwd={workspace}; model={self.model}; "
            f"resume={self.chat_id or '(new)'}; plugin={plugin_root or '(none)'}; "
            f"skills={sum(config.count_skill_packages(path) for path in skills_dirs)} from "
            f"{', '.join(str(path) for path in skills_dirs)}; MCP="
            f"{', '.join(str(path) for path in config.get_cursor_mcp_config_files())}; "
            f"custom_agent={self.custom_agent.slug if self.custom_agent else 'none'}",
            flush=True,
        )
        process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(workspace),
            env=os.environ.copy(),
            start_new_session=True,
            limit=STREAM_LIMIT,
        )
        self._process = process
        stderr_task = asyncio.create_task(self._drain_stderr(process))
        try:
            try:
                async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
                    assert process.stdout is not None
                    while True:
                        if self._cancel_event.is_set():
                            yield {"type": "interrupted", "content": ""}
                            return
                        line = await read_line(process.stdout)
                        if not line:
                            break
                        for event in self._map_line(line):
                            yield event
            except TimeoutError:
                yield {
                    "type": "error",
                    "content": "Cursor CLI timed out waiting for the turn to finish",
                }
                return
            return_code = await process.wait()
            if self._cancel_event.is_set():
                yield {"type": "interrupted", "content": ""}
            elif return_code not in (0, None) and not self._saw_result:
                detail = self._stderr_tail.strip() or f"exit status {return_code}"
                yield {"type": "error", "content": f"Cursor CLI failed: {detail}"}
        finally:
            await self._stop_process(process)
            if self._process is process:
                self._process = None
            if not stderr_task.done():
                stderr_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await stderr_task

    def _map_line(self, line: bytes) -> list[dict[str, Any]]:
        text = line.decode("utf-8", errors="replace").strip()
        if not text:
            return []
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            print(f"[cursor-cli] non-json stdout: {text[:300]}", flush=True)
            return []
        if not isinstance(event, dict):
            return []
        return self._map_event(event)

    def _map_event(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        event_type = event.get("type")
        session_id = event.get("session_id")
        if isinstance(session_id, str) and session_id:
            self.chat_id = session_id

        if event_type == "system":
            return []
        if event_type == "user":
            return []
        if event_type == "assistant":
            delta, saw = assistant_delta_text(
                event, saw_streaming_delta=self._saw_text_delta
            )
            self._saw_text_delta = saw
            if delta:
                return [{"type": "text", "content": delta}]
            return []
        if event_type in {"thinking", "reasoning"}:
            thinking = event.get("text") or event.get("content") or ""
            if isinstance(thinking, str) and thinking:
                return [{"type": "reasoning", "content": thinking}]
            return []
        if event_type == "tool_call":
            return self._map_tool_call(event)
        if event_type == "result":
            self._saw_result = True
            if event.get("is_error") or event.get("subtype") not in {None, "success"}:
                message = event.get("result") or event.get("error") or "Cursor CLI run failed"
                return [{"type": "error", "content": str(message)}]
            result_text = event.get("result")
            if (
                not self._saw_text_delta
                and isinstance(result_text, str)
                and result_text
            ):
                return [{"type": "text", "content": result_text}]
            return []
        if event_type == "error":
            message = event.get("error") or event.get("message") or event.get("content")
            return [{"type": "error", "content": str(message or "Cursor CLI error")}]
        return []

    def _map_tool_call(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        name, arguments, result = parse_cli_tool_call(event.get("tool_call"))
        call_id = str(event.get("call_id") or "")
        if not call_id and isinstance(arguments, dict):
            nested = arguments.get("toolCallId") or arguments.get("tool_call_id")
            if nested:
                call_id = str(nested)
        if not call_id:
            self._tool_seq += 1
            call_id = f"cursor_tool_{self._tool_seq}"
        subtype = str(event.get("subtype") or event.get("status") or "")
        started = tool_call_event(
            tool_call_id=call_id,
            name=name,
            title=_tool_title(name, arguments),
            arguments=arguments,
        )
        finished = subtype in {"completed", "complete", "error", "failed"} or (
            not subtype and result is not None
        )
        if finished:
            failure = tool_result_failure(result)
            if subtype in {"error", "failed"} and failure is None:
                failure = result or subtype
            events = []
            if call_id not in self._seen_tool_ids:
                events.append(started)
            self._seen_tool_ids.add(call_id)
            events.append(
                tool_result_event(
                    tool_call_id=call_id,
                    output=extract_tool_output(result),
                    error=failure,
                )
            )
            return events
        if call_id in self._seen_tool_ids:
            return []
        self._seen_tool_ids.add(call_id)
        return [started]

    async def _drain_stderr(self, process: asyncio.subprocess.Process) -> None:
        if process.stderr is None:
            return
        while True:
            line = await read_line(process.stderr)
            if not line:
                return
            text = line.decode("utf-8", errors="replace").rstrip()
            if not text:
                continue
            self._stderr_tail = (self._stderr_tail + "\n" + text)[-4000:]
            print(f"[cursor-cli] {text}", flush=True)

    async def _stop_process(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        _terminate_process_group(process)
        try:
            await asyncio.wait_for(process.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            _terminate_process_group(process, signal.SIGKILL)
            with suppress(ProcessLookupError):
                await process.wait()

    async def cancel(self) -> None:
        self._cancel_event.set()
        process = self._process
        if process is not None and process.returncode is None:
            print(
                f"[cursor-cli] interrupt requested for session {self.gui_session_id!r}",
                flush=True,
            )
            _terminate_process_group(process)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._cancel_event.set()
        process = self._process
        if process is not None:
            await self._stop_process(process)
            self._process = None


def _terminate_process_group(
    process: asyncio.subprocess.Process, sig: signal.Signals = signal.SIGTERM
) -> None:
    pid = process.pid
    if not pid:
        return
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        return
    except PermissionError:
        with suppress(ProcessLookupError):
            process.send_signal(sig)


async def create_cursor_cli_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCursorCliAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_cursor_custom_agent()
    )
    model = resolve_cursor_model(
        selected_agent, ("CURSOR_CLI_MODEL", "CURSOR_MODEL")
    )
    cli_path = _resolve_cli_path()
    ensure_cursor_plugin(selected_agent)
    return PersistentCursorCliAgent(
        session_id=session_id,
        cli_path=cli_path,
        model=model,
        custom_agent=selected_agent,
    )


async def invoke_cursor_cli_persistent_model_stream(
    agent: PersistentCursorCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_cursor_cli_persistent_resume_stream(session_id: str):
    state = _suspended_cursor_cli_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")
    queue: asyncio.Queue = state["queue"]
    done: asyncio.Future = state["done"]
    suspended = False
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, dict) and item.get("type") == "_stream_end":
                suspended = True
                _suspended_cursor_cli_streams[session_id] = state
                return
            yield item
        if not done.done():
            await done
    finally:
        if not suspended:
            pb.unregister_stream_queue(session_id, queue)
            agent: PersistentCursorCliAgent | None = state.get("agent")
            if agent is not None and agent._prompt_lock.locked():
                agent._prompt_lock.release()


async def invoke_cursor_cli_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentCursorCliAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    await send_text_stream_over_websocket(websocket, agent.stream_prompt(prompt))


async def cancel_cursor_cli_persistent_stream(agent: PersistentCursorCliAgent) -> None:
    await agent.cancel()


def resolve_cursor_cli_persistent_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
    answers: dict[str, Any] | None = None,
) -> bool:
    return pb.resolve_permission(
        session_id, request_id, action, feedback, answers=answers
    )
