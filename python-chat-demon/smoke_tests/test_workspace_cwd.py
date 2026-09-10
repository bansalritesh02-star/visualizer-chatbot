"""Shared design-directory cwd used by every agent backend."""

from __future__ import annotations

import pytest

import config


def _clear_workspace_config(monkeypatch) -> None:
    monkeypatch.setattr(config, "WORKSPACE_CONFIG", {})


def test_get_workspace_cwd_uses_configured_workspace(monkeypatch, tmp_path):
    design = tmp_path / "design"
    other = tmp_path / "other"
    design.mkdir()
    other.mkdir()

    _clear_workspace_config(monkeypatch)
    monkeypatch.chdir(other)
    config.WORKSPACE_CONFIG["cwd"] = design.resolve()
    assert config.get_workspace_cwd() == str(design.resolve())


def test_resolve_falls_back_to_process_cwd(monkeypatch, tmp_path):
    design = tmp_path / "waveform"
    design.mkdir()
    _clear_workspace_config(monkeypatch)
    monkeypatch.chdir(design)
    assert config.get_workspace_cwd() == str(design.resolve())


def test_apply_sessions_work_dir_publishes_agent_workspace_cwd(monkeypatch, tmp_path):
    design = tmp_path / "Arteries_debug_demo_3"
    design.mkdir()
    _clear_workspace_config(monkeypatch)

    workspace = config.apply_workspace_cwd(design)

    assert workspace == design.resolve()
    assert config.get_workspace_cwd() == str(design.resolve())
    assert config.WORKSPACE_CONFIG["cwd"] == design.resolve()


def test_apply_without_path_uses_existing_workspace_config(monkeypatch, tmp_path):
    design = tmp_path / "from-script"
    design.mkdir()
    _clear_workspace_config(monkeypatch)
    config.WORKSPACE_CONFIG["cwd"] = design.resolve()

    workspace = config.apply_workspace_cwd(None)
    assert workspace == design.resolve()
    assert config.get_workspace_cwd() == str(design.resolve())


def test_apply_rejects_missing_directory(tmp_path):
    missing = tmp_path / "no-such-dir"
    with pytest.raises(FileNotFoundError, match="sessions work directory"):
        config.apply_workspace_cwd(missing)
