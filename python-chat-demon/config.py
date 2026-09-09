# Shared configuration for the python-chat-demon server.

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# Default model IDs per provider.
DEFAULT_CLAUDE_MODEL: str = "claude-opus-4-8"
DEFAULT_GH_MODEL: str = "gpt-5.6-sol"

MCP_CONFIG_FILE: Path = Path(__file__).with_name("mcp.json")

# Agent skills live beside python-chat-demon (visualizer-chatbot/skills/<name>/SKILL.md).
# Resolve from this file, not Path.cwd(). Visualizer's QProcess cwd is
# python-chat-demon; the design directory is --sessions_work_dir / env.
SKILLS_DIR: Path = Path(__file__).resolve().parent.parent / "skills"

# Design/project directory for agent Read/Bash. Visualizer starts bundle.py
# with cwd=python-chat-demon; the design path is --sessions_work_dir or this env.
AGENT_WORKSPACE_CWD_ENV = "AGENT_WORKSPACE_CWD"


def resolve_workspace_cwd() -> Path:
    """Directory agents should treat as the project (Read/Bash default).

    Preference: ``AGENT_WORKSPACE_CWD``, then process cwd.
    ``bundle.apply_workspace_cwd`` publishes this from ``--sessions_work_dir``.
    """
    explicit = os.environ.get(AGENT_WORKSPACE_CWD_ENV, "").strip()
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(
                f"{AGENT_WORKSPACE_CWD_ENV}={explicit!r} is not a directory"
            )
        return path
    return Path.cwd().resolve()


def apply_workspace_cwd(path: Path | str | None = None) -> Path:
    """Publish the design cwd so every agent backend sees the same workspace."""
    if path is not None:
        workspace = Path(path).expanduser().resolve()
        if not workspace.is_dir():
            raise FileNotFoundError(
                f"sessions work directory does not exist or is not a directory: {path}"
            )
    else:
        workspace = resolve_workspace_cwd()
    os.environ[AGENT_WORKSPACE_CWD_ENV] = str(workspace)
    return workspace


def apply_copilot_skills_env(env: dict[str, str], skills_dir: Path | None = None) -> dict[str, str]:
    """Make Copilot CLI load Visualizer SKILL.md packages.

    The SDK takes ``skill_directories=[skills_dir]``. Copilot CLI does not.
    Extra skill trees are discovered only through ``COPILOT_SKILLS_DIRS``
    (comma-separated dirs that *contain* skill folders). ``--add-dir`` only
    loads ``.github/skills`` under that path, so it is not equivalent.
    """
    target = SKILLS_DIR if skills_dir is None else skills_dir
    if not target.is_dir():
        return env
    extra = str(target)
    existing = [part.strip() for part in env.get("COPILOT_SKILLS_DIRS", "").split(",") if part.strip()]
    if extra not in existing:
        existing.append(extra)
        env["COPILOT_SKILLS_DIRS"] = ",".join(existing)
    return env


def count_skill_packages(skills_dir: Path | None = None) -> int:
    target = SKILLS_DIR if skills_dir is None else skills_dir
    if not target.is_dir():
        return 0
    return sum(1 for child in target.iterdir() if child.is_dir() and (child / "SKILL.md").is_file())

# lm_type values accepted by /chat/{session_id}:
#   "github copilot", "github copilot cli persistent", "github copilot cli",
#   "claude cli persistent", "claude sdk agent", "claude agent", "fuse ai",
#   "dvt llms"


def load_mcp_servers(include_tools: bool = False) -> dict[str, dict[str, Any]]:
    """Load shared MCP server config from mcp.json next to this module."""
    if not MCP_CONFIG_FILE.exists():
        raise FileNotFoundError(f"Missing MCP config file: {MCP_CONFIG_FILE}")

    data = json.loads(MCP_CONFIG_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("mcp.json must contain a top-level object")

    servers: dict[str, dict[str, Any]] = {}
    for name, value in data.items():
        if not isinstance(name, str) or not isinstance(value, dict):
            raise ValueError("mcp.json must map server names to objects")
        server_config = dict(value)
        if include_tools and "tools" not in server_config:
            server_config["tools"] = ["*"]
        servers[name] = server_config
    return servers


def load_mcp_url(server_name: str = "questa-visualizer-service") -> str:
    """Load the MCP URL for a configured server from mcp.json."""
    servers = load_mcp_servers()
    try:
        server = servers[server_name]
    except KeyError as exc:
        raise KeyError(f"Missing MCP server '{server_name}' in {MCP_CONFIG_FILE}") from exc

    url = server.get("url")
    if not isinstance(url, str) or not url:
        raise ValueError(f"MCP server '{server_name}' must define a non-empty url")
    return url
