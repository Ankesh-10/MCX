"""Nightly flagger: record large daily moves as "needs review" (D-07).

Reads stored data only (no network). For every series it computes returns with the one shared
definition (analysis.returns.native_returns, on the series' own dates, with the active breaks
blanking their dates) and records every move above the series' review_move_pct in move_flags
as open. It never writes return_breaks and never changes a price: a flag becomes a break only
when Ankesh confirms it with the breaks command line (store/breaks_cli.py).

The level chart still shows a flagged spike (for example the 287.00 print on 2005-11-12),
because D-06 blanks returns only, not stored prices.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import pandas as pd

from mcx_research.analysis.returns import native_returns
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.runlog import one_line
from mcx_research.store import series as series_store
from mcx_research.store.prices import read_actions, read_series
from mcx_research.store.spot import read_spot_daily

SOURCE = "move_flags"


def _observations(conn, row: dict) -> pd.Series:
    if row["kind"] == "spot":
        data = [(r["trade_date"], r["price"]) for r in read_spot_daily(conn, row["symbol"])]
    else:
        data = [(r["trade_date"], r["close"]) for r in read_series(conn, row["series_key"])]
    data = [(d, v) for d, v in data if v is not None]
    if not data:
        return pd.Series(dtype=float)
    return pd.Series(
        [float(v) for _, v in data], index=pd.DatetimeIndex([d for d, _ in data]), dtype=float
    )


def _dividends(conn, row: dict) -> pd.Series | None:
    if row["return_basis"] != "close_plus_dividends":
        return None
    acts = [a for a in read_actions(conn, row["series_key"], "dividend") if a["value"] is not None]
    if not acts:
        return None
    return pd.Series(
        [float(a["value"]) for a in acts],
        index=pd.DatetimeIndex([a["action_date"] for a in acts]),
        dtype=float,
    )


def flag_large_moves(conn, series_keys: list[str] | None = None) -> list[dict]:
    """Record open flags for moves above each series' threshold; return the NEW hits.

    Insert-only: a flag that already exists (open, dismissed or confirmed) is never changed.
    """
    rows = series_store.list_series(conn)
    if series_keys is not None:
        wanted = set(series_keys)
        rows = [r for r in rows if r["series_key"] in wanted]
    hits: list[dict] = []
    for row in rows:
        key = row["series_key"]
        obs = _observations(conn, row)
        if len(obs) < 2:
            continue
        breaks = frozenset(pd.Timestamp(d) for d in series_store.active_breaks(conn, key))
        rets = native_returns(obs, _dividends(conn, row), breaks).dropna()
        threshold = float(row["review_move_pct"])
        for ts, ret in rets.items():
            move_pct = float(ret) * 100.0
            if abs(move_pct) <= threshold:
                continue
            day = ts.strftime("%Y-%m-%d")
            if series_store.record_flag(conn, key, day, move_pct, threshold):
                hits.append(
                    {
                        "series_key": key,
                        "flag_date": day,
                        "move_pct": move_pct,
                        "threshold_pct": threshold,
                        "message": (
                            f"{key} {day} moved {move_pct:+.1f}% (review above {threshold:g}%); "
                            "the level chart still shows it because only returns are blanked"
                        ),
                    }
                )
    return hits


def run_flags(ctx: RunContext) -> list[StepResult]:
    """Pipeline step: scan stored data, report how many new flags need review."""
    try:
        hits = flag_large_moves(ctx.conn)
    except Exception as exc:  # one broken scan must not stop the update
        return [
            StepResult(
                source=SOURCE,
                status="error",
                reason="flag_scan_failed",
                message=one_line(exc),
            )
        ]
    return [
        StepResult(
            source=SOURCE,
            status="ok",
            message=one_line(f"{len(hits)} new flag(s) need review"),
            rows_new=len(hits),
        )
    ]
