"""Stored series, lined up on the MCX calendar and as one returns table.

This is the one analysis module that reads the database, and it only does so through the store
readers (no query text lives here). Every later page asks for "these series, aligned" or "these
series, as returns" through the functions below, so the calendar, the carry limit and the return
definition are the same everywhere (analysis.calendar and analysis.returns).

Spot is read only through the one-value-a-day spot view reader. The futures near-month series is
a different quantity and is never read or merged here.

The calendar is the MCX spot dates plus the stored bhavcopy days, never weekday arithmetic.
Observations dated before ``start`` are left out, so a stale value from before the window can
never land on its first day; the cost is that the first two days of a window have no carried value.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import pandas as pd

from mcx_research.analysis.calendar import (
    CARRY_LIMIT,
    align_many,
    land_breaks,
    land_dividends,
    mcx_calendar,
)
from mcx_research.analysis.returns import daily_returns
from mcx_research.store import series as series_store
from mcx_research.store.futures import stored_days
from mcx_research.store.prices import read_actions, read_series
from mcx_research.store.spot import read_spot_daily

DEFAULT_CARRY_LIMIT = CARRY_LIMIT  # passthrough: pages that do not choose get the documented limit

_EARLIEST = "0001-01-01"


def _in_window(day: str, start: str | None, end: str | None) -> bool:
    return (start is None or day >= start) and (end is None or day <= end)


def _require(conn, series_key: str) -> dict:
    row = series_store.get_series(conn, series_key)
    if row is None:
        raise ValueError(f"unknown series {series_key!r}")
    return row


def _to_series(pairs: list[tuple[str, float]]) -> pd.Series:
    if not pairs:
        return pd.Series(dtype=float)
    return pd.Series(
        [float(v) for _, v in pairs], index=pd.DatetimeIndex([d for d, _ in pairs]), dtype=float
    )


def load_series_obs(
    conn, series_key: str, *, start: str | None = None, end: str | None = None
) -> tuple[pd.Series, pd.Series | None, str]:
    """(observations, dividends or None, return_basis) of one stored series on its own dates.

    Spot keys read the one-value-a-day spot view; every other key reads its daily bars. Dividends
    are returned only when the series return basis is close_plus_dividends.
    """
    row = _require(conn, series_key)
    if row["kind"] == "spot":
        data = [(r["trade_date"], r["price"]) for r in read_spot_daily(conn, row["symbol"], start, end)]
    else:
        data = [(r["trade_date"], r["close"]) for r in read_series(conn, series_key, start, end)]
    obs = _to_series([(d, v) for d, v in data if v is not None])
    basis = row["return_basis"]
    dividends = None
    if basis == "close_plus_dividends":
        acts = [
            (a["action_date"], a["value"])
            for a in read_actions(conn, series_key, "dividend")
            if a["value"] is not None and _in_window(a["action_date"], start, end)
        ]
        if acts:
            dividends = _to_series(acts)
    return obs, dividends, basis


def load_calendar(conn, start: str | None = None, end: str | None = None) -> pd.DatetimeIndex:
    """MCX trading days: every spot date plus every stored bhavcopy day, inside [start, end]."""
    days: list[str] = []
    for row in series_store.list_series(conn):
        if row["kind"] == "spot":
            days.extend(r["trade_date"] for r in read_spot_daily(conn, row["symbol"], start, end))
    days.extend(d for d in stored_days(conn, start or _EARLIEST, statuses={"stored"}) if _in_window(d, start, end))
    return mcx_calendar(days)


def load_aligned(
    conn,
    series_keys: list[str],
    *,
    start: str | None = None,
    end: str | None = None,
    carry_limit: int = DEFAULT_CARRY_LIMIT,
) -> dict[str, pd.DataFrame]:
    """Each series lined up on the shared MCX calendar (columns of analysis.calendar.align)."""
    cal = load_calendar(conn, start, end)
    observations = {
        key: load_series_obs(conn, key, start=start, end=end)[0] for key in series_keys
    }
    return align_many(cal, observations, carry_limit)


def load_returns(
    conn,
    series_keys: list[str],
    *,
    start: str | None = None,
    end: str | None = None,
    carry_limit: int = DEFAULT_CARRY_LIMIT,
) -> pd.DataFrame:
    """One wide frame of daily returns, one column per series key, on the shared MCX calendar.

    Dividends are added for close_plus_dividends series and each series' active breaks blank their
    own return (never a price), all landed on the calendar with the same rule as the values.
    """
    cal = load_calendar(conn, start, end)
    columns: dict[str, pd.Series] = {}
    for key in series_keys:
        obs, dividends, _basis = load_series_obs(conn, key, start=start, end=end)
        aligned = align_many(cal, {key: obs}, carry_limit)[key]
        landed_dividends = land_dividends(cal, dividends) if dividends is not None else None
        breaks = land_breaks(
            cal,
            [
                pd.Timestamp(d)
                for d in series_store.active_breaks(conn, key)
                if _in_window(d, start, end)
            ],
        )
        columns[key] = daily_returns(aligned, landed_dividends, breaks).rename(key)
    if not columns:
        return pd.DataFrame(index=cal)
    return pd.DataFrame(columns, index=cal)
