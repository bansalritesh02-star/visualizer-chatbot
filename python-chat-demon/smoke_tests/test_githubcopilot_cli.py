"""Unit tests for the Copilot CLI subprocess backend."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

import agents.ask_githubcopilot_cli as cli


def test_cli_session_uuid_passthrough():
    sid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    assert cli._cli_session_uuid(sid) == sid


def test_cli_session_uuid_stable_for_non_uuid():
    first = cli._cli_session_uuid("my-session")
    second = cli._cli_session_uuid("my-session")
    assert first == second
    assert first != cli._cli_session_uuid("other-session")


def test_map_delta_and_tool_events():
    events, saw = cli.map_cli_jsonl_line(
        json.dumps({"type": "assistant.message_delta", "data": {"deltaContent": "Hi"}}),
        saw_delta=False,
    )
    assert events == [{"type": "text", "content": "Hi"}]
    assert saw is True

    events, saw = cli.map_cli_jsonl_line(
        json.dumps({"type": "assistant.message", "data": {"content": "full"}}),
        saw_delta=True,
    )
    assert events == []
    assert saw is True

    events, _ = cli.map_cli_jsonl_line(
        json.dumps(
            {
                "type": "tool.execution_start",
                "data": {
                    "toolCallId": "t1",
                    "toolName": "mcp",
                    "mcp_tool_name": "execute_tcl",
                    "arguments": {"command": "zoom"},
                },
            }
        ),
        saw_delta=True,
    )
    assert events == [
        {
            "type": "tool_call",
            "tool_call_id": "t1",
            "name": "mcp",
            "title": "mcp (Tcl: zoom)",
            "arguments": {"command": "zoom"},
            "content": "mcp (Tcl: zoom)",
            "status": "running",
        }
    ]


def test_map_tool_execution_complete_event():
    events, _ = cli.map_cli_jsonl_line(
        json.dumps(
            {
                "type": "tool.execution_complete",
                "data": {"toolCallId": "t1", "result": {"content": "done"}},
            }
        ),
        saw_delta=True,
    )
    assert events == [
        {
            "type": "tool_result",
            "tool_call_id": "t1",
            "status": "completed",
            "output": "done",
            "error": None,
        }
    ]


def test_map_plain_text_fallback():
    events, _ = cli.map_cli_jsonl_line("hello from copilot\n", saw_delta=False)
    assert events == [{"type": "text", "content": "hello from copilot\n"}]


def test_build_cli_argv_uses_session_id_not_resume(tmp_path, monkeypatch):
    mcp_config = tmp_path / "mcp-config.json"
    mcp_config.write_text('{"mcpServers": {}}', encoding="utf-8")
    agent = cli.GhCliAgent(
        session_id="s",
        cli_session_id="11111111-1111-4111-8111-111111111111",
        cli_path="/usr/bin/copilot",
        work_dir=tmp_path,
        model="claude-sonnet-4.6",
        mcp_config_path=mcp_config,
    )
    monkeypatch.setattr(cli.config, "SKILLS_DIR", tmp_path)
    argv = cli._build_cli_argv(agent, "hello")
    assert argv[0] == "/usr/bin/copilot"
    assert "--prompt" in argv
    assert "hello" in argv
    assert "--session-id" in argv
    assert "--resume" not in argv
    assert "--allow-all-tools" in argv
    assert argv[argv.index("--output-format") + 1] == "json"
    assert argv[argv.index("--stream") + 1] == "on"
    # MCP must be passed explicitly; a workspace .mcp.json needs folder trust
    # and is dropped silently.
    assert f"@{mcp_config}" in argv
    assert argv[argv.index("--add-dir") + 1] == str(tmp_path)


def test_result_event_with_nonzero_exit_is_error():
    events, _ = cli.map_cli_jsonl_line(
        json.dumps({"type": "result", "exitCode": 1, "sessionId": "abc"}),
        saw_delta=True,
    )
    assert events and events[0]["type"] == "error"


def test_result_event_success_is_silent():
    events, _ = cli.map_cli_jsonl_line(
        json.dumps({"type": "result", "exitCode": 0, "sessionId": "abc"}),
        saw_delta=True,
    )
    assert events == []


@pytest.mark.asyncio
async def test_stream_maps_jsonl_from_subprocess(monkeypatch, tmp_path):
    lines = [
        json.dumps({"type": "assistant.message_delta", "data": {"deltaContent": "Hello "}}),
        json.dumps({"type": "assistant.message_delta", "data": {"deltaContent": "world"}}),
        json.dumps({"type": "assistant.message", "data": {"content": "Hello world"}}),
    ]

    def fake_stream(payloads: list[str]) -> asyncio.StreamReader:
        stream = asyncio.StreamReader()
        for payload in payloads:
            stream.feed_data(payload.encode() + b"\n")
        stream.feed_eof()
        return stream

    class FakeProc:
        def __init__(self):
            self.stdout = fake_stream(lines)
            self.stderr = fake_stream([])
            self.returncode = None

        async def wait(self):
            self.returncode = 0
            return 0

        def terminate(self):
            self.returncode = -15

        def kill(self):
            self.returncode = -9

    async def fake_exec(*_args, **_kwargs):
        return FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    agent = cli.GhCliAgent(
        session_id="s",
        cli_session_id="11111111-1111-4111-8111-111111111111",
        cli_path="/usr/bin/copilot",
        work_dir=tmp_path,
    )
    out = []
    async for event in cli.invoke_gh_cli_model_stream(agent, "hi", "s"):
        out.append(event)
    assert out == [
        {"type": "text", "content": "Hello "},
        {"type": "text", "content": "world"},
    ]


@pytest.mark.asyncio
async def test_cancel_terminates_running_process():
    terminated = SimpleNamespace(called=False)

    class FakeProc:
        returncode = None

        def terminate(self):
            terminated.called = True
            self.returncode = -15

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    agent = cli.GhCliAgent(
        session_id="s",
        cli_session_id="11111111-1111-4111-8111-111111111111",
        cli_path="/usr/bin/copilot",
        work_dir=".",
        process=FakeProc(),
    )
    await cli.cancel_gh_cli_stream(agent)
    assert terminated.called
    assert agent.process is None
