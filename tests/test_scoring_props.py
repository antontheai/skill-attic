"""Property-based tests for the scoring algorithm.

Uses hypothesis to verify invariants that must hold for all valid inputs.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from skill_attic.scoring import (
    _COLD_START_DAYS,
    _COLD_START_SCORE,
    _FREQUENCY_CAP,
    _RECENCY_HALF_LIFE,
    compute_scores,
    frequency_score,
    recency_score,
)

# ---------------------------------------------------------------------------
# Strategy helpers
# ---------------------------------------------------------------------------

# Valid ISO date strings for usage events (last 365 days)
_TODAY = date(2026, 4, 25)
_dates = st.dates(
    min_value=_TODAY - timedelta(days=365),
    max_value=_TODAY,
)
_non_neg_days = st.floats(min_value=0.0, max_value=1000.0, allow_nan=False)
_load_counts = st.integers(min_value=0, max_value=200)


# ---------------------------------------------------------------------------
# Property 1: recency_score is in (0, 1]
# ---------------------------------------------------------------------------


@given(_non_neg_days)
def test_recency_score_in_0_1(days: float) -> None:
    """recency_score is always in (0, 1] for non-negative days_since."""
    rs = recency_score(days)
    assert 0.0 < rs <= 1.0


@given(_non_neg_days)
def test_recency_score_monotone_decreasing(days: float) -> None:
    """recency_score decreases as days_since increases."""
    rs_now = recency_score(days)
    rs_later = recency_score(days + 1.0)
    assert rs_later <= rs_now


def test_recency_score_at_zero_is_one() -> None:
    """recency_score at days=0 must equal exactly 1.0."""
    assert recency_score(0) == pytest.approx(1.0)


def test_recency_score_half_life() -> None:
    """At exactly half_life days, score should be ≈ 1/e."""
    assert recency_score(_RECENCY_HALF_LIFE) == pytest.approx(math.exp(-1), abs=1e-9)


# ---------------------------------------------------------------------------
# Property 2: frequency_score is in [0, 1]
# ---------------------------------------------------------------------------


@given(_load_counts)
def test_frequency_score_in_0_1(loads: int) -> None:
    fs = frequency_score(loads)
    assert 0.0 <= fs <= 1.0


def test_frequency_score_zero_loads_is_zero() -> None:
    assert frequency_score(0) == 0.0


def test_frequency_score_cap_is_1() -> None:
    """frequency_score should max out at 1.0."""
    assert frequency_score(_FREQUENCY_CAP) == pytest.approx(1.0)
    assert frequency_score(_FREQUENCY_CAP * 10) == pytest.approx(1.0)


@given(st.integers(min_value=0, max_value=500))
def test_frequency_score_monotone(loads: int) -> None:
    """frequency_score never decreases as loads increase."""
    assert frequency_score(loads) <= frequency_score(loads + 1)


# ---------------------------------------------------------------------------
# Property 3: compute_scores — all scores in [0, 1]
# ---------------------------------------------------------------------------


@given(
    st.lists(
        st.fixed_dictionaries(
            {
                "ts": st.dates(
                    min_value=_TODAY - timedelta(days=60),
                    max_value=_TODAY,
                ).map(lambda d: f"{d.isoformat()}T12:00:00Z"),
                "event": st.sampled_from(["load", "inject", "error"]),
                "skill": st.sampled_from(["skill-a", "skill-b", "skill-c"]),
                "result": st.just("ok"),
            }
        ),
        min_size=0,
        max_size=200,
    ),
)
@settings(suppress_health_check=[HealthCheck.too_slow])
def test_compute_scores_all_in_0_1(events: list[dict]) -> None:
    """All computed scores are in [0, 1] regardless of event distribution."""
    from skill_attic.schemas import SkillRecord

    skills = [
        SkillRecord(
            name="skill-a",
            path="",
            last_modified=_TODAY - timedelta(days=30),
        ),
        SkillRecord(
            name="skill-b",
            path="",
            last_modified=_TODAY - timedelta(days=3),  # cold-start candidate
        ),
        SkillRecord(
            name="skill-c",
            path="",
            last_modified=_TODAY - timedelta(days=200),  # old, never used
        ),
    ]
    scores = compute_scores(events, skills, today=_TODAY)

    for name, sd in scores.items():
        assert 0.0 <= sd.score <= 1.0, (
            f"Score out of range for {name}: {sd.score}"
        )


# ---------------------------------------------------------------------------
# Property 4: recency dominates for recently-used skills
# ---------------------------------------------------------------------------


def test_recency_dominates_for_recent_use() -> None:
    """A skill used today scores higher than one used 30 days ago,
    even if the older one had more total loads."""
    from skill_attic.schemas import SkillRecord

    skills = [
        SkillRecord(name="recent-skill", path="", last_modified=_TODAY - timedelta(days=60)),
        SkillRecord(name="old-skill", path="", last_modified=_TODAY - timedelta(days=60)),
    ]

    _ts_today = f"{_TODAY.isoformat()}T12:00:00Z"
    events = (
        # recent-skill: 1 load today
        [{"ts": _ts_today, "event": "load", "skill": "recent-skill", "result": "ok"}]
        +
        # old-skill: 20 loads 28 days ago
        [
            {
                "ts": f"{(_TODAY - timedelta(days=28)).isoformat()}T12:00:00Z",
                "event": "load",
                "skill": "old-skill",
                "result": "ok",
            }
            for _ in range(20)
        ]
    )

    scores = compute_scores(events, skills, today=_TODAY)
    # With default weights (recency=0.6, frequency=0.4), recent usage should win
    assert scores["recent-skill"].score > scores["old-skill"].score


# ---------------------------------------------------------------------------
# Property 5: frequency dominates for skills with same recency
# ---------------------------------------------------------------------------


def test_frequency_dominates_for_same_recency() -> None:
    """Two skills last used the same day: the one with more loads scores higher."""
    from skill_attic.schemas import SkillRecord

    last_used_day = _TODAY - timedelta(days=5)
    skills = [
        SkillRecord(name="high-freq", path="", last_modified=_TODAY - timedelta(days=60)),
        SkillRecord(name="low-freq", path="", last_modified=_TODAY - timedelta(days=60)),
    ]

    events = (
        [
            {
                "ts": f"{last_used_day.isoformat()}T12:00:00Z",
                "event": "load",
                "skill": "high-freq",
                "result": "ok",
            }
            for _ in range(50)
        ]
        + [
            {
                "ts": f"{last_used_day.isoformat()}T12:00:00Z",
                "event": "load",
                "skill": "low-freq",
                "result": "ok",
            }
        ]
    )

    scores = compute_scores(events, skills, today=_TODAY)
    assert scores["high-freq"].score > scores["low-freq"].score


# ---------------------------------------------------------------------------
# Property 6: cold-start score is exactly 0.15 for new skills
# ---------------------------------------------------------------------------


def test_cold_start_score_is_015() -> None:
    """Brand-new skill (≤ 7 days, zero loads) gets exactly cold-start score."""
    from skill_attic.schemas import SkillRecord

    skills = [
        SkillRecord(
            name="brand-new",
            path="",
            last_modified=_TODAY - timedelta(days=_COLD_START_DAYS - 1),
        )
    ]
    scores = compute_scores([], skills, today=_TODAY)
    assert scores["brand-new"].score == pytest.approx(_COLD_START_SCORE)
    assert scores["brand-new"].cold_start is True


# ---------------------------------------------------------------------------
# Property 7: custom weights sum constraint
# ---------------------------------------------------------------------------


@given(
    recency_w=st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
)
def test_custom_weights_scores_in_0_1(recency_w: float) -> None:
    """Even with custom weights (not summing to 1), score stays bounded when
    weights are individually in [0, 1]."""
    frequency_w = 1.0 - recency_w
    from skill_attic.schemas import SkillRecord

    skills = [SkillRecord(name="x", path="", last_modified=_TODAY - timedelta(days=60))]
    ts = f"{_TODAY.isoformat()}T12:00:00Z"
    events = [{"ts": ts, "event": "load", "skill": "x", "result": "ok"}]

    scores = compute_scores(
        events, skills, today=_TODAY,
        recency_weight=recency_w,
        frequency_weight=frequency_w,
    )
    assert 0.0 <= scores["x"].score <= 1.0
