"""Phase 2 CLI implementation tests.

Tests for: init, scan, log, rank, tier, inject, search, archive, restore, stats, doctor.
All use isolated state via SKILL_ATTIC_STATE_DIR + SKILL_ATTIC_AGENT env vars.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from skill_attic.cli import cli

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def invoke(runner: CliRunner, args: list[str], env: dict | None = None) -> object:
    return runner.invoke(cli, args, env=env, catch_exceptions=False)


# ---------------------------------------------------------------------------
# Task 2.1 — init
# ---------------------------------------------------------------------------


class TestInit:
    def test_init_creates_state_dir(self, tmp_path):
        state = tmp_path / "state"
        env = {"SKILL_ATTIC_STATE_DIR": str(state), "SKILL_ATTIC_AGENT": "bob"}
        runner = CliRunner()
        result = invoke(runner, ["init"], env=env)
        assert result.exit_code == 0, result.output
        assert state.exists()

    def test_init_creates_agent_subdir(self, tmp_path):
        state = tmp_path / "state"
        env = {"SKILL_ATTIC_STATE_DIR": str(state), "SKILL_ATTIC_AGENT": "bob"}
        runner = CliRunner()
        invoke(runner, ["init"], env=env)
        assert (state / "bob").exists()

    def test_init_writes_config_toml(self, tmp_path):
        state = tmp_path / "state"
        skills = tmp_path / "skills"
        skills.mkdir()
        env = {"SKILL_ATTIC_STATE_DIR": str(state), "SKILL_ATTIC_AGENT": "bob"}
        runner = CliRunner()
        invoke(runner, ["init", "--skills-dir", str(skills)], env=env)
        config = state / "config.toml"
        assert config.exists()
        content = config.read_text()
        assert "bob" in content
        assert str(skills) in content

    def test_init_idempotent(self, tmp_path):
        """Re-running init on an existing state dir doesn't clobber config."""
        state = tmp_path / "state"
        skills = tmp_path / "skills"
        skills.mkdir()
        env = {"SKILL_ATTIC_STATE_DIR": str(state), "SKILL_ATTIC_AGENT": "bob"}
        runner = CliRunner()
        invoke(runner, ["init", "--skills-dir", str(skills)], env=env)
        config_before = (state / "config.toml").read_text()

        # Second run
        result = invoke(runner, ["init", "--skills-dir", str(skills)], env=env)
        assert result.exit_code == 0
        config_after = (state / "config.toml").read_text()
        assert config_before == config_after

    def test_init_agent_flag_overrides_env(self, tmp_path):
        state = tmp_path / "state"
        env = {"SKILL_ATTIC_STATE_DIR": str(state), "SKILL_ATTIC_AGENT": "env-agent"}
        runner = CliRunner()
        invoke(runner, ["init", "--agent", "flag-agent"], env=env)
        assert (state / "flag-agent").exists()


# ---------------------------------------------------------------------------
# Task 2.2 — scan
# ---------------------------------------------------------------------------


class TestScan:
    def test_scan_produces_index_json(self, skills_dir, agent_env):
        runner = CliRunner()
        result = invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        assert result.exit_code == 0, result.output
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        index_path = state / "test-agent" / "index.json"
        assert index_path.exists()

    def test_scan_index_has_correct_count(self, skills_dir, agent_env):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        index = json.loads((state / "test-agent" / "index.json").read_text())
        assert index["skills_total"] == 10

    def test_scan_index_preserves_metadata(self, skills_dir, agent_env):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        index = json.loads((state / "test-agent" / "index.json").read_text())
        assert "alexa-control" in index["skills"]
        skill = index["skills"]["alexa-control"]
        assert skill["description"] == "Control Amazon Echo/Alexa via the Alexa Skills API."
        assert "smart-home" in skill["tags"]

    def test_scan_output_reports_count(self, skills_dir, agent_env):
        runner = CliRunner()
        result = invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        assert "10" in result.output

    def test_scan_requires_skills_dir(self, agent_env):
        """scan without --skills-dir and no config should fail."""
        runner = CliRunner()
        result = runner.invoke(cli, ["scan"], env=agent_env)
        assert result.exit_code != 0 or "error" in result.output.lower()

    def test_scan_by_tag_populated(self, skills_dir, agent_env):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        index = json.loads((state / "test-agent" / "index.json").read_text())
        assert "smart-home" in index["by_tag"]
        assert "alexa-control" in index["by_tag"]["smart-home"]


# ---------------------------------------------------------------------------
# Task 2.3 — log
# ---------------------------------------------------------------------------


