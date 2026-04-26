"""Data types for skill-attic."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal


TierName = Literal["hot", "warm", "cold"]
EventType = Literal["load", "inject", "error", "disable"]


@dataclass
class SkillRecord:
    """Metadata for a single skill parsed from SKILL.md."""

    name: str
    path: str  # absolute path to SKILL.md
    description: str = ""
    tags: list[str] = field(default_factory=list)
    status: str = "active"
    last_modified: date | None = None


@dataclass
class ScoreData:
    """Computed score for a skill."""

    skill: str
    score: float
    recency_score: float
    frequency_score: float
    loads_30d: int
    last_used: date | None
    cold_start: bool = False  # True if within 7-day cold-start window


@dataclass
class TierResult:
    """Result of tier assignment."""

    hot: list[str]
    warm: list[str]
    cold: list[str]
