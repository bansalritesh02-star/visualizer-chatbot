"""Persistent GitHub Copilot CLI backend using Agent Client Protocol (ACP).

Unlike ``ask_githubcopilot_cli.py``, this provider starts one
``copilot --acp --stdio`` child process when the GUI session is created and
reuses that same process and ACP session for every chat turn.

ACP support in Copilot CLI is currently public preview.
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
    if found:
        return found
    raise FileNotFoundError(
        "Copilot CLI not found on PATH. Install GitHub Copilot CLI, or set "
        "COPILOT_CLI_PATH to the executable."
    )


def _skill_add_dirs(workspace: Path, skills_dirs: list[Path]) -> list[Path]:
    """Trust skill trees that sit outside the design workspace."""
    extra: list[Path] = []
    root = workspace.resolve()
    seen = {root}
    for skills_dir in skills_dirs:
        if not skills_dir.is_dir():
            continue
        resolved = skills_dir.resolve()
        if resolved in seen:
            continue
        try:
            resolved.relative_to(root)
        except ValueError:
            seen.add(resolved)
            extra.append(resolved)
    return extra


def _build_cli_argv(
    cli_path: str,
    model: str,
    workspace: Path,
    mcp_servers: dict[str, dict[str, Any]],
    custom_agent: custom_agents.CustomAgentProfile | None = None,
    extra_dirs: list[Path] | None = None,
) -> list[str]:
    """Build the persistent ``copilot --acp`` command line."""
    argv = [
        cli_path,
        "--acp",
        "--stdio",
        "--model",
        model,
        "--no-auto-update",
        "--additional-mcp-config",
        json.dumps({"mcpServers": mcp_servers}),
        "--add-dir",
        str(workspace),
    ]
    seen = {str(Path(workspace).resolve())}
    for directory in extra_dirs or []:
        resolved = str(Path(directory).resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        argv.extend(["--add-dir", resolved])
    if custom_agent is not None:
        argv.extend(["--agent", custom_agent.slug])
        if custom_agent.tools is not None:
            if custom_agent.tools:
                argv.extend(["--available-tools", *custom_agent.tools])
            else:
                argv.append("--available-tools=")
    return argv


class PersistentCopilotCliAgent(PersistentAcpAgent):
    """Copilot-specific ACP agent wrapping ``copilot --acp --stdio``."""

    provider_label = "Copilot ACP"
    log_tag = "copilot-cli-persistent"

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        model: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
    ) -> None:
        super().__init__(session_id, custom_agent)
        self.cli_path = cli_path
        self.model = model
        self._custom_agent_turn_count = 0

    def _build_argv(
        self,
        workspace: Path,
        mcp_servers: dict[str, dict[str, Any]],
        skills_dirs: list[Path],
    ) -> list[str]:
        model = self.model
        if self.custom_agent and self.custom_agent.model:
            model = self.custom_agent.model
        return _build_cli_argv(
            self.cli_path,
            model,
            workspace,
            mcp_servers,
            custom_agent=self.custom_agent,
            extra_dirs=_skill_add_dirs(workspace, skills_dirs),
        )

    def _build_env(
        self, workspace: Path, skills_dirs: list[Path]
    ) -> dict[str, str]:
        return config.apply_copilot_skills_env(
            os.environ.copy(), skills_dirs=skills_dirs
        )

    def _transform_prompt(self, prompt: str) -> str:
        return self._prepare_prompt(prompt)

    def _log_startup_info(
        self,
        workspace: Path,
        skills_dirs: list[Path],
        mcp_config_files: list[Path],
    ) -> None:
        skills_label = ", ".join(str(path) for path in skills_dirs) or "(none)"
        mcp_label = ", ".join(str(path) for path in mcp_config_files)
        present_skills = [path for path in skills_dirs if path.is_dir()]
        if present_skills:
            print(
                f"[copilot-cli-persistent] cwd={workspace}; skills: "
                f"{config.count_skill_packages()} packages from {skills_label}; "
                f"mcp={mcp_label}",
                flush=True,
            )
        else:
            print(
                f"[copilot-cli-persistent] cwd={workspace}; WARNING: skills directory "
                f"not found: {skills_label}; mcp={mcp_label}",
                flush=True,
            )
        if self.custom_agent is not None:
            print(
                f"[copilot-cli-persistent] custom agent: {self.custom_agent.slug} "
                f"({self.custom_agent.name}) from {self.custom_agent.source_path}",
                flush=True,
            )
        else:
            discovered = custom_agents.discover_custom_agents()
            if discovered:
                available = ", ".join(sorted(discovered))
                print(
                    f"[copilot-cli-persistent] no custom agent selected; "
                    f"available: {available}",
                    flush=True,
                )

    def _default_permission_title(self) -> str:
        return "Copilot CLI action"

    def _prepare_prompt(self, prompt: str) -> str:
        """Apply custom-agent instructions when ACP ignores ``--agent``."""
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


async def create_gh_cli_persistent_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCopilotCliAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_custom_agent()
    )
    model = os.environ.get("COPILOT_CLI_MODEL", config.DEFAULT_GH_MODEL)
    if selected_agent and selected_agent.model:
        model = selected_agent.model
    agent = PersistentCopilotCliAgent(
        session_id=session_id,
        cli_path=_resolve_cli_path(),
        model=model,
        custom_agent=selected_agent,
    )
    await agent.start()
    return agent


async def invoke_gh_cli_persistent_model_stream(
    agent: PersistentCopilotCliAgent, prompt: str, session_id: str
):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_gh_cli_persistent_resume_stream(session_id: str):
    async for event in resume_acp_stream(session_id):
        yield event


async def invoke_gh_cli_persistent_model_websocket(
    websocket: WebSocket,
    agent: PersistentCopilotCliAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    parts: list[str] = []
    async for event in agent.stream_prompt(prompt):
        if event.get("type") == "text":
            parts.append(str(event.get("content") or ""))
    await websocket.send_json({"type": "text", "content": "".join(parts)})


async def cancel_gh_cli_persistent_stream(
    agent: PersistentCopilotCliAgent,
) -> None:
    await agent.cancel()


def resolve_gh_cli_persistent_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
) -> bool:
    return pb.resolve_permission(session_id, request_id, action, feedback)
