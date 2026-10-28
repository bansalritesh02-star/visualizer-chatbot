"""Configuration tests for the Claude Agent SDK backend."""

from __future__ import annotations

from pathlib import Path

import pytest

import agents.ask_claude_sdk_agent as sdk
import config
import custom_agents


@pytest.mark.asyncio
async def test_sdk_uses_merged_claude_resources_and_custom_agent(
    tmp_path, monkeypatch
):
    workspace = tmp_path / "design"
    workspace.mkdir()
    bundled_skills = tmp_path / "visualizer-skills"
    workspace_skills = workspace / ".claude" / "skills"
    bundled_skills.mkdir()
    workspace_skills.mkdir(parents=True)
    plugin_root = tmp_path / "plugin"

    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug verification failures.",
        instructions="Follow the Q1 debug flow.",
        tools=["Read", "Bash"],
        model="sonnet",
    )
    servers = {
        "visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"},
        "debugagent": {"type": "stdio", "command": "/bin/debugagent"},
    }
    captured = {}

    class FakeClient:
        def __init__(self, *, options):
            captured["options"] = options

        async def connect(self):
            captured["connected"] = True

    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": workspace.resolve()})
    monkeypatch.setattr(
        config,
        "get_claude_skills_dirs",
        lambda: [bundled_skills, workspace_skills],
    )
    monkeypatch.setattr(
        config, "get_claude_mcp_config_files", lambda: [tmp_path / "mcp.json"]
    )
    monkeypatch.setattr(config, "load_claude_mcp_servers", lambda: servers)
    monkeypatch.setattr(
        sdk,
        "_ensure_skills_plugin",
        lambda *, skills_dirs: plugin_root,
    )
    monkeypatch.setattr(sdk, "ClaudeSDKClient", FakeClient)

    client = await sdk.create_claude_sdk_agent(
        "gui-session", custom_agent=profile
    )

    assert isinstance(client, FakeClient)
    assert captured["connected"] is True
    options = captured["options"]
    assert options.model == "sonnet"
    assert "Follow the Q1 debug flow." in options.system_prompt
    assert options.tools == ["Read", "Bash"]
    assert options.mcp_servers == servers
    assert options.add_dirs == [bundled_skills.resolve()]
    assert options.plugins == [{"type": "local", "path": str(plugin_root)}]
    assert options.thinking == {"type": "adaptive", "display": "summarized"}


def test_sdk_skills_plugin_workspace_package_overrides_bundled(tmp_path):
    bundled = tmp_path / "bundled"
    workspace = tmp_path / "workspace"
    for root, content in ((bundled, "bundled"), (workspace, "workspace")):
        package = root / "shared"
        package.mkdir(parents=True)
        (package / "SKILL.md").write_text(content, encoding="utf-8")

    plugin = sdk._ensure_skills_plugin(
        tmp_path / "plugin", [bundled, workspace]
    )

    assert (plugin / "skills" / "shared").resolve() == (
        workspace / "shared"
    ).resolve()
