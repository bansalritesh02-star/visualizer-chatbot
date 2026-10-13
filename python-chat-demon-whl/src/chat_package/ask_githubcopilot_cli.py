"""GitHub Copilot CLI backend (subprocess) for the Visualizer chatbot GUI.

This is the CLI-on-PATH alternative to ``ask_githubcopilot.py`` (SDK). It is
here so the two approaches can be compared in the same GUI: pick
``github_copilot_cli`` in the agent dropdown.

Limitations versus the SDK path (these are the point of the comparison):

* Requires a ``copilot`` binary on PATH (or ``COPILOT_CLI_PATH``). Version
  skew with this wrapper is the user's problem.
* Each user message is a new ``copilot -p`` process. Session continuity uses
  ``--session-id`` / resume, not a live JSON-RPC connection.
* Programmatic CLI cannot prompt the GUI for tool approval. This path uses
  ``--allow-all-tools`` (and ``--no-ask-user``) so the process does not hang
  on a TTY prompt. MCP Visualizer tools therefore run without the interactive
  permission_bridge flow.
* Streaming is best-effort JSONL on stdout. Older CLIs may only emit a full
  text answer at the end.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import WebSocket

from . import config
from .jsonl_stream import STREAM_LIMIT, read_line
from .tool_events import extract_tool_output, parse_json_arguments, tool_call_event, tool_result_event
_CONFIG_DIR = (Path(__file__).resolve().parent / ".copilot-cli-workspace").resolve()
_CLI_SESSION_NS = uuid.UUID("8f3c1e2a-7b04-4d9e-9c6a-1f2e3d4c5b6a")


@dataclass
class GhCliAgent:
    """Handle for a CLI-backed chat session. There is no long-lived CLI process."""

    session_id: str
    cli_session_id: str
    cli_path: str
    work_dir: Path
    model: str = config.DEFAULT_GH_MODEL
    mcp_config_path: Path | None = None
    process: asyncio.subprocess.Process | None = field(default=None, repr=False)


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
    if not found:
        raise FileNotFoundError(
            "Copilot CLI not found on PATH. Install GitHub Copilot CLI, or set "
            "COPILOT_CLI_PATH to the binary. This backend does not bundle a runtime."
        )
    return found


def _cli_session_uuid(session_id: str) -> str:
    try:
        return str(uuid.UUID(session_id))
    except ValueError:
        return str(uuid.uuid5(_CLI_SESSION_NS, session_id))


def _mcp_servers_file(work_dir: Path) -> Path:
    """Write the MCP config passed to the CLI via --additional-mcp-config.

    A workspace ``.mcp.json`` is not enough on its own: the CLI only loads
    workspace MCP config for a *trusted* folder, so it gets dropped silently.
    Passing the file explicitly avoids depending on folder trust.
    """
    servers = config.load_mcp_servers(include_tools=True)
    config_path = work_dir / "mcp-config.json"
    config_path.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")
    return config_path


def _check_user_mcp_config() -> None:
    """Warn when ~/.copilot/mcp-config.json is unreadable.

    The CLI validates that file before merging --additional-mcp-config. If it
    is empty or malformed it fails with "mcpServers: Required" and silently
    drops every non-builtin MCP server, including the Visualizer service.
    """
    user_config = Path.home() / ".copilot" / "mcp-config.json"
    if not user_config.exists():
        return
    try:
        payload = json.loads(user_config.read_text(encoding="utf-8") or "")
    except (OSError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict) or "mcpServers" not in payload:
        print(
            f"[copilot-cli] WARNING: {user_config} is empty or missing the "
            '"mcpServers" key. Copilot CLI will reject all MCP config and the '
            'Visualizer tools will be unavailable. Fix it with: {"mcpServers": {}}',
            flush=True,
        )


def _ensure_workspace() -> tuple[Path, Path]:
    """Return (agent_cwd, mcp_config_path).

    MCP config is written next to the daemon. The CLI process cwd is the
    design/project directory so Read/Bash see the Visualizer design, not
    python-chat-demon.
    """
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _check_user_mcp_config()
    return Path(config.get_workspace_cwd()), _mcp_servers_file(_CONFIG_DIR)


def _build_cli_argv(agent: GhCliAgent, prompt: str) -> list[str]:
    # --session-id with a UUID creates the session on first use and resumes it
    # later. Do not also pass --resume; those flags compete.
    argv = [
        agent.cli_path,
        "--prompt",
        prompt,
        "--output-format",
        "json",
        "--stream",
        "on",
        "--model",
        agent.model,
        "--session-id",
        agent.cli_session_id,
        "--no-ask-user",
        "--allow-all-tools",
        "--allow-all-paths",
    ]
    if agent.mcp_config_path is not None and agent.mcp_config_path.is_file():
        argv.extend(["--additional-mcp-config", f"@{agent.mcp_config_path}"])
    if config.SKILLS_DIR.is_dir():
        # Trust/read the skill files. Discovery itself is COPILOT_SKILLS_DIRS
        # in _cli_env(); --add-dir alone would only look for .github/skills.
        argv.extend(["--add-dir", str(config.SKILLS_DIR)])
    return argv


def _cli_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("COPILOT_ALLOW_ALL", "true")
    config.apply_copilot_skills_env(env)
    return env


def _event_type(obj: dict) -> str:
    return str(obj.get("type") or obj.get("event") or obj.get("kind") or "").strip()


def _event_data(obj: dict) -> dict:
    data = obj.get("data")
    return data if isinstance(data, dict) else obj


def _tool_display(data: dict) -> str:
    tool_name = (
        data.get("toolName")
        or data.get("tool_name")
        or data.get("name")
        or "tool"
    )
    mcp_tool_name = data.get("mcpToolName") or data.get("mcp_tool_name") or ""
    arguments = data.get("arguments") or data.get("args") or {}
    if mcp_tool_name in ("execute_tcl", "_execute_tcl") and isinstance(arguments, dict) and "command" in arguments:
        return f"{tool_name} (Tcl: {arguments['command']})"
    return str(tool_name)


def map_cli_jsonl_line(line: str, *, saw_delta: bool) -> tuple[list[dict], bool]:
    """Map one Copilot CLI JSONL line to GUI stream events.

    Returns (events, saw_delta_after). Unknown / non-JSON lines are ignored
    except for plain text fallback when the CLI is not emitting JSON.
    """
    text = line.strip()
    if not text:
        return [], saw_delta
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        if text.startswith("{") or text.startswith("["):
            return [], saw_delta
        return [{"type": "text", "content": line if line.endswith("\n") else line + "\n"}], saw_delta

    if not isinstance(obj, dict):
        return [], saw_delta

    etype = _event_type(obj)
    data = _event_data(obj)
    events: list[dict] = []

    if etype in {"assistant.message_delta", "assistant_message_delta", "assistant.delta"}:
        delta = data.get("deltaContent") or data.get("delta_content") or data.get("content") or ""
        if delta:
            events.append({"type": "text", "content": delta})
            saw_delta = True
    elif etype in {"assistant.reasoning_delta", "assistant_reasoning_delta", "assistant.thinking_delta"}:
        delta = data.get("deltaContent") or data.get("delta_content") or data.get("content") or ""
        if delta:
            events.append({"type": "reasoning", "content": delta})
    elif etype in {"assistant.message", "assistant_message", "assistant.turn_end"}:
        content = data.get("content") or data.get("text") or data.get("message") or ""
        if content and not saw_delta:
            events.append({"type": "text", "content": content})
    elif etype in {"assistant.reasoning", "assistant.thinking"}:
        content = data.get("content") or data.get("text") or ""
        if content:
            events.append({"type": "reasoning", "content": content})
    elif etype in {"tool.execution_start", "tool_execution_start", "tool.start", "tool.call"}:
        events.append(
            tool_call_event(
                tool_call_id=str(
                    data.get("toolCallId") or data.get("tool_call_id") or data.get("id") or ""
                ),
                name=str(
                    data.get("toolName") or data.get("tool_name") or data.get("name") or "tool"
                ),
                title=_tool_display(data),
                arguments=parse_json_arguments(data.get("arguments", data.get("args", {}))),
            )
        )
    elif etype in {"tool.execution_partial_result", "tool_execution_partial_result"}:
        events.append(
            tool_result_event(
                tool_call_id=str(data.get("toolCallId") or data.get("tool_call_id") or data.get("id") or ""),
                output=extract_tool_output(
                    data.get("partialOutput"), data.get("partial_output"),
                    data.get("contents"), data.get("content"), data.get("result"),
                    data.get("output"), data.get("structuredContent"),
                    data.get("structured_content"),
                ),
                status="running",
            )
        )
    elif etype in {"tool.execution_progress", "tool_execution_progress"}:
        events.append({
            "type": "tool_progress",
            "tool_call_id": str(
                data.get("toolCallId") or data.get("tool_call_id") or data.get("id") or ""
            ),
            "content": str(
                data.get("progressMessage") or data.get("progress_message") or data.get("message") or ""
            ),
        })
    elif etype in {
        "tool.execution_complete", "tool_execution_complete", "tool.complete",
        "tool.end", "tool.result", "tool_result",
    }:
        error = data.get("error")
        output = extract_tool_output(
            data.get("partialOutput"), data.get("partial_output"),
            data.get("contents"), data.get("content"), data.get("result"),
            data.get("output"), data.get("structuredContent"),
            data.get("structured_content"),
        )
        events.append(
            tool_result_event(
                tool_call_id=str(
                    data.get("toolCallId") or data.get("tool_call_id") or data.get("id") or ""
                ),
                output=output,
                error=error,
            )
        )
    elif etype == "session.mcp_servers_loaded":
        servers = data.get("servers")
        if isinstance(servers, list):
            names = ", ".join(
                f"{s.get('name')}({s.get('status')})" for s in servers if isinstance(s, dict)
            )
            print(f"[copilot-cli] MCP servers: {names or 'none'}", flush=True)
    elif etype == "result":
        exit_code = obj.get("exitCode", data.get("exitCode"))
        if isinstance(exit_code, int) and exit_code != 0:
            events.append(
                {"type": "error", "content": f"Copilot CLI reported exit code {exit_code}"}
            )
    elif etype in {"session.error", "error"}:
        message = data.get("message") or obj.get("message") or str(obj)
        events.append({"type": "error", "content": str(message)})

    return events, saw_delta


async def create_gh_cli_agent(session_id: str = "default") -> GhCliAgent:
    cli_path = _resolve_cli_path()
    work_dir, mcp_config_path = _ensure_workspace()
    if config.SKILLS_DIR.is_dir():
        print(
            f"[copilot-cli] cwd={work_dir}; skills: {config.count_skill_packages()} packages from {config.SKILLS_DIR}",
            flush=True,
        )
    else:
        print(
            f"[copilot-cli] cwd={work_dir}; WARNING: skills directory not found: {config.SKILLS_DIR}",
            flush=True,
        )
    return GhCliAgent(
        session_id=session_id,
        cli_session_id=_cli_session_uuid(session_id),
        cli_path=cli_path,
        work_dir=work_dir,
        model=os.environ.get("COPILOT_CLI_MODEL", config.DEFAULT_GH_MODEL),
        mcp_config_path=mcp_config_path,
    )


def register_gh_cli_websocket(session_id: str, websocket: WebSocket) -> None:
    """CLI path has no interactive permission round-trip; keep a no-op for parity."""
    del session_id, websocket


def unregister_gh_cli_websocket(session_id: str) -> None:
    del session_id


def resolve_gh_cli_permission(session_id: str, request_id: str, action: str, feedback: str | None = None) -> bool:
    """CLI subprocess mode never emits permission_request events."""
    del session_id, request_id, action, feedback
    return False


async def cancel_gh_cli_stream(agent: GhCliAgent) -> None:
    proc = agent.process
    if proc is None or proc.returncode is not None:
        return
    try:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=2.0)
        except TimeoutError:
            proc.kill()
            await proc.wait()
        print("[copilot-cli] process terminated", flush=True)
    except Exception as e:
        print(f"[copilot-cli] terminate failed: {e}", flush=True)
    finally:
        agent.process = None


async def _invoke_model_stream(agent: GhCliAgent, prompt: str, session_id: str):
    del session_id
    argv = _build_cli_argv(agent, prompt)
    env = _cli_env()

    print(f"\n\033[33m[User]:\033[0m {prompt}", flush=True)
    print(f"\033[36m[copilot-cli]\033[0m {' '.join(argv[:3])} ...", flush=True)

    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(agent.work_dir),
        env=env,
        limit=STREAM_LIMIT,
    )
    agent.process = proc
    assert proc.stdout is not None
    saw_delta = False
    stderr_chunks: list[bytes] = []

    async def _drain_stderr() -> None:
        assert proc.stderr is not None
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                return
            stderr_chunks.append(chunk)

    stderr_task = asyncio.create_task(_drain_stderr())
    try:
        while True:
            line = await read_line(proc.stdout)
            if not line:
                break
            decoded = line.decode("utf-8", errors="replace")
            events, saw_delta = map_cli_jsonl_line(decoded, saw_delta=saw_delta)
            for event in events:
                kind = event.get("type")
                content = event.get("content", "")
                if kind == "text":
                    print(content, end="", flush=True)
                elif kind == "reasoning":
                    print(f"\033[33m[Reasoning]:\033[0m {content}", flush=True)
                elif kind == "tool_call":
                    print(f"\033[33m[Tool call]:\033[0m {content}", flush=True)
                elif kind == "tool_result":
                    if event.get("error"):
                        print(f"\033[31m[Tool error]:\033[0m {event.get('error')}", flush=True)
                    else:
                        print(f"\033[33m[Tool result]:\033[0m (received)", flush=True)
                yield event
                if kind == "error":
                    raise RuntimeError(content)
        await proc.wait()
        if proc.returncode not in (0, None):
            await stderr_task
            err = b"".join(stderr_chunks).decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"Copilot CLI exited with code {proc.returncode}"
                + (f": {err}" if err else "")
            )
    finally:
        if not stderr_task.done():
            stderr_task.cancel()
            try:
                await stderr_task
            except asyncio.CancelledError:
                pass
        if proc.returncode is None:
            await cancel_gh_cli_stream(agent)
        agent.process = None
        print(flush=True)


async def _invoke_model(agent: GhCliAgent, prompt: str, session_id: str) -> str:
    parts: list[str] = []
    async for event in _invoke_model_stream(agent, prompt, session_id):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    return "".join(parts)


async def invoke_gh_cli_model_stream(agent: GhCliAgent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token


async def invoke_gh_cli_model_websocket(
    websocket: WebSocket, agent: GhCliAgent, prompt: str, session_id: str
) -> None:
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})


async def main() -> None:
    agent = await create_gh_cli_agent("cli-session")
    print("Copilot CLI chat. Type 'exit' or 'quit' to stop.")
    while True:
        prompt = input("You: ").strip()
        if not prompt:
            continue
        if prompt.lower() in {"exit", "quit"}:
            print("Bye")
            break
        print("Assistant: ", end="", flush=True)
        result = await _invoke_model(agent, prompt, agent.session_id)
        print(result)
        print()


if __name__ == "__main__":
    asyncio.run(main())