class TestLog:
    def test_log_appends_to_usage_jsonl(self, agent_env):
        runner = CliRunner()
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        agent_dir = state / "test-agent"
        agent_dir.mkdir(parents=True, exist_ok=True)

        result = invoke(runner, ["log", "alexa-control"], env=agent_env)
        assert result.exit_code == 0, result.output

        log_path = agent_dir / "usage.jsonl"
        assert log_path.exists()
        ev = json.loads(log_path.read_text().strip())
        assert ev["skill"] == "alexa-control"
        assert ev["event"] == "load"

    def test_log_custom_event_type(self, agent_env):
        runner = CliRunner()
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        (state / "test-agent").mkdir(parents=True, exist_ok=True)

        invoke(runner, ["log", "my-skill", "--event", "inject"], env=agent_env)
        log_path = state / "test-agent" / "usage.jsonl"
        ev = json.loads(log_path.read_text().strip())
        assert ev["event"] == "inject"

    def test_log_records_session(self, agent_env):
        runner = CliRunner()
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        (state / "test-agent").mkdir(parents=True, exist_ok=True)

        invoke(runner, ["log", "my-skill", "--session", "sess-xyz"], env=agent_env)
        log_path = state / "test-agent" / "usage.jsonl"
        ev = json.loads(log_path.read_text().strip())
        assert ev["session"] == "sess-xyz"

    def test_log_multiple_appends(self, agent_env):
        runner = CliRunner()
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        (state / "test-agent").mkdir(parents=True, exist_ok=True)

        for skill in ["skill-a", "skill-b", "skill-c"]:
            invoke(runner, ["log", skill], env=agent_env)

        log_path = state / "test-agent" / "usage.jsonl"
        lines = [ln for ln in log_path.read_text().splitlines() if ln.strip()]
        assert len(lines) == 3
        names = {json.loads(ln)["skill"] for ln in lines}
        assert names == {"skill-a", "skill-b", "skill-c"}


# ---------------------------------------------------------------------------
# Task 2.4 — rank + tier
# ---------------------------------------------------------------------------


class TestRankTier:
    @pytest.fixture(autouse=True)
    def _setup(self, skills_dir, agent_env, synthetic_usage_log):
        """Scan skills to create index, usage log already written by fixture."""
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        self.skills_dir = skills_dir
        self.agent_env = agent_env
        self.runner = runner

    def test_rank_produces_scores_json(self):
        result = invoke(self.runner, ["rank"], env=self.agent_env)
        assert result.exit_code == 0, result.output
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        scores_path = state / "test-agent" / "scores.json"
        assert scores_path.exists()

    def test_rank_scores_are_floats_in_0_1(self):
        invoke(self.runner, ["rank"], env=self.agent_env)
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        scores = json.loads((state / "test-agent" / "scores.json").read_text())
        for name, sd in scores.items():
            assert 0.0 <= sd["score"] <= 1.0, f"{name} score out of range: {sd['score']}"

    def test_rank_high_usage_skill_scores_higher(self):
        invoke(self.runner, ["rank"], env=self.agent_env)
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        scores = json.loads((state / "test-agent" / "scores.json").read_text())
        # alexa-control has 40x usage weight, paperclip-manager has 1x
        assert scores["alexa-control"]["score"] > scores["paperclip-manager"]["score"]

    def test_rank_cold_start_skill_gets_015(self):
        invoke(self.runner, ["rank"], env=self.agent_env)
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        scores = json.loads((state / "test-agent" / "scores.json").read_text())
        # new-skill-fresh: age_days=3, never used → cold-start score
        assert scores["new-skill-fresh"]["score"] == pytest.approx(0.15)
        assert scores["new-skill-fresh"]["cold_start"] is True

    def test_tier_updates_index_json(self):
        invoke(self.runner, ["rank"], env=self.agent_env)
        result = invoke(self.runner, ["tier"], env=self.agent_env)
        assert result.exit_code == 0, result.output
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        index = json.loads((state / "test-agent" / "index.json").read_text())
        assert "hot" in index["tiers"]
        assert "warm" in index["tiers"]
        assert "cold" in index["tiers"]

    def test_tier_hot_has_high_scorers(self):
        invoke(self.runner, ["rank"], env=self.agent_env)
        invoke(self.runner, ["tier"], env=self.agent_env)
        state = Path(self.agent_env["SKILL_ATTIC_STATE_DIR"])
        index = json.loads((state / "test-agent" / "index.json").read_text())
        # alexa-control should be hot
        assert "alexa-control" in index["tiers"]["hot"]

    def test_tier_requires_scores_json(self):
        """tier without rank should error or warn — covered by test_cli.py."""
        # autouse fixture already runs rank, so scores.json exists.
        # The no-scores-json error path is tested in test_cli.py::test_tier_fails_without_scores.
        pass


# ---------------------------------------------------------------------------
# Task 2.5 — inject
# ---------------------------------------------------------------------------


