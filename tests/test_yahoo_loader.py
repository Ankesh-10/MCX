"""Yahoo loader: frame to bars and actions, and the exact call it makes, offline.

A fake ticker factory and a fake timezone cache stand in for yfinance; nothing touches the
network or the real %LOCALAPPDATA% cache. The synthetic actions_*.csv files are labelled in
tests/fixtures/README.md.

Research tool for personal use, not investment advice.
"""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mcx_research.loaders.yahoo import (
    YahooFetchError,
    YahooNoData,
    YahooRateLimited,
    fetch_daily,
    frame_to_rows,
    validate_symbol,
)

FIXTURES = Path(__file__).parent / "fixtures" / "yahoo"
TODAY = date(2026, 12, 12)


def _frame(name: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURES / name, index_col="Date", parse_dates=True)


class FakeTzCache:
    def __init__(self, known: dict[str, str] | None = None) -> None:
        self.known = dict(known or {})
        self.stored: list[tuple[str, str]] = []

    def lookup(self, key):
        return self.known.get(key)

    def store(self, key, value):
        self.stored.append((key, value))
        self.known[key] = value


class FakeTicker:
    """Records the history call; every banned accessor raises if it is read."""

    def __init__(self, symbol: str, frame: pd.DataFrame | None, error: Exception | None = None):
        self.symbol = symbol
        self._frame = frame
        self._error = error
        self.calls: list[dict] = []

    def history(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._frame

    @property
    def info(self):
        raise AssertionError("info must never be read")

    @property
    def dividends(self):
        raise AssertionError("Ticker.dividends must never be read")

    @property
    def splits(self):
        raise AssertionError("Ticker.splits must never be read")

    @property
    def actions(self):
        raise AssertionError("Ticker.actions must never be read")


def _factory(frame=None, error=None):
    made: list[FakeTicker] = []

    def make(symbol):
        ticker = FakeTicker(symbol, frame, error)
        made.append(ticker)
        return ticker

    make.made = made  # type: ignore[attr-defined]
    return make


def test_vedl_bars_keep_the_post_step_close_rounded_to_four_decimals():
    bars, actions, warnings = frame_to_rows(_frame("actions_VEDL_NS.csv"), "VEDL.NS", TODAY)
    by_date = {b["trade_date"]: b for b in bars}
    assert by_date["2026-04-30"]["close"] == 271.55
    assert "2026-05-01" not in by_date  # a weekday holiday has no row
    assert by_date["2026-04-28"]["close"] == 739.3  # not 739.2999877929688
    assert by_date["2026-04-28"]["volume"] == 37978285
    for bar in bars:
        assert set(bar) == {"series_key", "trade_date", "open", "high", "low", "close", "volume"}
        assert bar["series_key"] == "VEDL.NS"
        assert round(bar["close"], 4) == bar["close"]
    assert not any("adj" in key.lower() for bar in bars for key in bar)


def test_nan_close_row_gives_no_bar_but_keeps_its_dividend():
    bars, actions, warnings = frame_to_rows(_frame("actions_VEDL_NS.csv"), "VEDL.NS", TODAY)
    assert "2026-12-12" not in {b["trade_date"] for b in bars}
    assert {"series_key": "VEDL.NS", "action_date": "2026-12-12", "kind": "dividend", "value": 4.5} in actions
    assert any("without a positive Close" in w for w in warnings)


def test_non_positive_close_gives_no_bar():
    frame = pd.DataFrame(
        {"Close": [0.0, -1.0, 5.0], "Open": [1, 1, 5], "High": [1, 1, 5], "Low": [1, 1, 5], "Volume": [1, 1, 1]},
        index=pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]),
    )
    bars, _, _ = frame_to_rows(frame, "X", TODAY)
    assert [b["trade_date"] for b in bars] == ["2026-12-03"]


def test_dividend_and_split_columns_become_actions_and_zeros_do_not():
    bars, actions, _ = frame_to_rows(_frame("actions_HINDALCO_NS.csv"), "HINDALCO.NS", TODAY)
    assert actions == [
        {"series_key": "HINDALCO.NS", "action_date": "2026-11-02", "kind": "dividend", "value": 3.5},
        {"series_key": "HINDALCO.NS", "action_date": "2026-11-11", "kind": "split", "value": 2.0},
    ]
    assert len(bars) == 30
    assert all("adj_close" not in bar and "Adj Close" not in bar for bar in bars)
    for action in actions:
        assert set(action) == {"series_key", "action_date", "kind", "value"}


def test_missing_action_columns_mean_no_actions():
    bars, actions, _ = frame_to_rows(_frame("INR_X.csv"), "INR=X", TODAY)
    assert actions == []
    assert bars


def test_inr_saturday_row_is_kept_with_its_local_date():
    bars, _, _ = frame_to_rows(_frame("INR_X.csv"), "INR=X", TODAY)
    assert date.fromisoformat("2026-12-12").weekday() == 5
    sat = [b for b in bars if b["trade_date"] == "2026-12-12"]
    assert len(sat) == 1 and sat[0]["close"] == 92.42
    assert sat[0]["volume"] == 0


def test_rows_after_today_in_india_are_dropped():
    bars, _, warnings = frame_to_rows(_frame("INR_X.csv"), "INR=X", date(2026, 12, 11))
    assert max(b["trade_date"] for b in bars) == "2026-12-11"
    assert any("after today" in w for w in warnings)


