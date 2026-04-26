# Hermes Integration Guide

> Wrap Hermes's `skill_view()` tool to log usage, replace static skill injection
> with `skill-attic inject`, and add a nightly ranking cron job.

---

## Overview

Hermes (VCG COO agent) maintains a skills directory at `~/.hermes/skills/`.
`skill-attic` adds telemetry and tiering on top — Hermes still owns and reads
its skills; skill-attic just tracks what gets used and surfaces the best ones.

```
~/.hermes/skills/        ← Hermes owns this (read-only for skill-attic)
~/.skill-attic/hermes/   ← skill-attic state (index, scores, archive)
```

---

## Quick Start

```bash
# 1. Install
pip install skill-attic

# 2. Initialize for the hermes agent
skill-attic init --agent hermes --skills-dir ~/.hermes/skills/

# 3. First scan
skill-attic scan --agent hermes --skills-dir ~/.hermes/skills/

# 4. Rank + tier (uses fresh usage log — all skills start at default)
skill-attic rank --agent hermes
skill-attic tier --agent hermes

# 5. Inject into system prompt
skill-attic inject --agent hermes --format prompt --max-tokens 1500
```

---

## Drop-in Hook Script

Save as `~/.hermes/scripts/skill_attic_hook.py`.

This wraps Hermes's existing `skill_view()` function so every skill load is
automatically logged to skill-attic without changing Hermes's core code.

```python
#!/usr/bin/env python3
"""skill_attic_hook.py — wrap Hermes skill_view() with skill-attic telemetry.

Usage:
    from skill_attic_hook import patched_skill_view as skill_view
    # use skill_view() as normal; usage is logged automatically
"""
from __future__ import annotations

import os
import subprocess
from typing import Any


AGENT_NAME = os.environ.get("SKILL_ATTIC_AGENT", "hermes")


def patched_skill_view(skill_name: str, session_id: str | None = None, **kwargs: Any) -> Any:
    """Call the original skill_view and log the event to skill-attic."""
    # Import the real skill_view from Hermes
    from hermes.core import skill_view as _original_skill_view  # type: ignore[import]

    # Log to skill-attic (fire-and-forget; failure is non-fatal)
    try:
        cmd = ["skill-attic", "log", skill_name, "--agent", AGENT_NAME, "--event", "load"]
        if session_id:
            cmd += ["--session", session_id]
        subprocess.run(cmd, check=False, capture_output=True, timeout=2)
    except Exception:  # noqa: BLE001
        pass  # telemetry never blocks Hermes

    return _original_skill_view(skill_name, **kwargs)
```

---

## System Prompt Injection

Replace the static skill list in Hermes's system prompt with dynamic output
from `skill-attic inject`. Add this to your prompt-building function:

```python
import subprocess

def build_system_prompt(base_prompt: str) -> str:
    """Inject hot/warm skills context into the system prompt."""
    try:
        result = subprocess.run(
            ["skill-attic", "inject", "--agent", "hermes",
             "--format", "prompt", "--max-tokens", "1500"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            skills_context = result.stdout.strip()
            return f"{base_prompt}\n\n---\n{skills_context}\n---\n"
    except Exception:  # noqa: BLE001
        pass  # fall back to base prompt without skills

    return base_prompt
```

---

## Nightly Cron Job

Add to Hermes's nightly maintenance cron (or equivalent scheduler):

```bash
# ~/.hermes/cron/nightly.sh
#!/bin/bash
set -euo pipefail

AGENT="hermes"
SKILLS_DIR="$HOME/.hermes/skills"

echo "[skill-attic] Starting nightly ranking — $(date -u +%Y-%m-%dT%H:%M:%SZ)"

# Rescan for any new/removed skills
skill-attic scan --agent "$AGENT" --skills-dir "$SKILLS_DIR"

# Recompute scores from usage log
skill-attic rank --agent "$AGENT"

# Reassign tiers
skill-attic tier --agent "$AGENT"

# Print stats report
skill-attic stats --agent "$AGENT" --days 7

echo "[skill-attic] Done."
```

Register with launchd (macOS) or cron:

```bash
# crontab entry — runs at 2am daily
0 2 * * * /bin/bash ~/.hermes/cron/nightly.sh >> ~/.hermes/logs/skill-attic-nightly.log 2>&1
```

---

## Archive Stale Skills

After `skill-attic tier`, check `stale_candidates` and archive them:

```python
import json
import subprocess
from pathlib import Path

state_path = Path.home() / ".skill-attic" / "hermes" / "index.json"
index = json.loads(state_path.read_text())

for skill in index.get("stale_candidates", []):
    print(f"Archiving stale skill: {skill}")
    subprocess.run(
        ["skill-attic", "archive", skill, "--agent", "hermes",
         "--reason", "auto-archived: cold + >180 days old"],
        check=False,
    )
```

---

## Health Check

```bash
skill-attic doctor --agent hermes
```

Expected output:
```
✅ Config found: /Users/you/.skill-attic/config.toml
✅ Skills dir: /Users/you/.hermes/skills (285 SKILL.md found)
✅ Usage log: 12483 events, no malformed lines
✅ Index found: /Users/you/.skill-attic/hermes/index.json

✅ All checks passed
```
