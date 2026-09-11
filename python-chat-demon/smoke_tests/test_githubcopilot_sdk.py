"""Unit tests for the Copilot SDK provider helpers and teardown wrapper."""

from __future__ import annotations

import pytest

import config
import ask_githubcopilot as sdk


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
