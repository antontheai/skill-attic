# Claude Code Integration Guide

Hook on skill load and use `skill-attic search` for tag-based discovery.

## On skill load

```bash
skill-attic log <skill_name> --event load --agent claude-code
```

## Search skills

```bash
skill-attic search "python" --tags deploy --agent claude-code
```
