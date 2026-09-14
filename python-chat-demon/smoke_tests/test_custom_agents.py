"""Tests for repository custom agent discovery and parsing."""

from __future__ import annotations

from pathlib import Path

import pytest

import config
import custom_agents


SAMPLE_AGENT = """\
---
name: q1-debug-agent
description: Debug failing verification runs.
tools:
  - read
  - search
model: gpt-5.6-sol
---

You are a specialized hardware verification debug agent.
Follow the ordered debug flow precisely.
"""


def test_parse_agent_file_reads_frontmatter_and_body(tmp_path):
    agent_path = tmp_path / "q1-debug-agent.agent.md"
    agent_path.write_text(SAMPLE_AGENT, encoding="utf-8")

    profile = custom_agents.parse_agent_file(agent_path)

    assert profile.slug == "q1-debug-agent"
    assert profile.name == "q1-debug-agent"
    assert profile.description == "Debug failing verification runs."
    assert profile.tools == ["read", "search"]
    assert profile.model == "gpt-5.6-sol"
    assert "hardware verification debug agent" in profile.instructions


def test_discover_custom_agents_indexes_by_slug(tmp_path, monkeypatch):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "alpha.agent.md").write_text(
        "---\nname: alpha\ndescription: Alpha agent\n---\nAlpha body\n",
        encoding="utf-8",
    )
    (agents_dir / "beta.agent.md").write_text(
        "---\nname: beta\ndescription: Beta agent\n---\nBeta body\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})

    profiles = custom_agents.discover_custom_agents()

    assert sorted(profiles) == ["alpha", "beta"]
    assert profiles["alpha"].instructions.strip() == "Alpha body"


def test_resolve_custom_agent_honors_env_and_auto_selects_single_agent(
    tmp_path, monkeypatch
):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "only-one.agent.md").write_text(
        "---\nname: only-one\ndescription: Solo agent\n---\nSolo\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.delenv("COPILOT_CUSTOM_AGENT", raising=False)

    profile = custom_agents.resolve_custom_agent()
    assert profile is not None
    assert profile.slug == "only-one"

    monkeypatch.setenv("COPILOT_CUSTOM_AGENT", "only-one")
    assert custom_agents.resolve_custom_agent().slug == "only-one"


def test_resolve_custom_agent_rejects_unknown_name(tmp_path, monkeypatch):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "known.agent.md").write_text(
        "---\nname: known\ndescription: Known agent\n---\nBody\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})

    with pytest.raises(ValueError, match="Unknown custom agent"):
        custom_agents.resolve_custom_agent("missing")


def test_parse_real_q1_debug_agent_profile():
    agent_path = Path(
        "/home/asingh/agentic_demo/Arteries_debug_demo_3/.github/agents/"
        "q1-debug-agent.agent.md"
    )
    if not agent_path.is_file():
        pytest.skip(f"design agent profile not present: {agent_path}")

    profile = custom_agents.parse_agent_file(agent_path)

    assert profile.slug == "q1-debug-agent"
    assert profile.name == "q1-debug-agent"
    assert "debug a failing verification run" in profile.description.lower()
    assert profile.tools is None
    assert "specialized hardware verification debug agent" in profile.instructions.lower()


def test_merge_agent_mcp_servers_overrides_workspace_servers():
    profile = custom_agents.CustomAgentProfile(
        slug="demo",
        name="demo",
        description="Demo",
        instructions="Go",
        mcp_servers={
            "debugagent": {"type": "local", "command": "/bin/debugagent"},
        },
    )
    merged = custom_agents.merge_agent_mcp_servers(
        {"visualizer": {"type": "sse", "url": "http://localhost:8080/sse/"}},
        profile,
    )
    assert merged["visualizer"]["type"] == "sse"
    assert merged["debugagent"]["type"] == "stdio"
    assert merged["debugagent"]["command"] == "/bin/debugagent"


def test_build_agent_prompt_prefix_matches_copilot_invocation():
    profile = custom_agents.CustomAgentProfile(
        slug="q1-debug-agent",
        name="q1-debug-agent",
        description="Debug agent",
        instructions="Follow the debug flow.",
    )
    prefix = custom_agents.build_agent_prompt_prefix(profile)
    assert prefix.startswith("Use the q1-debug-agent custom agent")
    assert "Follow the debug flow." in prefix


def _write_agent(path: Path, *, name: str, extra_frontmatter: str = "") -> None:
    path.write_text(
        f"---\nname: {name}\ndescription: {name} agent\n{extra_frontmatter}---\nBody\n",
        encoding="utf-8",
    )


def test_parse_tools_empty_list_disables_tools(tmp_path):
    agent_path = tmp_path / "locked.agent.md"
    agent_path.write_text(
        "---\nname: locked\ndescription: Locked agent\ntools: []\n---\nBody\n",
        encoding="utf-8",
    )
    profile = custom_agents.parse_agent_file(agent_path)
    assert profile.tools == []


def test_parse_tools_star_and_omitted_mean_all_tools(tmp_path):
    star = tmp_path / "star.agent.md"
    omitted = tmp_path / "open.agent.md"
    star.write_text(
        "---\nname: star\ndescription: Star agent\ntools: '*'\n---\nBody\n",
        encoding="utf-8",
    )
    omitted.write_text(
        "---\nname: open\ndescription: Open agent\n---\nBody\n",
        encoding="utf-8",
    )
    assert custom_agents.parse_agent_file(star).tools is None
    assert custom_agents.parse_agent_file(omitted).tools is None


def test_discover_custom_agents_ignores_plain_markdown_notes(tmp_path, monkeypatch):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    _write_agent(agents_dir / "only-one.agent.md", name="only-one")
    (agents_dir / "notes.md").write_text(
        "---\nname: notes\ndescription: Should not become an agent\n---\nNotes\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.delenv("COPILOT_CUSTOM_AGENT", raising=False)

    profiles = custom_agents.discover_custom_agents()
    assert list(profiles) == ["only-one"]
    profile = custom_agents.resolve_custom_agent()
    assert profile is not None
    assert profile.slug == "only-one"


def test_resolve_custom_agent_does_not_auto_select_when_multiple_exist(
    tmp_path, monkeypatch
):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    _write_agent(agents_dir / "visible.agent.md", name="visible")
    _write_agent(
        agents_dir / "hidden.agent.md",
        name="hidden",
        extra_frontmatter="user-invocable: false\n",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.delenv("COPILOT_CUSTOM_AGENT", raising=False)

    assert custom_agents.resolve_custom_agent() is None
    assert custom_agents.resolve_custom_agent("hidden").slug == "hidden"


def test_resolve_custom_agent_skips_disable_model_invocation_auto_select(
    tmp_path, monkeypatch
):
    agents_dir = tmp_path / ".github" / "agents"
    agents_dir.mkdir(parents=True)
    _write_agent(
        agents_dir / "manual.agent.md",
        name="manual",
        extra_frontmatter="disable-model-invocation: true\n",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.delenv("COPILOT_CUSTOM_AGENT", raising=False)

    assert custom_agents.resolve_custom_agent() is None
    assert custom_agents.resolve_custom_agent("manual").slug == "manual"


def test_resolve_claude_custom_agent_uses_workspace_profile(tmp_path, monkeypatch):
    agents_dir = tmp_path / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    profile_path = agents_dir / "q1-debug-agent.md"
    profile_path.write_text(
        "---\n"
        "name: q1-debug-agent\n"
        "description: Debug verification failures.\n"
        "tools: [Read, Bash]\n"
        "model: sonnet\n"
        "---\n"
        "Follow the Q1 debug flow.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.delenv("CLAUDE_CUSTOM_AGENT", raising=False)

    profile = custom_agents.resolve_claude_custom_agent()

    assert profile is not None
    assert profile.slug == "q1-debug-agent"
    assert profile.tools == ["Read", "Bash"]
    assert profile.model == "sonnet"
    assert profile.source_path == profile_path.resolve()


def test_resolve_claude_custom_agent_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {"cwd": tmp_path.resolve()})
    monkeypatch.setenv("CLAUDE_CUSTOM_AGENT", "none")
    assert custom_agents.resolve_claude_custom_agent() is None
