"""History report: content and read-only behaviour (offline, tmp databases only).

Research tool for personal use, not investment advice.
"""

import sqlite3

from mcx_research import FRAMING_LINE
from mcx_research.store import history_report
from mcx_research.store.prices import store_actions, store_bars
from mcx_research.store.runs import finish_run, log_fetch, start_run
from mcx_research.store.series import record_flag
from mcx_research.store.spot import store_sessions

BASE = 1583810400000  # 2020-03-10 09:00 IST


def _session(ms, price, location, ist_date):
    return {
        "product": "ALUMINIUM", "session_ms": ms, "ist_date": ist_date, "ist_time": "17:30",
        "location": location, "unit": "Rs/kg", "price": price, "change_raw": 0.5,
        "change_sign": "+", "formatted_date": None, "formatted_time": "17:30",
    }


def _bar(key, day, close):
    return {"series_key": key, "trade_date": day, "open": close, "high": close, "low": close,
            "close": close, "volume": 1}


def _populate(conn):
    store_sessions(conn, [
        _session(BASE, 140.0, "MUMBAI", "2020-03-10"),
        _session(BASE + 3600_000, 141.0, "MUMBAI", "2020-03-10"),
        _session(BASE + 86_400_000, 142.0, "THANE", "2020-03-11"),
    ])
    key = "yahoo:HINDALCO.NS"
    store_bars(conn, [_bar(key, "2020-03-10", 100.0), _bar(key, "2020-03-11", 101.0)])
    store_actions(conn, [{"series_key": key, "action_date": "2020-03-10", "kind": "dividend", "value": 1.5}])
    record_flag(conn, "mcx_spot:ALUMINIUM", "2020-03-11", 12.5, 10.0)
    run = start_run(conn, "cli")
    log_fetch(conn, run, source="yahoo", label="HINDALCO.NS", status="ok", rows_new=2, rows_changed=0)
    finish_run(conn, run, "ok")


def _db_path(conn):
    return conn.execute("PRAGMA database_list").fetchone()[2]


def _counts(conn):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}


def test_summary_numbers(tmp_db):
    _populate(tmp_db)
    data = history_report.summary(tmp_db)
    by_key = {s["series_key"]: s for s in data["series"]}
    assert len(by_key) == 7
    spot = by_key["mcx_spot:ALUMINIUM"]
    assert (spot["rows"], spot["sessions"], spot["locations"]) == (2, 3, 2)
    assert (spot["first_date"], spot["last_date"]) == ("2020-03-10", "2020-03-11")
    hind = by_key["yahoo:HINDALCO.NS"]
    assert hind["rows"] == 2 and hind["actions"] == {"dividend": 1}
    assert by_key["yahoo:^NSEI"]["rows"] == 0
    assert data["active_breaks"] == 3
    assert len(data["open_flags"]) == 1
    assert data["fetches"][0]["source"] == "yahoo"


def test_main_prints_report_and_writes_nothing(tmp_db, capsys):
    _populate(tmp_db)
    before = _counts(tmp_db)
    assert history_report.main(["--db", _db_path(tmp_db)]) == 0
    out = capsys.readouterr().out
    assert FRAMING_LINE in out
    assert "MCX aluminium spot (indicative)" in out
    assert "MUMBAI, THANE" in out
    assert "Open review flags: 1" in out
    assert _counts(tmp_db) == before


def test_connection_is_read_only(tmp_db):
    conn = history_report.open_readonly(_db_path(tmp_db))
    try:
        try:
            conn.execute("INSERT INTO series_daily (series_key, trade_date) VALUES ('yahoo:^NSEI', '2020-01-01')")
        except sqlite3.OperationalError as exc:
            assert "readonly" in str(exc)
        else:
            raise AssertionError("write was allowed")
    finally:
        conn.close()


def test_missing_database_is_not_created(tmp_path, capsys):
    target = tmp_path / "absent.db"
    assert history_report.main(["--db", str(target)]) == 1
    assert not target.exists()
    assert "not found" in capsys.readouterr().err


def test_unmigrated_database_gives_a_clear_message(tmp_path, capsys):
    target = tmp_path / "old.db"
    raw = sqlite3.connect(target)
    raw.execute("CREATE TABLE unrelated (x INTEGER)")
    raw.commit()
    raw.close()
    assert history_report.main(["--db", str(target)]) == 1
    assert "no history tables" in capsys.readouterr().err
