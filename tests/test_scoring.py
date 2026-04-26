"""Tests for scoring.py: compute_scores with known fixtures and edge cases."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import pytest

from skill_attic.schemas import SkillRecord, ScoreData
from skill_attic.scoring import compute_scores, recency_score, frequency_score


TODAY = date(2026, 4, 25)


# ---------------------------------------------------------------------------
# Unit tests for sub-formulas
# ---------------------------------------------------------------------------


def test_recency_score_today():
    """Used today → recency_score ≈ 1.0."""
    score = recency_score(days_since=0)
    assert abs(score - 1.0) < 0.001


def test_recency_score_14_days():
    """14 days ago → recency_score ≈ 0.368 (e^-1)."""
    score = recency_score(days_since=14)
    assert abs(score - math.exp(-1)) < 0.001


def test_recency_score_very_old():
    """Very old usage → score approaches 0."""
    score = recency_score(days_since=200)
    assert score < 0.001


def test_frequency_score_zero_loads():
    """Zero loads → frequency_score = 0."""
    assert frequency_score(loads=0) == 0.0


def test_frequency_score_one_load():
    """1 load → frequency_score = log(2)/log(101)."""
    expected = math.log(2) / math.log(101)
    assert abs(frequency_score(loads=1) - expected) < 0.0001


def test_frequency_score_100_loads():
    """100 loads → frequency_score = 1.0 (cap)."""
    assert abs(frequency_score(loads=100) - 1.0) < 0.0001


def test_frequency_score_over_100_capped():
    """More than 100 loads → still capped at 1.0."""
    assert frequency_score(loads=500) <= 1.0


# ---------------------------------------------------------------------------
# compute_scores — known fixture scenarios
# ---------------------------------------------------------------------------


def _make_skill(name: str, created_days_ago: int = 30) -> SkillRecord:
    """Helper to create a SkillRecord with last_modified set."""
    last_modified = TODAY - timedelta(days=created_days_ago)
    return SkillRecord(name=name, path=f"/fake/{name}/SKILL.md", last_modified=last_modified)


def _make_events(skill: str, n: int, days_ago: int = 0) -> list[dict]:
    """Generate n load events for *skill* occurring *days_ago* days before TODAY."""
    ts_date = TODAY - timedelta(days=days_ago)
    ts = f"{ts_date.isoformat()}T12:00:00Z"
    return [{"ts": ts, "event": "load", "skill": skill, "result": "ok"} for _ in range(n)]


def test_compute_scores_returns_all_skills():
    """compute_scores returns an entry for every skill in the input list."""
    skills = [_make_skill("a"), _make_skill("b"), _make_skill("c")]
    events: list[dict] = []
    scores = compute_scores(events, skills, today=TODAY)
    assert set(scores.keys()) == {"a", "b", "c"}


def test_compute_scores_no_usage_zero_score_for_old_skill():
    """Skill with no usage and last_modified > 7 days ago → score = 0."""
    skills = [_make_skill("old-skill", created_days_ago=30)]
    scores = compute_scores([], skills, today=TODAY)
    assert scores["old-skill"].score == 0.0
    assert scores["old-skill"].cold_start is False


def test_compute_scores_cold_start_new_skill():
    """Brand-new skill (last_modified < 7 days) with zero loads → score = 0.15."""
    skills = [_make_skill("new-skill", created_days_ago=3)]
    scores = compute_scores([], skills, today=TODAY)
    sd = scores["new-skill"]
    assert sd.score == 0.15
    assert sd.cold_start is True


def test_compute_scores_cold_start_7_days_exactly():
    """Skill created exactly 7 days ago is still in cold-start window."""
    skills = [_make_skill("edge-skill", created_days_ago=7)]
    scores = compute_scores([], skills, today=TODAY)
    assert scores["edge-skill"].score == 0.15
    assert scores["edge-skill"].cold_start is True


def test_compute_scores_cold_start_8_days():
    """Skill created 8 days ago with zero loads falls out of cold-start."""
    skills = [_make_skill("aging-skill", created_days_ago=8)]
    scores = compute_scores([], skills, today=TODAY)
    assert scores["aging-skill"].score == 0.0
    assert scores["aging-skill"].cold_start is False


def test_compute_scores_recent_heavy_use():
    """Skill used heavily today → high score."""
    skills = [_make_skill("hot-skill")]
    events = _make_events("hot-skill", n=47, days_ago=0)
    scores = compute_scores(events, skills, today=TODAY)
    sd = scores["hot-skill"]
    assert sd.score > 0.7
    assert sd.loads_30d == 47
    assert sd.last_used == TODAY


def test_compute_scores_only_old_loads():
    """Skill only used 60 days ago → very low score (outside 30d window)."""
    skills = [_make_skill("stale-skill")]
    events = _make_events("stale-skill", n=50, days_ago=60)
    scores = compute_scores(events, skills, today=TODAY)
    sd = scores["stale-skill"]
    assert sd.loads_30d == 0  # 60 days ago is outside the 30d window
    assert sd.score < 0.01   # recency is near zero at 60 days


def test_compute_scores_score_bounded_0_1():
    """All scores are in [0.0, 1.0]."""
    skills = [_make_skill(f"skill-{i}", created_days_ago=i) for i in range(10)]
    events = []
    for i in range(10):
        events += _make_events(f"skill-{i}", n=i * 10, days_ago=i)
    scores = compute_scores(events, skills, today=TODAY)
    for sd in scores.values():
        assert 0.0 <= sd.score <= 1.0, f"{sd.skill}: {sd.score}"


def test_compute_scores_weights():
    """Default weights: recency=0.6, frequency=0.4. Score matches formula."""
    skills = [_make_skill("skill-x")]
    events = _make_events("skill-x", n=10, days_ago=7)
    scores = compute_scores(events, skills, today=TODAY)
    sd = scores["skill-x"]

    expected_r = recency_score(7)
    expected_f = frequency_score(10)
    expected = 0.6 * expected_r + 0.4 * expected_f
    assert abs(sd.score - expected) < 0.0001


def test_compute_scores_custom_weights():
    """Custom weights are applied correctly."""
    skills = [_make_skill("skill-w")]
    events = _make_events("skill-w", n=5, days_ago=3)
    scores = compute_scores(events, skills, today=TODAY, recency_weight=0.8, frequency_weight=0.2)
    sd = scores["skill-w"]
    expected_r = recency_score(3)
    expected_f = frequency_score(5)
    expected = 0.8 * expected_r + 0.2 * expected_f
    assert abs(sd.score - expected) < 0.0001


def test_compute_scores_ignores_non_load_events():
    """Only 'load' events count toward loads_30d."""
    skills = [_make_skill("mixed-skill")]
    events = (
        _make_events("mixed-skill", n=5, days_ago=0)  # loads
        + [{"ts": f"{TODAY.isoformat()}T12:00:00Z", "event": "inject", "skill": "mixed-skill", "result": "ok"}] * 10
        + [{"ts": f"{TODAY.isoformat()}T12:00:00Z", "event": "error", "skill": "mixed-skill", "result": "err"}] * 3
    )
    scores = compute_scores(events, skills, today=TODAY)
    assert scores["mixed-skill"].loads_30d == 5
