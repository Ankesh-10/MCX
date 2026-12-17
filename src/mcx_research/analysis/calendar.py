"""MCX trading-day calendar and series alignment (pure pandas, no database).

The calendar is the MCX spot dates plus stored bhavcopy days, never Monday to
Friday arithmetic. An observation lands on the first MCX day on or after its
date. A value is carried forward at most CARRY_LIMIT MCX days and every carried
value is flagged. The rule is written down in docs/calendar_and_returns.md.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd

# MCX trading days a value may be carried forward. Evidence: exchange-holiday
# runs never exceed 2 days in 20 years of spike data, while a genuine data hole
# (INR=X from 2008-08-01) stays a gap. See docs/calendar_and_returns.md.
CARRY_LIMIT = 2


def mcx_calendar(spot_dates: Iterable, bhavcopy_dates: Iterable = ()) -> pd.DatetimeIndex:
    """Sorted unique union of MCX spot dates and stored bhavcopy days (tz-naive).

    A date absent from both is a holiday, not a gap.
    """
    dates = list(spot_dates) + list(bhavcopy_dates)
    idx = pd.DatetimeIndex(pd.to_datetime(dates))
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize().unique().sort_values()


def land_on_calendar(cal: pd.DatetimeIndex, dates) -> np.ndarray:
    """Position of the first calendar day >= each date (len(cal) if past the end)."""
    cal = pd.DatetimeIndex(cal).sort_values()
    d = pd.DatetimeIndex(pd.to_datetime(list(dates)))
    return np.searchsorted(cal.values, d.values, side="left")


def land_dividends(cal: pd.DatetimeIndex, dividends: pd.Series) -> pd.Series:
    """Sum dividends per landed MCX day, same mapping as align."""
    cal = pd.DatetimeIndex(cal).sort_values()
    div = dividends.dropna().sort_index()
    pos = land_on_calendar(cal, div.index)
    ok = pos < len(cal)
    landed = pd.Series(div.values[ok], index=cal[pos[ok]])
    return landed.groupby(level=0).sum().reindex(cal).fillna(0.0)


def land_breaks(cal: pd.DatetimeIndex, breaks: Iterable) -> frozenset:
    """Break dates mapped onto MCX calendar days with the same landing rule."""
    cal = pd.DatetimeIndex(cal).sort_values()
    br = list(breaks)
    if not br:
        return frozenset()
    pos = land_on_calendar(cal, br)
    return frozenset(cal[p] for p in pos if p < len(cal))


def align(cal: pd.DatetimeIndex, obs: pd.Series, carry_limit: int = CARRY_LIMIT) -> pd.DataFrame:
    """Line one series up on the calendar.

    Columns: fresh_value, fresh, fill_age, value, filled. ``value`` is the fresh
    value, or the carried value only while fill_age <= carry_limit, else NaN.
    """
    cal = pd.DatetimeIndex(cal).sort_values()
    o = obs.dropna().sort_index()
    pos = land_on_calendar(cal, o.index)
    ok = pos < len(cal)
    landed = pd.Series(o.values[ok], index=cal[pos[ok]])
    landed = landed[~landed.index.duplicated(keep="last")]  # latest observation wins
    out = pd.DataFrame(index=cal)
    out["fresh_value"] = landed.reindex(cal)
    out["fresh"] = out["fresh_value"].notna()
    grp = out["fresh"].cumsum()
    out["fill_age"] = out.groupby(grp).cumcount().where(grp > 0).astype("float64")
    carried = out["fresh_value"].ffill()  # bounded below by fill_age <= carry_limit
    out["value"] = carried.where(out["fill_age"] <= carry_limit)
    out["filled"] = ~out["fresh"] & out["value"].notna()
    return out


def align_many(
    cal: pd.DatetimeIndex,
    series_by_key: Mapping[str, pd.Series],
    carry_limit: int = CARRY_LIMIT,
) -> dict[str, pd.DataFrame]:
    """align() for every series, all on the same calendar index."""
    return {k: align(cal, s, carry_limit) for k, s in series_by_key.items()}
