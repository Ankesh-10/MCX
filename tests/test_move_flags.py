"""Move flagger and breaks command line (offline, tmp_path databases only).

Research tool for personal use, not investment advice.
"""

import json
import logging
from pathlib import Path

import pandas as pd

from mcx_research.analysis.returns import native_returns
from mcx_research.db import connect
from mcx_research.loaders.mcx_spot import parse_archive
from mcx_research.pipeline.common import RunContext
from mcx_research.pipeline.flags import SOURCE, flag_large_moves, run_flags
from mcx_research.store import breaks_cli
from mcx_research.store import series as series_store
from mcx_research.store.prices import read_series, store_bars
from mcx_research.store.spot import read_spot_daily, store_sessions

FIXTURE = Path(__file__).parent / "fixtures" / "mcx_spot" / "pre2016_trimmed.json"
SPOT = "mcx_spot:ALUMINIUM"


def _load_spot(conn):
    rows, _ = parse_archive(json.loads(FIXTURE.read_text(encoding="utf-8")))
    store_sessions(conn, rows)


def _bars(key, closes, start="2024-01-01"):
    days = pd.bdate_range(start, periods=len(closes))
    rows = [
        {"series_key": key, "trade_date": d.strftime("%Y-%m-%d"), "open": c, "high": c, "low": c, "close": c, "volume": 1}
        for d, c in zip(days, closes)
    ]
    return rows


def _count_breaks(conn):
    return conn.execute("SELECT COUNT(*) FROM return_breaks").fetchone()[0]


def test_tracer_bad_print_flagged_and_nothing_blanked(tmp_db):
    _load_spot(tmp_db)
    assert _count_breaks(tmp_db) == 3
    hits = flag_large_moves(tmp_db, [SPOT])
    flagged = {h["flag_date"]: h["move_pct"] for h in hits}
    assert "2005-11-12" in flagged and flagged["2005-11-12"] > 150
    assert "2005-11-14" in flagged and flagged["2005-11-14"] < -50
    open_dates = {f["flag_date"] for f in series_store.list_flags(tmp_db, "open") if f["series_key"] == SPOT}
    assert {"2005-11-12", "2005-11-14"} <= open_dates
    assert _count_breaks(tmp_db) == 3  # D-07: flagging never writes a break
    assert flag_large_moves(tmp_db, [SPOT]) == []  # idempotent


def test_thresholds_per_kind(tmp_db):
    stock, index, fx = "yahoo:HINDALCO.NS", "yahoo:^NSEI", "yahoo:INR=X"
    store_bars(tmp_db, _bars(stock, [100, 125, 125 * 1.15]))
    store_bars(tmp_db, _bars(index, [100, 111]))
    store_bars(tmp_db, _bars(fx, [80, 83.2]))
    hits = flag_large_moves(tmp_db, [stock, index, fx])
    by_key = {(h["series_key"]) : h for h in hits}
    assert by_key[stock]["flag_date"] == "2024-01-02"  # +25% flagged, +15% not
    assert len([h for h in hits if h["series_key"] == stock]) == 1
    assert index in by_key  # 11% > 10
    assert fx in by_key  # 4% > 3


def test_active_break_not_flagged_and_dismissed_stays(tmp_db):
    key = "yahoo:VEDL.NS"
    store_bars(
        tmp_db,
        [
            {"series_key": key, "trade_date": "2026-04-29", "open": 1, "high": 1, "low": 1, "close": 773.6, "volume": 1},
            {"series_key": key, "trade_date": "2026-04-30", "open": 1, "high": 1, "low": 1, "close": 271.55, "volume": 1},
        ],
    )
    assert flag_large_moves(tmp_db, [key]) == []
    # a dismissed flag is never re-opened
    store_bars(tmp_db, _bars("yahoo:^CNXMETAL", [100, 150]))
    flag_large_moves(tmp_db, ["yahoo:^CNXMETAL"])
    series_store.dismiss_flag(tmp_db, "yahoo:^CNXMETAL", "2024-01-02")
    assert flag_large_moves(tmp_db, ["yahoo:^CNXMETAL"]) == []
    assert series_store.list_flags(tmp_db, "dismissed")[0]["flag_date"] == "2024-01-02"


def test_run_flags_step_result(tmp_db):
    ctx = RunContext(conn=tmp_db, run_id=1, session=None, guards={}, started_by="test", log=logging.getLogger("t"))
    [res] = run_flags(ctx)
    assert res.source == SOURCE == "move_flags"
    assert res.status == "ok" and res.rows_new == 0 and "0 new flag" in res.message
    store_bars(tmp_db, _bars("yahoo:^NSEI", [100, 130]))
    [res] = run_flags(ctx)
    assert res.status == "ok" and res.rows_new == 1 and "1 new flag" in res.message


