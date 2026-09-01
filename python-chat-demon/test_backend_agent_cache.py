"""Tests for backend agent cache teardown on provider switch."""

from __future__ import annotations

import pytest

import backend


class _FakePersistent:
    def __init__(self) -> None:
        self.running = True
        self.closed = False

    async def close(self) -> None:
        self.closed = True
        self.running = False


class _FakeSdk:
    def __init__(self) -> None:
        self.disconnected = False

    async def disconnect(self) -> None:
        self.disconnected = True


@pytest.fixture(autouse=True)
def _isolate_agent_cache():
    previous = dict(backend.agents)
    backend.agents.clear()
    yield
    backend.agents.clear()
    backend.agents.update(previous)


@pytest.mark.asyncio
async def test_switching_provider_closes_previous_persistent_child():
    previous = _FakePersistent()
    backend.agents[("claude cli persistent", "gui-1")] = previous
    other_session = _FakePersistent()
    backend.agents[("claude cli persistent", "gui-2")] = other_session

    await backend._retire_other_session_agents("gui-1", "github copilot")

    assert previous.closed is True
    assert ("claude cli persistent", "gui-1") not in backend.agents
    assert other_session.closed is False
    assert backend.agents[("claude cli persistent", "gui-2")] is other_session


@pytest.mark.asyncio
async def test_switching_provider_disconnects_sdk_client():
    previous = _FakeSdk()
    backend.agents[("claude sdk agent", "gui-1")] = previous

    await backend._retire_other_session_agents("gui-1", "claude cli persistent")

    assert previous.disconnected is True
    assert ("claude sdk agent", "gui-1") not in backend.agents


@pytest.mark.asyncio
async def test_same_provider_is_not_retired():
    current = _FakePersistent()
    backend.agents[("claude cli persistent", "gui-1")] = current

    await backend._retire_other_session_agents("gui-1", "claude cli persistent")

    assert current.closed is False
    assert backend.agents[("claude cli persistent", "gui-1")] is current
