"""Tests for cli.py: all subcommands exist and are registered correctly.

Phase 1 originally tested "stub exits 0".  Phase 2 implementations properly
fail (exit 1) when required state is missing (no index.json, etc.).  These
tests have been updated to reflect real Phase 2 behaviour.
"""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from skill_attic.cli import cli


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _help_ok(runner: CliRunner, *args: str) -> None:
    """Verify sub-command --help exits 0 (proves the command is registered)."""
    result = runner.invoke(cli, [*args, "--help"])
    assert result.exit_code == 0, (
        f"Command {args!r} --help exited {result.exit_code}:\n{result.output}"
    )


def _invoke_ok(runner: CliRunner, *args: str) -> None:
    """Invoke *args* and assert exit code 0."""
    result = runner.invoke(cli, list(args))
    assert result.exit_code == 0, (
        f"Command {args!r} exited {result.exit_code}:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Every subcommand is registered and shows help
# ---------------------------------------------------------------------------


def test_cli_help(runner):
    _invoke_ok(runner, "--help")


def test_init_registered(runner):
    _help_ok(runner, "init")


def test_scan_registered(runner):
    _help_ok(runner, "scan")


def test_log_registered(runner):
    _help_ok(runner, "log")


def test_rank_registered(runner):
    _help_ok(runner, "rank")


def test_tier_registered(runner):
    _help_ok(runner, "tier")


def test_inject_registered(runner):
    _help_ok(runner, "inject")


def test_search_registered(runner):
    _help_ok(runner, "search")


def test_archive_registered(runner):
    _help_ok(runner, "archive")


def test_restore_registered(runner):
    _help_ok(runner, "restore")


def test_stats_registered(runner):
    _help_ok(runner, "stats")


def test_doctor_registered(runner):
    _help_ok(runner, "doctor")


# ---------------------------------------------------------------------------
# Commands that work without existing state
# ---------------------------------------------------------------------------


def test_init_exits_0(runner):
    """init creates state — succeeds even without prior state."""
    _invoke_ok(runner, "init")


def test_log_exits_0(runner):
    """log just appends to usage.jsonl — works without index.json."""
    _invoke_ok(runner, "log", "my-skill")


def test_stats_exits_0(runner):
    """stats with no data produces graceful empty output."""
    _invoke_ok(runner, "stats")


def test_doctor_exits_0_or_1(runner):
    """doctor exits 0 (warnings) or 1 (errors) — never crashes."""
    result = runner.invoke(cli, ["doctor"])
    assert result.exit_code in (0, 1)


# ---------------------------------------------------------------------------
# Commands that require state properly exit 1 when state is missing
# ---------------------------------------------------------------------------


def test_inject_fails_without_index(runner):
    result = runner.invoke(cli, ["inject"])
    assert result.exit_code == 1


def test_archive_fails_without_index(runner):
    result = runner.invoke(cli, ["archive", "my-skill"])
    assert result.exit_code == 1


def test_restore_fails_without_archive(runner):
    result = runner.invoke(cli, ["restore", "my-skill"])
    assert result.exit_code == 1


def test_rank_fails_without_index(runner):
    result = runner.invoke(cli, ["rank"])
    assert result.exit_code == 1


def test_tier_fails_without_scores(runner):
    result = runner.invoke(cli, ["tier"])
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Check expected flags are declared (not implemented yet, just present)
# ---------------------------------------------------------------------------


def test_log_has_event_option(runner):
    result = runner.invoke(cli, ["log", "--help"])
    assert result.exit_code == 0
    assert "--event" in result.output


def test_log_has_session_option(runner):
    result = runner.invoke(cli, ["log", "--help"])
    assert "--session" in result.output


def test_scan_has_skills_dir_option(runner):
    result = runner.invoke(cli, ["scan", "--help"])
    assert "--skills-dir" in result.output


def test_inject_has_format_option(runner):
    result = runner.invoke(cli, ["inject", "--help"])
    assert "--format" in result.output


def test_inject_has_max_tokens_option(runner):
    result = runner.invoke(cli, ["inject", "--help"])
    assert "--max-tokens" in result.output


def test_search_has_tags_option(runner):
    result = runner.invoke(cli, ["search", "--help"])
    assert "--tags" in result.output


def test_stats_has_days_option(runner):
    result = runner.invoke(cli, ["stats", "--help"])
    assert "--days" in result.output


def test_archive_has_reason_option(runner):
    result = runner.invoke(cli, ["archive", "--help"])
    assert "--reason" in result.output