class TestInject:
    @pytest.fixture(autouse=True)
    def _setup(self, skills_dir, agent_env, synthetic_usage_log):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        invoke(runner, ["rank"], env=agent_env)
        invoke(runner, ["tier"], env=agent_env)
        self.runner = runner
        self.agent_env = agent_env

    def test_inject_exits_0(self):
        result = invoke(self.runner, ["inject"], env=self.agent_env)
        assert result.exit_code == 0, result.output

    def test_inject_respects_token_budget(self):
        result = invoke(self.runner, ["inject", "--max-tokens", "200"], env=self.agent_env)
        assert result.exit_code == 0
        # word count × 1.3 ≤ 200 → word count ≤ ~154
        words = len(result.output.split())
        approx_tokens = int(words * 1.3)
        assert approx_tokens <= 200, f"Token budget exceeded: {approx_tokens} tokens"

    def test_inject_contains_hot_skills(self):
        result = invoke(self.runner, ["inject"], env=self.agent_env)
        assert "alexa-control" in result.output

    def test_inject_json_format(self):
        result = invoke(self.runner, ["inject", "--format", "json"], env=self.agent_env)
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "hot" in data
        assert "warm" in data
        assert "by_tag" in data

    def test_inject_json_has_token_count(self):
        result = invoke(self.runner, ["inject", "--format", "json"], env=self.agent_env)
        data = json.loads(result.output)
        assert "token_count" in data
        assert isinstance(data["token_count"], int)

    def test_inject_json_respects_token_budget(self):
        result = invoke(
            self.runner, ["inject", "--format", "json", "--max-tokens", "300"], env=self.agent_env
        )
        data = json.loads(result.output)
        assert data["token_count"] <= 300


# ---------------------------------------------------------------------------
# Task 2.6 — search
# ---------------------------------------------------------------------------


class TestSearch:
    @pytest.fixture(autouse=True)
    def _setup(self, skills_dir, agent_env, synthetic_usage_log):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        invoke(runner, ["rank"], env=agent_env)
        invoke(runner, ["tier"], env=agent_env)
        self.runner = runner
        self.agent_env = agent_env

    def test_search_finds_skill_by_name(self):
        result = invoke(
            self.runner, ["search", "alexa", "--include-cold"], env=self.agent_env
        )
        assert result.exit_code == 0
        assert "alexa-control" in result.output

    def test_search_finds_skill_by_tag(self):
        result = invoke(
            self.runner, ["search", "smart", "--tags", "smart-home", "--include-cold"],
            env=self.agent_env,
        )
        assert "alexa-control" in result.output
        assert "sonos-control" in result.output

    def test_search_default_excludes_cold(self):
        """paperclip-manager should be cold; default search should not include it
        unless it happens to be warm/hot (which it shouldn't be with low usage)."""
        result = invoke(self.runner, ["search", "paperclip"], env=self.agent_env)
        # paperclip-manager is cold — should not appear without --include-cold
        assert "paperclip-manager" not in result.output

    def test_search_include_cold_shows_cold_skills(self):
        result = invoke(
            self.runner, ["search", "paperclip", "--include-cold"], env=self.agent_env
        )
        assert "paperclip-manager" in result.output

    def test_search_no_match_returns_empty(self):
        result = invoke(
            self.runner, ["search", "zzznomatch", "--include-cold"], env=self.agent_env
        )
        assert result.exit_code == 0
        out = result.output
        assert "0" in out or "no results" in out.lower() or out.strip() == ""


# ---------------------------------------------------------------------------
# Task 2.7 — archive + restore
# ---------------------------------------------------------------------------


