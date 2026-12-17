"""Offline tests of the MCX calendar. Research tool for personal use, not investment advice."""

from pathlib import Path

import numpy as np
import pandas as pd

from mcx_research.analysis import calendar as calmod
from mcx_research.analysis import returns as retmod
from mcx_research.analysis.calendar import align, align_many, mcx_calendar
from mcx_research.analysis.returns import daily_returns, native_returns


def test_mcx_calendar_union_keeps_saturday_and_drops_holidays():
    cal = mcx_calendar(["2026-11-06", "2026-11-07", "2026-11-09"], ["2026-11-09", pd.Timestamp("2026-11-10")])
    assert list(cal.strftime("%Y-%m-%d")) == ["2026-11-06", "2026-11-07", "2026-11-09", "2026-11-10"]
    assert pd.Timestamp("2026-11-08") not in cal
    assert cal.is_monotonic_increasing and cal.is_unique


def test_third_missing_day_is_not_filled():
    cal = pd.date_range("2026-11-02", periods=5, freq="D")
    obs = pd.Series([100.0], index=pd.to_datetime(["2026-11-02"]))
    a = align(cal, obs)
    assert list(a["fill_age"]) == [0, 1, 2, 3, 4]
    assert a.loc["2026-11-03", "filled"] and a.loc["2026-11-04", "filled"]
    third = a.loc["2026-11-05"]
    assert np.isnan(third["value"]) and not third["filled"]


def test_saturday_inr_lands_on_monday():
    cal = pd.DatetimeIndex(["2026-12-11", "2026-12-14"])
    obs = pd.Series([90.0, 91.0], index=pd.to_datetime(["2026-12-11", "2026-12-12"]))
    a = align(cal, obs)
    assert a.loc["2026-12-14", "fresh"] and a.loc["2026-12-14", "value"] == 91.0


def test_before_first_after_last_and_duplicates():
    cal = pd.DatetimeIndex(["2026-11-03", "2026-11-04"])
    obs = pd.Series([1.0, 2.0, 3.0, 4.0], index=pd.to_datetime(["2026-11-01", "2026-11-03", "2026-11-04", "2026-11-09"]))
    a = align(cal, obs)
    # 11-01 lands on 11-03 first, then the 11-03 observation is later and wins
    assert a.loc["2026-11-03", "value"] == 2.0
    assert a.loc["2026-11-04", "value"] == 3.0
    assert len(a) == 2  # the 11-09 observation is dropped
    cal2 = pd.DatetimeIndex(["2026-11-01", "2026-11-02"])
    a2 = align(cal2, pd.Series([5.0], index=pd.to_datetime(["2026-11-02"])))
    assert np.isnan(a2.loc["2026-11-01", "value"]) and np.isnan(a2.loc["2026-11-01", "fill_age"])


def test_native_returns_matches_daily_returns():
    obs = pd.Series([10.0, 11.0, 12.1], index=pd.to_datetime(["2026-11-02", "2026-11-03", "2026-11-04"]))
    pd.testing.assert_series_equal(native_returns(obs), daily_returns(align(obs.index, obs)))


def test_align_many_same_index():
    cal = pd.date_range("2026-11-02", periods=3, freq="D")
    s = pd.Series([1.0], index=pd.to_datetime(["2026-11-02"]))
    out = align_many(cal, {"a": s, "b": s})
    assert set(out) == {"a", "b"}
    assert out["a"].index.equals(out["b"].index)


def test_modules_have_no_database_import():
    for mod in (calmod, retmod):
        src = Path(mod.__file__).read_text(encoding="utf-8")
        assert "sqlite3" not in src
        assert "mcx_research.db" not in src
        assert "bdate_range" not in src and "BDay" not in src
