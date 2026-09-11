"""Discover and parse custom agent profiles for GitHub Copilot (``.github/agents/*.agent.md``) and Claude (``.claude/agents/*.md``)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

import config

AGENT_TYPE_GITHUB = "github"
AGENT_TYPE_CLAUDE = "claude"

# File suffix used to discover/strip agent slugs, keyed by agent_type.
_AGENT_FILE_SUFFIXES = {
    AGENT_TYPE_GITHUB: ".agent.md",
    AGENT_TYPE_CLAUDE:  ".md",
}

_DEFAULT_REMINDER_INTERVAL = 8


_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)

# Mtime-based cache for discover_custom_agents: (dir, type) -> (mtime_snapshot, profiles)
_discovery_cache: dict[tuple[Path, str], tuple[dict[str, int], dict[str, CustomAgentProfile]]] = {}


@dataclass(frozen=True)
class CustomAgentProfile:
    """Parsed repository custom agent profile."""

    slug: str
    name: str
    description: str
    instructions: str
    tools: list[str] | None = None
    model: str | None = None
    target: str | None = None
    copyright: str | None = None
    license: str | None = None
    disable_model_invocation: bool = False
    user_invocable: bool = True
    metadata: dict[str, str] = field(default_factory=dict)
    mcp_servers: dict[str, dict[str, Any]] | None = None
    source_path: Path = Path()
    agent_type: str = AGENT_TYPE_GITHUB


def _agent_file_suffix(agent_type: str) -> str:
    try:
        return _AGENT_FILE_SUFFIXES[agent_type]
    except KeyError:
        available = ", ".join(sorted(_AGENT_FILE_SUFFIXES))
        raise ValueError(f"Unknown agent_type {agent_type!r}. Expected one of: {available}")


def _default_agents_dir(agent_type: str) -> Path:
    if agent_type == AGENT_TYPE_CLAUDE:
        return config.workspace_root() / ".claude" / "agents"
    return config.get_agents_dir()


def agent_slug_from_path(path: Path, agent_type: str = AGENT_TYPE_GITHUB) -> str:
    suffix = _agent_file_suffix(agent_type)
    name = path.name
    if name.endswith(suffix):
        return name[: -len(suffix)]
    return path.stem


def _split_frontmatter(text: str) -> tuple[str, str]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return "", text.lstrip("\n")
    return match.group(1), match.group(2).lstrip("\n")


def _parse_tools(value: Any) -> list[str] | None:
    """Return None when all tools are enabled; [] when the profile disables tools."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "*":
            return None
        if not stripped:
            return []
        return [part.strip() for part in stripped.split(",") if part.strip()]
    if isinstance(value, list):
        if len(value) == 0:
            return []
        tools = [str(item).strip() for item in value if str(item).strip()]
        if tools == ["*"]:
            return None
        return tools
    raise ValueError(f"Unsupported tools value: {value!r}")


def _parse_metadata(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(key): str(item) for key, item in value.items()}


def _parse_mcp_servers(value: Any) -> dict[str, dict[str, Any]] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("mcp-servers front matter must be a mapping")
    servers: dict[str, dict[str, Any]] = {}
    for name, server in value.items():
        if isinstance(name, str) and isinstance(server, dict):
            servers[name] = dict(server)
    return servers or None

