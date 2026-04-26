"""Tests for the MCP server implementation.

Tests the tool functions directly (without running the stdio server transport).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from skill_attic.cli import cli
from skill_attic.mcp_server import _MCP_AVAILABLE, _do_inject, _do_log, _do_search

# ---------------------------------------------------------------------------
# Fixtures: fully initialized agent state with real env vars
# ---------------------------------------------------------------------------


@pytest.fixture()
def agent_state(
    skills_dir: Path,
    agent_env: dict[str, str],
    synthetic_usage_log,
    monkeypatch,
) -> dict:
    """Fully initialised agent with env vars set for direct function calls.

    Monkeypatches SKILL_ATTIC_STATE_DIR + SKILL_ATTIC_AGENT into the real
    os.environ so that direct calls to _do_search / _do_inject / _do_log
    hit the temp state directory.
    """
    for key, val in agent_env.items():
        monkeypatch.setenv(key, val)

    runner = CliRunner()

    def invoke(*args):
        result = runner.invoke(cli, list(args), env=agent_env, catch_exceptions=False)
        assert result.exit_code == 0, result.output
        return result

    invoke("scan", "--skills-dir", str(skills_dir))
    invoke("rank")
    invoke("tier")
    return agent_env


@pytest.fixture()
def log_env(agent_env: dict[str, str], monkeypatch) -> dict:
    """Minimal env for log tests (no index needed, just state dir)."""
    for key, val in agent_env.items():
        monkeypatch.setenv(key, val)
    state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
    (state / "test-agent").mkdir(parents=True, exist_ok=True)
    return agent_env


# ---------------------------------------------------------------------------
# _do_search
# ---------------------------------------------------------------------------


class TestMcpSearch:
    def test_search_returns_json(self, agent_state):
        result = _do_search(
            agent="test-agent",
            query="alexa",
            tags="",
            include_cold=True,
        )
        data = json.loads(result)
        assert "results" in data
        assert "count" in data

    def test_search_finds_by_tag(self, agent_state):
        result = _do_search(
            agent="test-agent",
            query="",
            tags="smart-home",
            include_cold=True,
        )
        data = json.loads(result)
        names = [r["name"] for r in data["results"]]
        assert "alexa-control" in names

    def test_search_no_index_returns_error(self, agent_env, monkeypatch):
        # Fresh env, no index.json — don't set SKILL_ATTIC_STATE_DIR
        monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(agent_env["SKILL_ATTIC_STATE_DIR"]))
        result = _do_search(agent="test-agent", query="x")
        data = json.loads(result)
        assert "error" in data

    def test_search_returns_skill_fields(self, agent_state):
        result = _do_search(agent="test-agent", query="alexa", include_cold=True)
        data = json.loads(result)
        skill = next(r for r in data["results"] if r["name"] == "alexa-control")
        assert "description" in skill
        assert "tags" in skill


# ---------------------------------------------------------------------------
# _do_inject
# ---------------------------------------------------------------------------


class TestMcpInject:
    def test_inject_json_format(self, agent_state):
        result = _do_inject(agent="test-agent", fmt="json")
        data = json.loads(result)
        assert "hot" in data
        assert "warm" in data

    def test_inject_prompt_format(self, agent_state):
        result = _do_inject(agent="test-agent", fmt="prompt")
        assert "🔥" in result or "Hot" in result

    def test_inject_respects_token_budget(self, agent_state):
        result = _do_inject(agent="test-agent", fmt="json", max_tokens=300)
        data = json.loads(result)
        assert data["token_count"] <= 300

    def test_inject_no_index_returns_error(self, agent_env, monkeypatch):
        monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(agent_env["SKILL_ATTIC_STATE_DIR"]))
        result = _do_inject(agent="test-agent")
        data = json.loads(result)
        assert "error" in data


# ---------------------------------------------------------------------------
# _do_log
# ---------------------------------------------------------------------------


class TestMcpLog:
    def test_log_returns_ok(self, log_env):
        result = _do_log(agent="test-agent", skill_name="alexa-control")
        data = json.loads(result)
        assert data["ok"] is True
        assert data["skill"] == "alexa-control"

    def test_log_writes_event(self, log_env):
        state = Path(log_env["SKILL_ATTIC_STATE_DIR"])
        _do_log(agent="test-agent", skill_name="test-skill", event="inject")
        log_path = state / "test-agent" / "usage.jsonl"
        assert log_path.exists()
        ev = json.loads(log_path.read_text().strip())
        assert ev["skill"] == "test-skill"
        assert ev["event"] == "inject"


# ---------------------------------------------------------------------------
# build_server (structural test)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not _MCP_AVAILABLE, reason="mcp package not installed")
class TestMcpServerBuild:
    def test_build_server_returns_server(self):
        from mcp.server import Server

        from skill_attic.mcp_server import build_server

        server = build_server("test-agent")
        assert isinstance(server, Server)

    def test_server_has_tools_handler(self):
        import mcp.types as types

        from skill_attic.mcp_server import build_server

        server = build_server("test-agent")
        assert types.ListToolsRequest in server.request_handlers
        assert types.CallToolRequest in server.request_handlers
