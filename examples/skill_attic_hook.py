#!/usr/bin/env python3
"""skill_attic_hook.py — drop-in hook for Hermes skill_view() telemetry.

Copy this file to ~/.hermes/scripts/skill_attic_hook.py and import it in your
Hermes configuration to automatically log skill usage to skill-attic.

Usage
-----
    # In Hermes config / skill loader:
    from skill_attic_hook import patched_skill_view as skill_view

    result = skill_view("alexa-control", session_id="sess-123")
"""
from __future__ import annotations

import os
import subprocess
from typing import Any

AGENT_NAME: str = os.environ.get("SKILL_ATTIC_AGENT", "hermes")
_TIMEOUT: int = 2  # seconds — telemetry must never block the main flow


def log_skill_usage(
    skill_name: str,
    event: str = "load",
    session_id: str | None = None,
) -> None:
    """Fire-and-forget skill usage log to skill-attic.

    Silently swallows all errors — telemetry is advisory, never blocking.
    """
    try:
        cmd = [
            "skill-attic", "log", skill_name,
            "--agent", AGENT_NAME,
            "--event", event,
        ]
        if session_id:
            cmd += ["--session", session_id]
        subprocess.run(cmd, check=False, capture_output=True, timeout=_TIMEOUT)
    except Exception:  # noqa: BLE001
        pass


def patched_skill_view(
    skill_name: str,
    session_id: str | None = None,
    **kwargs: Any,
) -> Any:
    """Wrap Hermes skill_view() with skill-attic telemetry.

    Parameters
    ----------
    skill_name:
        Name of the skill to load (matches name in SKILL.md frontmatter).
    session_id:
        Optional session identifier for grouping related events.
    **kwargs:
        Passed through to the underlying ``skill_view`` unchanged.
    """
    # Import the real Hermes skill_view lazily to avoid hard dependency
    try:
        from hermes.core import skill_view as _real_skill_view  # type: ignore[import]
    except ImportError as exc:
        raise ImportError(
            "Hermes skill_view not found. Make sure hermes is installed and on PYTHONPATH."
        ) from exc

    # Log load event (non-blocking)
    log_skill_usage(skill_name, event="load", session_id=session_id)

    try:
        result = _real_skill_view(skill_name, **kwargs)
        return result
    except Exception:
        log_skill_usage(skill_name, event="error", session_id=session_id)
        raise


def get_inject_context(max_tokens: int = 1500, fmt: str = "prompt") -> str:
    """Return skill-attic inject output for system prompt injection.

    Parameters
    ----------
    max_tokens:
        Token budget for the output block.
    fmt:
        ``"prompt"`` (human-readable) or ``"json"`` (structured).

    Returns
    -------
    str
        The formatted skill context, or empty string on failure.
    """
    try:
        result = subprocess.run(
            [
                "skill-attic", "inject",
                "--agent", AGENT_NAME,
                "--format", fmt,
                "--max-tokens", str(max_tokens),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout
    except Exception:  # noqa: BLE001
        pass
    return ""
