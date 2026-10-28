"""Unit tests for the persistent Claude CLI stream-json provider."""

from __future__ import annotations

import asyncio
import json

import pytest

import config
import custom_agents
import agents.ask_claude_cli_persistent as persistent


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


def test_mcp_config_has_claude_cli_wrapper(monkeypatch):
    monkeypatch.setattr(
        config,
        "load_claude_mcp_servers",
        lambda: {
            "visualizer": {
                "type": "sse",
                "url": "http://localhost:8080/sse/",
            }
        },
    )

    assert json.loads(persistent._mcp_config_json()) == {
        "mcpServers": {
            "visualizer": {
                "type": "sse",
                "url": "http://localhost:8080/sse/",
            }
        }
    }


def test_cli_argv_enables_persistent_protocol_mcp_and_skills(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(persistent, "_mcp_config_json", lambda: '{"mcpServers":{}}')
    extra = tmp_path / "skills"
    extra.mkdir()
    argv = persistent._build_cli_argv(
        "/bin/claude", "sonnet", tmp_path, extra_dirs=[extra]
    )

    assert argv[0] == "/bin/claude"
    assert argv[argv.index("--input-format") + 1] == "stream-json"
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert argv[argv.index("--permission-prompt-tool") + 1] == "stdio"
    assert argv[argv.index("--plugin-dir") + 1] == str(tmp_path)
    assert argv[argv.index("--allowedTools") + 1] == "Skill"
    assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert argv[argv.index("--add-dir") + 1] == str(extra.resolve())
    assert "--strict-mcp-config" in argv
    assert "-p" not in argv


def test_get_workspace_cwd_uses_env_then_process_cwd(monkeypatch, tmp_path):
    design = tmp_path / "waveform"
    design.mkdir()
    monkeypatch.setitem(config.WORKSPACE_CONFIG, "cwd", design.resolve())
    assert config.get_workspace_cwd() == str(design.resolve())

    monkeypatch.delitem(config.WORKSPACE_CONFIG, "cwd")
    monkeypatch.chdir(design)
    assert config.get_workspace_cwd() == str(design.resolve())


def test_extra_add_dirs_skips_skills_already_under_workspace(tmp_path):
    workspace = tmp_path / "design"
    skills = workspace / "skills"
    skills.mkdir(parents=True)
    assert persistent._extra_add_dirs(workspace, skills) == []

    shared = tmp_path / "shared-skills"
    shared.mkdir()
    assert persistent._extra_add_dirs(workspace, shared) == [shared.resolve()]


def test_skills_plugin_links_shared_skill_tree(tmp_path):
    skills_dir = tmp_path / "shared-skills"
    skill = skills_dir / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# Demo\n", encoding="utf-8")

    plugin = persistent._ensure_skills_plugin(
        tmp_path / "plugin", skills_dir
    )

    assert (plugin / "skills").is_symlink()
    assert (plugin / "skills").resolve() == skills_dir.resolve()
    manifest = json.loads(
        (plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    assert manifest["name"] == "visualizer-cli-skills"


def test_skills_plugin_bundles_workspace_and_visualizer_skills(tmp_path):
    bundled = tmp_path / "visualizer-skills"
    workspace = tmp_path / "workspace-skills"
    for root, body in ((bundled, "bundled"), (workspace, "workspace")):
        shared = root / "shared"
        shared.mkdir(parents=True)
        (shared / "SKILL.md").write_text(body, encoding="utf-8")
    bundled_only = bundled / "visualizer-only"
    bundled_only.mkdir()
    (bundled_only / "SKILL.md").write_text("only", encoding="utf-8")

    plugin = persistent._ensure_skills_plugin(
        tmp_path / "plugin", [bundled, workspace]
    )

    assert (plugin / "skills").is_dir()
    assert (plugin / "skills" / "visualizer-only").resolve() == bundled_only.resolve()
    assert (plugin / "skills" / "shared").resolve() == (workspace / "shared").resolve()


def test_claude_resource_merge_uses_native_workspace_paths(tmp_path, monkeypatch):
    workspace = tmp_path / "design"
    workspace.mkdir()
    workspace_mcp = workspace / ".mcp.json"
    workspace_mcp.write_text(
        '{"mcpServers": {'
        '"debugagent": {"type": "stdio", "command": "/bin/debugagent"},'
        '"shared": {"type": "sse", "url": "http://workspace/shared"}'
        "}}",
        encoding="utf-8",
    )
    bundled_mcp = tmp_path / "mcp.json"
    bundled_mcp.write_text(
        '{"mcpServers": {'
        '"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"},'
        '"shared": {"type": "sse", "url": "http://bundled/shared"}'
        "}}",
        encoding="utf-8",
    )
    bundled_skills = tmp_path / "skills"
    workspace_skills = workspace / ".claude" / "skills"
    bundled_skills.mkdir()
    workspace_skills.mkdir(parents=True)
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": workspace.resolve()})
    monkeypatch.setattr(config, "MCP_CONFIG_FILE", bundled_mcp)
    monkeypatch.setattr(config, "SKILLS_DIR", bundled_skills)
    monkeypatch.setenv(config.MERGE_WORKSPACE_RESOURCES_ENV, "1")

    servers = config.load_claude_mcp_servers()

    assert set(servers) == {"visualizer", "debugagent", "shared"}
    assert servers["shared"]["url"] == "http://workspace/shared"
    assert config.get_claude_mcp_config_files() == [bundled_mcp, workspace_mcp]
    assert config.get_claude_skills_dirs() == [bundled_skills, workspace_skills]


def test_cli_argv_applies_claude_custom_agent(tmp_path, monkeypatch):
    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug verification failures.",
        instructions="Follow the Q1 debug flow.",
        tools=["Read", "Bash"],
        model="sonnet",
    )
    monkeypatch.setattr(
        persistent, "_mcp_config_json", lambda _profile: '{"mcpServers":{}}'
    )

    argv = persistent._build_cli_argv(
        "/bin/claude",
        "sonnet",
        tmp_path,
        custom_agent=profile,
    )

    system_prompt = argv[argv.index("--system-prompt") + 1]
    assert "Follow the Q1 debug flow." in system_prompt
    assert argv[argv.index("--tools") + 1] == "Read,Bash"


def test_user_message_is_ndjson_serializable():
    message = persistent._user_message("hello", "gui-session")

    assert json.loads(json.dumps(message)) == message
    assert message["message"] == {"role": "user", "content": "hello"}
    assert message["session_id"] == "gui-session"


def test_stream_events_emit_completed_tool_arguments_without_duplicate_text():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()

    agent._handle_provider_message(
        {
            "type": "stream_event",
            "event": {
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": "Hi"},
            },
        }
    )
    agent._handle_provider_message(
        {
            "type": "stream_event",
            "event": {
                "type": "content_block_start",
                "content_block": {
                    "type": "tool_use",
                    "id": "tool-1",
                    "name": "Read",
                    "input": {},
                },
            },
        }
    )
    # The final assistant message repeats both completed blocks. Text and tool
    # must not be duplicated after partial events were already emitted.
    agent._handle_provider_message(
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "text", "text": "Hi"},
                    {
                        "type": "tool_use",
                        "id": "tool-1",
                        "name": "Read",
                            "input": {"file_path": "/tmp/complete.txt"},
                    },
                ]
            },
        }
    )

    assert agent._event_queue.get_nowait() == {"type": "text", "content": "Hi"}
    assert agent._event_queue.get_nowait() == {
        "type": "tool_call",
        "content": "Read",
        "tool_call_id": "tool-1",
        "name": "Read",
        "title": "Read",
        "arguments": {},
        "status": "running",
    }
    assert agent._event_queue.get_nowait() == {
        "type": "tool_call",
        "content": "Read",
        "tool_call_id": "tool-1",
        "name": "Read",
        "title": "Read",
        "arguments": {"file_path": "/tmp/complete.txt"},
        "status": "running",
    }
    assert agent._event_queue.empty()


