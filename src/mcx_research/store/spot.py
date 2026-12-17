"""Storage for MCX spot sessions and the one-value-a-day view over them.

Every raw session row the MCX spot archive returns is stored, keyed by (product, session_ms),
the epoch-millisecond instant of the session (D-01). The daily value is not stored: the view
v_mcx_spot_daily picks the latest session of each IST date and keeps its location, so the
daily rule can change later without re-fetching anything.

Sessions go through the fill-only upsert, so storing the same batch again inserts nothing and
writes no revisions. No per-fetch value (file name, fetch time) is a value column, because it
would be revised on every nightly refetch. Rows are never deleted (triggers in migration 008).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping

from mcx_research.store.upsert import UpsertReport, upsert_rows

SESSION_KEYS = ("product", "session_ms")
# first_fetched_at is a column default and is deliberately not listed.
SESSION_VALUES = (
    "ist_date",
    "ist_time",
    "location",
    "unit",
    "price",
    "change_raw",
    "change_sign",
    "formatted_date",
    "formatted_time",
)


def store_sessions(
    conn: sqlite3.Connection,
    rows: Iterable[Mapping[str, object]],
    *,
    run_id: int | str | None = None,
) -> UpsertReport:
    """Store raw spot session rows in one all-or-nothing batch."""
    return upsert_rows(
        conn,
        "mcx_spot_sessions",
        SESSION_KEYS,
        SESSION_VALUES,
        rows,
        run_id=None if run_id is None else str(run_id),
    )


def latest_spot_date(conn: sqlite3.Connection, product: str = "ALUMINIUM") -> str | None:
    """Newest IST date that has a stored session, or None."""
    row = conn.execute(
        "SELECT MAX(trade_date) FROM v_mcx_spot_daily WHERE product = ?", (product,)
    ).fetchone()
    return row[0] if row and row[0] is not None else None


def read_spot_daily(
    conn: sqlite3.Connection,
    product: str = "ALUMINIUM",
    start: str | None = None,
    end: str | None = None,
) -> list[dict]:
    """One row per IST date (the latest session), oldest first, location kept."""
    sql = (
        "SELECT product, trade_date, price, location, ist_time, session_ms "
        "FROM v_mcx_spot_daily WHERE product = ?"
    )
    params: list[object] = [product]
    if start is not None:
        sql += " AND trade_date >= ?"
        params.append(start)
    if end is not None:
        sql += " AND trade_date <= ?"
        params.append(end)
    sql += " ORDER BY trade_date"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def read_sessions(
    conn: sqlite3.Connection, product: str, start: str | None = None, end: str | None = None
) -> list[dict]:
    """Every raw session row between two IST dates (inclusive), oldest first."""
    sql = (
        "SELECT product, session_ms, ist_date, ist_time, location, unit, price, change_raw, "
        "change_sign, formatted_date, formatted_time FROM mcx_spot_sessions WHERE product = ?"
    )
    params: list[object] = [product]
    if start is not None:
        sql += " AND ist_date >= ?"
        params.append(start)
    if end is not None:
        sql += " AND ist_date <= ?"
        params.append(end)
    sql += " ORDER BY session_ms"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]
