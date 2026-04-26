"""Click-based CLI for skill-attic.

Phase 2: full implementations for all subcommands.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import click

from skill_attic import __version__
from skill_attic.core import (
    get_agent_dir,
    get_agent_name,
    get_archive_dir,
    get_state_dir,
    load_config,
    log_event,
    read_index,
    read_scores,
    read_usage_log,
    write_config,
    write_index,
    write_scores,
)
from skill_attic.indexer import assign_tiers, scan_skills
from skill_attic.schemas import SkillRecord
from skill_attic.scoring import compute_scores

_AGENT_OPTION = click.option(
    "--agent",
    default=None,
    metavar="NAME",
    help="Agent identity (overrides env / config).",
)

# ---------------------------------------------------------------------------
# Token counting (word-count × 1.3 approximation)
# ---------------------------------------------------------------------------


def _count_tokens(text: str) -> int:
    """Approximate token count: word count × 1.3, rounded up."""
    return math.ceil(len(text.split()) * 1.3)


# ---------------------------------------------------------------------------
# Index building helpers
# ---------------------------------------------------------------------------


def _build_fresh_index(agent: str, skills: list[SkillRecord]) -> dict[str, Any]:
    """Build a fresh index dict from scanned skills (no tiers yet)."""
    by_tag: dict[str, list[str]] = {}
    skills_dict: dict[str, Any] = {}

    for sk in skills:
        skills_dict[sk.name] = {
            "name": sk.name,
            "description": sk.description,
            "tags": sk.tags,
            "status": sk.status,
            "last_modified": sk.last_modified.isoformat() if sk.last_modified else None,
            "path": sk.path,
        }
        for tag in sk.tags:
            by_tag.setdefault(tag, []).append(sk.name)

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "agent": agent,
        "skills_total": len(skills),
        "skills": skills_dict,
        "tiers": {"hot": [], "warm": [], "cold": list(skills_dict.keys())},
        "by_tag": by_tag,
        "stale_candidates": [],
    }


def _rebuild_by_tag(skills_dict: dict[str, Any]) -> dict[str, list[str]]:
    by_tag: dict[str, list[str]] = {}
    for name, sk in skills_dict.items():
        for tag in sk.get("tags", []):
            by_tag.setdefault(tag, []).append(name)
    return by_tag


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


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
    agent_name = get_agent_name(agent)
    state_dir = get_state_dir()
    agent_dir = get_agent_dir(agent_name)  # creates dir

    config_path = state_dir / "config.toml"
    already_exists = config_path.exists()

    write_config(agent=agent_name, skills_dir=skills_dir, overwrite=False)

    if already_exists:
        click.echo(f"ℹ️  Already initialized (state dir: {state_dir})")
    else:
        click.echo(f"✅ Initialized skill-attic for agent: {agent_name}")
        click.echo(f"   State dir : {state_dir}")
        if skills_dir:
            click.echo(f"   Skills dir: {skills_dir}")

    click.echo(f"   Agent dir : {agent_dir}")


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option("--skills-dir", default=None, metavar="PATH", help="Path to skills directory.")
def scan(agent: str | None, skills_dir: str | None) -> None:
    """Build index from skills directory + usage log. Writes index.json."""
    agent_name = get_agent_name(agent)
    cfg = load_config()

    # Resolve skills dir: flag > config > error
    sd_str = skills_dir or cfg.get("skill_attic", {}).get("skills_dir")
    if not sd_str:
        click.echo(
            "Error: --skills-dir is required (or set skill_attic.skills_dir in config.toml)",
            err=True,
        )
        sys.exit(1)

    sd_path = Path(sd_str).expanduser().resolve()
    if not sd_path.exists():
        click.echo(f"Error: skills directory not found: {sd_path}", err=True)
        sys.exit(1)

    skills = scan_skills(sd_path)
    index = _build_fresh_index(agent_name, skills)
    write_index(agent_name, index)

    click.echo(f"✅ Scanned {len(skills)} skills → index.json")
    click.echo(f"   Agent     : {agent_name}")
    click.echo(f"   Skills dir: {sd_path}")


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
    agent_name = get_agent_name(agent)
    log_event(agent_name, skill_name, event=event, session=session)
    click.echo(f"✅ Logged: {event} {skill_name}")


# ---------------------------------------------------------------------------
# rank
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def rank(agent: str | None) -> None:
    """Recompute scores from usage.jsonl + skill metadata. Writes scores.json."""
    agent_name = get_agent_name(agent)

    index = read_index(agent_name)
    if index is None:
        click.echo("Error: index.json not found — run 'skill-attic scan' first.", err=True)
        sys.exit(1)

    events = read_usage_log(agent_name)

    # Reconstruct SkillRecord objects from index
    skills: list[SkillRecord] = []
    for sk_data in index.get("skills", {}).values():
        from datetime import date

        lm_raw = sk_data.get("last_modified")
        lm: date | None = None
        if lm_raw:
            try:
                lm = date.fromisoformat(lm_raw)
            except ValueError:
                pass
        skills.append(
            SkillRecord(
                name=sk_data["name"],
                path=sk_data.get("path", ""),
                description=sk_data.get("description", ""),
                tags=sk_data.get("tags", []),
                status=sk_data.get("status", "active"),
                last_modified=lm,
            )
        )

    score_map = compute_scores(events, skills)

    # Serialise ScoreData → dict
    scores_out: dict[str, Any] = {}
    for name, sd in score_map.items():
        scores_out[name] = {
            "skill": sd.skill,
            "score": sd.score,
            "recency_score": sd.recency_score,
            "frequency_score": sd.frequency_score,
            "loads_30d": sd.loads_30d,
            "last_used": sd.last_used.isoformat() if sd.last_used else None,
            "cold_start": sd.cold_start,
        }

    write_scores(agent_name, scores_out)
    click.echo(f"✅ Ranked {len(scores_out)} skills → scores.json")


# ---------------------------------------------------------------------------
# tier
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def tier(agent: str | None) -> None:
    """Assign hot/warm/cold tiers and update index.json."""
    agent_name = get_agent_name(agent)

    scores_raw = read_scores(agent_name)
    if scores_raw is None:
        click.echo("Error: scores.json not found — run 'skill-attic rank' first.", err=True)
        sys.exit(1)

    index = read_index(agent_name)
    if index is None:
        click.echo("Error: index.json not found — run 'skill-attic scan' first.", err=True)
        sys.exit(1)

    from skill_attic.schemas import ScoreData

    # Reconstruct ScoreData from serialised dict
    score_map: dict[str, ScoreData] = {}
    for name, sd in scores_raw.items():
        from datetime import date

        lu_raw = sd.get("last_used")
        lu: date | None = None
        if lu_raw:
            try:
                lu = date.fromisoformat(lu_raw)
            except ValueError:
                pass
        score_map[name] = ScoreData(
            skill=name,
            score=sd["score"],
            recency_score=sd["recency_score"],
            frequency_score=sd["frequency_score"],
            loads_30d=sd["loads_30d"],
            last_used=lu,
            cold_start=sd.get("cold_start", False),
        )

    result = assign_tiers(score_map)

    # Identify stale candidates: cold AND last_modified > 180 days
    today = datetime.now(UTC).date()
    stale: list[str] = []
    for name in result.cold:
        sk = index.get("skills", {}).get(name, {})
        lm_raw = sk.get("last_modified")
        if lm_raw:
            try:
                from datetime import date

                lm = date.fromisoformat(lm_raw)
                if (today - lm).days > 180:
                    stale.append(name)
            except ValueError:
                pass

    # Update index
    index["tiers"] = {
        "hot": result.hot,
        "warm": result.warm,
        "cold": result.cold,
    }
    index["stale_candidates"] = stale
    index["generated_at"] = (
        datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    )

    write_index(agent_name, index)

    click.echo(
        f"✅ Tiers assigned: {len(result.hot)} hot, {len(result.warm)} warm, "
        f"{len(result.cold)} cold ({len(stale)} stale)"
    )


# ---------------------------------------------------------------------------
# inject
# ---------------------------------------------------------------------------

_INJECT_HOT_HEADER = "## 🔥 Hot Skills\n"
_INJECT_WARM_HEADER = "\n## 🌤 Warm Skills\n"
_INJECT_TAG_HEADER = "\n## 🏷 By Tag\n"


def _format_prompt(
    index: dict[str, Any],
    scores: dict[str, Any] | None,
    max_tokens: int,
) -> str:
    """Render index as a human-readable prompt block within the token budget."""
    skills_dict = index.get("skills", {})
    tiers = index.get("tiers", {})
    by_tag = index.get("by_tag", {})

    hot_names: list[str] = tiers.get("hot", [])
    warm_names: list[str] = tiers.get("warm", [])

    parts: list[str] = [_INJECT_HOT_HEADER]
    token_used = _count_tokens(_INJECT_HOT_HEADER)

    for name in hot_names:
        sk = skills_dict.get(name, {})
        desc = sk.get("description", "")
        tags_str = ", ".join(sk.get("tags", []))
        line = f"**{name}** [{tags_str}] — {desc}\n"
        cost = _count_tokens(line)
        if token_used + cost > max_tokens:
            break
        parts.append(line)
        token_used += cost

    if token_used < max_tokens:
        parts.append(_INJECT_WARM_HEADER)
        token_used += _count_tokens(_INJECT_WARM_HEADER)
        for name in warm_names:
            sk = skills_dict.get(name, {})
            desc = sk.get("description", "")
            tags_str = ", ".join(sk.get("tags", []))
            line = f"- {name}: {desc} ({tags_str})\n"
            cost = _count_tokens(line)
            if token_used + cost > max_tokens:
                break
            parts.append(line)
            token_used += cost

    if token_used < max_tokens:
        parts.append(_INJECT_TAG_HEADER)
        token_used += _count_tokens(_INJECT_TAG_HEADER)
        for tag, names in sorted(by_tag.items()):
            line = f"{tag}: {', '.join(names)}\n"
            cost = _count_tokens(line)
            if token_used + cost > max_tokens:
                break
            parts.append(line)
            token_used += cost

    return "".join(parts)


def _format_json(
    index: dict[str, Any],
    scores: dict[str, Any] | None,
    max_tokens: int,
) -> str:
    """Render index as structured JSON within the token budget."""
    skills_dict = index.get("skills", {})
    tiers = index.get("tiers", {})
    by_tag = index.get("by_tag", {})

    hot_names: list[str] = tiers.get("hot", [])
    warm_names: list[str] = tiers.get("warm", [])

    hot_out: list[dict] = []
    warm_out: list[dict] = []
    token_used = 0

    for name in hot_names:
        sk = skills_dict.get(name, {})
        score_val = scores.get(name, {}).get("score", 0.0) if scores else 0.0
        entry = {
            "name": name,
            "description": sk.get("description", ""),
            "tags": sk.get("tags", []),
            "score": score_val,
        }
        cost = _count_tokens(json.dumps(entry))
        if token_used + cost > max_tokens:
            break
        hot_out.append(entry)
        token_used += cost

    for name in warm_names:
        sk = skills_dict.get(name, {})
        score_val = scores.get(name, {}).get("score", 0.0) if scores else 0.0
        entry = {
            "name": name,
            "description": sk.get("description", ""),
            "tags": sk.get("tags", []),
            "score": score_val,
        }
        cost = _count_tokens(json.dumps(entry))
        if token_used + cost > max_tokens:
            break
        warm_out.append(entry)
        token_used += cost

    result = {
        "hot": hot_out,
        "warm": warm_out,
        "by_tag": by_tag,
        "token_count": token_used,
    }
    return json.dumps(result, indent=2)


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
    agent_name = get_agent_name(agent)

    index = read_index(agent_name)
    if index is None:
        click.echo(
            "Error: index.json not found — run 'skill-attic scan && rank && tier' first.",
            err=True,
        )
        sys.exit(1)

    scores = read_scores(agent_name)

    if fmt == "json":
        click.echo(_format_json(index, scores, max_tokens))
    else:
        click.echo(_format_prompt(index, scores, max_tokens))


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------


def _search_skills(
    index: dict[str, Any],
    query: str,
    tags: list[str],
    include_cold: bool,
) -> list[dict[str, Any]]:
    """Return matching skill dicts from the index."""
    skills_dict = index.get("skills", {})
    tiers = index.get("tiers", {})

    hot_set = set(tiers.get("hot", []))
    warm_set = set(tiers.get("warm", []))

    query_lower = query.strip().lower()
    results: list[dict[str, Any]] = []

    for name, sk in skills_dict.items():
        # Tier filter
        if not include_cold and name not in hot_set and name not in warm_set:
            continue

        # Tag filter
        if tags:
            skill_tags = [t.lower() for t in sk.get("tags", [])]
            if not any(t.lower() in skill_tags for t in tags):
                continue

        # Text match (empty query = match all)
        if query_lower:
            haystack = " ".join([
                name.lower(),
                sk.get("description", "").lower(),
                " ".join(sk.get("tags", [])).lower(),
            ])
            if query_lower not in haystack:
                continue

        results.append(sk)

    return results


@cli.command()
@click.argument("query", default="", required=False)
@_AGENT_OPTION
@click.option("--tags", default=None, metavar="TAG[,TAG...]", help="Comma-separated tag filter.")
@click.option("--include-cold", is_flag=True, default=False, help="Include cold/archived skills.")
def search(query: str, agent: str | None, tags: str | None, include_cold: bool) -> None:
    """Find skills by name, description, or tag. QUERY is optional."""
    agent_name = get_agent_name(agent)

    index = read_index(agent_name)
    if index is None:
        click.echo("Error: index.json not found — run 'skill-attic scan' first.", err=True)
        sys.exit(1)

    tag_list = [t.strip() for t in tags.split(",")] if tags else []
    results = _search_skills(index, query, tag_list, include_cold)

    if not results:
        click.echo(f"0 results for '{query}'")
        return

    click.echo(f"{len(results)} result(s):\n")
    for sk in results:
        name = sk.get("name", "?")
        desc = sk.get("description", "")
        tag_str = ", ".join(sk.get("tags", []))
        click.echo(f"  {name} [{tag_str}]")
        if desc:
            click.echo(f"    {desc}")


# ---------------------------------------------------------------------------
# archive
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("skill_name")
@_AGENT_OPTION
@click.option("--reason", default=None, metavar="TEXT", help="Reason for archiving.")
def archive(skill_name: str, agent: str | None, reason: str | None) -> None:
    """Move SKILL_NAME to the archive (never auto-loaded, still queryable)."""
    agent_name = get_agent_name(agent)

    index = read_index(agent_name)
    if index is None:
        click.echo("Error: index.json not found — run 'skill-attic scan' first.", err=True)
        sys.exit(1)

    skills_dict = index.get("skills", {})
    if skill_name not in skills_dict:
        click.echo(f"Error: skill '{skill_name}' not found in index.", err=True)
        sys.exit(1)

    # Save to archive/<skill>.json
    archive_dir = get_archive_dir(agent_name)
    archive_data = dict(skills_dict[skill_name])
    archive_data["archived_at"] = (
        datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    )
    if reason:
        archive_data["reason"] = reason

    archive_path = archive_dir / f"{skill_name}.json"
    archive_path.write_text(json.dumps(archive_data, indent=2, default=str), encoding="utf-8")

    # Remove from index
    del skills_dict[skill_name]

    # Remove from tiers
    for tier_name in ["hot", "warm", "cold"]:
        tier_list = index["tiers"].get(tier_name, [])
        if skill_name in tier_list:
            tier_list.remove(skill_name)

    # Remove from stale_candidates
    stale = index.get("stale_candidates", [])
    if skill_name in stale:
        stale.remove(skill_name)

    # Rebuild by_tag
    index["by_tag"] = _rebuild_by_tag(skills_dict)
    index["skills_total"] = len(skills_dict)

    write_index(agent_name, index)
    click.echo(f"✅ Archived: {skill_name}")


# ---------------------------------------------------------------------------
# restore
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("skill_name")
@_AGENT_OPTION
def restore(skill_name: str, agent: str | None) -> None:
    """Pull SKILL_NAME back from archive and reset its score."""
    agent_name = get_agent_name(agent)

    archive_dir = get_archive_dir(agent_name)
    archive_path = archive_dir / f"{skill_name}.json"

    if not archive_path.exists():
        click.echo(f"Error: '{skill_name}' not found in archive.", err=True)
        sys.exit(1)

    archived_data = json.loads(archive_path.read_text(encoding="utf-8"))

    # Remove archive-only fields
    archived_data.pop("archived_at", None)
    archived_data.pop("reason", None)

    # Reset last_modified to today so cold-start logic kicks in
    today = datetime.now(UTC).date().isoformat()
    archived_data["last_modified"] = today

    index = read_index(agent_name)
    if index is None:
        click.echo("Error: index.json not found — run 'skill-attic scan' first.", err=True)
        sys.exit(1)

    index["skills"][skill_name] = archived_data
    index["skills_total"] = len(index["skills"])

    # Add to cold tier (will be re-ranked on next rank/tier run)
    cold_list = index["tiers"].get("cold", [])
    if skill_name not in cold_list:
        cold_list.append(skill_name)
    index["tiers"]["cold"] = cold_list

    # Rebuild by_tag
    index["by_tag"] = _rebuild_by_tag(index["skills"])

    write_index(agent_name, index)
    archive_path.unlink()

    click.echo(f"✅ Restored: {skill_name} (score reset — will cold-start on next rank)")


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
@click.option(
    "--days", default=30, show_default=True, metavar="N", help="Reporting window in days."
)
def stats(agent: str | None, days: int) -> None:
    """Print usage report: top skills, stale list, total loads, by-tag breakdown."""
    agent_name = get_agent_name(agent)

    events = read_usage_log(agent_name)
    index = read_index(agent_name)
    scores = read_scores(agent_name)

    # Count loads in window
    cutoff = datetime.now(UTC) - timedelta(days=days)
    load_events = [
        e for e in events
        if e.get("event") == "load"
        and _parse_event_dt(e.get("ts", "")) >= cutoff
    ]
    total_loads = len(load_events)

    # Per-skill load counts
    skill_loads: dict[str, int] = {}
    for ev in load_events:
        name = ev.get("skill", "")
        if name:
            skill_loads[name] = skill_loads.get(name, 0) + 1

    # Top 10 by score
    top_skills: list[tuple[str, float]] = []
    if scores:
        top_skills = sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)[:10]

    # By-tag breakdown from index
    by_tag = index.get("by_tag", {}) if index else {}

    # Stale candidates from index
    stale = index.get("stale_candidates", []) if index else []

    click.echo(f"📊 skill-attic stats — agent: {agent_name} (last {days}d)\n")
    click.echo(f"Total load events: {total_loads}")

    if top_skills:
        click.echo(f"\nTop {len(top_skills)} skills by score:")
        for name, sd in top_skills:
            score = sd["score"]
            loads = skill_loads.get(name, 0)
            click.echo(f"  {name:<35} score={score:.3f}  loads={loads}")

    if by_tag:
        click.echo(f"\nBy tag ({len(by_tag)} tags):")
        for tag, names in sorted(by_tag.items()):
            click.echo(f"  {tag:<20} {len(names)} skill(s): {', '.join(names[:5])}")

    if stale:
        click.echo(f"\nStale candidates ({len(stale)} — cold + >180 days old):")
        for name in stale:
            click.echo(f"  {name}")


def _parse_event_dt(ts: str) -> datetime:
    """Parse ISO timestamp to datetime; return epoch on failure."""
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return datetime(1970, 1, 1, tzinfo=UTC)


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------


@cli.command()
@_AGENT_OPTION
def doctor(agent: str | None) -> None:
    """Check config, validate skills directory, verify usage log integrity."""
    agent_name = get_agent_name(agent)
    state_dir = get_state_dir()
    cfg = load_config()

    issues: list[str] = []
    warnings: list[str] = []

    # 1. Config exists?
    config_path = state_dir / "config.toml"
    if config_path.exists():
        click.echo(f"✅ Config found: {config_path}")
    else:
        warnings.append(f"No config.toml at {config_path} — run 'skill-attic init'")
        click.echo(f"⚠️  No config.toml at {config_path}")

    # 2. Skills dir configured and exists?
    skills_dir_cfg = cfg.get("skill_attic", {}).get("skills_dir")
    if not skills_dir_cfg:
        warnings.append("skill_attic.skills_dir not set in config.toml")
        click.echo("⚠️  skill_attic.skills_dir not set in config — missing or not configured")
    else:
        sd = Path(skills_dir_cfg).expanduser()
        if sd.exists():
            skill_count = len(list(sd.rglob("SKILL.md")))
            click.echo(f"✅ Skills dir: {sd} ({skill_count} SKILL.md found)")
        else:
            issues.append(f"Skills dir not found: {sd}")
            click.echo(f"❌ Skills dir not found: {sd}")

    # 3. Usage log integrity
    log_path = state_dir / agent_name / "usage.jsonl"
    if log_path.exists():
        bad_lines = 0
        total_lines = 0
        with log_path.open("r", encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                total_lines += 1
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    bad_lines += 1
        if bad_lines == 0:
            click.echo(f"✅ Usage log: {total_lines} events, no malformed lines")
        else:
            warnings.append(f"Usage log has {bad_lines} malformed/corrupt line(s)")
            click.echo(f"⚠️  Usage log: {bad_lines} malformed/invalid/corrupt line(s) in {log_path}")
    else:
        click.echo(f"ℹ️  No usage log yet: {log_path}")

    # 4. Index.json
    index_path = state_dir / agent_name / "index.json"
    if index_path.exists():
        click.echo(f"✅ Index found: {index_path}")
    else:
        click.echo("ℹ️  No index.json — run 'skill-attic scan'")

    # Summary
    click.echo("")
    if issues:
        click.echo(f"❌ {len(issues)} issue(s) found")
        sys.exit(1)
    elif warnings:
        click.echo(f"⚠️  {len(warnings)} warning(s)")
    else:
        click.echo("✅ All checks passed")
