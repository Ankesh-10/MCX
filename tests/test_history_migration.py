"""Migration 008: history tables, view, guards and seeds (offline, tmp_db only).

Research tool for personal use, not investment advice.
"""

import sqlite3

import pytest

NEW_TABLES = [
    "series",
    "mcx_spot_sessions",
    "series_daily",
    "corporate_actions",
    "return_breaks",
    "move_flags",
    "history_backfill",
]


def test_tables_view_and_seeds(tmp_db):
    names = {r[0] for r in tmp_db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    for table in NEW_TABLES:
        assert table in names
    assert "v_mcx_spot_daily" in names
    assert tmp_db.execute("SELECT COUNT(*) FROM series").fetchone()[0] == 7
    assert tmp_db.execute("SELECT COUNT(*) FROM return_breaks").fetchone()[0] == 3
    seeded = {
        (r["series_key"], r["break_date"], r["origin"], r["active"])
        for r in tmp_db.execute("SELECT * FROM return_breaks")
    }
    assert seeded == {
        ("mcx_spot:ALUMINIUM", "2019-03-01", "seed", 1),
        ("mcx_spot:ALUMINIUM", "2021-03-01", "seed", 1),
        ("yahoo:VEDL.NS", "2026-04-30", "seed", 1),
    }
    for r in tmp_db.execute("SELECT reason, source FROM return_breaks"):
        assert r["reason"] and r["source"]


def test_no_adj_close_column(tmp_db):
    for table in ("series_daily", "corporate_actions", "mcx_spot_sessions"):
        cols = {r[1] for r in tmp_db.execute(f"PRAGMA table_info({table})")}
        assert "adj_close" not in cols


def test_spot_series_name_and_unit(tmp_db):
    row = tmp_db.execute("SELECT * FROM series WHERE series_key = 'mcx_spot:ALUMINIUM'").fetchone()
    assert row["display_name"] == "MCX aluminium spot (indicative)"
    assert row["unit"] == "Rs/kg"
    assert row["review_move_pct"] == 10


@pytest.mark.parametrize("table", NEW_TABLES)
def test_delete_is_blocked(tmp_db, table):
    if table == "mcx_spot_sessions":
        tmp_db.execute(
            "INSERT INTO mcx_spot_sessions (product, session_ms, ist_date, ist_time, location, unit, price) "
            "VALUES ('ALUMINIUM', 1, '2020-01-01', '10:00', 'MUMBAI', 'Rs/kg', 150)"
        )
    elif table == "history_backfill":
        tmp_db.execute(
            "INSERT INTO history_backfill (series_key, chunk_from, chunk_to, status, rows_stored) "
            "VALUES ('k', '2005-01-01', '2015-12-31', 'done', 1)"
        )
    elif table == "move_flags":
        tmp_db.execute(
            "INSERT INTO move_flags (series_key, flag_date, move_pct, threshold_pct) "
            "VALUES ('yahoo:^NSEI', '2020-03-23', -13.0, 10)"
        )
    elif table == "series_daily":
        tmp_db.execute("INSERT INTO series_daily (series_key, trade_date, close) VALUES ('yahoo:^NSEI', '2020-01-01', 1)")
    elif table == "corporate_actions":
        tmp_db.execute(
            "INSERT INTO corporate_actions (series_key, action_date, kind, value) "
            "VALUES ('yahoo:VEDL.NS', '2020-01-01', 'dividend', 1)"
        )
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute(f"DELETE FROM {table}")
    assert tmp_db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] >= 1


@pytest.mark.parametrize("column", ["series_key", "source", "symbol"])
def test_series_identity_fixed(tmp_db, column):
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute(f"UPDATE series SET {column} = 'changed' WHERE series_key = 'yahoo:^NSEI'")
    # other columns may still change
    tmp_db.execute("UPDATE series SET review_move_pct = 12 WHERE series_key = 'yahoo:^NSEI'")
