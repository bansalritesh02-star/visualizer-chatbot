"""Unit tests for the persistent Copilot CLI ACP provider."""

from __future__ import annotations

import asyncio
import json

import pytest

import ask_githubcopilot_cli_persistent as persistent


class _RaisingStream:
    """stdout whose read fails while the child process stays alive."""

    def __init__(self, error: BaseException) -> None:
        self._error = error

    async def readuntil(self, separator: bytes = b"\n") -> bytes:
        raise self._error


class _NeverExitingProcess:
    """A child that keeps running, so ``wait()`` must never be awaited."""

    pid = 4242

    def __init__(self, stdout, returncode=None) -> None:
        self.stdout = stdout
        self.stderr = None
        self.stdin = None
        self.returncode = returncode
        self.killed = False

    async def wait(self) -> None:
        await asyncio.Event().wait()

    def kill(self) -> None:
        self.killed = True


def test_mcp_servers_are_converted_to_acp(monkeypatch):
    monkeypatch.setattr(
        persistent,
        "load_mcp_servers",
        lambda: {
            "visualizer": {
                "type": "sse",
                "url": "http://localhost:8080/sse/",
            },
            "remote": {
                "type": "streamable-http",
                "url": "https://example.com/mcp",
                "headers": {"Authorization": "Bearer test"},
            },
        },
    )

    assert persistent._mcp_servers_as_acp() == [
        {
            "name": "visualizer",
            "type": "sse",
            "url": "http://localhost:8080/sse/",
            "headers": [],
        },
        {
            "name": "remote",
            "type": "http",
            "url": "https://example.com/mcp",
            "headers": [{"name": "Authorization", "value": "Bearer test"}],
        },
    ]


def test_stdio_mcp_server_is_converted_to_acp(monkeypatch):
    monkeypatch.setattr(
        persistent,
        "load_mcp_servers",
        lambda: {
            "local": {
                "type": "stdio",
                "command": "/usr/bin/server",
                "args": ["--json"],
                "env": {"TOKEN": "secret"},
            }
        },
    )

    assert persistent._mcp_servers_as_acp() == [
        {
            "name": "local",
            "type": "stdio",
            "command": "/usr/bin/server",
            "args": ["--json"],
            "env": [{"name": "TOKEN", "value": "secret"}],
        }
    ]


def test_permission_option_prefers_matching_scope():
    options = [
        {"optionId": "once", "kind": "allow_once"},
        {"optionId": "always", "kind": "allow_always"},
        {"optionId": "reject", "kind": "reject_once"},
    ]

    assert persistent._permission_option(options, "approve_once")["optionId"] == "once"
    assert persistent._permission_option(options, "approve_all")["optionId"] == "always"
    assert persistent._permission_option(options, "deny")["optionId"] == "reject"


def test_permission_option_fails_closed():
    assert persistent._permission_option([], "approve_once") is None


def test_acp_message_is_ndjson_serializable(monkeypatch):
    monkeypatch.setattr(
        persistent,
        "load_mcp_servers",
        lambda: {
            "visualizer": {
                "type": "sse",
                "url": "http://localhost:8080/sse/",
            }
        },
    )
    message = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "session/new",
        "params": {
            "cwd": "/tmp",
            "mcpServers": persistent._mcp_servers_as_acp(),
        },
    }

    assert json.loads(json.dumps(message)) == message


def test_skills_dir_is_sibling_of_python_chat_demon():
    from config import SKILLS_DIR, count_skill_packages

    assert SKILLS_DIR.name == "skills"
    assert SKILLS_DIR.is_dir()
    assert count_skill_packages() >= 1
    assert (SKILLS_DIR / "visualizer-tcl-commands-user" / "SKILL.md").is_file()


@pytest.mark.asyncio
async def test_stdout_reader_failure_ends_the_turn_instead_of_hanging():
    agent = persistent.PersistentCopilotCliAgent(
        "gui-session", "/bin/copilot", "gpt-5.6-sol"
    )
    error = ValueError("Separator is not found, and chunk exceed the limit")
    process = _NeverExitingProcess(_RaisingStream(error))
    agent.process = process
    agent._event_queue = asyncio.Queue()
    prompt_request = asyncio.get_running_loop().create_future()
    agent._pending[1] = prompt_request

    await asyncio.wait_for(agent._read_loop(), timeout=5)

    with pytest.raises(ValueError, match="chunk exceed the limit"):
        prompt_request.result()
    assert agent._event_queue.get_nowait()["type"] == "error"
    # The unreadable session must be dropped so the next turn gets a new one.
    assert process.killed


@pytest.mark.asyncio
async def test_stdout_eof_still_reports_an_unexpected_exit():
    agent = persistent.PersistentCopilotCliAgent(
        "gui-session", "/bin/copilot", "gpt-5.6-sol"
    )
    stdout = asyncio.StreamReader()
    stdout.feed_eof()
    process = _NeverExitingProcess(stdout, returncode=3)
    agent.process = process
    agent._event_queue = asyncio.Queue()
    prompt_request = asyncio.get_running_loop().create_future()
    agent._pending[1] = prompt_request

    await asyncio.wait_for(agent._read_loop(), timeout=5)

    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        prompt_request.result()
    assert not process.killed


def test_apply_copilot_skills_env_appends_skills_dir(tmp_path, monkeypatch):
    from config import apply_copilot_skills_env

    (tmp_path / "demo-skill").mkdir()
    (tmp_path / "demo-skill" / "SKILL.md").write_text("n", encoding="utf-8")
    env = apply_copilot_skills_env({"COPILOT_SKILLS_DIRS": "/other"}, skills_dir=tmp_path)
    assert env["COPILOT_SKILLS_DIRS"] == f"/other,{tmp_path}"