@pytest.mark.asyncio
async def test_permission_approval_uses_control_response(monkeypatch):
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    written = []

    async def fake_write(message):
        written.append(message)

    async def approve(_session_id, _payload):
        return {"action": "approve_once"}

    monkeypatch.setattr(agent, "_write", fake_write)
    monkeypatch.setattr(persistent.pb, "request_permission", approve)
    monkeypatch.setattr(persistent.pb, "is_exempt_tool", lambda _name: False)

    await agent._handle_permission(
        "permission-1",
        {
            "subtype": "can_use_tool",
            "tool_name": "Bash",
            "input": {"command": "pwd"},
        },
    )

    response = written[0]["response"]
    assert response["request_id"] == "permission-1"
    assert response["response"] == {
        "behavior": "allow",
        "updatedInput": {"command": "pwd"},
    }


def test_interrupt_event_is_queued_with_empty_content():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()
    agent._queue_event("interrupted", "")
    agent._queue_event("text", "")

    assert agent._event_queue.get_nowait() == {
        "type": "interrupted",
        "content": "",
    }
    assert agent._event_queue.empty()


def test_resolve_cli_path_uses_env_then_path(monkeypatch, tmp_path):
    exe = tmp_path / "claude"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("CLAUDE_CLI_PATH", str(exe))
    assert persistent._resolve_cli_path() == str(exe)

    monkeypatch.delenv("CLAUDE_CLI_PATH")
    monkeypatch.setattr(
        persistent.shutil, "which", lambda name: "/opt/bin/claude" if name == "claude" else None
    )
    assert persistent._resolve_cli_path() == "/opt/bin/claude"


