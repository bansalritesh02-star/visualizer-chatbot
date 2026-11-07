# Shared configuration for the python-chat-demon server.

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from typing import Any

import yaml

# Default model IDs per provider.
DEFAULT_CLAUDE_MODEL: str = "claude-opus-4-8"
DEFAULT_GH_MODEL: str = "gpt-5.6-sol"
DEFAULT_CURSOR_MODEL: str = "composer-2.5"

# Values accepted in ``<workspace>/.q1atk/config.yaml`` ``coding_agent``.
Q1ATK_CODING_AGENTS: frozenset[str] = frozenset(
    {"cursor", "github-copilot", "claude-code", "codex"}
)

# MCP_CONFIG_FILE: Path = Path(__file__).with_name("mcp.json")

# Fallback skill tree bundled with the package (src/chat_package/skills).
# Design workspaces prefer <cwd>/.github/skills when that directory exists.
SKILLS_DIR: Path = Path(__file__).with_name("skills")

# When set (1/true/yes/on), load workspace and bundled skills together.
# MCP configs are workspace-only; the bundled MCP fallback is disabled.
MERGE_WORKSPACE_RESOURCES_ENV = "AGENT_MERGE_WORKSPACE_RESOURCES"

# Design/project directory for agent Read/Bash. Visualizer starts bundle.py
# with cwd=python-chat-demon; the design path is --sessions_work_dir.
WORKSPACE_CONFIG: dict[str, Path] = {}

__all__ = [
    "DEFAULT_CLAUDE_MODEL",
    "DEFAULT_CURSOR_MODEL",
    "DEFAULT_GH_MODEL",
    # "MCP_CONFIG_FILE",
    "MERGE_WORKSPACE_RESOURCES_ENV",
    "SKILLS_DIR",
    "apply_copilot_skills_env",
    "apply_workspace_cwd",
    "count_skill_packages",
    "get_claude_agent_file",
    "get_claude_mcp_config_files",
    "get_claude_skills_dirs",
    "get_codex_agents_dir",
    "get_codex_mcp_config_files",
    "get_codex_skills_dirs",
    "get_cursor_agents_dir",
    "get_cursor_mcp_config_files",
    "get_cursor_skills_dirs",
    "get_plugin_root",
    "get_agents_dir",
    "get_mcp_config_file",
    "get_mcp_config_files",
    "get_skills_dir",
    "get_skills_dirs",
    "get_q1atk_coding_agent",
    "get_workspace_cwd",
    "get_workspace_root",
    "Q1ATK_CODING_AGENTS",
    "load_mcp_servers",
    "load_mcp_servers_from_files",
    "load_claude_mcp_servers",
    "load_codex_mcp_servers",
    "load_cursor_mcp_servers",
    "load_mcp_url",
    "merge_workspace_resources",
    "resolve_mcp_config_file",
    "resolve_mcp_config_files",
    "resolve_skills_dir",
    "resolve_skills_dirs",
    "workspace_agents_dir",
    "workspace_root",
]


# Cache keyed by resolved config path + mtime so /health polling stays quiet.
_Q1ATK_CODING_AGENT_CACHE: dict[str, Any] = {
    "path": None,
    "mtime": None,
    "value": None,
}


def get_q1atk_coding_agent() -> str | None:
    """Return ``coding_agent`` from ``<workspace>/.q1atk/config.yaml``, if set.

    Recognized values: ``cursor``, ``github-copilot``, ``claude-code``, ``codex``.
    Missing ``.q1atk`` / file / field, or an unknown value, returns ``None`` so
    the UI keeps the unrestricted agent dropdown.
    """
    config_path = workspace_root() / ".q1atk" / "config.yaml"
    resolved = str(config_path.resolve()) if config_path.exists() else str(config_path)
    mtime: float | None = None
    if config_path.is_file():
        try:
            mtime = config_path.stat().st_mtime
        except OSError:
            mtime = None

    cached_path = _Q1ATK_CODING_AGENT_CACHE.get("path")
    cached_mtime = _Q1ATK_CODING_AGENT_CACHE.get("mtime")
    if cached_path == resolved and cached_mtime == mtime:
        return _Q1ATK_CODING_AGENT_CACHE.get("value")  # type: ignore[return-value]

    value: str | None = None
    if not config_path.is_file():
        print(
            f"[agent-prefs] no file at {config_path}; coding_agent=None "
            "(full agent dropdown)",
            flush=True,
        )
    else:
        try:
            data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            print(f"[agent-prefs] could not read {config_path}: {exc}", flush=True)
            data = None
        if isinstance(data, dict):
            raw = data.get("coding_agent")
            if isinstance(raw, str):
                candidate = raw.strip().lower()
                if candidate in Q1ATK_CODING_AGENTS:
                    value = candidate
                    print(
                        f"[agent-prefs] loaded coding_agent={value!r} from {config_path}",
                        flush=True,
                    )
                else:
                    print(
                        f"[agent-prefs] ignoring unknown coding_agent={raw!r} "
                        f"in {config_path}",
                        flush=True,
                    )
            else:
                print(
                    f"[agent-prefs] {config_path} has no string coding_agent "
                    f"(got {raw!r}); coding_agent=None",
                    flush=True,
                )
        elif data is not None:
            print(
                f"[agent-prefs] {config_path} is not a mapping; coding_agent=None",
                flush=True,
            )

    _Q1ATK_CODING_AGENT_CACHE["path"] = resolved
    _Q1ATK_CODING_AGENT_CACHE["mtime"] = mtime
    _Q1ATK_CODING_AGENT_CACHE["value"] = value
    return value