# ---- command line -------------------------------------------------------


def _db_with_flags(tmp_path):
    path = tmp_path / "cli.db"
    conn = connect(path)
    try:
        _load_spot(conn)
        flag_large_moves(conn, [SPOT])
    finally:
        conn.close()
    return path


def test_cli_list_flags(tmp_path, capsys):
    path = _db_with_flags(tmp_path)
    assert breaks_cli.main(["--db", str(path), "list-flags"]) == 0
    out = capsys.readouterr().out
    assert "not investment advice" in out
    assert f"{SPOT} | 2005-11-12" in out
    empty = tmp_path / "empty.db"
    connect(empty).close()
    assert breaks_cli.main(["--db", str(empty), "list-flags"]) == 0
    assert "0 open flags" in capsys.readouterr().out


def test_cli_confirm_blanks_only_that_return(tmp_path, capsys):
    path = _db_with_flags(tmp_path)
    conn = connect(path)
    before_price = [r["price"] for r in read_spot_daily(conn)]
    conn.close()
    code = breaks_cli.main(["--db", str(path), "confirm", SPOT, "2005-11-12", "--reason", "bad print"])
    assert code == 0
    conn = connect(path)
    try:
        row = conn.execute(
            "SELECT origin, active, source, reason FROM return_breaks WHERE series_key = ? AND break_date = ?",
            (SPOT, "2005-11-12"),
        ).fetchone()
        assert row["origin"] == "confirmed_flag" and row["active"] == 1
        assert "Ankesh" in row["source"] and row["reason"] == "bad print"
        assert [f["status"] for f in series_store.list_flags(conn) if f["flag_date"] == "2005-11-12"] == ["confirmed_break"]
        spot = read_spot_daily(conn)
        assert [r["price"] for r in spot] == before_price  # prices unchanged
        obs = pd.Series([r["price"] for r in spot], index=pd.DatetimeIndex([r["trade_date"] for r in spot]))
        rets = native_returns(obs, None, frozenset(pd.Timestamp(d) for d in series_store.active_breaks(conn, SPOT)))
        assert pd.isna(rets.loc["2005-11-12"])
    finally:
        conn.close()


def test_cli_dismiss(tmp_path, capsys):
    path = _db_with_flags(tmp_path)
    assert breaks_cli.main(["--db", str(path), "dismiss", SPOT, "2005-11-12", "--note", "real"]) == 0
    capsys.readouterr()
    breaks_cli.main(["--db", str(path), "list-flags"])
    assert "2005-11-12" not in capsys.readouterr().out
    conn = connect(path)
    try:
        assert flag_large_moves(conn, [SPOT]) == []
        assert [f["status"] for f in series_store.list_flags(conn) if f["flag_date"] == "2005-11-12"] == ["dismissed"]
    finally:
        conn.close()


def test_cli_errors_write_nothing(tmp_path, capsys):
    path = _db_with_flags(tmp_path)
    conn = connect(path)
    before = _count_breaks(conn)
    conn.close()
    bad = [
        ["confirm", SPOT, "12-11-2005", "--reason", "x"],
        ["confirm", "nope:series", "2005-11-12", "--reason", "x"],
        ["confirm", SPOT, "2001-01-01", "--reason", "x"],
        ["dismiss", SPOT, "2001-01-01"],
    ]
    for argv in bad:
        assert breaks_cli.main(["--db", str(path), *argv]) == 1
        assert "error" in capsys.readouterr().err
    conn = connect(path)
    try:
        assert _count_breaks(conn) == before
    finally:
        conn.close()


def test_cli_list_and_deactivate_breaks(tmp_path, capsys):
    path = tmp_path / "b.db"
    connect(path).close()
    assert breaks_cli.main(["--db", str(path), "list-breaks"]) == 0
    out = capsys.readouterr().out
    assert "3 breaks" in out and "Thane" in out
    assert breaks_cli.main(["--db", str(path), "deactivate-break", SPOT, "2019-03-01"]) == 0
    conn = connect(path)
    try:
        assert conn.execute(
            "SELECT active FROM return_breaks WHERE series_key = ? AND break_date = '2019-03-01'", (SPOT,)
        ).fetchone()[0] == 0
        assert _count_breaks(conn) == 3
    finally:
        conn.close()
