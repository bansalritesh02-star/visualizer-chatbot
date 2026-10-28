"""Unit tests for the persistent Copilot CLI ACP provider."""

from __future__ import annotations

import asyncio
import json

import pytest

import agents.ask_githubcopilot_cli_persistent as persistent
import config
import custom_agents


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
        config,
        "load_mcp_servers",
        lambda include_tools=False: {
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
        config,
        "load_mcp_servers",
        lambda include_tools=False: {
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
        config,
        "load_mcp_servers",
        lambda include_tools=False: {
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


def test_build_cli_argv_passes_empty_tools_to_lock_down_agent(tmp_path):
    workspace = tmp_path / "design"
    workspace.mkdir()
    locked = custom_agents.CustomAgentProfile(
        slug="locked",
        name="locked",
        description="Locked agent",
        instructions="Stay locked.",
        tools=[],
    )
    open_agent = custom_agents.CustomAgentProfile(
        slug="open",
        name="open",
        description="Open agent",
        instructions="All tools.",
        tools=None,
    )
    limited = custom_agents.CustomAgentProfile(
        slug="limited",
        name="limited",
        description="Limited agent",
        instructions="Read only.",
        tools=["read", "search"],
    )
    servers = {"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"}}

    locked_argv = persistent._build_cli_argv(
        "/bin/copilot", "gpt-5.6-sol", workspace, servers, custom_agent=locked
    )
    open_argv = persistent._build_cli_argv(
        "/bin/copilot", "gpt-5.6-sol", workspace, servers, custom_agent=open_agent
    )
    limited_argv = persistent._build_cli_argv(
        "/bin/copilot", "gpt-5.6-sol", workspace, servers, custom_agent=limited
    )

    assert locked_argv[locked_argv.index("--agent") + 1] == "locked"
    assert "--available-tools=" in locked_argv
    assert "--available-tools" not in open_argv
    assert "--available-tools=" not in open_argv
    assert limited_argv[limited_argv.index("--available-tools") + 1] == "read"
    assert limited_argv[limited_argv.index("--available-tools") + 2] == "search"


def test_prepare_prompt_injects_custom_agent_once():
    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug agent",
        instructions="Follow the debug flow.",
    )
    agent = persistent.PersistentCopilotCliAgent(
        "gui-session", "/bin/copilot", "gpt-5.6-sol", custom_agent=profile
    )

    first = agent._prepare_prompt("start debug flow")
    second = agent._prepare_prompt("continue")

    assert "Use the q1-debug-agent custom agent" in first
    assert "Follow the debug flow." in first
    assert "start debug flow" in first
    assert second == "continue"


def test_resolve_mcp_config_prefers_workspace_vscode_file(tmp_path, monkeypatch):
    design = tmp_path / "design"
    design.mkdir()
    workspace_mcp = design / ".vscode" / "mcp.json"
    workspace_mcp.parent.mkdir(parents=True)
    workspace_mcp.write_text(
        '{"servers": {"debugagent": {"type": "stdio", "command": "/bin/server"}}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": design.resolve()})
    monkeypatch.delenv(config.MERGE_WORKSPACE_RESOURCES_ENV, raising=False)
    bundled_mcp = tmp_path / "bundled-mcp.json"
    bundled_mcp.write_text(
        '{"mcpServers": {"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"}}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "MCP_CONFIG_FILE", bundled_mcp)

    assert config.resolve_mcp_config_file() == workspace_mcp.resolve()
    servers = config.load_mcp_servers()
    assert "debugagent" in servers
    assert servers["debugagent"]["command"] == "/bin/server"
    assert "visualizer" not in servers


def test_resolve_skills_dir_prefers_workspace_github_skills(tmp_path, monkeypatch):
    design = tmp_path / "design"
    skills = design / ".github" / "skills" / "demo-skill"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("demo", encoding="utf-8")
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": design.resolve()})
    monkeypatch.delenv(config.MERGE_WORKSPACE_RESOURCES_ENV, raising=False)

    assert config.resolve_skills_dir() == (design / ".github" / "skills").resolve()
    assert config.count_skill_packages() == 1


def test_merge_workspace_resources_loads_both_mcp_and_skills(tmp_path, monkeypatch):
    design = tmp_path / "design"
    bundled_root = tmp_path / "chatbot"
    bundled_mcp = bundled_root / "mcp.json"
    bundled_skills = bundled_root / "skills" / "visualizer-skill"
    design_skills = design / ".github" / "skills" / "design-skill"
    design_mcp = design / ".vscode" / "mcp.json"

    design_skills.mkdir(parents=True)
    bundled_skills.mkdir(parents=True)
    design_mcp.parent.mkdir(parents=True)
    (design_skills / "SKILL.md").write_text("design", encoding="utf-8")
    (bundled_skills / "SKILL.md").write_text("visualizer", encoding="utf-8")
    bundled_mcp.write_text(
        '{"mcpServers": {'
        '"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"},'
        '"shared": {"type": "sse", "url": "http://bundled/shared"}'
        "}}",
        encoding="utf-8",
    )
    design_mcp.write_text(
        '{"servers": {'
        '"debugagent": {"type": "stdio", "command": "/bin/debugagent"},'
        '"shared": {"type": "sse", "url": "http://workspace/shared"}'
        "}}",
        encoding="utf-8",
    )

    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": design.resolve()})
    monkeypatch.setattr(config, "MCP_CONFIG_FILE", bundled_mcp)
    monkeypatch.setattr(config, "SKILLS_DIR", bundled_skills.parent)
    monkeypatch.setenv(config.MERGE_WORKSPACE_RESOURCES_ENV, "1")

    servers = config.load_mcp_servers()
    assert set(servers) == {"visualizer", "debugagent", "shared"}
    assert servers["shared"]["url"] == "http://workspace/shared"
    assert config.get_mcp_config_files() == [bundled_mcp, design_mcp]

    skill_dirs = config.get_skills_dirs()
    assert skill_dirs[0] == design / ".github" / "skills"
    assert skill_dirs[1] == bundled_skills.parent
    assert config.count_skill_packages() == 2

    env = config.apply_copilot_skills_env({})
    assert str(design / ".github" / "skills") in env["COPILOT_SKILLS_DIRS"]
    assert str(bundled_skills.parent) in env["COPILOT_SKILLS_DIRS"]


def test_build_cli_argv_adds_bundled_skills_outside_workspace(tmp_path):
    workspace = tmp_path / "design"
    bundled_skills = tmp_path / "visualizer-chatbot" / "skills"
    workspace.mkdir()
    bundled_skills.mkdir(parents=True)
    servers = {"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"}}
    extra = persistent._skill_add_dirs(workspace, [workspace / ".github" / "skills", bundled_skills])
    argv = persistent._build_cli_argv(
        "/bin/copilot",
        "gpt-5.6-sol",
        workspace,
        servers,
        extra_dirs=extra,
    )
    add_dirs = [argv[i + 1] for i, item in enumerate(argv) if item == "--add-dir"]
    assert str(workspace) in add_dirs
    assert str(bundled_skills.resolve()) in add_dirs


def test_skills_dir_is_sibling_of_python_chat_demon():
    import config

    assert config.SKILLS_DIR.name == "skills"
    assert config.SKILLS_DIR.is_dir()
    assert config.count_skill_packages(config.SKILLS_DIR) >= 1
    assert (config.SKILLS_DIR / "visualizer-tcl-commands-user" / "SKILL.md").is_file()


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
    import config

    (tmp_path / "demo-skill").mkdir()
    (tmp_path / "demo-skill" / "SKILL.md").write_text("n", encoding="utf-8")
    env = config.apply_copilot_skills_env({"COPILOT_SKILLS_DIRS": "/other"}, skills_dir=tmp_path)
    assert env["COPILOT_SKILLS_DIRS"] == f"/other,{tmp_path}"