def get_workspace_cwd() -> str:
    """Directory agents should treat as the project (Read/Bash default).

    Return the workspace already published by ``apply_workspace_cwd``. When
    used standalone, fall back to the process cwd.
    """
    return str(WORKSPACE_CONFIG.get("cwd", Path.cwd()))


def apply_workspace_cwd(path: Path | str | None = None) -> Path:
    """Publish the design cwd so every agent backend sees the same workspace."""
    if path is not None:
        workspace = Path(path).expanduser().resolve()
        if not workspace.is_dir():
            raise FileNotFoundError(
                f"sessions work directory does not exist or is not a directory: {path}"
            )
    else:
        workspace = Path(get_workspace_cwd())
    WORKSPACE_CONFIG["cwd"] = workspace
    return workspace


def workspace_root() -> Path:
    return Path(get_workspace_cwd()).expanduser().resolve()


def get_plugin_root(name: str) -> Path:
    """Generated plugin dir inside the sessions work dir (not the package dir)."""
    return workspace_root() / name


def workspace_agents_dir() -> Path:
    return workspace_root() / ".github" / "agents"


def get_claude_agent_file(agent_name: str = "q1-debug-agent") -> Path:
    """Return one workspace-local Claude custom-agent profile path."""
    return workspace_root() / ".claude" / "agents" / f"{agent_name}.md"


