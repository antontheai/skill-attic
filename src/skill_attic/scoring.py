"""Score computation for skill-attic.

Formula
-------
score = (recency_weight * recency_score) + (frequency_weight * frequency_score)

recency_score  = exp(-days_since_last_use / 14)        # 14-day half-life
frequency_score = log(loads_in_30d + 1) / log(101)    # capped at 100 → 1.0

Default weights: recency=0.6, frequency=0.4

Cold-start: new skills (last_modified ≤ 7 days ago, zero loads) → score = 0.15.
"""

from __future__ import annotations

import math
from datetime import UTC, date, timedelta
from typing import Any

from skill_attic.schemas import ScoreData, SkillRecord

_RECENCY_HALF_LIFE = 14      # days
_FREQUENCY_CAP = 100         # loads
_COLD_START_DAYS = 7         # days after creation skill is in cold-start
_COLD_START_SCORE = 0.15     # score during cold-start window


def recency_score(days_since: int | float) -> float:
    """Exponential decay: exp(-days_since / 14)."""
    return math.exp(-days_since / _RECENCY_HALF_LIFE)


def frequency_score(loads: int) -> float:
    """Log-scaled frequency: log(loads + 1) / log(101), capped at 1.0."""
    if loads <= 0:
        return 0.0
    return min(math.log(loads + 1) / math.log(_FREQUENCY_CAP + 1), 1.0)


def compute_scores(
    events: list[dict[str, Any]],
    skills: list[SkillRecord],
    today: date | None = None,
    recency_weight: float = 0.6,
    frequency_weight: float = 0.4,
) -> dict[str, ScoreData]:
    """Compute a :class:`ScoreData` for every skill.

    Parameters
    ----------
    events:
        All events from ``usage.jsonl``.
    skills:
        All :class:`SkillRecord` objects from the current index.
    today:
        Reference date (defaults to ``date.today()``).  Injected for testing.
    recency_weight / frequency_weight:
        Must sum to 1.0 (not enforced — caller's responsibility).
    """
    if today is None:
        from datetime import datetime

        today = datetime.now(UTC).date()

    window_start = today - timedelta(days=30)

    # --- Aggregate load events per skill ---
    last_used_map: dict[str, date] = {}
    loads_30d_map: dict[str, int] = {}

    for ev in events:
        if ev.get("event") != "load":
            continue
        skill_name = ev.get("skill", "")
        if not skill_name:
            continue

        ts_raw = ev.get("ts", "")
        try:
            ev_date = date.fromisoformat(ts_raw[:10])
        except (ValueError, TypeError):
            continue

        # Track last used
        if skill_name not in last_used_map or ev_date > last_used_map[skill_name]:
            last_used_map[skill_name] = ev_date

        # Count loads within 30-day window
        if ev_date >= window_start:
            loads_30d_map[skill_name] = loads_30d_map.get(skill_name, 0) + 1

    # --- Build ScoreData for each skill ---
    result: dict[str, ScoreData] = {}

    for skill in skills:
        name = skill.name
        last_used = last_used_map.get(name)
        loads_30d = loads_30d_map.get(name, 0)

        # Cold-start: brand-new skill with no loads
        cold_start = False
        if last_used is None and skill.last_modified is not None:
            days_since_created = (today - skill.last_modified).days
            if days_since_created <= _COLD_START_DAYS:
                cold_start = True

        if cold_start:
            score = _COLD_START_SCORE
            r_score = 0.0
            f_score = 0.0
        elif last_used is None:
            # Old skill, never used → 0
            score = 0.0
            r_score = 0.0
            f_score = 0.0
        else:
            days_since = (today - last_used).days
            r_score = recency_score(days_since)
            f_score = frequency_score(loads_30d)
            score = min(recency_weight * r_score + frequency_weight * f_score, 1.0)

        result[name] = ScoreData(
            skill=name,
            score=round(score, 6),
            recency_score=round(r_score, 6),
            frequency_score=round(f_score, 6),
            loads_30d=loads_30d,
            last_used=last_used,
            cold_start=cold_start,
        )

    return result
