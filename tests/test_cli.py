"""Tests for cli.py: all subcommands exist and exit 0 as stubs."""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from skill_attic.cli import cli


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


# ---------------------------------------------------------------------------
# Smoke-test every subcommand: exists, exits 0
# ---------------------------------------------------------------------------


def _invoke_ok(runner: CliRunner, *args: str) -> None:
    """Invoke *args* and assert exit code 0."""
    result = runner.invoke(cli, list(args))
    assert result.exit_code == 0, (
        f"Command {args!r} exited {result.exit_code}:\n{result.output}"
    )


def test_cli_help(runner):
    _invoke_ok(runner, "--help")


def test_init_stub(runner):
    _invoke_ok(runner, "init")


def test_scan_stub(runner):
    _invoke_ok(runner, "scan")


def test_log_stub(runner):
    _invoke_ok(runner, "log", "my-skill")


def test_rank_stub(runner):
    _invoke_ok(runner, "rank")


def test_tier_stub(runner):
    _invoke_ok(runner, "tier")


def test_inject_stub(runner):
    _invoke_ok(runner, "inject")


def test_search_stub(runner):
    _invoke_ok(runner, "search", "query-term")


def test_archive_stub(runner):
    _invoke_ok(runner, "archive", "my-skill")


def test_restore_stub(runner):
    _invoke_ok(runner, "restore", "my-skill")


def test_stats_stub(runner):
    _invoke_ok(runner, "stats")


def test_doctor_stub(runner):
    _invoke_ok(runner, "doctor")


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
