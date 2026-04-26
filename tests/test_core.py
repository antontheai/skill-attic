"""Tests for core.py: state dir resolution, config loading, agent naming."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pytest

from skill_attic.core import get_agent_name, get_state_dir, load_config, get_agent_dir


# ---------------------------------------------------------------------------
# get_state_dir
# ---------------------------------------------------------------------------


def test_get_state_dir_default(tmp_path, monkeypatch):
    """Default state dir is ~/.skill-attic/."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SKILL_ATTIC_STATE_DIR", raising=False)
    result = get_state_dir()
    assert result == tmp_path / ".skill-attic"


def test_get_state_dir_env_override(tmp_path, monkeypatch):
    """SKILL_ATTIC_STATE_DIR env var overrides the default."""
    custom = tmp_path / "custom-state"
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(custom))
    result = get_state_dir()
    assert result == custom


# ---------------------------------------------------------------------------
# get_agent_name — priority: flag > env > config > hostname
# ---------------------------------------------------------------------------


def test_get_agent_name_explicit_arg():
    """Explicit name argument wins."""
    assert get_agent_name(name="my-agent") == "my-agent"


def test_get_agent_name_env_var(monkeypatch):
    """SKILL_ATTIC_AGENT env var used when no explicit arg."""
    monkeypatch.setenv("SKILL_ATTIC_AGENT", "env-agent")
    assert get_agent_name() == "env-agent"


def test_get_agent_name_env_var_not_used_when_arg_provided(monkeypatch):
    """Explicit arg wins over env var."""
    monkeypatch.setenv("SKILL_ATTIC_AGENT", "env-agent")
    assert get_agent_name(name="explicit") == "explicit"


def test_get_agent_name_config_fallback(tmp_path, monkeypatch):
    """Config file used when no arg or env var."""
    monkeypatch.delenv("SKILL_ATTIC_AGENT", raising=False)
    config_dir = tmp_path / ".skill-attic"
    config_dir.mkdir()
    config_file = config_dir / "config.toml"
    config_file.write_text('[skill_attic]\nagent = "config-agent"\n')
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(config_dir))
    assert get_agent_name() == "config-agent"


def test_get_agent_name_hostname_fallback(monkeypatch):
    """Falls back to hostname when nothing else is set."""
    monkeypatch.delenv("SKILL_ATTIC_AGENT", raising=False)
    # Point state dir somewhere that has no config
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", "/nonexistent/path/that/does/not/exist")
    import socket
    result = get_agent_name()
    assert result == socket.gethostname()


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------


def test_load_config_missing_file(tmp_path, monkeypatch):
    """Returns empty dict when config.toml doesn't exist."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path / "no-such-dir"))
    cfg = load_config()
    assert cfg == {}


def test_load_config_reads_values(tmp_path, monkeypatch):
    """Reads config.toml and returns parsed values."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[skill_attic]\nagent = "hermes"\nskills_dir = "/some/path"\n'
    )
    cfg = load_config()
    assert cfg["skill_attic"]["agent"] == "hermes"
    assert cfg["skill_attic"]["skills_dir"] == "/some/path"


# ---------------------------------------------------------------------------
# get_agent_dir — isolation
# ---------------------------------------------------------------------------


def test_get_agent_dir_isolation(tmp_path, monkeypatch):
    """Two different agents get different dirs under state root."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    dir_a = get_agent_dir("agent-a")
    dir_b = get_agent_dir("agent-b")
    assert dir_a != dir_b
    assert dir_a.parent == dir_b.parent  # same root
    assert dir_a.name == "agent-a"
    assert dir_b.name == "agent-b"


def test_get_agent_dir_creates_directory(tmp_path, monkeypatch):
    """get_agent_dir creates the directory if it doesn't exist."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    agent_dir = get_agent_dir("new-agent")
    assert agent_dir.exists()
    assert agent_dir.is_dir()