def merge_workspace_resources() -> bool:
    """Whether to bundle workspace and chatbot MCP/skills together."""
    raw = os.environ.get(MERGE_WORKSPACE_RESOURCES_ENV, "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _dedupe_paths(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(path)
    return unique


def resolve_skills_dirs() -> list[Path]:
    """Skill trees to load.

    Default: ``<workspace>/.github/skills`` if it exists, else ``SKILLS_DIR``.
    Merge mode: both directories that exist, workspace first.
    """
    design_skills = workspace_root() / ".github" / "skills"
    if merge_workspace_resources():
        return _dedupe_paths(
            [path for path in (design_skills, SKILLS_DIR) if path.is_dir()]
        ) or [design_skills if design_skills.is_dir() else SKILLS_DIR]
    if design_skills.is_dir():
        return [design_skills]
    return [SKILLS_DIR]


def get_claude_skills_dirs() -> list[Path]:
    """Resolve Claude skill trees using Claude's workspace conventions.

    Default behavior mirrors Copilot: prefer ``<workspace>/.claude/skills``
    when present, otherwise use the bundled Visualizer skill tree. In merge
    mode both are returned, bundled first and workspace second.
    """
    workspace_skills = workspace_root() / ".claude" / "skills"
    if merge_workspace_resources():
        return _dedupe_paths(
            [path for path in (SKILLS_DIR, workspace_skills) if path.is_dir()]
        ) or [workspace_skills if workspace_skills.is_dir() else SKILLS_DIR]
    if workspace_skills.is_dir():
        return [workspace_skills]
    return [SKILLS_DIR]


def resolve_skills_dir() -> Path:
    """Prefer ``<workspace>/.github/skills``, else the chatbot repo skill tree."""
    return resolve_skills_dirs()[0]


def resolve_mcp_config_files() -> list[Path]:
    """Load only the workspace's ``.vscode/mcp.json`` configuration."""
    design_mcp = workspace_root() / ".vscode" / "mcp.json"
    # if merge_workspace_resources():
    #     files = [path for path in (MCP_CONFIG_FILE, design_mcp) if path.is_file()]
    #     return _dedupe_paths(files) or [design_mcp if design_mcp.is_file() else MCP_CONFIG_FILE]
    # if design_mcp.is_file():
    #     return [design_mcp]
    # return [MCP_CONFIG_FILE]
    return [design_mcp]


def get_claude_mcp_config_files() -> list[Path]:
    """Load only Claude's workspace ``.mcp.json`` configuration."""
    workspace_mcp = workspace_root() / ".mcp.json"
    # if merge_workspace_resources():
    #     files = [path for path in (MCP_CONFIG_FILE, workspace_mcp) if path.is_file()]
    #     return _dedupe_paths(files) or [
    #         workspace_mcp if workspace_mcp.is_file() else MCP_CONFIG_FILE
    #     ]
    # if workspace_mcp.is_file():
    #     return [workspace_mcp]
    # return [MCP_CONFIG_FILE]
    return [workspace_mcp]



def get_codex_mcp_config_files() -> list[Path]:
    """MCP configs for Codex CLI / SDK.

    ``<workspace>/.codex/config.toml`` ``[mcp_servers.*]`` when that file
    exists, otherwise the bundled Visualizer ``mcp.json``. The two files are
    not merged.
    """
    codex_toml = workspace_root() / ".codex" / "config.toml"
    if codex_toml.is_file():
        return [codex_toml]
    return []


def get_cursor_mcp_config_files() -> list[Path]:
    """MCP config for Cursor CLI / SDK: ``<workspace>/.cursor/mcp.json``."""
    return [workspace_root() / ".cursor" / "mcp.json"]


def get_cursor_skills_dirs() -> list[Path]:
    """Skill trees for Cursor CLI / SDK.

    Workspace skills live under ``<workspace>/.cursor/skills``. Merge mode
    combines the bundled Visualizer skills with that tree. Default prefers
    ``.cursor/skills`` when present, else the bundled skill tree.
    """
    cursor_skills = workspace_root() / ".cursor" / "skills"
    if merge_workspace_resources():
        return _dedupe_paths(
            [path for path in (SKILLS_DIR, cursor_skills) if path.is_dir()]
        ) or [cursor_skills if cursor_skills.is_dir() else SKILLS_DIR]
    if cursor_skills.is_dir():
        return [cursor_skills]
    return [SKILLS_DIR]


def get_cursor_agents_dir() -> Path:
    """Cursor custom-agent profiles live under ``<workspace>/.cursor/agents``."""
    return workspace_root() / ".cursor" / "agents"


def get_codex_skills_dirs() -> list[Path]:
    """Skill trees for Codex CLI / SDK (``skills/extraRoots/set``).

    Workspace skills live under ``<workspace>/.codex/skills``. Merge mode
    combines bundled Visualizer skills with that tree. Default prefers
    ``.codex/skills`` when present, else the bundled skill tree.
    """
    codex_skills = workspace_root() / ".codex" / "skills"
    if merge_workspace_resources():
        return _dedupe_paths(
            [path for path in (SKILLS_DIR, codex_skills) if path.is_dir()]
        ) or [SKILLS_DIR]
    if codex_skills.is_dir():
        return [codex_skills]
    return [SKILLS_DIR]


def resolve_mcp_config_file() -> Path:
    """Return the workspace's ``.vscode/mcp.json`` path."""
    files = resolve_mcp_config_files()
    design_mcp = workspace_root() / ".vscode" / "mcp.json"
    if merge_workspace_resources() and design_mcp.is_file():
        return design_mcp
    return files[0]


def get_workspace_root() -> Path:
    return workspace_root()


def get_skills_dir() -> Path:
    return resolve_skills_dir()


def get_skills_dirs() -> list[Path]:
    return resolve_skills_dirs()


def get_mcp_config_file() -> Path:
    return resolve_mcp_config_file()


def get_mcp_config_files() -> list[Path]:
    return resolve_mcp_config_files()


def get_agents_dir() -> Path:
    return workspace_agents_dir()


def get_codex_agents_dir() -> Path:
    """Codex custom-agent profiles live under ``<workspace>/.codex/agents``."""
    return workspace_root() / ".codex" / "agents"


def _normalize_mcp_servers_payload(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    for key in ("mcpServers", "servers"):
        nested = data.get(key)
        if isinstance(nested, dict):
            return {
                name: dict(value)
                for name, value in nested.items()
                if isinstance(name, str) and isinstance(value, dict)
            }

    servers: dict[str, dict[str, Any]] = {}
    for name, value in data.items():
        if not isinstance(name, str) or not isinstance(value, dict):
            continue
        if any(field in value for field in ("type", "transport", "url", "command")):
            servers[name] = dict(value)
    if servers:
        return servers
    raise ValueError("mcp.json must define MCP servers")


def apply_copilot_skills_env(
    env: dict[str, str],
    skills_dir: Path | None = None,
    skills_dirs: list[Path] | None = None,
) -> dict[str, str]:
    """Make Copilot CLI load Visualizer SKILL.md packages.

    The SDK takes ``skill_directories=[skills_dir]``. Copilot CLI does not.
    Extra skill trees are discovered only through ``COPILOT_SKILLS_DIRS``
    (comma-separated dirs that *contain* skill folders). ``--add-dir`` only
    loads ``.github/skills`` under that path, so it is not equivalent.
    """
    if skills_dirs is not None:
        targets = skills_dirs
    elif skills_dir is not None:
        targets = [skills_dir]
    else:
        targets = get_skills_dirs()

    existing = [part.strip() for part in env.get("COPILOT_SKILLS_DIRS", "").split(",") if part.strip()]
    for target in targets:
        if not target.is_dir():
            continue
        extra = str(target)
        if extra not in existing:
            existing.append(extra)
    if existing:
        env["COPILOT_SKILLS_DIRS"] = ",".join(existing)
    return env


def count_skill_packages(skills_dir: Path | None = None) -> int:
    targets = [skills_dir] if skills_dir is not None else get_skills_dirs()
    total = 0
    for target in _dedupe_paths([path for path in targets if path is not None]):
        if not target.is_dir():
            continue
        total += sum(
            1 for child in target.iterdir() if child.is_dir() and (child / "SKILL.md").is_file()
        )
    return total

# lm_type values accepted by /chat/{session_id}:
#   "github_copilot", "github_copilot_cli_persistent",
#   "claude_cli_persistent", "codex_cli_persistent", "cursor_cli_persistent",
#   "claude_sdk_agent", "codex_sdk_agent", "cursor_sdk_agent",
#   "claude_agent", "fuse_ai", "dvt_llms"


def _load_mcp_servers_file(config_file: Path) -> dict[str, dict[str, Any]]:
    if not config_file.exists():
        return {}

    data = json.loads(config_file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_file} must contain a top-level object")
    return _normalize_mcp_servers_payload(data)


def _load_mcp_servers_toml(config_file: Path) -> dict[str, dict[str, Any]]:
    """Load ``[mcp_servers.<name>]`` tables from a Codex ``config.toml``."""
    if not config_file.exists():
        return {}

    data = tomllib.loads(config_file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_file} must contain a top-level table")
    mcp = data.get("mcp_servers")
    if mcp is None:
        return {}
    if not isinstance(mcp, dict):
        raise ValueError(f"{config_file}: mcp_servers must be a table")

    servers: dict[str, dict[str, Any]] = {}
    for name, value in mcp.items():
        if not isinstance(name, str) or not isinstance(value, dict):
            continue
        entry = dict(value)
        if "type" not in entry and "transport" not in entry:
            if entry.get("command"):
                entry["type"] = "stdio"
            elif entry.get("url"):
                entry["type"] = "http"
        servers[name] = entry
    return servers


def _load_mcp_servers_any(config_file: Path) -> dict[str, dict[str, Any]]:
    if config_file.suffix.lower() == ".toml":
        return _load_mcp_servers_toml(config_file)
    return _load_mcp_servers_file(config_file)


def load_mcp_servers_from_files(
    config_files: list[Path], *, include_tools: bool = False
) -> dict[str, dict[str, Any]]:
    """Merge MCP files in order; later files override duplicate server names."""
    if not config_files:
        return {}

    servers: dict[str, dict[str, Any]] = {}
    for config_file in config_files:
        if not config_file.exists():
            continue
        servers.update(_load_mcp_servers_any(config_file))
    if include_tools:
        return {
            name: (
                {**server_config, "tools": server_config.get("tools", ["*"])}
                if "tools" not in server_config
                else server_config
            )
            for name, server_config in servers.items()
        }
    return servers


def load_mcp_servers(include_tools: bool = False) -> dict[str, dict[str, Any]]:
    """Load Copilot MCP config from the workspace."""
    return load_mcp_servers_from_files(
        get_mcp_config_files(), include_tools=include_tools
    )


def load_claude_mcp_servers(
    include_tools: bool = False,
) -> dict[str, dict[str, Any]]:
    """Load Claude MCP config from the workspace."""
    return load_mcp_servers_from_files(
        get_claude_mcp_config_files(), include_tools=include_tools
    )




def load_codex_mcp_servers(
    include_tools: bool = False,
) -> dict[str, dict[str, Any]]:
    """Load Codex MCP from ``.codex/config.toml``, or bundled mcp.json if absent."""
    return load_mcp_servers_from_files(
        get_codex_mcp_config_files(), include_tools=include_tools
    )


def load_cursor_mcp_servers(
    include_tools: bool = False,
) -> dict[str, dict[str, Any]]:
    """Load Cursor MCP from ``<workspace>/.cursor/mcp.json``."""
    return load_mcp_servers_from_files(
        get_cursor_mcp_config_files(), include_tools=include_tools
    )


def load_mcp_url(server_name: str = "questa_visualizer_service") -> str:
    """Load the MCP URL for a configured server from mcp.json.

    Returns an empty string when the server is not configured so that
    agents can still start without a valid MCP config.
    """
    servers = load_mcp_servers()
    server = servers.get(server_name)
    if server is None:
        return ""

    url = server.get("url")
    if not isinstance(url, str) or not url:
        return ""
    return url
