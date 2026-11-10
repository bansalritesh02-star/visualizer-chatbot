"""Lazy registry for creating provider agent sessions."""

from __future__ import annotations

import importlib
from typing import Awaitable, Callable

from .agent_base import StreamingAgentBase

AgentCreator = Callable[[str], Awaitable[StreamingAgentBase]]

_AGENT_MODULES: dict[str, str] = {
    "dvt_llms": ".ask_agent",
    "claude_agent": ".ask_claude_agent",
    "claude_sdk_agent": ".ask_claude_sdk_agent",
    "codex_sdk_agent": ".ask_codex_sdk_agent",
    "claude_cli_persistent": ".ask_claude_cli_persistent",
    "codex_cli_persistent": ".ask_codex_cli_persistent",
    "codex_acp_persistent": ".ask_codex_acp_persistent",
    "fuse_ai": ".ask_fuse_agent",
    "github_copilot": ".ask_githubcopilot_sdk_agent",
    "github_copilot_sdk_agent": ".ask_githubcopilot_sdk_agent",
    "github_copilot_cli": ".ask_githubcopilot_cli",
    "github_copilot_cli_persistent": ".ask_githubcopilot_cli_persistent",
    "github_copilot_acp_persistent": ".ask_githubcopilot_acp_persistent",
    "cursor_sdk_agent": ".ask_cursor_sdk_agent",
    "cursor_cli_persistent": ".ask_cursor_cli_persistent",
}


class AgentFactory:
    """Resolve registered factories while importing providers only on demand."""

    def __init__(self, module_map: dict[str, str] | None = None) -> None:
        self._module_map = module_map if module_map is not None else _AGENT_MODULES
        self._factories: dict[str, AgentCreator] = {}

    def register(self, lm_type: str, factory: AgentCreator) -> None:
        self._factories[lm_type] = factory

    def _resolve(self, lm_type: str) -> AgentCreator:
        factory = self._factories.get(lm_type)
        if factory is not None:
            return factory

        module_name = self._module_map.get(lm_type)
        if module_name is None:
            raise ValueError(f"Unknown agent type: {lm_type}")

        importlib.import_module(module_name, package=__package__)
        factory = self._factories.get(lm_type)
        if factory is None:
            raise RuntimeError(
                f"Agent module {module_name} did not register type {lm_type!r}"
            )
        return factory

    async def create(
        self, lm_type: str, session_id: str
    ) -> StreamingAgentBase:
        return await self._resolve(lm_type)(session_id)


agent_factory = AgentFactory()


def register_agent_type(lm_type: str, factory: AgentCreator) -> None:
    agent_factory.register(lm_type, factory)