"""Offline tests of align + daily_returns. Research tool for personal use, not investment advice."""

import numpy as np
import pandas as pd

from mcx_research.analysis.calendar import align, land_breaks, land_dividends
from mcx_research.analysis.returns import daily_returns, native_returns

CAL = pd.DatetimeIndex(["2026-11-06", "2026-11-08", "2026-11-09", "2026-11-10"])


def _obs(d):
    return pd.Series(list(d.values()), index=pd.to_datetime(list(d.keys())), dtype=float)


def test_sunday_filled_and_returns_nan_around_it():
    a = align(CAL, _obs({"2026-11-06": 100, "2026-11-09": 104, "2026-11-10": 105}))
    sun = pd.Timestamp("2026-11-08")
    assert sun in a.index
    assert bool(a.loc[sun, "filled"]) is True
    assert a.loc[sun, "fill_age"] == 1
    assert a.loc[sun, "value"] == 100
    r = daily_returns(a)
    assert np.isnan(r.loc[sun])
    assert np.isnan(r.loc["2026-11-09"])  # previous day was filled
    assert np.isfinite(r.loc["2026-11-10"])
    assert abs(r.loc["2026-11-10"] - (105 / 104 - 1)) < 1e-12


def test_break_blanks_only_return():
    a = align(CAL, _obs({"2026-11-06": 100, "2026-11-08": 101, "2026-11-09": 150, "2026-11-10": 151}))
    brk = frozenset([pd.Timestamp("2026-11-09")])
    r = daily_returns(a, breaks=brk)
    assert np.isnan(r.loc["2026-11-09"])
    assert a.loc["2026-11-09", "value"] == 150
    assert np.isfinite(r.loc["2026-11-08"])
    assert np.isfinite(r.loc["2026-11-10"])


def test_dividend_in_window():
    a = align(CAL, _obs({"2026-11-06": 100, "2026-11-08": 98, "2026-11-09": 99, "2026-11-10": 100}))
    div = pd.Series([2.0], index=pd.to_datetime(["2026-11-08"]))
    r = daily_returns(a, land_dividends(CAL, div))
    assert abs(r.loc["2026-11-08"] - ((98 + 2.0) / 100 - 1)) < 1e-12
    assert abs(r.loc["2026-11-09"] - (99 / 98 - 1)) < 1e-12


def test_native_equals_daily_returns_on_own_dates():
    obs = _obs({"2026-11-02": 10, "2026-11-03": 11, "2026-11-05": 12, "2026-11-06": 13})
    div = pd.Series([0.5], index=pd.to_datetime(["2026-11-04"]))  # off-calendar: lands 11-05
    brk = [pd.Timestamp("2026-11-03")]
    nat = native_returns(obs, div, brk)
    cal = obs.index
    ref = daily_returns(align(cal, obs), land_dividends(cal, div), land_breaks(cal, brk))
    pd.testing.assert_series_equal(nat, ref)
    assert np.isnan(nat.loc["2026-11-03"])
    assert abs(nat.loc["2026-11-05"] - ((12 + 0.5) / 11 - 1)) < 1e-12
