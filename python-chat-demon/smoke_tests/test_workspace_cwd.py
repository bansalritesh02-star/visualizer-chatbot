"""Shared design-directory cwd used by every agent backend."""

from __future__ import annotations

import os

import pytest

from config import AGENT_WORKSPACE_CWD_ENV, apply_workspace_cwd, resolve_workspace_cwd


def _clear_workspace_env(monkeypatch) -> None:
    monkeypatch.delenv(AGENT_WORKSPACE_CWD_ENV, raising=False)


def test_resolve_prefers_agent_workspace_cwd(monkeypatch, tmp_path):
    design = tmp_path / "design"
    other = tmp_path / "other"
    design.mkdir()
    other.mkdir()

    _clear_workspace_env(monkeypatch)
    monkeypatch.chdir(other)
    monkeypatch.setenv(AGENT_WORKSPACE_CWD_ENV, str(design))
    assert resolve_workspace_cwd() == design.resolve()


def test_resolve_falls_back_to_process_cwd(monkeypatch, tmp_path):
    design = tmp_path / "waveform"
    design.mkdir()
    _clear_workspace_env(monkeypatch)
    monkeypatch.chdir(design)
    assert resolve_workspace_cwd() == design.resolve()


def test_apply_sessions_work_dir_publishes_agent_workspace_cwd(monkeypatch, tmp_path):
    design = tmp_path / "Arteries_debug_demo_3"
    design.mkdir()
    _clear_workspace_env(monkeypatch)
    monkeypatch.delenv("COPILOT_SDK_CWD", raising=False)
    monkeypatch.delenv("CLAUDE_CLI_CWD", raising=False)

    workspace = apply_workspace_cwd(design)

    assert workspace == design.resolve()
    assert resolve_workspace_cwd() == design.resolve()
    assert os.environ[AGENT_WORKSPACE_CWD_ENV] == str(design.resolve())
    assert "COPILOT_SDK_CWD" not in os.environ
    assert "CLAUDE_CLI_CWD" not in os.environ


def test_apply_without_path_uses_existing_agent_workspace_env(monkeypatch, tmp_path):
    design = tmp_path / "from-script"
    design.mkdir()
    _clear_workspace_env(monkeypatch)
    monkeypatch.setenv(AGENT_WORKSPACE_CWD_ENV, str(design))

    workspace = apply_workspace_cwd(None)
    assert workspace == design.resolve()
    assert resolve_workspace_cwd() == design.resolve()


def test_apply_rejects_missing_directory(tmp_path):
    missing = tmp_path / "no-such-dir"
    with pytest.raises(FileNotFoundError, match="sessions work directory"):
        apply_workspace_cwd(missing)
