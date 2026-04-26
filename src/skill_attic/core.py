"""Core state management: paths, config, agent identity, usage log."""

from __future__ import annotations

import json
import os
import socket
import threading
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skill_attic.schemas import EventType

_log_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Config writing (tomllib is read-only; we hand-write TOML)
# ---------------------------------------------------------------------------


def write_config(
    agent: str | None = None,
    skills_dir: str | None = None,
    *,
    overwrite: bool = False,
) -> Path:
    """Write ``config.toml`` to the state dir.

    If the file already exists and *overwrite* is False, this is a no-op
    (idempotency guarantee for ``init``).  Returns the path to the config file.
    """
    state_dir = get_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    config_path = state_dir / "config.toml"

    if config_path.exists() and not overwrite:
        return config_path

    lines: list[str] = ["[skill_attic]\n"]
    if agent:
        lines.append(f'agent = "{agent}"\n')
    if skills_dir:
        lines.append(f'skills_dir = "{skills_dir}"\n')

    config_path.write_text("".join(lines), encoding="utf-8")
    return config_path


# ---------------------------------------------------------------------------
# Index I/O
# ---------------------------------------------------------------------------


def write_index(agent: str, data: dict[str, Any]) -> Path:
    """Serialise *data* as ``index.json`` in the agent state dir."""
    agent_dir = get_agent_dir(agent)
    path = agent_dir / "index.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.write("\n")
    return path


def read_index(agent: str) -> dict[str, Any] | None:
    """Return parsed ``index.json`` or ``None`` if absent."""
    path = get_agent_dir(agent) / "index.json"
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Scores I/O
# ---------------------------------------------------------------------------


def write_scores(agent: str, data: dict[str, Any]) -> Path:
    """Serialise *data* as ``scores.json`` in the agent state dir."""
    agent_dir = get_agent_dir(agent)
    path = agent_dir / "scores.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.write("\n")
    return path


def read_scores(agent: str) -> dict[str, Any] | None:
    """Return parsed ``scores.json`` or ``None`` if absent."""
    path = get_agent_dir(agent) / "scores.json"
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Archive helpers
# ---------------------------------------------------------------------------


def get_archive_dir(agent: str) -> Path:
    """Return (and create) the per-agent archive directory."""
    path = get_agent_dir(agent) / "archive"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_state_dir() -> Path:
    """Return the root state directory.

    Resolution order:
    1. ``SKILL_ATTIC_STATE_DIR`` env var
    2. ``~/.skill-attic/``
    """
    env = os.environ.get("SKILL_ATTIC_STATE_DIR")
    if env:
        return Path(env)
    return Path.home() / ".skill-attic"


def load_config() -> dict[str, Any]:
    """Load ``config.toml`` from state dir.  Returns ``{}`` when absent."""
    config_path = get_state_dir() / "config.toml"
    if not config_path.exists():
        return {}
    with config_path.open("rb") as fh:
        return tomllib.load(fh)


def get_agent_name(name: str | None = None) -> str:
    """Resolve agent identity.

    Priority:
    1. *name* argument (explicit flag)
    2. ``SKILL_ATTIC_AGENT`` env var
    3. ``agent`` field in ``config.toml``
    4. ``socket.gethostname()`` fallback
    """
    if name:
        return name

    env = os.environ.get("SKILL_ATTIC_AGENT")
    if env:
        return env

    cfg = load_config()
    from_config = cfg.get("skill_attic", {}).get("agent")
    if from_config:
        return from_config

    return socket.gethostname()


def get_agent_dir(agent: str) -> Path:
    """Return (and create) the per-agent state directory."""
    path = get_state_dir() / agent
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_event(
    agent: str,
    skill: str,
    event: EventType = "load",
    session: str | None = None,
    result: str = "ok",
) -> None:
    """Append one usage event to ``usage.jsonl``.

    Thread-safe: uses a module-level lock so concurrent callers don't
    interleave partial lines.
    """
    agent_dir = get_agent_dir(agent)
    log_path = agent_dir / "usage.jsonl"

    record: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "event": event,
        "skill": skill,
        "result": result,
    }
    if session is not None:
        record["session"] = session

    line = json.dumps(record, ensure_ascii=False) + "\n"

    with _log_lock:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()


def read_usage_log(agent: str) -> list[dict[str, Any]]:
    """Read all events from ``usage.jsonl``, skipping malformed lines."""
    log_path = get_agent_dir(agent) / "usage.jsonl"
    if not log_path.exists():
        return []

    events: list[dict[str, Any]] = []
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # skip malformed lines
    return events
