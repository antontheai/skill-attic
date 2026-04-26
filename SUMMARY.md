# Phase 1 Implementation Summary — skill-attic

**Date:** 2026-04-25  
**Status:** ✅ Phase 1 complete — 70 tests passing, ruff clean, 7 commits  

---

## Files Created

### Source (`src/skill_attic/`)

| File | Purpose |
|---|---|
| `__init__.py` | Package init, version string |
| `schemas.py` | Dataclasses: `SkillRecord`, `ScoreData`, `TierResult`, type aliases |
| `core.py` | State dir resolution, agent identity, config loading, `log_event`, `read_usage_log` |
| `scoring.py` | `recency_score`, `frequency_score`, `compute_scores` with cold-start logic |
| `indexer.py` | `scan_skills` (SKILL.md walker + frontmatter parser), `assign_tiers` |
| `cli.py` | Click CLI: 11 subcommands stubbed (`init scan log rank tier inject search archive restore stats doctor`) |

### Tests (`tests/`)

| File | Tests | What's covered |
|---|---|---|
| `test_core.py` | 11 | State dir, env overrides, agent priority chain, config parse, dir isolation |
| `test_usage_log.py` | 7 | Append, JSONL integrity, session omission, all event types, **10-thread × 100-event concurrency** |
| `test_indexer.py` | 14 | Full/partial/no frontmatter parsing, nested skills, all tier rules, thresholds, accounting |
| `test_scoring.py` | 18 | Sub-formula math, cold-start edge cases (7/8 day boundary), weights, score bounds [0,1], non-load event filtering |
| `test_cli.py` | 20 | Every subcommand exits 0, all expected flags present |

### Other

| File | Purpose |
|---|---|
| `pyproject.toml` | Build config, deps (`click`, `python-frontmatter`), pytest/ruff config |
| `LICENSE` | MIT |
| `README.md` | Tagline, quick-start, architecture diagram, scoring formula |
| `examples/hermes_integration.md` | Hermes cron + system prompt snippet |
| `examples/claude_code_integration.md` | Claude Code hook + search snippet |
| `.gitignore` | Standard Python ignores |

---

## Tests Passing

```
70 passed in 0.12s
```

Breakdown:
- `test_cli.py`: 20/20
- `test_core.py`: 11/11
- `test_indexer.py`: 14/14
- `test_scoring.py`: 18/18
- `test_usage_log.py`: 7/7

---

## Decisions Made

### 1. `tomllib` as stdlib (not dependency)
Python 3.11+ ships `tomllib` in stdlib. No `tomli` dep needed. Kept `pyproject.toml` clean.

### 2. Thread safety via module-level lock
`core.py` uses a single `threading.Lock()` for `log_event`. This is correct for in-process concurrency (multiple threads in one Python process). For multi-process safety, a file lock (e.g., `fcntl`) would be needed — noted as a gap below.

### 3. Hashtag extraction for tag fallback
Skills with no frontmatter tags get `#word` tokens extracted from the markdown body via regex `(?<!\w)#([A-Za-z][A-Za-z0-9_-]*)`. This is a best-effort heuristic — pragmatic for the expected corpus.

### 4. Cold-start boundary: `days <= 7` (inclusive)
The spec says "first 7 days". Interpreted as `(today - last_modified).days <= 7` — i.e., 0 through 7 inclusive. Day 8 falls out of the window.

### 5. Tier boundary: skill can be in warm even if `i < 10` when score ≤ 0.30
The hot threshold is enforced per-skill. If the 5th-ranked skill scores exactly 0.25, it goes to warm, not hot. This matches spec: "top 10 by score, **score > 0.30**".

### 6. `_AGENT_OPTION` as shared decorator
Common `--agent` option defined once and reused across all subcommands to avoid copy-paste drift.

---

## Gaps / Uncertainties

| Item | Note |
|---|---|
| **Multi-process file safety** | `log_event` uses a threading lock, not a POSIX file lock. Concurrent *processes* (e.g., two CLI calls at once) could still interleave writes on some OS/FS combinations. Phase 2 should add `fcntl.flock` or a lock file. |
| **Score for `last_modified = None`** | If a skill has no frontmatter and file mtime fails (unlikely), `last_modified` falls back to mtime. If both fail, cold-start can't be computed — skill gets `score = 0.0`. Acceptable for Phase 1. |
| **`tomllib` import path** | Using `import tomllib` (stdlib). If someone pins Python 3.10 despite `requires-python = ">=3.11"`, this will break. Intentional — spec says 3.11+. |
| **Phase 2 stubs** | All 11 CLI commands print `"not implemented yet"`. Phase 2 wires them to real logic. |
| **No `conftest.py`** | Shared fixtures (synthetic skills dir, synthetic usage log) are defined per-test-file. Phase 4 should extract to `conftest.py`. |

---

## Commit Log

```
573a4ee feat: task 1.7 — CLI scaffold with all 11 subcommands stubbed (cli.py)
4ea032d feat: task 1.6 — tier assignment hot/warm/cold with threshold enforcement (indexer.py)
6d882dc feat: task 1.5 — scoring algorithm with cold-start and custom weights (scoring.py)
161a286 feat: task 1.4 — usage log append with thread safety (log_event, read_usage_log)
92dd685 feat: task 1.3 — skill scanning with frontmatter + hashtag fallback (indexer.py)
223a8f1 feat: task 1.2 — state paths, config loading, agent identity (core.py)
1b5be3b feat: task 1.1 — project scaffold (pyproject.toml, structure, LICENSE, README)
```

---

## Total Time

~45 minutes (estimated from session context — 2026-04-25).

---

**Phase 2 not started.** Awaiting go-ahead from Hermes.
