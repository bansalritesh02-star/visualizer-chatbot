"""End-to-end guard for provider JSON lines that exceed the asyncio pipe limit.

Each test drives the real agent class against a stub CLI over real pipes. The
stub replies with a single JSON line of ~1 MB, which is what actually happens
when an MCP query like "get me the variables of the top module" comes back, or
when the model asks permission to write a large temp file. Before the reader
was made limit-free, these turns produced no events and no error at all.
"""

from __future__ import annotations

import asyncio
import textwrap

import pytest

import agents.ask_claude_cli_persistent as claude_cli
import agents.ask_githubcopilot_cli_persistent as copilot_cli
import config

# Comfortably past asyncio's 64 KiB StreamReader default.
_PAYLOAD_CHARS = 1_000_000


def _write_stub(tmp_path, name: str, body: str):
    stub = tmp_path / name
    stub.write_text(
        "#!/usr/bin/env python3\n"
        + textwrap.dedent(
            """
            import json, sys

            PAYLOAD = "v" * {payload}

            def send(obj):
                sys.stdout.write(json.dumps(obj) + "\\n")
                sys.stdout.flush()

            """
        ).format(payload=_PAYLOAD_CHARS)
        + textwrap.dedent(body),
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return stub


_COPILOT_STUB = """
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        method, mid = msg.get("method"), msg.get("id")
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": 1}})
        elif method == "session/new":
            send({"jsonrpc": "2.0", "id": mid, "result": {"sessionId": "stub"}})
        elif method == "session/prompt":
            # One oversized notification, then an oversized answer chunk.
            send({"jsonrpc": "2.0", "method": "session/update", "params": {
                "sessionId": "stub",
                "update": {"sessionUpdate": "tool_call_update",
                           "toolCallId": "t1",
                           "rawOutput": PAYLOAD}}})
            send({"jsonrpc": "2.0", "method": "session/update", "params": {
                "sessionId": "stub",
                "update": {"sessionUpdate": "agent_message_chunk",
                           "content": {"type": "text", "text": PAYLOAD}}}})
            send({"jsonrpc": "2.0", "id": mid,
                  "result": {"stopReason": "end_turn"}})
        elif method == "session/close":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
            break
"""


_CLAUDE_STUB = """
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        if msg.get("type") == "control_request":
            send({"type": "control_response", "response": {
                "subtype": "success",
                "request_id": msg["request_id"]}})
        elif msg.get("type") == "user":
            # One oversized assistant message, then the turn result.
            send({"type": "assistant", "message": {"content": [
                {"type": "text", "text": PAYLOAD}]}})
            send({"type": "result", "subtype": "success", "is_error": False})
"""


async def _drain(agent, prompt: str):
    events = []
    async for event in agent.stream_prompt(prompt):
        events.append(event)
    return events


@pytest.mark.asyncio
async def test_copilot_acp_turn_completes_with_oversized_json_line(
    tmp_path, monkeypatch
):
    stub = _write_stub(tmp_path, "copilot-stub", _COPILOT_STUB)
    monkeypatch.setattr(copilot_cli, "_resolve_cli_path", lambda: str(stub))

    agent = await copilot_cli.create_gh_cli_persistent_agent("gui-session")
    try:
        events = await asyncio.wait_for(_drain(agent, "get me the variables"), timeout=60)
    finally:
        await agent.close()

    text = "".join(e["content"] for e in events if e["type"] == "text")
    assert len(text) == _PAYLOAD_CHARS
    assert not [e for e in events if e["type"] == "error"]


@pytest.mark.asyncio
async def test_claude_stream_json_turn_completes_with_oversized_json_line(
    tmp_path, monkeypatch
):
    stub = _write_stub(tmp_path, "claude-stub", _CLAUDE_STUB)
    monkeypatch.setattr(claude_cli, "_resolve_cli_path", lambda: str(stub))
    monkeypatch.setitem(config.WORKSPACE_CONFIG, "cwd", tmp_path)

    agent = await claude_cli.create_claude_cli_persistent_agent("gui-session")
    try:
        events = await asyncio.wait_for(_drain(agent, "get me the variables"), timeout=60)
    finally:
        await agent.close()

    text = "".join(e["content"] for e in events if e["type"] == "text")
    assert len(text) == _PAYLOAD_CHARS
    assert not [e for e in events if e["type"] == "error"]


def test_stub_payload_exceeds_the_asyncio_default_limit():
    assert _PAYLOAD_CHARS > 64 * 1024
