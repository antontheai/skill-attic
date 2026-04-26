# Hermes Integration Guide

Wrap `skill_view()` and replace system prompt injection with `skill-attic inject`.

## Nightly cron

```bash
skill-attic rank --agent hermes && skill-attic tier --agent hermes
```

## System prompt

```bash
skill-attic inject --agent hermes --format prompt --max-tokens 1500
```
