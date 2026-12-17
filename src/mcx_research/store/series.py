"""Series metadata, the known return-break list, the review-flag list and the backfill ledger.

A break (return_breaks) is the one place a return is blanked (D-06). A flag (move_flags) is
only a review list entry and never blanks anything; it becomes a break when Ankesh confirms it
(D-07). A mistaken break is switched off with deactivate_break, never removed, and a dismissed
or confirmed flag is never reopened by a later scan. Nothing here deletes a row.

The backfill ledger (history_backfill) records finished chunks. It is written after the data
commit, so a crash loses only the ledger row and the next run repeats the chunk harmlessly.

Dates are validated as ISO text and series keys by lookup before any write; every value is a
bound parameter.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import re
import sqlite3

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ORIGINS = ("seed", "confirmed_flag")


def _check_date(value: str) -> str:
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise ValueError(f"not an ISO date (YYYY-MM-DD): {value!r}")
    return value


def _require_series(conn: sqlite3.Connection, series_key: str) -> None:
    if get_series(conn, series_key) is None:
        raise ValueError(f"unknown series {series_key!r}")


def get_series(conn: sqlite3.Connection, series_key: str) -> dict | None:
    row = conn.execute("SELECT * FROM series WHERE series_key = ?", (series_key,)).fetchone()
    return dict(row) if row else None


def list_series(conn: sqlite3.Connection, source: str | None = None) -> list[dict]:
    sql = "SELECT * FROM series"
    params: tuple[str, ...] = ()
    if source is not None:
        sql += " WHERE source = ?"
        params = (source,)
    sql += " ORDER BY series_key"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _defaults_for(symbol: str) -> tuple[str, str, str, float]:
    """(kind, exchange_tz, return_basis, review_move_pct) from the shape of a Yahoo symbol."""
    if symbol.startswith("^"):
        return "index", "Asia/Kolkata", "close", 10.0
    if symbol.endswith("=X"):
        return "fx", "Europe/London", "close", 3.0
    if symbol.endswith(".NS"):
        return "stock", "Asia/Kolkata", "close_plus_dividends", 20.0
    return "stock", "Asia/Kolkata", "close_plus_dividends", 20.0


def ensure_series(conn: sqlite3.Connection, series_key: str, symbol: str, source: str) -> dict:
    """Return the series row, inserting a default one first when it is missing."""
    kind, tz, basis, pct = _defaults_for(symbol)
    unit = {"index": "index points", "fx": "rate", "stock": "Rs/share"}[kind]
    conn.execute(
        "INSERT INTO series (series_key, display_name, unit, kind, source, symbol, exchange_tz, "
        "return_basis, review_move_pct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(series_key) DO NOTHING",
        (series_key, symbol, unit, kind, source, symbol, tz, basis, pct),
    )
    found = get_series(conn, series_key)
    assert found is not None
    return found


def active_breaks(conn: sqlite3.Connection, series_key: str) -> set[str]:
    rows = conn.execute(
        "SELECT break_date FROM return_breaks WHERE series_key = ? AND active = 1", (series_key,)
    ).fetchall()
    return {r[0] for r in rows}


def _add_break_in_tx(
    conn: sqlite3.Connection, series_key: str, break_date: str, reason: str, source: str, origin: str
) -> None:
    conn.execute(
        "INSERT INTO return_breaks (series_key, break_date, reason, source, origin) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(series_key, break_date) DO NOTHING",
        (series_key, break_date, reason, source, origin),
    )
    conn.execute(
        "UPDATE return_breaks SET active = 1 WHERE series_key = ? AND break_date = ? AND active = 0",
        (series_key, break_date),
    )


def add_break(
    conn: sqlite3.Connection,
    series_key: str,
    break_date: str,
    reason: str,
    source: str,
    origin: str,
) -> None:
    """Add a break; an existing row is kept, and switched back on if it was off."""
    _check_date(break_date)
    if origin not in _ORIGINS:
        raise ValueError(f"origin must be one of {_ORIGINS}")
    _require_series(conn, series_key)
    conn.execute("BEGIN IMMEDIATE")
    try:
        _add_break_in_tx(conn, series_key, break_date, reason, source, origin)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def deactivate_break(conn: sqlite3.Connection, series_key: str, break_date: str) -> None:
    """Switch a break off. The row stays. Raises ValueError when no active break matches."""
    _check_date(break_date)
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE return_breaks SET active = 0 WHERE series_key = ? AND break_date = ? AND active = 1",
            (series_key, break_date),
        )
        if cur.rowcount != 1:
            raise ValueError(f"no active break for {series_key} on {break_date}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def record_flag(
    conn: sqlite3.Connection, series_key: str, flag_date: str, move_pct: float, threshold_pct: float
) -> bool:
    """Insert an open flag once. Returns False when a flag for that date already exists.

    Insert-only, so a dismissed or confirmed flag is never reset by a later scan (D-07).
    """
    _check_date(flag_date)
    _require_series(conn, series_key)
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "INSERT INTO move_flags (series_key, flag_date, move_pct, threshold_pct) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(series_key, flag_date) DO NOTHING",
            (series_key, flag_date, float(move_pct), float(threshold_pct)),
        )
        added = cur.rowcount == 1
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return added


def list_flags(conn: sqlite3.Connection, status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM move_flags"
    params: tuple[str, ...] = ()
    if status is not None:
        sql += " WHERE status = ?"
        params = (status,)
    sql += " ORDER BY series_key, flag_date"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def confirm_flag(
    conn: sqlite3.Connection, series_key: str, flag_date: str, reason: str, source: str
) -> None:
    """Turn a flag into a break (origin confirmed_flag) in one transaction."""
    _check_date(flag_date)
    conn.execute("BEGIN IMMEDIATE")
    try:
        found = conn.execute(
            "SELECT status FROM move_flags WHERE series_key = ? AND flag_date = ?", (series_key, flag_date)
        ).fetchone()
        if found is None:
            raise ValueError(f"no flag for {series_key} on {flag_date}")
        if found[0] != "open":
            raise ValueError(f"flag for {series_key} on {flag_date} is already {found[0]}, not open")
        _add_break_in_tx(conn, series_key, flag_date, reason, source, "confirmed_flag")
        conn.execute(
            "UPDATE move_flags SET status = 'confirmed_break' WHERE series_key = ? AND flag_date = ?",
            (series_key, flag_date),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def dismiss_flag(
    conn: sqlite3.Connection, series_key: str, flag_date: str, note: str | None = None
) -> None:
    """Mark an open flag as reviewed and not a break. The row stays and is never reopened.

    Raises ValueError when there is no such flag or it is not open (a confirmed flag has an
    active break; switch that off with deactivate_break instead).
    """
    _check_date(flag_date)
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE move_flags SET status = 'dismissed', note = COALESCE(?, note) "
            "WHERE series_key = ? AND flag_date = ? AND status = 'open'",
            (note, series_key, flag_date),
        )
        if cur.rowcount != 1:
            row = conn.execute(
                "SELECT status FROM move_flags WHERE series_key = ? AND flag_date = ?",
                (series_key, flag_date),
            ).fetchone()
            if row is None:
                raise ValueError(f"no flag for {series_key} on {flag_date}")
            hint = "; use deactivate-break" if row[0] == "confirmed_break" else ""
            raise ValueError(f"flag for {series_key} on {flag_date} is already {row[0]}, not open{hint}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def backfill_done(conn: sqlite3.Connection, series_key: str, chunk_from: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM history_backfill WHERE series_key = ? AND chunk_from = ? AND status = 'done'",
        (series_key, chunk_from),
    ).fetchone()
    return row is not None


def record_chunk(
    conn: sqlite3.Connection,
    series_key: str,
    chunk_from: str,
    chunk_to: str,
    rows_stored: int,
    raw_file: str | None,
    run_id: int | str | None,
) -> None:
    """Record a finished chunk, after its data is committed. An existing row is kept."""
    _check_date(chunk_from)
    _check_date(chunk_to)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "INSERT INTO history_backfill "
            "(series_key, chunk_from, chunk_to, status, rows_stored, raw_file, run_id) "
            "VALUES (?, ?, ?, 'done', ?, ?, ?) ON CONFLICT(series_key, chunk_from) DO NOTHING",
            (series_key, chunk_from, chunk_to, int(rows_stored), raw_file, None if run_id is None else str(run_id)),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
