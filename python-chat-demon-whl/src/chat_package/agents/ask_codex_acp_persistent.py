"""Persistent Codex ACP backend using ``@agentclientprotocol/codex-acp``.

This provider wraps Codex CLI via the ``codex-acp`` npm adapter which exposes
standard Agent Client Protocol (ACP) over stdio — the same wire format used by
GitHub Copilot CLI.  The existing native Codex backend
(``ask_codex_cli_persistent.py``) is left untouched.

The ``codex-acp`` adapter is invocable via ``npx -y @agentclientprotocol/codex-acp``
and is configured entirely through environment variables.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import WebSocket

from .. import config
from .. import custom_agents
from .. import permission_bridge as pb
from .acp_agent import (
    PersistentAcpAgent,
    _mcp_servers_as_acp,
    _permission_option,
    cleanup_suspended_acp_stream,
    resume_acp_stream,
)
from ..stream_utils import send_text_stream_over_websocket

_DEFAULT_SANDBOX = "workspace-write"

# codex-acp INITIAL_AGENT_MODE uses Codex's own sandbox names
_SANDBOX_TO_AGENT_MODE = {
    "read-only": "read-only",
    "workspace-write": "workspace-write",
    "danger-full-access": "agent-full-access",
}


def _resolve_codex_acp_path() -> str:
    """Find the ``codex-acp`` binary or fall back to ``npx``.

    Checks ``CODEX_ACP_PATH`` env var first, then ``codex-acp`` on PATH,
    then ``npx`` on PATH.
    """
    explicit = os.environ.get("CODEX_ACP_PATH", "").strip()
    if explicit:
        if os.path.isfile(explicit) and os.access(explicit, os.X_OK):
            return explicit
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(
            f"CODEX_ACP_PATH={explicit!r} is not an executable"
        )

    found = shutil.which("codex-acp")
    if found:
        return found

    npx = shutil.which("npx")
    if npx:
        return npx

    raise FileNotFoundError(
        "codex-acp not found on PATH and npx is unavailable. "
        "Install @agentclientprotocol/codex-acp globally, or set CODEX_ACP_PATH."
    )


def _sandbox_mode() -> str:
    raw = os.environ.get("CODEX_CLI_SANDBOX", _DEFAULT_SANDBOX).strip()
    allowed = {"read-only", "workspace-write", "danger-full-access"}
    if raw not in allowed:
        raise ValueError(
            f"CODEX_CLI_SANDBOX={raw!r} is invalid; expected one of {sorted(allowed)}"
        )
    return raw


def _build_codex_home_with_skills(skills_dirs: list[Path]) -> Path:
    """Overlay of the real CODEX_HOME whose ``skills/`` links every skill package.

    codex-acp hides Codex's ``skills/extraRoots/set`` RPC, so skills are
    exposed through ``$CODEX_HOME/skills`` instead.
    """
    real_home = Path(
        os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    ).expanduser()
    overlay = Path(tempfile.gettempdir()) / f"codex-acp-home-{os.getuid()}"
    overlay.mkdir(mode=0o700, exist_ok=True)

    def _relink(link: Path, target: Path) -> None:
        if link.is_symlink() or link.exists():
            if link.is_symlink() and link.resolve() == target.resolve():
                return
            if link.is_symlink():
                link.unlink()
            else:
                return
        link.symlink_to(target)

    if real_home.is_dir() and real_home.resolve() != overlay.resolve():
        for entry in real_home.iterdir():
            if entry.name != "skills":
                _relink(overlay / entry.name, entry)

    skills_root = overlay / "skills"
    if skills_root.is_symlink():
        skills_root.unlink()
    skills_root.mkdir(exist_ok=True)
    for stale in skills_root.iterdir():
        if stale.is_symlink():
            stale.unlink()
    # Later dirs (workspace) take precedence over earlier (bundled) on name clash.
    for skills_dir in [real_home / "skills", *skills_dirs]:
        if not skills_dir.is_dir():
            continue
        for pkg in skills_dir.iterdir():
            if pkg.is_dir() and (pkg / "SKILL.md").is_file():
                link = skills_root / pkg.name
                if link.is_symlink():
                    link.unlink()
                link.symlink_to(pkg.resolve())
    return overlay


class PersistentCodexAcpAgent(PersistentAcpAgent):
    """Codex-specific ACP agent wrapping ``codex-acp`` over stdio."""

    provider_label = "Codex ACP"
    log_tag = "codex-acp-persistent"

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        super().__init__(
            session_id, custom_agent, lm_type="codex_acp_persistent"
        )
        self.cli_path = cli_path
        self._custom_agent_turn_count = 0

    def _skills_dirs(self) -> list[Path]:
        return config.get_codex_skills_dirs()

    def _mcp_config_files(self) -> list[Path]:
        return config.get_codex_mcp_config_files()

    def _load_mcp_servers(self) -> dict[str, dict[str, Any]]:
        return custom_agents.merge_agent_mcp_servers(
            config.load_codex_mcp_servers(), self.custom_agent
        )

    def _build_argv(
        self,
        workspace: Path,
        mcp_servers: dict[str, dict[str, Any]],
        skills_dirs: list[Path],
    ) -> list[str]:
        del mcp_servers, skills_dirs
        if self.cli_path.endswith("npx") or os.path.basename(self.cli_path) == "npx":
            return [self.cli_path, "-y", "@agentclientprotocol/codex-acp"]
        return [self.cli_path]

    def _build_env(
        self, workspace: Path, skills_dirs: list[Path]
    ) -> dict[str, str]:
        env = os.environ.copy()

        codex_skills = [
            path for path in config.get_codex_skills_dirs() if path.is_dir()
        ]
        env["CODEX_HOME"] = str(_build_codex_home_with_skills(codex_skills))

        sandbox = _sandbox_mode()
        agent_mode = _SANDBOX_TO_AGENT_MODE.get(sandbox, "workspace-write")
        env["INITIAL_AGENT_MODE"] = agent_mode

        codex_path = os.environ.get("CODEX_CLI_PATH", "").strip()
        if codex_path:
            env["CODEX_PATH"] = codex_path

        model = os.environ.get("CODEX_CLI_MODEL", "").strip()
        if model:
            codex_config: dict[str, Any] = {}
            try:
                codex_config = json.loads(env.get("CODEX_CONFIG", "{}"))
            except (json.JSONDecodeError, TypeError):
                codex_config = {}
            codex_config["model"] = model
            env["CODEX_CONFIG"] = json.dumps(codex_config)

        return env

    def _transform_prompt(self, prompt: str) -> str:
        return self._prepare_prompt(prompt)

    def _log_startup_info(
        self,
        workspace: Path,
        skills_dirs: list[Path],
        mcp_config_files: list[Path],
    ) -> None:
        mcp_label = ", ".join(str(path) for path in mcp_config_files)
        codex_skills = [
            path for path in config.get_codex_skills_dirs() if path.is_dir()
        ]
        skills_label = ", ".join(str(path) for path in codex_skills) or "(none)"
        skill_count = sum(config.count_skill_packages(p) for p in codex_skills)
        print(
            f"[codex-acp-persistent] cwd={workspace}; "
            f"skills: {skill_count} packages from {skills_label}; mcp={mcp_label}",
            flush=True,
        )
        if self.custom_agent is not None:
            print(
                f"[codex-acp-persistent] custom agent: {self.custom_agent.slug} "
                f"({self.custom_agent.name}) from {self.custom_agent.source_path}",
                flush=True,
            )
        else:
            discovered = custom_agents.discover_codex_custom_agents()
            if discovered:
                available = ", ".join(sorted(discovered))
                print(
                    f"[codex-acp-persistent] no custom agent selected; "
                    f"available: {available}",
                    flush=True,
                )

    def _default_permission_title(self) -> str:
        return "Codex ACP action"

    def _prepare_prompt(self, prompt: str) -> str:
        if self.custom_agent is None:
            return prompt
        self._custom_agent_turn_count += 1
        return custom_agents.apply_prompt_context(
            self.custom_agent,
            prompt,
            turn_index=self._custom_agent_turn_count,
        )


# ---------------------------------------------------------------------------
# Module-level duck-typed functions (backend.py dispatch interface)
# ---------------------------------------------------------------------------


async def create_codex_acp_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCodexAcpAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_codex_custom_agent()
    )
    agent = PersistentCodexAcpAgent(
        session_id=session_id,
        cli_path=_resolve_codex_acp_path(),
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_codex_acp_persistent_model_stream(
    agent: PersistentCodexAcpAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_codex_acp_persistent_resume_stream(session_id: str):
    async for event in resume_acp_stream(session_id):
        yield event


async def invoke_codex_acp_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentCodexAcpAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    await send_text_stream_over_websocket(websocket, agent.stream_prompt(prompt))


async def cancel_codex_acp_persistent_stream(
    agent: PersistentCodexAcpAgent,
) -> None:
    await agent.cancel()


def resolve_codex_acp_persistent_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
) -> bool:
    return StreamingAgentBase.resolve_permission_for_session(
        session_id, request_id, action, feedback
    )


from .agent_factory import register_agent_type

async def create_agent(session_id: str) -> PersistentCodexAcpAgent:
    return await create_codex_acp_persistent_agent(session_id)


register_agent_type("codex_acp_persistent", create_agent)
