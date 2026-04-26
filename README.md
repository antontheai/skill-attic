# skill-attic 📦🧹

> **The garbage collector your agent skills always needed.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

skill-attic adds **telemetry, scoring, tiering, and archive** to agent skill systems — the things every AI framework forgot.

It does **one thing**: keep a small set of high-value skills warm in the agent's working context, and gracefully archive the rest without losing them.

---

## Why this exists

Every agent framework today (Hermes, Claude Code, Cursor, LangGraph) treats skills as static config. You add them, they accumulate, none decay. After 10 weeks of real use you have 285+ skills, ~5 actually load-bearing, and a 3,000-line system prompt eating tokens.

**skill-attic fills the gap.**

---

## Quick Start (60 seconds)

```bash
pip install skill-attic

# Initialize for your agent
skill-attic init --agent myagent --skills-dir ~/.my-agent/skills/

# Build the index
skill-attic scan

# Rank + tier (uses usage log; first run all skills start at default score)
skill-attic rank && skill-attic tier

# Emit prompt-ready context
skill-attic inject --max-tokens 1500

# Check health
skill-attic doctor
```

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│  skill-attic CLI                                │
│   ├─ init     (first-time setup)                │
│   ├─ scan     (build index from skills dir)     │
│   ├─ log      (record usage event)              │
│   ├─ rank     (compute scores → scores.json)    │
│   ├─ tier     (assign hot/warm/cold)            │
│   ├─ inject   (emit prompt-ready context)       │
│   ├─ search   (tag/text query)                  │
│   ├─ archive  (move stale to attic)             │
│   ├─ restore  (pull from attic)                 │
│   ├─ stats    (usage report)                    │
│   └─ doctor   (health check)                    │
└─────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────┐
│  State (per-agent, never shared)                │
│    ~/.skill-attic/                              │
│      ├─ config.toml                             │
│      └─ <agent>/                               │
│          ├─ index.json    (current index)       │
│          ├─ usage.jsonl   (append-only events)  │
│          ├─ scores.json   (computed scores)     │
│          └─ archive/      (cold skills moved)   │
└─────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────┐
│  Skills directory (read-only by skill-attic)    │
│    ~/.hermes/skills/  or  ~/.claude/skills/     │
│      └─ */SKILL.md  (optional YAML frontmatter) │
└─────────────────────────────────────────────────┘
```

**Multi-tenant**: each agent gets its own `~/.skill-attic/<agent_name>/` directory.
`hermes` cannot see `claude`'s index even on the same host.

---

## Scoring Algorithm

```
score = (0.6 × recency_score) + (0.4 × frequency_score)

recency_score   = exp(-days_since_last_use / 14)       # 14-day half-life
frequency_score = log(loads_in_30d + 1) / log(101)    # capped at 100 loads = 1.0

Tier assignment:
  hot  → top 10 by score AND score > 0.30
  warm → next 30 by score AND score > 0.05
  cold → everything else
```

**Cold-start**: new skills (≤7 days old, zero loads) get `score = 0.15` automatically,
placing them in warm tier for discovery.

---

## Skill Frontmatter (optional)

skill-attic works with any skill directory. Frontmatter adds richer metadata:

```yaml
---
name: alexa-control
description: Control Amazon Echo/Alexa via the Alexa Skills API.
tags: [smart-home, voice, alexa]
status: active
last_modified: 2026-04-25
---
```

Without frontmatter, skill-attic derives the name from the directory name and
extracts `#hashtag` style tags from the body.

---

## CLI Reference