def test_cli_env_strips_ci_and_nested_claude_markers():
    env = persistent._cli_env(
        {
            "PATH": "/usr/bin",
            "CI": "true",
            "CONTINUOUS_INTEGRATION": "1",
            "CLAUDECODE": "1",
            "ANTHROPIC_API_KEY": "secret",
        }
    )
    assert "CI" not in env
    assert "CONTINUOUS_INTEGRATION" not in env
    assert "CLAUDECODE" not in env
    assert env["ANTHROPIC_API_KEY"] == "secret"
    assert env["CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS"] == "1"


def test_resolve_cli_path_does_not_hardcode_home(monkeypatch):
    monkeypatch.delenv("CLAUDE_CLI_PATH", raising=False)
    monkeypatch.setattr(persistent.shutil, "which", lambda _name: None)
    with pytest.raises(FileNotFoundError, match="PATH"):
        persistent._resolve_cli_path()


@pytest.mark.asyncio
async def test_auth_rejection_reports_error_and_ends_turn():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    retry = {
        "type": "system",
        "subtype": "api_retry",
        "attempt": 1,
        "max_retries": 10,
        "error_status": 401,
        "error": "authentication_failed",
    }
    agent._handle_provider_message(retry)
    assert agent._event_queue.empty()
    assert not agent._turn_done.done()

    agent._handle_provider_message({**retry, "attempt": 2})
    event = agent._event_queue.get_nowait()
    assert event["type"] == "error"
    assert "401" in event["content"]
    assert "ANTHROPIC_API_KEY" in event["content"]
    assert agent._turn_done.result()["subtype"] == "auth_failed"


@pytest.mark.asyncio
async def test_transient_api_retry_does_not_end_turn():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    for attempt in (1, 2, 3):
        agent._handle_provider_message(
            {
                "type": "system",
                "subtype": "api_retry",
                "attempt": attempt,
                "max_retries": 10,
                "error_status": 529,
                "error": "overloaded",
            }
        )

    assert agent._event_queue.empty()
    assert not agent._turn_done.done()


@pytest.mark.asyncio
async def test_result_waits_for_delegated_agent_tasks():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    agent._handle_provider_message(
        {
            "type": "system",
            "subtype": "task_started",
            "task_id": "t1",
            "task_type": "local_agent",
        }
    )
    agent._handle_provider_message({"type": "result", "is_error": False})
    assert not agent._turn_done.done()

    agent._handle_provider_message(
        {
            "type": "system",
            "subtype": "task_notification",
            "task_id": "t1",
            "status": "completed",
        }
    )
    agent._handle_provider_message({"type": "result", "is_error": False})
    assert agent._turn_done.done()


@pytest.mark.asyncio
async def test_background_shell_task_does_not_defer_result():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    agent._handle_provider_message(
        {
            "type": "system",
            "subtype": "task_started",
            "task_id": "shell-1",
            "task_type": "local_bash",
        }
    )
    agent._handle_provider_message({"type": "result", "is_error": False})
    assert agent._turn_done.done()


@pytest.mark.asyncio
async def test_stdout_reader_failure_ends_the_turn_instead_of_hanging():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    error = ValueError("Separator is not found, and chunk exceed the limit")
    process = _NeverExitingProcess(_RaisingStream(error))
    agent.process = process
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    await asyncio.wait_for(agent._read_loop(), timeout=5)

    with pytest.raises(ValueError, match="chunk exceed the limit"):
        agent._turn_done.result()
    assert agent._event_queue.get_nowait()["type"] == "error"
    # The unreadable session must be dropped so the next turn gets a new one.
    assert process.killed


@pytest.mark.asyncio
async def test_stdout_eof_still_reports_an_unexpected_exit():
    agent = persistent.PersistentClaudeCliAgent(
        "gui-session", "/bin/claude", "sonnet"
    )
    stdout = asyncio.StreamReader()
    stdout.feed_eof()
    process = _NeverExitingProcess(stdout, returncode=3)
    agent.process = process
    agent._event_queue = asyncio.Queue()
    agent._turn_done = asyncio.get_running_loop().create_future()

    await asyncio.wait_for(agent._read_loop(), timeout=5)

    with pytest.raises(RuntimeError, match="exited unexpectedly"):
        agent._turn_done.result()
    assert not process.killed


def test_cached_dead_persistent_agent_is_replaced():
    from backend import _cached_agent_is_alive

    class Dead:
        running = False

    class Live:
        running = True

    class Stateless:
        pass

    assert _cached_agent_is_alive(Dead()) is False
    assert _cached_agent_is_alive(Live()) is True
    assert _cached_agent_is_alive(Stateless()) is True
