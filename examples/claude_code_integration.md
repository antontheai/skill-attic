# Claude Code Integration Guide

> Hook skill-attic into Claude Code's skill load events and enable tag-based
> skill discovery in the skills marketplace.

---

## Overview

Claude Code (this tool) manages skills in `~/.claude/skills/`. skill-attic
wraps the load telemetry and surfaces the most-used skills at context injection
time — meaning the top skills appear first in your system prompt.

```
~/.claude/skills/          ← Claude Code skills directory
~/.skill-attic/claude/     ← skill-attic state
```

---

## Quick Start

```bash
# 1. Install
pip install skill-attic

# 2. Initialize
skill-attic init --agent claude --skills-dir ~/.claude/skills/

# 3. Scan
skill-attic scan --agent claude --skills-dir ~/.claude/skills/

# 4. Initial rank + tier
skill-attic rank --agent claude && skill-attic tier --agent claude

# 5. Check health
skill-attic doctor --agent claude
```

---

## CLAUDE.md Snippet

Add to your `CLAUDE.md` or global instructions to tell Claude Code to log skill
usage automatically:

```markdown
## Skill Telemetry

When you load or use a skill, log it:

    skill-attic log <skill_name> --agent claude --event load

This keeps your skill rankings up to date. Run nightly:

    skill-attic scan && skill-attic rank && skill-attic tier
```

---

## Inject into Context

In your `.claude/settings.json` or equivalent config, add a context hook that
calls `skill-attic inject` before each session:

```json
{
  "contextHooks": [
    {
      "trigger": "session_start",
      "command": "skill-attic inject --agent claude --format prompt --max-tokens 1200",
      "injectAs": "system"
    }
  ]
}
```

This prepends the hot/warm skill context to every session automatically.

---

## Tag-Based Skill Discovery

The `search` command enables marketplace-style skill browsing:

```bash
# Find all devops skills
skill-attic search --tags devops --agent claude --include-cold

# Search by keyword
skill-attic search "azure deploy" --agent claude

# JSON output for programmatic use
skill-attic search "github" --agent claude --include-cold | head -20
```

From a Python skill loader:

```python
import subprocess, json

def find_skills_by_tag(tag: str, agent: str = "claude") -> list[dict]:
    """Find active skills matching a tag."""
    result = subprocess.run(
        ["skill-attic", "search", "--tags", tag, "--agent", agent,
         "--include-cold", "--format", "json"],  # if search gets JSON output
        capture_output=True, text=True, timeout=5, check=False,
    )
    # For now, parse the text output
    lines = result.stdout.splitlines()
    return [{"name": l.strip().split()[0]} for l in lines if l.strip().startswith("  ")]
```

---

## Skill Load Hook (Python)

```python
"""claude_skill_loader.py — wrap Claude Code skill loads with skill-attic."""
from __future__ import annotations

import subprocess


def load_skill(skill_name: str, session_id: str | None = None) -> str:
    """Load a skill and log the event to skill-attic."""
    # Log usage (non-blocking)
    try:
        cmd = ["skill-attic", "log", skill_name, "--agent", "claude"]
        if session_id:
            cmd += ["--session", session_id]
        subprocess.run(cmd, check=False, capture_output=True, timeout=2)
    except Exception:  # noqa: BLE001
        pass

    # Read and return the skill content
    import os
    from pathlib import Path
    skills_dir = Path(os.environ.get("CLAUDE_SKILLS_DIR", "~/.claude/skills")).expanduser()
    skill_path = skills_dir / skill_name / "SKILL.md"
    return skill_path.read_text(encoding="utf-8") if skill_path.exists() else ""
```

---

## Nightly Maintenance

Add to your shell profile or a launchd job:

```bash
# ~/.zprofile or similar — runs once per login
if command -v skill-attic &>/dev/null; then
    nohup bash -c "
        skill-attic scan --agent claude --skills-dir ~/.claude/skills/ &&
        skill-attic rank --agent claude &&
        skill-attic tier --agent claude
    " > /tmp/skill-attic-nightly.log 2>&1 &
fi
```

---

## Archive Old Skills

```bash
# See what's stale
skill-attic stats --agent claude --days 30

# Archive a specific skill
skill-attic archive old-unused-skill --agent claude --reason "never used in 6 months"

# Restore if needed
skill-attic restore old-unused-skill --agent claude
```
