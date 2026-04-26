"""Tests for core.log_event: appending, JSONL integrity, thread safety."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from skill_attic.core import log_event, read_usage_log


# ---------------------------------------------------------------------------
# Basic append
# ---------------------------------------------------------------------------


def test_log_event_creates_file(tmp_path, monkeypatch):
    """log_event creates usage.jsonl if it doesn't exist."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    log_event("test-agent", "my-skill")
    log_path = tmp_path / "test-agent" / "usage.jsonl"
    assert log_path.exists()


def test_log_event_single_record(tmp_path, monkeypatch):
    """Single event produces a valid JSONL line."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    log_event("agent1", "skill-a", event="load", session="s1", result="ok")

    events = read_usage_log("agent1")
    assert len(events) == 1
    e = events[0]
    assert e["skill"] == "skill-a"
    assert e["event"] == "load"
    assert e["session"] == "s1"
    assert e["result"] == "ok"
    assert "ts" in e


def test_log_event_multiple_appends(tmp_path, monkeypatch):
    """Multiple calls append multiple lines."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    for i in range(5):
        log_event("agent2", f"skill-{i}", event="load")

    events = read_usage_log("agent2")
    assert len(events) == 5
    names = [e["skill"] for e in events]
    assert names == [f"skill-{i}" for i in range(5)]


def test_log_event_no_session_omits_field(tmp_path, monkeypatch):
    """When session=None, 'session' key is not in the record."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    log_event("agent3", "skill-x", session=None)
    events = read_usage_log("agent3")
    assert "session" not in events[0]


def test_log_event_all_event_types(tmp_path, monkeypatch):
    """All valid event types are written without error."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    for ev in ("load", "inject", "error", "disable"):
        log_event("agent4", "skill-y", event=ev)  # type: ignore[arg-type]
    events = read_usage_log("agent4")
    assert [e["event"] for e in events] == ["load", "inject", "error", "disable"]


# ---------------------------------------------------------------------------
# JSONL integrity — each line is valid JSON
# ---------------------------------------------------------------------------


def test_jsonl_each_line_valid_json(tmp_path, monkeypatch):
    """usage.jsonl: every line is independently parseable JSON."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))
    for i in range(10):
        log_event("agent5", f"skill-{i}")

    log_path = tmp_path / "agent5" / "usage.jsonl"
    lines = log_path.read_text().splitlines()
    assert len(lines) == 10
    for line in lines:
        parsed = json.loads(line)  # raises if invalid
        assert "ts" in parsed
        assert "skill" in parsed


# ---------------------------------------------------------------------------
# Thread safety: 10 threads × 100 events each = 1000 events, no corruption
# ---------------------------------------------------------------------------


def test_concurrent_appends_no_corruption(tmp_path, monkeypatch):
    """10 threads × 100 events each — all 1000 events land intact."""
    monkeypatch.setenv("SKILL_ATTIC_STATE_DIR", str(tmp_path))

    errors: list[Exception] = []

    def worker(thread_id: int) -> None:
        try:
            for i in range(100):
                log_event("concurrent-agent", f"skill-t{thread_id}-e{i}", event="load")
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Thread errors: {errors}"

    events = read_usage_log("concurrent-agent")
    assert len(events) == 1000

    # Every line must be valid JSON (no interleaving)
    log_path = tmp_path / "concurrent-agent" / "usage.jsonl"
    for line in log_path.read_text().splitlines():
        json.loads(line)  # raises on corruption
