"""Daily bar and corporate action store (offline, tmp_db only).

Research tool for personal use, not investment advice.
"""

import math

from mcx_research.store.prices import (
    latest_trade_date,
    nth_last_date,
    read_actions,
    read_series,
    store_actions,
    store_bars,
)

KEY = "yahoo:HINDALCO.NS"


def _bar(day, close=100.0, **extra):
    return {"series_key": KEY, "trade_date": day, "open": 99.0, "high": 101.0, "low": 98.0, "close": close, "volume": 10, **extra}


def _revisions(conn):
    return conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0]


def test_store_and_rerun(tmp_db):
    assert store_bars(tmp_db, [_bar("2024-01-01"), _bar("2024-01-02")]).inserted == 2
    before = _revisions(tmp_db)
    again = store_bars(tmp_db, [_bar("2024-01-01"), _bar("2024-01-02")])
    assert again.inserted == 0 and again.revised == 0
    assert _revisions(tmp_db) == before


def test_changed_close_revised_once(tmp_db):
    store_bars(tmp_db, [_bar("2024-01-01")])
    report = store_bars(tmp_db, [_bar("2024-01-01", close=105.0)])
    assert report.revised == 1
    assert read_series(tmp_db, KEY)[0]["close"] == 105.0
    row = tmp_db.execute("SELECT * FROM value_revisions WHERE table_name = 'series_daily'").fetchall()
    assert len(row) == 1 and row[0]["column_name"] == "close"
    assert store_bars(tmp_db, [_bar("2024-01-01", close=105.0)]).revised == 0
    assert _revisions(tmp_db) == 1


def test_blank_close_never_overwrites(tmp_db):
    store_bars(tmp_db, [_bar("2024-01-01")])
    before = _revisions(tmp_db)
    store_bars(tmp_db, [_bar("2024-01-01", close=None)])
    store_bars(tmp_db, [_bar("2024-01-01", close=math.nan)])
    assert read_series(tmp_db, KEY)[0]["close"] == 100.0
    assert _revisions(tmp_db) == before


def test_actions_same_date_two_kinds(tmp_db):
    rows = [
        {"series_key": KEY, "action_date": "2024-05-01", "kind": "dividend", "value": 3.0},
        {"series_key": KEY, "action_date": "2024-05-01", "kind": "split", "value": 2.0},
    ]
    assert store_actions(tmp_db, rows).inserted == 2
    assert len(read_actions(tmp_db, KEY)) == 2
    assert [r["value"] for r in read_actions(tmp_db, KEY, "split")] == [2.0]
    assert store_actions(tmp_db, rows).inserted == 0


def test_nth_last_date(tmp_db):
    days = [f"2024-01-{d:02d}" for d in range(1, 13)]
    store_bars(tmp_db, [_bar(d) for d in days])
    assert nth_last_date(tmp_db, KEY, 1) == "2024-01-12"
    assert nth_last_date(tmp_db, KEY, 10) == "2024-01-03"
    assert nth_last_date(tmp_db, KEY, 13) is None
    assert latest_trade_date(tmp_db, KEY) == "2024-01-12"
    assert latest_trade_date(tmp_db, "yahoo:^NSEI") is None


def test_read_series_range(tmp_db):
    store_bars(tmp_db, [_bar("2024-01-01"), _bar("2024-01-02"), _bar("2024-01-03")])
    assert [r["trade_date"] for r in read_series(tmp_db, KEY, "2024-01-02", "2024-01-02")] == ["2024-01-02"]
