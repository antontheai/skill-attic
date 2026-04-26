"""Skill scanning and tier assignment."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import frontmatter

from skill_attic.schemas import ScoreData, SkillRecord, TierResult

# Regex to extract #hashtag style tags from markdown body
_HASHTAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_-]*)")


def _extract_body_tags(text: str) -> list[str]:
    """Pull #hashtag tokens out of markdown body text."""
    return list(dict.fromkeys(_HASHTAG_RE.findall(text)))  # deduplicated, order-preserving


def _parse_last_modified(raw: object) -> date | None:
    """Parse last_modified field — accepts date, datetime, or ISO string."""
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None
    return None


def scan_skills(skills_dir: Path) -> list[SkillRecord]:
    """Walk *skills_dir* recursively and return a :class:`SkillRecord` per SKILL.md found.

    Parsing rules:
    - Full frontmatter: use all declared fields.
    - Partial / no frontmatter: derive name from parent directory name;
      extract ``#hashtag`` style tags from the body as a best-effort fallback.
    """
    records: list[SkillRecord] = []

    for skill_file in sorted(skills_dir.rglob("SKILL.md")):
        post = frontmatter.load(str(skill_file))
        meta = post.metadata
        body = post.content

        # --- name ---
        name: str = meta.get("name") or skill_file.parent.name

        # --- description ---
        description: str = meta.get("description", "")

        # --- tags ---
        raw_tags = meta.get("tags", [])
        if isinstance(raw_tags, str):
            raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
        tags: list[str] = list(raw_tags)

        # Fall back to body hashtags when frontmatter has none
        if not tags:
            tags = _extract_body_tags(body)

        # --- status ---
        status: str = meta.get("status", "active")

        # --- last_modified ---
        last_modified = _parse_last_modified(meta.get("last_modified"))
        if last_modified is None:
            # Fall back to file mtime
            mtime = skill_file.stat().st_mtime
            from datetime import datetime
            last_modified = datetime.fromtimestamp(mtime).date()

        records.append(
            SkillRecord(
                name=name,
                path=str(skill_file.resolve()),
                description=description,
                tags=tags,
                status=status,
                last_modified=last_modified,
            )
        )

    return records


# ---------------------------------------------------------------------------
# Tier assignment — implemented in Task 1.6
# ---------------------------------------------------------------------------

def assign_tiers(scores: dict[str, ScoreData]) -> TierResult:
    """Assign hot / warm / cold tiers based on score.

    Rules (from spec):
    - hot:  top 10 by score AND score > 0.30
    - warm: next 30 by score AND score > 0.05
    - cold: everything else
    """
    ranked = sorted(scores.values(), key=lambda s: s.score, reverse=True)

    hot: list[str] = []
    warm: list[str] = []
    cold: list[str] = []

    for i, sd in enumerate(ranked):
        if i < 10 and sd.score > 0.30:
            hot.append(sd.skill)
        elif i < 40 and sd.score > 0.05:
            warm.append(sd.skill)
        else:
            cold.append(sd.skill)

    return TierResult(hot=hot, warm=warm, cold=cold)
