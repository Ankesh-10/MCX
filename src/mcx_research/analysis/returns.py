"""One returns definition for every series (pure pandas, no database).

Simple return r = (fresh_value + dividend) / previous fresh_value - 1 between
two fresh consecutive calendar days. Log returns, when a later phase needs
them, are np.log1p of this. The only place a return is blanked is the
``breaks`` argument (D-02, D-06). See docs/calendar_and_returns.md.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from mcx_research.analysis.calendar import align, land_breaks, land_dividends


def daily_returns(
    aligned: pd.DataFrame,
    dividends: pd.Series | None = None,
    breaks=frozenset(),
) -> pd.Series:
    """Returns from an aligned frame.

    dividends: Series on the calendar index, already landed and summed per day.
    breaks: Timestamps already landed on calendar days; the return there is NaN.
    """
    v = aligned["fresh_value"]  # filled values never become return observations
    prev = v.shift(1)
    if dividends is not None:
        d = dividends.reindex(aligned.index).fillna(0.0)
    else:
        d = 0.0
    r = (v + d) / prev - 1.0
    if len(breaks):
        r = r.mask(r.index.isin(list(breaks)))
    return r.rename("ret")


def native_returns(obs: pd.Series, dividends: pd.Series | None = None, breaks=frozenset()) -> pd.Series:
    """Returns on a series' own dates (same definition, only the index changes)."""
    o = obs.dropna().sort_index()
    cal = pd.DatetimeIndex(o.index).unique().sort_values()
    aligned = align(cal, o)
    div = land_dividends(cal, dividends) if dividends is not None else None
    brk = land_breaks(cal, breaks)
    return daily_returns(aligned, div, brk)
