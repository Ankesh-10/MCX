"""Status guards on flag and break changes (review WR-03, WR-04)."""

import pytest

from mcx_research.store.series import (
    active_breaks,
    confirm_flag,
    deactivate_break,
    dismiss_flag,
    list_flags,
    record_flag,
)

NSEI = "yahoo:^NSEI"
DAY = "2020-03-23"


def _status(conn):
    return [f["status"] for f in list_flags(conn) if f["flag_date"] == DAY]


def test_dismiss_confirmed_flag_raises_and_changes_nothing(tmp_db):
    record_flag(tmp_db, NSEI, DAY, -13.0, 10.0)
    confirm_flag(tmp_db, NSEI, DAY, "r", "s")
    with pytest.raises(ValueError, match="confirmed_break"):
        dismiss_flag(tmp_db, NSEI, DAY, note="x")
    assert _status(tmp_db) == ["confirmed_break"]
    assert active_breaks(tmp_db, NSEI) == {DAY}


def test_dismiss_twice_raises(tmp_db):
    record_flag(tmp_db, NSEI, DAY, -13.0, 10.0)
    dismiss_flag(tmp_db, NSEI, DAY)
    with pytest.raises(ValueError, match="dismissed"):
        dismiss_flag(tmp_db, NSEI, DAY)


def test_confirm_non_open_flag_raises(tmp_db):
    record_flag(tmp_db, NSEI, DAY, -13.0, 10.0)
    dismiss_flag(tmp_db, NSEI, DAY)
    with pytest.raises(ValueError, match="dismissed"):
        confirm_flag(tmp_db, NSEI, DAY, "r", "s")
    assert _status(tmp_db) == ["dismissed"]
    assert active_breaks(tmp_db, NSEI) == set()


def test_deactivate_missing_break_raises(tmp_db):
    with pytest.raises(ValueError, match="no active break"):
        deactivate_break(tmp_db, "yahoo:VEDL.NS", "2000-01-01")


def test_deactivate_already_inactive_break_raises(tmp_db):
    deactivate_break(tmp_db, "yahoo:VEDL.NS", "2026-04-30")
    with pytest.raises(ValueError, match="no active break"):
        deactivate_break(tmp_db, "yahoo:VEDL.NS", "2026-04-30")
