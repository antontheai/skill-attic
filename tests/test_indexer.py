"""Tests for indexer.py: scan_skills, assign_tiers."""

from __future__ import annotations

import json
from pathlib import Path
from datetime import date, timedelta

import pytest

from skill_attic.indexer import scan_skills
from skill_attic.schemas import SkillRecord


# ---------------------------------------------------------------------------
# Fixtures: synthetic skills directory
# ---------------------------------------------------------------------------


@pytest.fixture()
def skills_dir(tmp_path: Path) -> Path:
    """Return a temp skills directory with three SKILL.md files."""
    d = tmp_path / "skills"
    d.mkdir()

    # Full frontmatter
    full_fm = d / "alexa-control"
    full_fm.mkdir()
    (full_fm / "SKILL.md").write_text(
        "---\n"
        "name: alexa-control\n"
        "description: Control Amazon Echo via API.\n"
        "tags:\n  - smart-home\n  - voice\n  - alexa\n"
        "status: active\n"
        "last_modified: 2026-04-20\n"
        "---\n\n"
        "# Alexa Control\n\nTurn lights on, play music, etc.\n"
    )

    # Partial frontmatter (name only)
    partial_fm = d / "vcg-deploy"
    partial_fm.mkdir()
    (partial_fm / "SKILL.md").write_text(
        "---\n"
        "name: vcg-deploy\n"
        "---\n\n"
        "# VCG Deploy\n\nDeploy #vcg #deploy website.\n"
    )

    # No frontmatter at all
    no_fm = d / "paperclip-manager"
    no_fm.mkdir()
    (no_fm / "SKILL.md").write_text(
        "# Paperclip Manager\n\nManage paperclips for the office. #paperclip #office\n"
    )

    return d


# ---------------------------------------------------------------------------
# scan_skills
# ---------------------------------------------------------------------------


def test_scan_finds_all_skills(skills_dir: Path):
    """scan_skills returns one SkillRecord per SKILL.md found."""
    records = scan_skills(skills_dir)
    names = {r.name for r in records}
    assert "alexa-control" in names
    assert "vcg-deploy" in names
    assert "paperclip-manager" in names
    assert len(records) == 3


def test_scan_full_frontmatter(skills_dir: Path):
    """Full frontmatter parsed correctly."""
    records = scan_skills(skills_dir)
    alexa = next(r for r in records if r.name == "alexa-control")
    assert alexa.description == "Control Amazon Echo via API."
    assert set(alexa.tags) == {"smart-home", "voice", "alexa"}
    assert alexa.status == "active"
    assert alexa.last_modified == date(2026, 4, 20)


def test_scan_partial_frontmatter(skills_dir: Path):
    """Partial frontmatter: name from frontmatter, tags best-effort from body."""
    records = scan_skills(skills_dir)
    vcg = next(r for r in records if r.name == "vcg-deploy")
    assert vcg.description == ""
    # Tags extracted from #hashtags in body
    assert "vcg" in vcg.tags
    assert "deploy" in vcg.tags


def test_scan_no_frontmatter_uses_dirname(skills_dir: Path):
    """No frontmatter: name derived from directory name."""
    records = scan_skills(skills_dir)
    pc = next(r for r in records if r.name == "paperclip-manager")
    assert pc.name == "paperclip-manager"
    # Tags extracted from #hashtags
    assert "paperclip" in pc.tags
    assert "office" in pc.tags


def test_scan_path_is_absolute(skills_dir: Path):
    """Each SkillRecord.path is an absolute path to SKILL.md."""
    records = scan_skills(skills_dir)
    for r in records:
        assert Path(r.path).is_absolute()
        assert Path(r.path).name == "SKILL.md"


def test_scan_empty_dir(tmp_path: Path):
    """Empty skills directory returns empty list."""
    empty = tmp_path / "empty-skills"
    empty.mkdir()
    assert scan_skills(empty) == []


def test_scan_nested_skills(tmp_path: Path):
    """Skills can be nested (folder/subfolder/SKILL.md)."""
    nested = tmp_path / "skills" / "category" / "deep-skill"
    nested.mkdir(parents=True)
    (nested / "SKILL.md").write_text("---\nname: deep-skill\n---\nBody.\n")
    records = scan_skills(tmp_path / "skills")
    assert any(r.name == "deep-skill" for r in records)


# ---------------------------------------------------------------------------
# assign_tiers
# ---------------------------------------------------------------------------


from skill_attic.indexer import assign_tiers
from skill_attic.schemas import ScoreData


def _sd(name: str, score: float) -> ScoreData:
    """Helper: minimal ScoreData for tier testing."""
    return ScoreData(
        skill=name,
        score=score,
        recency_score=score,
        frequency_score=score,
        loads_30d=0,
        last_used=None,
    )


def test_assign_tiers_empty():
    """No skills → all tiers empty."""
    result = assign_tiers({})
    assert result.hot == []
    assert result.warm == []
    assert result.cold == []


def test_assign_tiers_hot_limit_10():
    """At most 10 skills in hot, all must score > 0.30."""
    scores = {f"skill-{i}": _sd(f"skill-{i}", 0.95 - i * 0.05) for i in range(20)}
    result = assign_tiers(scores)
    assert len(result.hot) <= 10
    for name in result.hot:
        assert scores[name].score > 0.30


def test_assign_tiers_warm_limit_30():
    """At most 30 skills in warm (next after hot), all must score > 0.05."""
    # 50 skills with evenly spaced scores [0.49, 0.48, ..., 0.00]
    scores = {f"skill-{i}": _sd(f"skill-{i}", round(0.49 - i * 0.01, 2)) for i in range(50)}
    result = assign_tiers(scores)
    assert len(result.warm) <= 30
    for name in result.warm:
        assert scores[name].score > 0.05


def test_assign_tiers_threshold_enforcement():
    """Skills below threshold fall to cold even if fewer than 10/30 exist."""
    scores = {
        "high": _sd("high", 0.50),    # hot
        "mid": _sd("mid", 0.20),       # warm (> 0.05, but not > 0.30 → warm)
        "low": _sd("low", 0.03),       # cold (< 0.05)
        "zero": _sd("zero", 0.0),      # cold
    }
    result = assign_tiers(scores)
    assert "high" in result.hot
    assert "mid" in result.warm
    assert "low" in result.cold
    assert "zero" in result.cold


def test_assign_tiers_all_cold():
    """All skills with score=0 → everything in cold."""
    scores = {f"s{i}": _sd(f"s{i}", 0.0) for i in range(5)}
    result = assign_tiers(scores)
    assert result.hot == []
    assert result.warm == []
    assert len(result.cold) == 5


def test_assign_tiers_all_skills_accounted_for():
    """Every skill ends up in exactly one tier."""
    scores = {f"skill-{i}": _sd(f"skill-{i}", i * 0.01) for i in range(60)}
    result = assign_tiers(scores)
    all_assigned = set(result.hot) | set(result.warm) | set(result.cold)
    assert all_assigned == set(scores.keys())
    # No duplicates
    total = len(result.hot) + len(result.warm) + len(result.cold)
    assert total == len(scores)


def test_assign_tiers_exactly_10_above_threshold():
    """Exactly 10 skills scoring > 0.30 → all 10 in hot."""
    scores = {f"skill-{i}": _sd(f"skill-{i}", 0.31 + i * 0.01) for i in range(10)}
    result = assign_tiers(scores)
    assert len(result.hot) == 10
    assert result.warm == []
    assert result.cold == []
