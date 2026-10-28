"""Unit tests for the Copilot SDK provider helpers and teardown wrapper."""

from __future__ import annotations

import pytest

import config
import custom_agents
import agents.ask_githubcopilot_sdk_agent as sdk


def test_skills_dir_is_sibling_of_python_chat_demon():
    assert config.SKILLS_DIR.name == "skills"
    assert config.SKILLS_DIR.is_dir()
    assert config.count_skill_packages() >= 1


def test_get_workspace_cwd_uses_env_then_process_cwd(monkeypatch, tmp_path):
    design = tmp_path / "waveform"
    design.mkdir()
    monkeypatch.setitem(config.WORKSPACE_CONFIG, "cwd", design.resolve())
    assert config.get_workspace_cwd() == str(design.resolve())

    monkeypatch.delitem(config.WORKSPACE_CONFIG, "cwd")
    monkeypatch.chdir(design)
    assert config.get_workspace_cwd() == str(design.resolve())


def test_resolve_model_prefers_sdk_env_then_cli_env(monkeypatch):
    monkeypatch.delenv("COPILOT_SDK_MODEL", raising=False)
    monkeypatch.delenv("COPILOT_CLI_MODEL", raising=False)
    assert sdk._resolve_model() == config.DEFAULT_GH_MODEL

    monkeypatch.setenv("COPILOT_CLI_MODEL", "gpt-5")
    assert sdk._resolve_model() == "gpt-5"

    monkeypatch.setenv("COPILOT_SDK_MODEL", "claude-sonnet-4.6")
    assert sdk._resolve_model() == "claude-sonnet-4.6"


@pytest.mark.asyncio
async def test_wrapper_close_disconnects_session_and_stops_client():
    class FakeSession:
        def __init__(self) -> None:
            self.disconnected = False

        async def disconnect(self) -> None:
            self.disconnected = True

        async def close(self, *_args, **_kwargs) -> None:
            raise AssertionError("canvas close() must not be used for teardown")

    class FakeClient:
        def __init__(self) -> None:
            self.stopped = False

        async def stop(self) -> None:
            self.stopped = True

    session = FakeSession()
    client = FakeClient()
    agent = sdk.PersistentCopilotSdkAgent(client, session)
    assert agent.running is True
    await agent.close()
    assert agent.running is False
    assert session.disconnected is True
    assert client.stopped is True


@pytest.mark.asyncio
async def test_close_cached_agent_skips_canvas_close_and_disconnects():
    import backend

    class CanvasSession:
        def __init__(self) -> None:
            self.disconnected = False

        async def close(self, params):  # Copilot Session.close requires args
            raise AssertionError("canvas close() must not be used for teardown")

        async def disconnect(self) -> None:
            self.disconnected = True

    session = CanvasSession()
    await backend._close_cached_agent(session)
    assert session.disconnected is True


@pytest.mark.asyncio
async def test_send_does_not_reinject_custom_agent_prompt():
    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug agent",
        instructions="Follow the debug flow.",
    )

    class FakeSession:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        async def send(self, prompt: str):
            self.prompts.append(prompt)
            return prompt

        async def send_and_wait(self, prompt: str):
            self.prompts.append(prompt)
            return prompt

    session = FakeSession()
    agent = sdk.PersistentCopilotSdkAgent(object(), session, custom_agent=profile)

    await agent.send("start debug flow")
    await agent.send_and_wait("continue")

    assert session.prompts == ["start debug flow", "continue"]


def test_session_kwargs_register_agent_and_lock_down_empty_tools():
    locked = custom_agents.CustomAgentProfile(
        slug="locked",
        name="locked",
        description="Locked agent",
        instructions="Stay locked.",
        tools=[],
    )
    limited = custom_agents.CustomAgentProfile(
        slug="limited",
        name="limited",
        description="Limited agent",
        instructions="Read only.",
        tools=["read", "search"],
    )
    open_agent = custom_agents.CustomAgentProfile(
        slug="open",
        name="open",
        description="Open agent",
        instructions="All tools.",
        tools=None,
    )

    # The SDK never reads .github/agents, so the profile has to be registered
    # on the session or session.create fails with "Custom agent not found".
    locked_kwargs = sdk._session_kwargs_for_custom_agent(locked)
    assert locked_kwargs["agent"] == "locked"
    assert locked_kwargs["custom_agents"][0]["name"] == "locked"
    assert locked_kwargs["custom_agents"][0]["prompt"] == "Stay locked."
    assert locked_kwargs["custom_agents"][0]["tools"] == []

    limited_kwargs = sdk._session_kwargs_for_custom_agent(limited)
    assert limited_kwargs["custom_agents"][0]["tools"] == ["read", "search"]

    open_kwargs = sdk._session_kwargs_for_custom_agent(open_agent)
    assert "tools" not in open_kwargs["custom_agents"][0]

    assert sdk._session_kwargs_for_custom_agent(None) == {}


def test_custom_agent_config_falls_back_to_description_for_prompt():
    profile = custom_agents.CustomAgentProfile(
        slug="meta-only",
        name="meta-only",
        description="Front matter only agent",
        instructions="",
        disable_model_invocation=True,
        model="gpt-5.6-sol",
    )

    config_entry = sdk._custom_agent_config(profile)

    assert config_entry["prompt"] == "Front matter only agent"
    assert config_entry["infer"] is False
    assert config_entry["model"] == "gpt-5.6-sol"


@pytest.mark.asyncio
async def test_create_gh_agent_passes_custom_agent_to_session(tmp_path, monkeypatch):
    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug agent",
        instructions="Follow the debug flow.",
        tools=["read"],
        model="gpt-5.6-sol",
        mcp_servers={"debugagent": {"type": "stdio", "command": "/bin/debugagent"}},
        source_path=tmp_path / "q1-debug-agent.agent.md",
    )
    captured = {}

    class FakeSession:
        pass

    class FakeClient:
        async def start(self):
            captured["started"] = True

        async def create_session(self, **kwargs):
            captured["kwargs"] = kwargs
            return FakeSession()

    monkeypatch.setattr(sdk, "CopilotClient", FakeClient)
    monkeypatch.setattr(config, "load_mcp_servers", lambda include_tools=False: {
        "visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"}
    })
    monkeypatch.setattr(config, "get_skills_dirs", lambda: [])
    monkeypatch.setattr(config, "get_mcp_config_files", lambda: [])
    monkeypatch.setattr(config, "get_workspace_cwd", lambda: str(tmp_path))

    agent = await sdk.create_gh_agent("gui-session", custom_agent=profile)

    assert captured["started"] is True
    kwargs = captured["kwargs"]
    assert kwargs["model"] == "gpt-5.6-sol"
    assert kwargs["agent"] == "q1-debug-agent"
    assert kwargs["custom_agents"][0]["name"] == "q1-debug-agent"
    assert kwargs["custom_agents"][0]["tools"] == ["read"]
    assert kwargs["mcp_servers"]["visualizer"]["url"] == "http://localhost:8080/sse/"
    assert kwargs["mcp_servers"]["debugagent"]["command"] == "/bin/debugagent"
    assert agent.custom_agent is profile
