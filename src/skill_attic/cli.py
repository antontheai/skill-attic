"""Click-based CLI for skill-attic.

Phase 1: all subcommands are stubbed — they print "not implemented yet"
and exit 0.  Full implementations land in Phase 2.
"""

from __future__ import annotations

import click

from skill_attic import __version__

_AGENT_OPTION = click.option(
    "--agent",
    default=None,
    metavar="NAME",
    help="Agent identity (overrides env / config).",
)


@click.group()
@click.version_option(__version__, prog_name="skill-attic")
def cli() -> None:
    """📦🧹 skill-attic — the garbage collector your agent skills always needed."""


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option("--skills-dir", default=None, metavar="PATH", help="Path to skills directory.")
def init(agent: str | None, skills_dir: str | None) -> None:
    """First-time setup: create state dir and write config.toml."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option("--skills-dir", default=None, metavar="PATH", help="Path to skills directory.")
def scan(agent: str | None, skills_dir: str | None) -> None:
    """Build index from skills directory + usage log."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# log
# ---------------------------------------------------------------------------


@cli.command(name="log")
@click.argument("skill_name")
@_AGENT_OPTION
@click.option(
    "--event",
    default="load",
    type=click.Choice(["load", "inject", "error", "disable"]),
    show_default=True,
    help="Event type to record.",
)
@click.option("--session", default=None, metavar="ID", help="Session identifier.")
def log_cmd(skill_name: str, agent: str | None, event: str, session: str | None) -> None:
    """Record a usage event for SKILL_NAME."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# rank
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def rank(agent: str | None) -> None:
    """Recompute scores from usage.jsonl + skill metadata."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# tier
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def tier(agent: str | None) -> None:
    """Assign hot/warm/cold tiers and update index.json."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# inject
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option(
    "--format",
    "fmt",
    default="prompt",
    type=click.Choice(["prompt", "json"]),
    show_default=True,
    help="Output format.",
)
@click.option(
    "--max-tokens",
    default=1500,
    show_default=True,
    metavar="N",
    help="Token budget for prompt output.",
)
def inject(agent: str | None, fmt: str, max_tokens: int) -> None:
    """Emit prompt-ready context: hot skills full, warm one-line, by-tag map."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("query")
@_AGENT_OPTION
@click.option("--tags", default=None, metavar="TAG[,TAG...]", help="Comma-separated tag filter.")
@click.option("--include-cold", is_flag=True, default=False, help="Include cold/archived skills.")
def search(query: str, agent: str | None, tags: str | None, include_cold: bool) -> None:
    """Find skills by name, description, or tag."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# archive
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("skill_name")
@_AGENT_OPTION
@click.option("--reason", default=None, metavar="TEXT", help="Reason for archiving.")
def archive(skill_name: str, agent: str | None, reason: str | None) -> None:
    """Move SKILL_NAME to the archive (never auto-loaded, still searchable)."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# restore
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("skill_name")
@_AGENT_OPTION
def restore(skill_name: str, agent: str | None) -> None:
    """Pull SKILL_NAME back from archive and reset its score."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option(
    "--days", default=30, show_default=True, metavar="N", help="Reporting window in days."
)
def stats(agent: str | None, days: int) -> None:
    """Print usage report: top N skills, stale list, total loads, by-tag breakdown."""
    click.echo("not implemented yet")


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def doctor(agent: str | None) -> None:
    """Check config, validate skills directory, verify usage log integrity."""
    click.echo("not implemented yet")