class TestArchiveRestore:
    @pytest.fixture(autouse=True)
    def _setup(self, skills_dir, agent_env, synthetic_usage_log):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        invoke(runner, ["rank"], env=agent_env)
        invoke(runner, ["tier"], env=agent_env)
        self.runner = runner
        self.agent_env = agent_env
        self.state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])

    def test_archive_exits_0(self):
        result = invoke(
            self.runner, ["archive", "sonos-control"], env=self.agent_env
        )
        assert result.exit_code == 0, result.output

    def test_archive_creates_archive_file(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        archive_file = self.state / "test-agent" / "archive" / "sonos-control.json"
        assert archive_file.exists()

    def test_archive_removes_from_index(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        index = json.loads((self.state / "test-agent" / "index.json").read_text())
        assert "sonos-control" not in index["skills"]

    def test_archive_reason_stored(self):
        invoke(
            self.runner,
            ["archive", "sonos-control", "--reason", "no longer needed"],
            env=self.agent_env,
        )
        archive_file = self.state / "test-agent" / "archive" / "sonos-control.json"
        data = json.loads(archive_file.read_text())
        assert data["reason"] == "no longer needed"

    def test_archive_nonexistent_skill_fails(self):
        result = self.runner.invoke(
            cli, ["archive", "does-not-exist"], env=self.agent_env
        )
        assert result.exit_code != 0 or "not found" in result.output.lower()

    def test_restore_exits_0(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        result = invoke(self.runner, ["restore", "sonos-control"], env=self.agent_env)
        assert result.exit_code == 0, result.output

    def test_restore_brings_skill_back(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        invoke(self.runner, ["restore", "sonos-control"], env=self.agent_env)
        index = json.loads((self.state / "test-agent" / "index.json").read_text())
        assert "sonos-control" in index["skills"]

    def test_restore_deletes_archive_file(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        invoke(self.runner, ["restore", "sonos-control"], env=self.agent_env)
        archive_file = self.state / "test-agent" / "archive" / "sonos-control.json"
        assert not archive_file.exists()

    def test_archive_restore_roundtrip_preserves_tags(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        invoke(self.runner, ["restore", "sonos-control"], env=self.agent_env)
        index = json.loads((self.state / "test-agent" / "index.json").read_text())
        skill = index["skills"]["sonos-control"]
        assert "smart-home" in skill["tags"]

    def test_search_archived_skill_hidden_by_default(self):
        invoke(self.runner, ["archive", "sonos-control"], env=self.agent_env)
        result = invoke(self.runner, ["search", "sonos", "--include-cold"], env=self.agent_env)
        # --include-cold means include cold-tier skills; archived are separate
        # archived skills should not appear even with --include-cold unless we add special flag
        # Actually per spec: archive moves OUT of main index. search --include-cold
        # searches cold tier in main index, not archive.
        assert "sonos-control" not in result.output

    def test_restore_nonexistent_fails(self):
        result = self.runner.invoke(cli, ["restore", "not-archived"], env=self.agent_env)
        assert result.exit_code != 0 or "not found" in result.output.lower()


# ---------------------------------------------------------------------------
# Task 2.8 — stats + doctor
# ---------------------------------------------------------------------------


class TestStats:
    @pytest.fixture(autouse=True)
    def _setup(self, skills_dir, agent_env, synthetic_usage_log):
        runner = CliRunner()
        invoke(runner, ["scan", "--skills-dir", str(skills_dir)], env=agent_env)
        invoke(runner, ["rank"], env=agent_env)
        invoke(runner, ["tier"], env=agent_env)
        self.runner = runner
        self.agent_env = agent_env

    def test_stats_exits_0(self):
        result = invoke(self.runner, ["stats"], env=self.agent_env)
        assert result.exit_code == 0, result.output

    def test_stats_shows_total_loads(self):
        result = invoke(self.runner, ["stats"], env=self.agent_env)
        # Should mention load count somewhere
        assert "load" in result.output.lower() or any(c.isdigit() for c in result.output)

    def test_stats_shows_top_skills(self):
        result = invoke(self.runner, ["stats"], env=self.agent_env)
        assert "alexa-control" in result.output

    def test_stats_days_flag(self):
        result = invoke(self.runner, ["stats", "--days", "7"], env=self.agent_env)
        assert result.exit_code == 0

    def test_stats_shows_stale_candidates(self):
        result = invoke(self.runner, ["stats"], env=self.agent_env)
        # paperclip-manager is 400 days old and cold → stale
        assert "stale" in result.output.lower() or "paperclip" in result.output


class TestDoctor:
    def test_doctor_passes_valid_setup(self, skills_dir, agent_env):
        runner = CliRunner()
        # init + scan to get a valid state
        invoke(runner, ["init", "--skills-dir", str(skills_dir)], env=agent_env)
        result = invoke(runner, ["doctor"], env=agent_env)
        assert result.exit_code == 0, result.output
        out = result.output.lower()
        assert "ok" in out or "✅" in result.output or "pass" in out

    def test_doctor_warns_missing_skills_dir(self, agent_env):
        runner = CliRunner()
        # No init, no skills dir configured
        # Doctor should warn about missing skills dir config
        result = runner.invoke(cli, ["doctor"], env=agent_env)
        out = result.output.lower()
        # Should exit non-zero or output warning
        assert result.exit_code != 0 or "warn" in out or "missing" in out or "no" in out

    def test_doctor_detects_corrupt_usage_log(self, skills_dir, agent_env):
        runner = CliRunner()
        invoke(runner, ["init", "--skills-dir", str(skills_dir)], env=agent_env)
        state = Path(agent_env["SKILL_ATTIC_STATE_DIR"])
        # Write a corrupt line
        log_path = state / "test-agent" / "usage.jsonl"
        (state / "test-agent").mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as fh:
            fh.write('{"ts": "2026-01-01T00:00:00Z", "event": "load", "skill": "x"}\n')
            fh.write("NOT VALID JSON\n")
        result = invoke(runner, ["doctor"], env=agent_env)
        out = result.output.lower()
        # Doctor should warn about malformed lines
        assert "corrupt" in out or "malformed" in out or "invalid" in out or "warn" in out
