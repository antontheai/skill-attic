"""Shared pytest fixtures for skill-attic test suite.

Phase 4 (Task 4.1): synthetic skills directory + usage log used across all tests.
"""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# 10 synthetic skill definitions
# ---------------------------------------------------------------------------

SYNTHETIC_SKILLS: list[dict] = [
    {
        "name": "alexa-control",
        "description": "Control Amazon Echo/Alexa via the Alexa Skills API.",
        "tags": ["smart-home", "voice", "alexa"],
        "status": "active",
        "age_days": 60,  # days since last_modified
    },
    {
        "name": "x-content-extraction",
        "description": "Extract and summarize content from X/Twitter posts.",
        "tags": ["web", "scraping", "social"],
        "status": "active",
        "age_days": 45,
    },
    {
        "name": "vcg-website-deploy",
        "description": "Deploy VCG website to Azure Static Web Apps.",
        "tags": ["vcg", "deploy", "azure"],
        "status": "active",
        "age_days": 30,
    },
    {
        "name": "github-pr-review",
        "description": "Automated PR review and comment generation.",
        "tags": ["github", "devops", "code-review"],
        "status": "active",
        "age_days": 20,
    },
    {
        "name": "invoice-generator",
        "description": "Generate PDF invoices for VCG clients.",
        "tags": ["vcg", "billing", "pdf"],
        "status": "active",
        "age_days": 90,
    },
    {
        "name": "sonos-control",
        "description": "Control Sonos speakers via the Sonos HTTP API.",
        "tags": ["smart-home", "audio", "sonos"],
        "status": "active",
        "age_days": 120,
    },
    {
        "name": "email-digest",
        "description": "Generate daily email digest from multiple sources.",
        "tags": ["email", "automation", "digest"],
        "status": "active",
        "age_days": 15,
    },
    {
        "name": "paperclip-manager",
        "description": "Legacy tool for managing paperclip inventory.",
        "tags": ["legacy", "inventory"],
        "status": "active",
        "age_days": 400,  # very old
    },
    {
        "name": "new-skill-fresh",
        "description": "Brand new skill added recently.",
        "tags": ["new", "experimental"],
        "status": "active",
        "age_days": 3,  # cold-start candidate
    },
    {
        "name": "data-export",
        "description": "Export agent data to CSV/JSON formats.",
        "tags": ["data", "export", "utility"],
        "status": "active",
        "age_days": 200,  # stale candidate
    },
]

# Usage weights: higher = more frequently used in synthetic log
_USAGE_WEIGHTS = {
    "alexa-control": 40,
    "x-content-extraction": 35,
    "vcg-website-deploy": 15,
    "github-pr-review": 20,
    "invoice-generator": 8,
    "sonos-control": 5,
    "email-digest": 12,
    "paperclip-manager": 0,  # never used — stays cold (score=0.0, age=400d → stale)
    "new-skill-fresh": 0,   # never used (cold-start test, age=3d → score=0.15)
    "data-export": 0,       # never used — stays cold (score=0.0, age=200d → stale)
}


@pytest.fixture()
def skills_dir(tmp_path: Path) -> Path:
    """Create a synthetic skills directory with 10 SKILL.md files."""
    sd = tmp_path / "skills"
    sd.mkdir()

    today = datetime.now(UTC).date()

    for skill in SYNTHETIC_SKILLS:
        skill_subdir = sd / skill["name"]
        skill_subdir.mkdir()

        last_mod = today - timedelta(days=skill["age_days"])
        tags_yaml = ", ".join(skill["tags"])

        frontmatter = (
            f"---\n"
            f"name: {skill['name']}\n"
            f"description: {skill['description']}\n"
            f"tags: [{tags_yaml}]\n"
            f"status: {skill['status']}\n"
            f"last_modified: {last_mod.isoformat()}\n"
            f"---\n\n"
            f"# {skill['name']}\n\n"
            f"{skill['description']}\n"
        )
        (skill_subdir / "SKILL.md").write_text(frontmatter, encoding="utf-8")

    return sd


@pytest.fixture()
def state_dir(tmp_path: Path) -> Path:
    """Isolated state directory."""
    sd = tmp_path / "state"
    sd.mkdir()
    return sd


@pytest.fixture()
def agent_env(state_dir: Path) -> dict[str, str]:
    """Environment variables for agent isolation in CLI tests."""
    return {
        "SKILL_ATTIC_STATE_DIR": str(state_dir),
        "SKILL_ATTIC_AGENT": "test-agent",
    }


@pytest.fixture()
def synthetic_usage_log(state_dir: Path) -> list[dict]:
    """Generate ~1000 synthetic usage events over the last 30 days.

    Returns the event list AND writes it to state_dir/test-agent/usage.jsonl.
    """
    rng = random.Random(42)  # deterministic

    agent_dir = state_dir / "test-agent"
    agent_dir.mkdir(parents=True, exist_ok=True)

    # Only pick from skills with non-zero weight
    all_names = [s["name"] for s in SYNTHETIC_SKILLS]
    skill_names = [n for n in all_names if _USAGE_WEIGHTS[n] > 0]
    weights = [_USAGE_WEIGHTS[n] for n in skill_names]

    now = datetime.now(UTC)
    events: list[dict] = []

    for _ in range(1000):
        skill = rng.choices(skill_names, weights=weights, k=1)[0]

        days_ago = rng.uniform(0, 30)
        ts = now - timedelta(days=days_ago)
        event_type = rng.choices(
            ["load", "inject", "error"],
            weights=[80, 15, 5],
            k=1,
        )[0]

        events.append(
            {
                "ts": ts.isoformat(timespec="seconds").replace("+00:00", "Z"),
                "event": event_type,
                "skill": skill,
                "result": "ok" if event_type != "error" else "fail",
                "session": f"sess-{rng.randint(1, 50):03d}",
            }
        )

    log_path = agent_dir / "usage.jsonl"
    with log_path.open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(json.dumps(ev) + "\n")

    return events