def test_today_is_accepted_as_an_iso_string_and_nan_volume_becomes_none():
    frame = pd.DataFrame(
        {"Close": [10.0], "Open": [10.0], "High": [11.0], "Low": [9.0], "Volume": [np.nan]},
        index=pd.to_datetime(["2026-12-01"]),
    )
    bars, _, _ = frame_to_rows(frame, "X", "2026-12-12")
    assert bars[0]["volume"] is None


def test_fetch_passes_the_decided_arguments_and_the_whole_history_by_default():
    make = _factory(_frame("actions_VEDL_NS.csv"))
    cache = FakeTzCache()
    frame = fetch_daily("VEDL.NS", "Asia/Kolkata", ticker_factory=make, tz_cache=cache, timeout=7)
    call = make.made[0].calls[0]
    assert call["auto_adjust"] is False
    assert call["actions"] is True
    assert call["repair"] is False
    assert call["keepna"] is False
    assert call["interval"] == "1d"
    assert call["timeout"] == 7
    assert call["period"] == "max" and "start" not in call
    assert isinstance(frame.index, pd.DatetimeIndex) and frame.index.tz is None


def test_fetch_with_a_start_date_uses_start_not_period():
    make = _factory(_frame("actions_VEDL_NS.csv"))
    fetch_daily("VEDL.NS", "Asia/Kolkata", start="2026-12-01", ticker_factory=make, tz_cache=FakeTzCache())
    call = make.made[0].calls[0]
    assert call["start"] == "2026-12-01" and "period" not in call


def test_tz_cache_is_pre_seeded_only_when_the_symbol_is_unknown():
    frame = _frame("actions_VEDL_NS.csv")
    empty = FakeTzCache()
    fetch_daily("VEDL.NS", "Asia/Kolkata", ticker_factory=_factory(frame), tz_cache=empty)
    assert empty.stored == [("VEDL.NS", "Asia/Kolkata")]
    known = FakeTzCache({"VEDL.NS": "Asia/Kolkata"})
    fetch_daily("VEDL.NS", "Asia/Kolkata", ticker_factory=_factory(frame), tz_cache=known)
    assert known.stored == []


def test_banned_accessors_are_never_touched():
    ticker = FakeTicker("VEDL.NS", None)
    for name in ("info", "dividends", "splits", "actions"):
        with pytest.raises(AssertionError):
            getattr(ticker, name)
    make = _factory(_frame("actions_HINDALCO_NS.csv"))
    frame = fetch_daily("HINDALCO.NS", "Asia/Kolkata", ticker_factory=make, tz_cache=FakeTzCache())
    assert len(frame) == 30  # completed, so none of the raising accessors was read


def test_timezone_is_dropped_without_converting_to_utc():
    index = pd.DatetimeIndex(["2026-12-11 00:00:00"]).tz_localize("Asia/Kolkata")
    frame = pd.DataFrame({"Close": [5.0]}, index=index)
    out = fetch_daily("VEDL.NS", "Asia/Kolkata", ticker_factory=_factory(frame), tz_cache=FakeTzCache())
    assert str(out.index[0]) == "2026-12-11 00:00:00"  # converting to UTC would give 12-10 18:30


@pytest.mark.parametrize("symbol", ["^CNXMETAL", "INR=X", "HINDALCO.NS", "DX-Y.NYB", "ALI=F"])
def test_validate_symbol_accepts_real_tickers(symbol):
    assert validate_symbol(symbol) == symbol


@pytest.mark.parametrize("symbol", ["A;DROP", "X" * 30, "", "lower", "A B", "A/B", None])
def test_validate_symbol_rejects_the_rest(symbol):
    with pytest.raises(ValueError):
        validate_symbol(symbol)


def test_bad_symbol_never_reaches_the_factory():
    make = _factory(None)
    with pytest.raises(ValueError):
        fetch_daily("A;DROP", "Asia/Kolkata", ticker_factory=make, tz_cache=FakeTzCache())
    assert make.made == []


def test_rate_limit_and_no_data_map_to_their_own_errors():
    class YFRateLimitError(Exception):
        pass

    class YFPricesMissingError(Exception):
        pass

    with pytest.raises(YahooRateLimited) as limited:
        fetch_daily("X", "UTC", ticker_factory=_factory(error=YFRateLimitError("Too Many Requests")), tz_cache=FakeTzCache())
    assert limited.value.reason == "rate_limited"

    with pytest.raises(YahooNoData) as missing:
        fetch_daily("X", "UTC", ticker_factory=_factory(error=YFPricesMissingError("no prices")), tz_cache=FakeTzCache())
    assert missing.value.reason == "no_data"

    with pytest.raises(YahooNoData):
        fetch_daily("X", "UTC", ticker_factory=_factory(pd.DataFrame()), tz_cache=FakeTzCache())

    with pytest.raises(YahooFetchError) as other:
        fetch_daily("X", "UTC", ticker_factory=_factory(error=RuntimeError("boom")), tz_cache=FakeTzCache())
    assert not isinstance(other.value, (YahooRateLimited, YahooNoData))
    assert other.value.reason == "fetch_failed"
