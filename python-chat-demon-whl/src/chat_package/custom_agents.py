"""Discover and parse provider custom-agent profiles.

- Copilot: ``.github/agents/*.agent.md``
- Claude: ``.claude/agents/*.md``
- Codex: ``.codex/agents/*.agent.md`` (GitHub-style) and ``*.toml`` (native)
- Cursor: ``.cursor/agents/*.md``
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import config

AGENT_FILE_SUFFIX = ".agent.md"
_DEFAULT_REMINDER_INTERVAL = 8
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)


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
    disable_model_invocation: bool = False
    user_invocable: bool = True
    metadata: dict[str, str] = field(default_factory=dict)
    mcp_servers: dict[str, dict[str, Any]] | None = None
    source_path: Path = Path()


def agent_slug_from_path(path: Path) -> str:
    name = path.name
    if name.endswith(AGENT_FILE_SUFFIX):
        return name[: -len(AGENT_FILE_SUFFIX)]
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


def parse_agent_file(path: Path) -> CustomAgentProfile:
    """Parse one *.agent.md file into a CustomAgentProfile."""
    text = path.read_text(encoding="utf-8")
    frontmatter, instructions = _split_frontmatter(text)
    meta = yaml.safe_load(frontmatter) if frontmatter.strip() else {}
    if not isinstance(meta, dict):
        raise ValueError(f"Agent front matter must be a mapping: {path}")

    slug = agent_slug_from_path(path)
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
        disable_model_invocation=disable_model_invocation,
        user_invocable=user_invocable,
        metadata=_parse_metadata(meta.get("metadata")),
        mcp_servers=_parse_mcp_servers(meta.get("mcp-servers")),
        source_path=path.resolve(),
    )


def _iter_agent_profile_paths(agents_dir: Path) -> list[Path]:
    """Return ``*.agent.md`` files only.

    Plain ``*.md`` notes in ``.github/agents`` are ignored so they cannot
    become profiles or change auto-select.
    """
    skip_names = {"readme.md", "agents.md"}
    seen: set[Path] = set()
    paths: list[Path] = []
    for path in sorted(agents_dir.glob(f"*{AGENT_FILE_SUFFIX}")):
        if not path.is_file() or path.name.lower() in skip_names:
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        paths.append(path)
    return paths


def discover_custom_agents(agents_dir: Path | None = None) -> dict[str, CustomAgentProfile]:
    """Return slug -> profile for every ``*.agent.md`` under ``.github/agents``."""
    target = config.get_agents_dir() if agents_dir is None else agents_dir
    if not target.is_dir():
        return {}

    profiles: dict[str, CustomAgentProfile] = {}
    for path in _iter_agent_profile_paths(target):
        try:
            profile = parse_agent_file(path)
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
    return profiles


def list_user_invocable_agents(agents_dir: Path | None = None) -> dict[str, CustomAgentProfile]:
    """Agents that may be presented in a manual picker UI."""
    return {
        slug: profile
        for slug, profile in discover_custom_agents(agents_dir).items()
        if profile.user_invocable
    }


def reminder_interval() -> int:
    """Turn cadence for compact custom-agent reminders (0 disables)."""
    raw = os.environ.get("COPILOT_CUSTOM_AGENT_REMINDER_INTERVAL", "").strip()
    if not raw:
        return _DEFAULT_REMINDER_INTERVAL
    try:
        return max(0, int(raw))
    except ValueError:
        return _DEFAULT_REMINDER_INTERVAL


def resolve_custom_agent(name: str | None = None) -> CustomAgentProfile | None:
    """Resolve the active custom agent for this session.

    Resolution order:
    1. Explicit ``name`` argument
    2. ``COPILOT_CUSTOM_AGENT`` environment variable
    3. When set to ``auto`` or unset, auto-select only if the repo has exactly
       one discovered ``*.agent.md`` profile, it is user-invocable, and it
       does not disable model invocation. Extra agent files never cause a
       silent pick of the remaining invocable profile.
    """
    profiles = discover_custom_agents()
    if not profiles:
        return None

    requested = (name or os.environ.get("COPILOT_CUSTOM_AGENT", "")).strip()
    if requested.lower() == "auto":
        requested = ""

    if requested:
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

    if len(profiles) != 1:
        return None
    profile = next(iter(profiles.values()))
    if not profile.user_invocable or profile.disable_model_invocation:
        return None
    return profile


def resolve_claude_custom_agent(
    name: str | None = None,
) -> CustomAgentProfile | None:
    """Load one Claude profile from ``<workspace>/.claude/agents``.

    ``CLAUDE_CUSTOM_AGENT`` may select another filename. The requested
    ``q1-debug-agent.md`` profile is the default. Set the variable to
    ``none`` or ``off`` to disable it explicitly.
    """
    requested = (
        name
        if name is not None
        else os.environ.get("CLAUDE_CUSTOM_AGENT", "q1-debug-agent")
    ).strip()
    if not requested or requested.lower() in {"none", "off", "false", "0"}:
        return None
    filename = Path(requested).name
    if not filename.endswith(".md"):
        filename = f"{filename}.md"
    path = config.workspace_root() / ".claude" / "agents" / filename
    if not path.is_file():
        return None
    return parse_agent_file(path)


def parse_codex_agent_toml(path: Path) -> CustomAgentProfile:
    """Parse a native Codex ``.codex/agents/*.toml`` custom-agent file."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Codex agent TOML must be a table: {path}")

    name = str(data.get("name") or path.stem).strip()
    if not name:
        raise ValueError(f"Codex agent profile {path} is missing required name")
    description = str(data.get("description") or "").strip()
    if not description:
        raise ValueError(
            f"Codex agent profile {path} is missing required description"
        )
    instructions = str(
        data.get("developer_instructions") or data.get("instructions") or ""
    ).strip()
    mcp_raw = data.get("mcp_servers")
    mcp_servers: dict[str, dict[str, Any]] | None = None
    if isinstance(mcp_raw, dict):
        mcp_servers = {
            key: dict(value)
            for key, value in mcp_raw.items()
            if isinstance(key, str) and isinstance(value, dict)
        } or None

    return CustomAgentProfile(
        slug=name,
        name=name,
        description=description,
        instructions=instructions,
        tools=None,
        model=str(data["model"]).strip() if data.get("model") else None,
        target=None,
        disable_model_invocation=False,
        user_invocable=True,
        metadata={},
        mcp_servers=mcp_servers,
        source_path=path.resolve(),
    )


def _iter_codex_agent_profile_paths(agents_dir: Path) -> list[Path]:
    """Return Codex agent files: ``*.agent.md`` (GitHub-style) and ``*.toml``."""
    skip_names = {"readme.md", "agents.md", "readme.toml"}
    seen: set[Path] = set()
    paths: list[Path] = []
    for pattern in (f"*{AGENT_FILE_SUFFIX}", "*.toml"):
        for path in sorted(agents_dir.glob(pattern)):
            if not path.is_file() or path.name.lower() in skip_names:
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            paths.append(path)
    return paths


def discover_codex_custom_agents(
    agents_dir: Path | None = None,
) -> dict[str, CustomAgentProfile]:
    """Return slug -> profile for agents under ``.codex/agents``."""
    target = config.get_codex_agents_dir() if agents_dir is None else agents_dir
    if not target.is_dir():
        return {}

    profiles: dict[str, CustomAgentProfile] = {}
    for path in _iter_codex_agent_profile_paths(target):
        try:
            if path.suffix.lower() == ".toml":
                profile = parse_codex_agent_toml(path)
            else:
                profile = parse_agent_file(path)
        except ValueError as exc:
            print(f"[codex-custom-agents] skipping {path}: {exc}", flush=True)
            continue
        if profile.slug in profiles:
            print(
                f"[codex-custom-agents] skipping {path}: duplicate slug "
                f"{profile.slug!r} (already loaded from "
                f"{profiles[profile.slug].source_path})",
                flush=True,
            )
            continue
        profiles[profile.slug] = profile
    return profiles


def resolve_codex_custom_agent(
    name: str | None = None,
) -> CustomAgentProfile | None:
    """Resolve the active Codex custom agent from ``.codex/agents``.

    Resolution order mirrors Copilot's ``resolve_custom_agent``:
    1. Explicit ``name`` argument
    2. ``CODEX_CUSTOM_AGENT`` environment variable
    3. Auto-select only when the repo has exactly one discovered profile
       that is user-invocable and does not disable model invocation

    Set ``CODEX_CUSTOM_AGENT`` to ``none`` / ``off`` to disable selection.
    """
    profiles = discover_codex_custom_agents()
    if not profiles:
        return None

    requested = (
        name if name is not None else os.environ.get("CODEX_CUSTOM_AGENT", "")
    ).strip()
    if requested.lower() in {"none", "off", "false", "0"}:
        return None
    if requested.lower() == "auto":
        requested = ""

    if requested:
        if requested in profiles:
            profile = profiles[requested]
        else:
            requested_lower = requested.lower()
            profile = None
            for slug, candidate in profiles.items():
                if (
                    slug.lower() == requested_lower
                    or candidate.name.lower() == requested_lower
                ):
                    profile = candidate
                    break
            if profile is None:
                # Allow selecting by filename stem (e.g. q1-debug-agent.agent.md).
                stem = Path(requested).stem
                if stem.endswith(".agent"):
                    stem = stem[: -len(".agent")]
                for slug, candidate in profiles.items():
                    if slug.lower() == stem.lower():
                        profile = candidate
                        break
                    if candidate.source_path.stem.lower() in {
                        stem.lower(),
                        f"{stem.lower()}.agent",
                    }:
                        profile = candidate
                        break
            if profile is None:
                available = ", ".join(sorted(profiles))
                raise ValueError(
                    f"Unknown Codex custom agent {requested!r}. "
                    f"Available agents in .codex/agents: {available}"
                )
        if not profile.user_invocable:
            print(
                f"[codex-custom-agents] selected non-user-invocable agent "
                f"{profile.slug!r} via explicit programmatic request",
                flush=True,
            )
        return profile

    if len(profiles) != 1:
        return None
    profile = next(iter(profiles.values()))
    if not profile.user_invocable or profile.disable_model_invocation:
        return None
    return profile


def _iter_cursor_agent_profile_paths(agents_dir: Path) -> list[Path]:
    """Return Cursor agent markdown files under ``.cursor/agents``."""
    skip_names = {"readme.md", "agents.md"}
    seen: set[Path] = set()
    paths: list[Path] = []
    for path in sorted(agents_dir.glob("*.md")):
        if not path.is_file() or path.name.lower() in skip_names:
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        paths.append(path)
    return paths


def discover_cursor_custom_agents(
    agents_dir: Path | None = None,
) -> dict[str, CustomAgentProfile]:
    """Return slug -> profile for agents under ``.cursor/agents``."""
    target = config.get_cursor_agents_dir() if agents_dir is None else agents_dir
    if not target.is_dir():
        return {}

    profiles: dict[str, CustomAgentProfile] = {}
    for path in _iter_cursor_agent_profile_paths(target):
        try:
            profile = parse_agent_file(path)
        except ValueError as exc:
            print(f"[cursor-custom-agents] skipping {path}: {exc}", flush=True)
            continue
        if profile.slug in profiles:
            print(
                f"[cursor-custom-agents] skipping {path}: duplicate slug "
                f"{profile.slug!r} (already loaded from "
                f"{profiles[profile.slug].source_path})",
                flush=True,
            )
            continue
        profiles[profile.slug] = profile
    return profiles


def resolve_cursor_custom_agent(
    name: str | None = None,
) -> CustomAgentProfile | None:
    """Resolve the active Cursor custom agent from ``.cursor/agents``.

    Resolution order mirrors Codex:
    1. Explicit ``name`` argument
    2. ``CURSOR_CUSTOM_AGENT`` environment variable
    3. Auto-select only when the repo has exactly one discovered profile
       that is user-invocable and does not disable model invocation

    Set ``CURSOR_CUSTOM_AGENT`` to ``none`` / ``off`` to disable selection.
    """
    profiles = discover_cursor_custom_agents()
    if not profiles:
        return None

    requested = (
        name if name is not None else os.environ.get("CURSOR_CUSTOM_AGENT", "")
    ).strip()
    if requested.lower() in {"none", "off", "false", "0"}:
        return None
    if requested.lower() == "auto":
        requested = ""

    if requested:
        if requested in profiles:
            profile = profiles[requested]
        else:
            requested_lower = requested.lower()
            profile = None
            for slug, candidate in profiles.items():
                if (
                    slug.lower() == requested_lower
                    or candidate.name.lower() == requested_lower
                ):
                    profile = candidate
                    break
            if profile is None:
                stem = Path(requested).stem
                if stem.endswith(".agent"):
                    stem = stem[: -len(".agent")]
                for slug, candidate in profiles.items():
                    if slug.lower() == stem.lower():
                        profile = candidate
                        break
            if profile is None:
                available = ", ".join(sorted(profiles))
                raise ValueError(
                    f"Unknown Cursor custom agent {requested!r}. "
                    f"Available agents in .cursor/agents: {available}"
                )
        if not profile.user_invocable:
            print(
                f"[cursor-custom-agents] selected non-user-invocable agent "
                f"{profile.slug!r} via explicit programmatic request",
                flush=True,
            )
        return profile

    if len(profiles) != 1:
        return None
    profile = next(iter(profiles.values()))
    if not profile.user_invocable or profile.disable_model_invocation:
        return None
    return profile


def build_claude_system_prompt(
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


def build_agent_prompt_prefix(profile: CustomAgentProfile) -> str:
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


def build_agent_prompt_reminder(profile: CustomAgentProfile) -> str:
    """Compact reminder for long persistent sessions."""
    return (
        f"Continue operating as the {profile.slug} custom agent ({profile.name}).\n\n"
        f"Agent scope: {profile.description}\n\n"
        "Follow the agent instructions established at the start of this session."
    )


def apply_prompt_context(
    profile: CustomAgentProfile,
    user_prompt: str,
    *,
    turn_index: int,
    reminder_every: int | None = None,
) -> str:
    """Attach full or reminder agent context to a user prompt when needed."""
    prompt = user_prompt.strip()
    interval = reminder_interval() if reminder_every is None else max(0, reminder_every)

    if turn_index <= 0:
        raise ValueError("turn_index must be positive")

    if turn_index == 1:
        return f"{build_agent_prompt_prefix(profile)}\n\n---\n\n{prompt}"

    if interval > 0 and turn_index > 1 and (turn_index - 1) % interval == 0:
        return f"{build_agent_prompt_reminder(profile)}\n\n---\n\n{prompt}"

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
