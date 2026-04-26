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