```
skill-attic init [--agent NAME] [--skills-dir PATH]
    First-time setup. Creates state dir and config.toml.

skill-attic scan [--skills-dir PATH] [--agent NAME]
    Walk skills directory, write index.json.

skill-attic log <skill_name> [--event load|inject|error] [--session ID]
    Record a usage event. Thread-safe, append-only.

skill-attic rank [--agent NAME]
    Recompute scores → scores.json.

skill-attic tier [--agent NAME]
    Assign hot/warm/cold tiers → updates index.json.

skill-attic inject [--format prompt|json] [--max-tokens N] [--agent NAME]
    Emit context: hot skills full, warm one-line, by-tag map.
    Default: --max-tokens 1500, --format prompt.

skill-attic search [QUERY] [--tags TAG,...] [--include-cold] [--agent NAME]
    Find skills. Default excludes cold/archived.

skill-attic archive <skill_name> [--reason TEXT]
    Move to archive. Never auto-loaded; still searchable.

skill-attic restore <skill_name>
    Pull from archive. Score resets (cold-start for 7 days).

skill-attic stats [--days N] [--agent NAME]
    Usage report: top skills, by-tag, stale candidates.

skill-attic doctor [--agent NAME]
    Config + skills dir + usage log health check.
```

---

## Integration Patterns

### Hermes / Nous-style agents

```bash
# Wrap skill_view() to log usage automatically
# See examples/hermes_integration.md for the full hook script

# Nightly cron
skill-attic scan && skill-attic rank && skill-attic tier
```

### Claude Code

```bash
# Log each skill load
skill-attic log <skill_name> --agent claude

# Inject at session start
skill-attic inject --agent claude --max-tokens 1200
```

### MCP Server (any MCP-compatible agent)

```bash
# Run the MCP server (exposes search, inject, log as tools)
python -m skill_attic.mcp_server --agent myagent
```

Three MCP tools are exposed:
- `skill_attic_search` — find skills by keyword/tag
- `skill_attic_inject` — get current hot/warm context
- `skill_attic_log` — record a skill usage event

See `examples/` for full integration guides.

---

## Why Not Mem0 / Letta / YourMemory?

Those tools do **memory tiering for chat history** — summarising and compressing
conversation context over time.

skill-attic does something different: **skill metadata hygiene**. It tracks
which *capabilities* your agent uses, not what it *said*. The problems are
orthogonal and the tools are complementary.

| Problem | Tool |
|---------|------|
| "My conversation history is getting too long" | Mem0, Letta |
| "My skill list is 285 skills and 5 are load-bearing" | **skill-attic** |
| "I need semantic search over past conversations" | vector DB + RAG |
| "I need to know which skills to surface in context" | **skill-attic** |

skill-attic is also intentionally small (no vector DB, no cloud sync, no
multi-agent coordination) and works with whatever skill system you already have.

---

## Development

```bash
git clone https://github.com/vossconsulting/skill-attic
cd skill-attic
uv venv && uv pip install -e ".[dev,mcp]"
pytest
ruff check src/ tests/
```

### Running tests

```bash
pytest                    # all tests
pytest --cov=skill_attic  # with coverage
pytest -k "test_scoring"  # specific tests
```

### Project structure

```
src/skill_attic/
  cli.py        — Click CLI (all subcommands)
  core.py       — state paths, config, agent identity, I/O helpers
  scoring.py    — recency/frequency scoring algorithm
  indexer.py    — skill scanning + tier assignment
  schemas.py    — dataclasses (SkillRecord, ScoreData, TierResult)
  mcp_server.py — MCP server (optional, requires mcp extra)

tests/
  conftest.py            — shared fixtures (10 synthetic skills + 1000 events)
  test_cli.py            — CLI registration + state-error behaviour
  test_cli_phase2.py     — full CLI integration tests
  test_core.py           — state management unit tests
  test_indexer.py        — scan + tier unit tests
  test_scoring.py        — scoring algorithm unit tests
  test_usage_log.py      — usage log concurrency tests
  test_mcp_server.py     — MCP tool function tests
  test_scoring_props.py  — property-based tests (hypothesis)

examples/
  hermes_integration.md     — Hermes/Nous integration guide
  skill_attic_hook.py       — drop-in Hermes hook script
  claude_code_integration.md — Claude Code integration guide
```

---

## Contributing

1. Fork, create a branch
2. Write tests first (TDD)
3. `pytest` must pass, `ruff check` must be clean
4. Submit PR with proof (test output in description)

---

## License

MIT — see [LICENSE](LICENSE).

---

*Developed for the [VCG](https://vossconsulting.com) agent fleet.
Designed by Hermes (VCG COO). The LLM Council review (2026-04-25) cut 70% of
the original scope — the result is sharper for it.*
