"""The scheduled-run excuse in the session guard of tests/conftest.py (02-REVIEW IN-R1). Offline.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

from datetime import datetime

import pytest

import conftest

START = "2026-12-16 11:00:36,988 INFO mcx_research: === update start 2026-12-16 11:00:36 IST started_by={by} pid={pid} ===\n"
END = "2026-12-16 11:03:00,000 INFO mcx_research: === update end 2026-12-16 11:03:00 IST exit=0 duration=143.0s ===\n"
NOW = datetime(2026, 12, 16, 12, 30, 0)


def _log(tmp_path, monkeypatch, text: str):
    path = tmp_path / "update.log"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(conftest, "_LIVE_UPDATE_LOG", path)
    return path


def test_scheduler_start_and_manual_start_on_different_lines_do_not_match(tmp_path, monkeypatch):
    _log(
        tmp_path, monkeypatch,
        START.format(by="cli", pid=1) + "note: the old task said started_by=scheduler once\n",
    )
    assert not conftest._scheduled_run_since(0)


def test_scheduler_start_before_the_session_is_not_a_run_during_it(tmp_path, monkeypatch):
    _log(tmp_path, monkeypatch, START.format(by="scheduler", pid=1))
    # the line sits after the offset, but its time is hours before the session start
    assert not conftest._scheduled_run_since(0, since=NOW)
    assert conftest._scheduled_run_since(0, since=datetime(2026, 12, 16, 11, 0, 0))


def test_scheduler_start_after_the_session_start_matches(tmp_path, monkeypatch):
    _log(tmp_path, monkeypatch, START.format(by="scheduler", pid=1))
    assert conftest._scheduled_run_since(0, since=datetime(2026, 12, 16, 10, 59, 0))


def _active(path_offset_text, tmp_path, monkeypatch, alive=True, now=NOW):
    path = _log(tmp_path, monkeypatch, path_offset_text)
    return conftest._scheduled_run_active(path.stat().st_size, now, pid_alive=lambda pid: alive)


def test_unfinished_scheduled_run_with_a_live_process_is_active(tmp_path, monkeypatch):
    assert _active(START.format(by="scheduler", pid=77), tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "text, alive",
    [
        (START.format(by="scheduler", pid=77) + END, True),  # it ended
        (START.format(by="scheduler", pid=77), False),  # a stale line: the process is gone
        (START.format(by="cli", pid=77), True),  # a manual run is not the scheduler
        ("", True),
    ],
)
def test_finished_dead_manual_or_absent_runs_are_not_active(tmp_path, monkeypatch, text, alive):
    assert not _active(text, tmp_path, monkeypatch, alive=alive)


def test_an_old_unfinished_run_is_not_active(tmp_path, monkeypatch):
    assert not _active(
        START.format(by="scheduler", pid=77), tmp_path, monkeypatch, now=datetime(2026, 12, 16, 20, 0, 0)
    )


def test_only_the_last_start_before_the_offset_counts(tmp_path, monkeypatch):
    text = START.format(by="scheduler", pid=77) + START.format(by="cli", pid=78)
    assert not _active(text, tmp_path, monkeypatch)
