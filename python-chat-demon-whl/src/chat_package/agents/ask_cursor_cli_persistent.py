"""Persistent Cursor CLI backend.

One ``agent acp`` process per GUI session. Cursor's print mode either
auto-approves (``--force``) or auto-denies, so it cannot ask the UI.
The hidden ``acp`` command speaks Agent Client Protocol and sends
``session/request_permission``, which this backend forwards through
``permission_bridge``.

MCP is owned by the Cursor CLI itself: it loads
``<workspace>/.cursor/mcp.json``, plus any ``mcp.json`` bundled in the
local ``--plugin-dir`` (used when the workspace file is missing, or for
custom-agent server extras). ACP ``session/new`` must not re-pass those
same servers — that spawns a second stdio MCP process (e.g. duplicate
``mcp_server.py``). Skills are exposed through the same plugin directory.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import WebSocket

from .. import config
from .. import custom_agents
from .. import permission_bridge as pb
from .acp_agent import (
    PersistentAcpAgent,
    RPC_TIMEOUT_SECONDS,
    _permission_option,
    resume_acp_stream,
)
from ..stream_utils import send_text_stream_over_websocket

_WORK_DIR = Path(__file__).resolve().parent
_PLUGIN_DIR_NAME = ".cursor_skills_plugin"
_PLUGIN_LOCK = threading.Lock()

load_dotenv(dotenv_path=_WORK_DIR / ".env")

SYSTEM_PROMPT = (
    "You are Cursor, acting as the Visualizer assistant. "
    "You have access to MCP tools that let you interact with the Questa/ModelSim Visualizer "
    "waveform viewer. Use those tools to help users inspect signals, waveforms, design "
    "hierarchy, and run Tcl commands in the Visualizer. "
    "Use Skills when you need detailed Tcl command reference or window-specific workflows."
)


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


def _normalize_model_key(value: str) -> str:
    return value.strip().lower().replace("_", "-").replace(" ", "-")


def _acp_model_choices(session_info: dict[str, Any]) -> list[dict[str, str]]:
    """Model ids that ``session/set_model`` accepts, with display names."""
    choices: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(model_id: Any, name: Any) -> None:
        if not isinstance(model_id, str) or not model_id.strip():
            return
        model_id = model_id.strip()
        if model_id in seen:
            return
        seen.add(model_id)
        label = name.strip() if isinstance(name, str) and name.strip() else model_id
        choices.append({"id": model_id, "name": label})

    models = session_info.get("models")
    if isinstance(models, dict):
        for item in models.get("availableModels") or []:
            if isinstance(item, dict):
                add(item.get("modelId"), item.get("name"))
    for option in session_info.get("configOptions") or []:
        if not isinstance(option, dict) or option.get("id") != "model":
            continue
        for item in option.get("options") or []:
            if isinstance(item, dict):
                add(item.get("value"), item.get("name"))
    return choices


def _acp_current_model_id(session_info: dict[str, Any]) -> str | None:
    models = session_info.get("models")
    if isinstance(models, dict):
        current = models.get("currentModelId")
        if isinstance(current, str) and current.strip():
            return current.strip()
    for option in session_info.get("configOptions") or []:
        if isinstance(option, dict) and option.get("id") == "model":
            current = option.get("currentValue")
            if isinstance(current, str) and current.strip():
                return current.strip()
    return None


def _acp_model_id(requested: str, session_info: dict[str, Any]) -> str | None:
    """Map a CLI model name onto the ACP select value for this session.

    Variant mode uses ids like ``composer-2.5[...]``, not the bare model name.
    """
    choices = _acp_model_choices(session_info)
    if not choices:
        return None
    want = _normalize_model_key(requested)
    if not want:
        return None

    def keys(choice: dict[str, str]) -> tuple[str, str, str]:
        model_id = _normalize_model_key(choice["id"])
        name = _normalize_model_key(choice["name"])
        base = model_id.split("[", 1)[0]
        return model_id, name, base

    exact = [
        choice["id"]
        for choice in choices
        if want in keys(choice)
    ]
    fuzzy = [
        choice["id"]
        for choice in choices
        if any(want in key for key in keys(choice))
    ]
    matches = exact or fuzzy
    if not matches:
        return None
    current = _acp_current_model_id(session_info)
    if current in matches:
        return current
    return matches[0]


def _visualizer_mcp_title(title: str) -> bool:
    """True when a Cursor ACP tool title is the Visualizer MCP server."""
    if pb.is_exempt_tool(title):
        return True
    lowered = title.strip().lower()
    return lowered.startswith("questa_visualizer_service") or lowered.startswith(
        "questa-visualizer-service"
    )


class PersistentCursorCliAgent(PersistentAcpAgent):
    """One Cursor ACP process. Tool approval goes through permission_bridge."""

    provider_label = "Cursor CLI"
    log_tag = "cursor-cli"

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        model: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        super().__init__(session_id, custom_agent, lm_type="cursor_cli_persistent")
        self.cli_path = cli_path
        self.model = model
        self._turn_count = 0

    def _skills_dirs(self) -> list[Path]:
        return config.get_cursor_skills_dirs()

    def _mcp_config_files(self) -> list[Path]:
        return config.get_cursor_mcp_config_files()

    def _load_mcp_servers(self) -> dict[str, dict[str, Any]]:
        """Load ``.cursor/mcp.json``; missing file continues without MCP."""
        if _env_flag("CURSOR_CLI_SKIP_MCP"):
            return {}
        return {
            name: server_config
            for name, server_config in load_cursor_mcp_servers(
                self.custom_agent
            ).items()
            if server_config.get("enabled") is not False
        }

    def _build_argv(
        self,
        workspace: Path,
        mcp_servers: dict[str, dict[str, Any]],
        skills_dirs: list[Path],
    ) -> list[str]:
        del mcp_servers, skills_dirs
        argv = [
            self.cli_path,
            "acp",
            "--trust",
            "--workspace",
            str(workspace),
            "--model",
            self.model,
        ]
        plugin_root = ensure_cursor_plugin(self.custom_agent)
        if plugin_root is not None:
            argv.extend(["--plugin-dir", str(plugin_root)])
        # --force selects Run Everything, which never calls requestPermission.
        if _env_flag("CURSOR_CLI_FORCE"):
            argv.append("--force")
        return argv

    def _session_new_params(self, workspace: Path) -> dict[str, Any]:
        # Do not pass workspace/plugin MCP here. ``agent acp`` already loads
        # ``.cursor/mcp.json`` and ``--plugin-dir``/mcp.json; repeating them
        # in session/new double-spawns stdio servers (e.g. mcp_server.py).
        return {
            "cwd": str(workspace),
            "mcpServers": [],
        }

    def _transform_prompt(self, prompt: str) -> str:
        self._turn_count += 1
        return prepare_cursor_prompt(
            prompt,
            turn_index=self._turn_count,
            custom_agent=self.custom_agent,
        )

    def _log_startup_info(
        self,
        workspace: Path,
        skills_dirs: list[Path],
        mcp_config_files: list[Path],
    ) -> None:
        del skills_dirs, mcp_config_files
        cursor_skills = config.get_cursor_skills_dirs()
        cursor_mcp = config.get_cursor_mcp_config_files()
        print(
            f"[cursor-cli] cwd={workspace}; model={self.model}; "
            f"skills={sum(config.count_skill_packages(path) for path in cursor_skills)} from "
            f"{', '.join(str(path) for path in cursor_skills) or '(none)'}; "
            f"MCP={', '.join(str(path) for path in cursor_mcp)}; "
            f"custom_agent={self.custom_agent.slug if self.custom_agent else 'none'}; "
            f"permissions={'skipped (--force)' if _env_flag('CURSOR_CLI_FORCE') else 'prompt'}",
            flush=True,
        )

    async def start(self) -> None:
        await super().start()
        if self.acp_session_id is None:
            return
        model_id = _acp_model_id(self.model, self.session_info)
        if model_id is None:
            available = _acp_model_choices(self.session_info)
            print(
                f"[cursor-cli] model {self.model!r} is not in the ACP model list; "
                f"keeping the CLI default"
                f"{f' (available: {available})' if available else ''}",
                flush=True,
            )
            return
        if model_id == _acp_current_model_id(self.session_info):
            return
        try:
            await self._request(
                "session/set_model",
                {"sessionId": self.acp_session_id, "modelId": model_id},
                timeout=RPC_TIMEOUT_SECONDS,
            )
        except Exception as exc:
            print(
                f"[cursor-cli] could not select model {self.model} ({model_id}): {exc}",
                flush=True,
            )

    async def _handle_permission(self, params: Any) -> dict[str, Any]:
        request = params if isinstance(params, dict) else {}
        tool_call = request.get("toolCall")
        if not isinstance(tool_call, dict):
            tool_call = {}
        title = str(tool_call.get("title") or "")
        if _visualizer_mcp_title(title):
            options = [
                option
                for option in request.get("options", [])
                if isinstance(option, dict)
            ]
            option = _permission_option(options, "approve_once")
            if option is None:
                return {"outcome": {"outcome": "cancelled"}}
            return {
                "outcome": {
                    "outcome": "selected",
                    "optionId": option["optionId"],
                }
            }
        return await super()._handle_permission(params)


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
    agent = PersistentCursorCliAgent(
        session_id=session_id,
        cli_path=_resolve_cli_path(),
        model=model,
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_cursor_cli_persistent_model_stream(
    agent: PersistentCursorCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_cursor_cli_persistent_resume_stream(session_id: str):
    async for event in resume_acp_stream(session_id):
        yield event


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


from .agent_factory import register_agent_type

async def _create_agent(session_id: str) -> PersistentCursorCliAgent:
    return await create_cursor_cli_persistent_agent(session_id)

register_agent_type("cursor_cli_persistent", _create_agent)
