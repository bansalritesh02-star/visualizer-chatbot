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
from pathlib import Path
from typing import Any

from fastapi import WebSocket

from . import config
from . import custom_agents
from . import permission_bridge as pb
from .acp_agent import (
    PersistentAcpAgent,
    _mcp_servers_as_acp,
    _permission_option,
    cleanup_suspended_acp_stream,
    resume_acp_stream,
)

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
        super().__init__(session_id, custom_agent)
        self.cli_path = cli_path
        self._custom_agent_turn_count = 0

    def _build_argv(
        self,
        workspace: Path,
        mcp_servers: dict[str, dict[str, Any]],
        skills_dirs: list[Path],
    ) -> list[str]:
        if self.cli_path.endswith("npx") or os.path.basename(self.cli_path) == "npx":
            return [self.cli_path, "-y", "@agentclientprotocol/codex-acp"]
        return [self.cli_path]

    def _build_env(
        self, workspace: Path, skills_dirs: list[Path]
    ) -> dict[str, str]:
        env = os.environ.copy()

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
        print(
            f"[codex-acp-persistent] cwd={workspace}; mcp={mcp_label}",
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
    parts: list[str] = []
    async for event in agent.stream_prompt(prompt):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})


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
    return pb.resolve_permission(session_id, request_id, action, feedback)
