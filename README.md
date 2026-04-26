# 📦🧹 skill-attic

> **The garbage collector your agent skills always needed.**

`skill-attic` is the missing memory hygiene layer for AI agent fleets. It adds **telemetry, scoring, tiering, and archive** to skill systems — the things every agent framework forgot.

## Why

Every agent framework today treats skills as static config. You add them, they accumulate, none decay. After 10 weeks of real use you have 285+ skills, ~5 actually load-bearing, and a 3,000-line system prompt eating tokens.

`skill-attic` fixes that.

## Quick start

```bash
pip install skill-attic

skill-attic init --agent hermes --skills-dir ~/.hermes/skills/
skill-attic scan
skill-attic rank
skill-attic tier
skill-attic inject
```

## Architecture

```
┌─────────────────────────────────────────────────┐
│ skill-attic CLI                                 │
│   ├─ scan      (build index)                    │
│   ├─ log       (record usage event)             │
│   ├─ rank      (compute scores)                 │
│   ├─ tier      (assign hot/warm/cold)           │
│   ├─ inject    (emit prompt-ready context)      │
│   ├─ search    (tag/text query)                 │
│   ├─ archive   (move stale to attic)            │
│   ├─ restore   (pull from attic)                │
│   └─ stats     (usage report)                   │
└─────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────┐
│ State (per-agent, never shared)                 │
│   ~/.skill-attic/<agent>/                       │
│     ├─ index.json    (current index)            │
│     ├─ usage.jsonl   (append-only events)       │
│     ├─ scores.json   (computed scores)          │
│     └─ archive/      (cold skills moved out)    │
└─────────────────────────────────────────────────┘
```

## Scoring

```
score = (0.6 × recency_score) + (0.4 × frequency_score)

recency_score  = exp(-days_since_last_use / 14)
frequency_score = log(loads_in_30d + 1) / log(101)
```

Cold-start: new skills get `score = 0.15` for their first 7 days.

## License

MIT — © 2026 Voss Consulting Group
