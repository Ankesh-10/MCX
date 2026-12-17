"""Series metadata, breaks, flags and backfill ledger (offline, tmp_db only).

Research tool for personal use, not investment advice.
"""

import pytest

from mcx_research.store.series import (
    active_breaks,
    add_break,
    backfill_done,
    confirm_flag,
    deactivate_break,
    dismiss_flag,
    ensure_series,
    get_series,
    list_flags,
    list_series,
    record_chunk,
    record_flag,
)

NSEI = "yahoo:^NSEI"


def test_seeded_series_and_listing(tmp_db):
    assert get_series(tmp_db, "yahoo:VEDL.NS")["display_name"] == "Vedanta"
    assert get_series(tmp_db, "nope") is None
    assert len(list_series(tmp_db)) == 7
    assert len(list_series(tmp_db, source="mcx")) == 1


def test_ensure_series_defaults(tmp_db):
    assert ensure_series(tmp_db, "yahoo:HINDALCO.NS", "HINDALCO.NS", "yahoo")["display_name"] == "Hindalco"
    new = ensure_series(tmp_db, "yahoo:TATASTEEL.NS", "TATASTEEL.NS", "yahoo")
    assert (new["kind"], new["exchange_tz"], new["return_basis"], new["review_move_pct"]) == (
        "stock", "Asia/Kolkata", "close_plus_dividends", 20.0)
    idx = ensure_series(tmp_db, "yahoo:^NSEBANK", "^NSEBANK", "yahoo")
    assert (idx["kind"], idx["return_basis"], idx["review_move_pct"]) == ("index", "close", 10.0)
    fx = ensure_series(tmp_db, "yahoo:EUR=X", "EUR=X", "yahoo")
    assert (fx["kind"], fx["exchange_tz"], fx["review_move_pct"]) == ("fx", "Europe/London", 3.0)


def test_breaks_seed_and_deactivate(tmp_db):
    assert active_breaks(tmp_db, "yahoo:VEDL.NS") == {"2026-04-30"}
    deactivate_break(tmp_db, "yahoo:VEDL.NS", "2026-04-30")
    assert active_breaks(tmp_db, "yahoo:VEDL.NS") == set()
    row = tmp_db.execute("SELECT active FROM return_breaks WHERE series_key = 'yahoo:VEDL.NS'").fetchone()
    assert row["active"] == 0
    add_break(tmp_db, "yahoo:VEDL.NS", "2026-04-30", "again", "test", "confirmed_flag")
    assert active_breaks(tmp_db, "yahoo:VEDL.NS") == {"2026-04-30"}


def test_add_break_validates(tmp_db):
    with pytest.raises(ValueError):
        add_break(tmp_db, NSEI, "30/04/2026", "r", "s", "seed")
    with pytest.raises(ValueError):
        add_break(tmp_db, "unknown", "2026-04-30", "r", "s", "seed")
    with pytest.raises(ValueError):
        add_break(tmp_db, NSEI, "2026-04-30", "r", "s", "other")


def test_flag_lifecycle(tmp_db):
    assert record_flag(tmp_db, NSEI, "2020-03-23", -13.0, 10.0) is True
    assert record_flag(tmp_db, NSEI, "2020-03-23", -13.0, 10.0) is False
    assert [f["status"] for f in list_flags(tmp_db, "open")] == ["open"]
    confirm_flag(tmp_db, NSEI, "2020-03-23", "reason", "source")
    assert active_breaks(tmp_db, NSEI) == {"2020-03-23"}
    origin = tmp_db.execute("SELECT origin FROM return_breaks WHERE series_key = ?", (NSEI,)).fetchone()[0]
    assert origin == "confirmed_flag"
    assert list_flags(tmp_db)[0]["status"] == "confirmed_break"
    assert record_flag(tmp_db, NSEI, "2020-03-23", -13.0, 10.0) is False
    assert list_flags(tmp_db)[0]["status"] == "confirmed_break"


def test_dismissed_flag_stays_dismissed(tmp_db):
    record_flag(tmp_db, NSEI, "2020-03-24", 8.0, 5.0)
    dismiss_flag(tmp_db, NSEI, "2020-03-24", note="real move")
    assert record_flag(tmp_db, NSEI, "2020-03-24", 8.0, 5.0) is False
    flag = list_flags(tmp_db)[0]
    assert flag["status"] == "dismissed" and flag["note"] == "real move"
    assert active_breaks(tmp_db, NSEI) == set()


def test_confirm_missing_flag_raises(tmp_db):
    with pytest.raises(ValueError):
        confirm_flag(tmp_db, NSEI, "2020-03-25", "r", "s")
    assert active_breaks(tmp_db, NSEI) == set()
    with pytest.raises(ValueError):
        dismiss_flag(tmp_db, NSEI, "2020-03-25")


def test_backfill_ledger(tmp_db):
    key = "mcx_spot:ALUMINIUM"
    assert backfill_done(tmp_db, key, "2005-01-01") is False
    record_chunk(tmp_db, key, "2005-01-01", "2015-12-31", 9121, "raw/a.json.gz", 7)
    assert backfill_done(tmp_db, key, "2005-01-01") is True
    assert backfill_done(tmp_db, key, "2016-01-01") is False
    record_chunk(tmp_db, key, "2005-01-01", "2015-12-31", 1, None, None)
    assert tmp_db.execute("SELECT rows_stored FROM history_backfill").fetchone()[0] == 9121
