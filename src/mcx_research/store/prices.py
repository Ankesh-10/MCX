"""Storage for generic daily bars and corporate actions (Yahoo series now, others later).

series_daily holds open, high, low, close and volume per (series_key, trade_date). There is no
adjusted-close column: stocks keep Close plus their dividends and splits in corporate_actions
(D-05), and returns are built from those later. Both tables go through the fill-only upsert, so
re-storing a batch adds nothing, a changed value is revised once and logged in value_revisions,
and a blank never overwrites a stored value (D-08). One upsert call per batch commits all rows
or none, so a crashed run resumes without duplicates. Rows are never deleted.

Rows with a non-finite or non-positive close are the loader's job to drop; blanks that reach
here are passed to the upsert, which keeps whatever is already stored.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping

from mcx_research.store.upsert import UpsertReport, upsert_rows

BAR_KEYS = ("series_key", "trade_date")
BAR_VALUES = ("open", "high", "low", "close", "volume")
ACTION_KEYS = ("series_key", "action_date", "kind")
ACTION_VALUES = ("value",)


def store_bars(
    conn: sqlite3.Connection,
    rows: Iterable[Mapping[str, object]],
    *,
    run_id: int | str | None = None,
) -> UpsertReport:
    """Store daily bars; rows are dicts carrying series_key and trade_date."""
    return upsert_rows(
        conn,
        "series_daily",
        BAR_KEYS,
        BAR_VALUES,
        rows,
        run_id=None if run_id is None else str(run_id),
    )


def store_actions(
    conn: sqlite3.Connection,
    rows: Iterable[Mapping[str, object]],
    *,
    run_id: int | str | None = None,
) -> UpsertReport:
    """Store dividends and splits; rows are dicts carrying series_key, action_date, kind, value."""
    return upsert_rows(
        conn,
        "corporate_actions",
        ACTION_KEYS,
        ACTION_VALUES,
        rows,
        run_id=None if run_id is None else str(run_id),
    )


def read_series(
    conn: sqlite3.Connection, series_key: str, start: str | None = None, end: str | None = None
) -> list[dict]:
    """Daily bars for one series, oldest first."""
    sql = (
        "SELECT series_key, trade_date, open, high, low, close, volume "
        "FROM series_daily WHERE series_key = ?"
    )
    params: list[object] = [series_key]
    if start is not None:
        sql += " AND trade_date >= ?"
        params.append(start)
    if end is not None:
        sql += " AND trade_date <= ?"
        params.append(end)
    sql += " ORDER BY trade_date"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def read_actions(conn: sqlite3.Connection, series_key: str, kind: str | None = None) -> list[dict]:
    """Corporate actions for one series, oldest first, optionally one kind."""
    sql = "SELECT series_key, action_date, kind, value FROM corporate_actions WHERE series_key = ?"
    params: list[object] = [series_key]
    if kind is not None:
        sql += " AND kind = ?"
        params.append(kind)
    sql += " ORDER BY action_date, kind"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def nth_last_date(conn: sqlite3.Connection, series_key: str, n: int) -> str | None:
    """The n-th most recent trade date of a series (n=1 is the latest), or None if fewer rows."""
    if n < 1:
        raise ValueError("n must be 1 or more")
    row = conn.execute(
        "SELECT trade_date FROM series_daily WHERE series_key = ? "
        "ORDER BY trade_date DESC LIMIT 1 OFFSET ?",
        (series_key, n - 1),
    ).fetchone()
    return row[0] if row else None


def latest_trade_date(conn: sqlite3.Connection, series_key: str) -> str | None:
    """Newest stored trade date of a series, or None."""
    return nth_last_date(conn, series_key, 1)