def _parse_bool(value: Any, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1"}:
            return True
        if lowered in {"false", "no", "0"}:
            return False
    raise ValueError(f"Expected boolean front matter value, got {value!r}")


def _parse_invocation_flags(meta: dict[str, Any]) -> tuple[bool, bool]:
    """Return (disable_model_invocation, user_invocable)."""
    disable = meta.get("disable-model-invocation")
    infer = meta.get("infer")
    user_invocable = meta.get("user-invocable")

    if disable is not None:
        disable_model_invocation = _parse_bool(disable, default=False)
    elif infer is not None:
        disable_model_invocation = not _parse_bool(infer, default=True)
    else:
        disable_model_invocation = False

    if user_invocable is None:
        return disable_model_invocation, True
    return disable_model_invocation, _parse_bool(user_invocable, default=True)

def parse_agent_file(path: Path, agent_type: str = AGENT_TYPE_GITHUB) -> CustomAgentProfile:
    """Parse one *.agent.md file into a CustomAgentProfile."""
    text = path.read_text(encoding="utf-8")
    frontmatter, instructions = _split_frontmatter(text)
    meta = yaml.safe_load(frontmatter) if frontmatter.strip() else {}
    if not isinstance(meta, dict):
        raise ValueError(f"Agent front matter must be a mapping: {path}")

    slug = agent_slug_from_path(path, agent_type)
    name = str(meta.get("name") or slug).strip()
    description = str(meta.get("description") or "").strip()
    if not description:
        raise ValueError(f"Agent profile {path} is missing required description")

    disable_model_invocation, user_invocable = _parse_invocation_flags(meta)

    return CustomAgentProfile(
        slug=slug,
        name=name,
        description=description,
        instructions=instructions.strip(),
        tools=_parse_tools(meta.get("tools")),
        model=str(meta["model"]).strip() if meta.get("model") else None,
        target=str(meta["target"]).strip() if meta.get("target") else None,
        copyright=str(meta["copyright"]).strip() if meta.get("copyright") else None,
        license=str(meta["license"]).strip() if meta.get("license") else None,
        disable_model_invocation=disable_model_invocation,
        user_invocable=user_invocable,
        metadata=_parse_metadata(meta.get("metadata")),
        mcp_servers=_parse_mcp_servers(meta.get("mcp-servers")),
        source_path=path.resolve(),
        agent_type=agent_type,
    )


def discover_custom_agents(
    agents_dir: Path | None = None, agent_type: str = AGENT_TYPE_GITHUB
) -> dict[str, CustomAgentProfile]:
    """Return slug -> profile for every agent file under the agents directory.

    ``agent_type`` selects both the default agents directory and the file
    suffix used to discover/strip slugs (``.agent.md`` for GitHub, ``.md`` for Claude).

    Results are cached and only re-parsed when agent files are added, removed,
    or modified on disk.
    """
    suffix = _agent_file_suffix(agent_type)
    target = _default_agents_dir(agent_type) if agents_dir is None else agents_dir
    if not target.is_dir():
        return {}

    files = sorted(p for p in target.glob(f"*{suffix}") if p.is_file())
    mtime_snapshot = {p.name: p.stat().st_mtime_ns for p in files}

    cache_key = (target, agent_type)
    cached = _discovery_cache.get(cache_key)
    if cached is not None and cached[0] == mtime_snapshot:
        return cached[1]

    profiles: dict[str, CustomAgentProfile] = {}
    for path in files:
        try:
            profile = parse_agent_file(path, agent_type=agent_type)
        except ValueError as exc:
            print(f"[custom-agents] skipping {path}: {exc}", flush=True)
            continue
        if profile.slug in profiles:
            print(
                f"[custom-agents] skipping {path}: duplicate slug {profile.slug!r} "
                f"(already loaded from {profiles[profile.slug].source_path})",
                flush=True,
            )
            continue
        profiles[profile.slug] = profile
    _discovery_cache[cache_key] = (mtime_snapshot, profiles)
    return profiles

def reminder_interval() -> int:
    """Turn cadence for compact custom-agent reminders (0 disables)."""
    raw = os.environ.get("COPILOT_CUSTOM_AGENT_REMINDER_INTERVAL", "").strip()
    if not raw:
        return _DEFAULT_REMINDER_INTERVAL
    try:
        return max(0, int(raw))
    except ValueError:
        return _DEFAULT_REMINDER_INTERVAL


def resolve_custom_agent(
    name: str | None = None, agent_type: str = AGENT_TYPE_GITHUB
) -> CustomAgentProfile | None:
    """Resolve the active custom agent for this session.

    Requires an explicit, non-empty ``name``; an empty/``None``/``"auto"``
    name returns ``None`` immediately without picking any profile.
    """
    profiles = discover_custom_agents(agent_type=agent_type)
    if not profiles:
        return None

    requested = (name or "").strip()
    if requested.lower() == "auto":
        requested = ""

    if not requested:
        return None

    if requested in profiles:
        profile = profiles[requested]
    else:
        requested_lower = requested.lower()
        profile = None
        for slug, candidate in profiles.items():
            if slug.lower() == requested_lower or candidate.name.lower() == requested_lower:
                profile = candidate
                break
        if profile is None:
            available = ", ".join(sorted(profiles))
            raise ValueError(
                f"Unknown custom agent {requested!r}. Available agents: {available}"
            )
    if not profile.user_invocable:
        print(
            f"[custom-agents] selected non-user-invocable agent {profile.slug!r} "
            "via explicit programmatic request",
            flush=True,
        )
    return profile


def _build_claude_system_prompt(
    base_prompt: str, profile: CustomAgentProfile | None
) -> str:
    """Apply a workspace Claude profile as the primary agent persona."""
    if profile is None:
        return base_prompt
    return (
        f"{base_prompt.rstrip()}\n\n"
        f"Active custom agent: {profile.name} ({profile.slug})\n"
        f"Agent description: {profile.description}\n\n"
        f"{profile.instructions.strip()}"
    ).strip()


def _build_agent_prompt_prefix(profile: CustomAgentProfile) -> str:
    """Build a Copilot-style explicit custom-agent invocation block."""
    lines = [
        f"Use the {profile.slug} custom agent for this task.",
        "",
        "Agent description:",
        profile.description,
        "",
        profile.instructions,
    ]
    return "\n".join(lines).strip()

def _build_agent_prompt_reminder(profile: CustomAgentProfile) -> str:
    """Compact reminder for long persistent sessions."""
    return (
        f"Continue operating as the {profile.slug} custom agent ({profile.name}).\n\n"
        f"Agent scope: {profile.description}\n\n"
        "Follow the agent instructions established at the start of this session."
    )


def apply_prompt_context(
    profile: CustomAgentProfile | None,
    user_prompt: str,
    *,
    turn_index: int,
    agent_type: str = AGENT_TYPE_GITHUB,
    reminder_every: int | None = None,
) -> str:
    """Attach full or reminder agent context to a user prompt when needed.

    ``agent_type`` selects which builder produces the turn-1 context:
    ``AGENT_TYPE_CLAUDE`` uses the Claude system-prompt style, everything
    else uses the Copilot-style explicit invocation prefix.
    """
    prompt = user_prompt.strip()

    if turn_index <= 0:
        raise ValueError("turn_index must be positive")

    if profile is None:
        return prompt

    if turn_index == 1:
        if agent_type == AGENT_TYPE_CLAUDE:
            return _build_claude_system_prompt(prompt, profile)
        return f"{_build_agent_prompt_prefix(profile)}\n\n---\n\n{prompt}"

    interval = reminder_interval() if reminder_every is None else max(0, reminder_every)
    if interval > 0 and turn_index > 1 and (turn_index - 1) % interval == 0:
        return f"{_build_agent_prompt_reminder(profile)}\n\n---\n\n{prompt}"

    return prompt

def merge_agent_mcp_servers(
    base_servers: dict[str, dict[str, Any]],
    profile: CustomAgentProfile | None,
) -> dict[str, dict[str, Any]]:
    """Merge profile-local MCP servers into the workspace MCP config."""
    if profile is None or not profile.mcp_servers:
        return base_servers

    merged = dict(base_servers)
    for name, server in profile.mcp_servers.items():
        server_config = dict(server)
        server_type = str(server_config.get("type") or "").lower()
        if server_type == "local":
            server_config["type"] = "stdio"
        merged[name] = server_config
    return merged
