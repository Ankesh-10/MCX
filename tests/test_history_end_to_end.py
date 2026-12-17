"""Known-date checks end to end, offline: fixtures go through the real loaders and stores into a
temporary database, then analysis.history reads them back aligned and as returns.

Real rows come from the committed fixtures. Where a fixture lacks an MCX day the landing check
needs, the day is added as a SYNTHETIC spot session (labelled in the test); the checks only depend
on the day being an MCX day, not on its price.

Research tool for personal use, not investment advice.
"""

import json
import re
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from mcx_research.analysis import history
from mcx_research.loaders.mcx_spot import parse_archive
from mcx_research.loaders.yahoo import frame_to_rows
from mcx_research.store.prices import store_actions, store_bars
from mcx_research.store.spot import store_sessions

FIXTURES = Path(__file__).parent / "fixtures"
IST = ZoneInfo("Asia/Kolkata")
TODAY = date(2026, 12, 17)
SPOT = "mcx_spot:ALUMINIUM"
INR = "yahoo:INR=X"
VEDL = "yahoo:VEDL.NS"

# SYNTHETIC MCX sessions, one per day, at 11:00 IST (price 100.0 is a placeholder).
SYNTHETIC_DAYS = [
    "2026-04-27", "2026-04-28", "2026-04-29", "2026-04-30",  # VEDL break window (05-01 is no MCX day here)
    "2026-05-04", "2026-05-05",
    "2026-12-11", "2026-12-14",  # Friday and Monday around the INR Saturday 2026-12-12
]


def synthetic_sessions() -> list[dict]:
    rows = []
    for day in SYNTHETIC_DAYS:
        d = date.fromisoformat(day)
        ms = int(datetime.combine(d, time(11, 0), tzinfo=IST).timestamp() * 1000)
        rows.append(
            {
                "product": "ALUMINIUM", "session_ms": ms, "ist_date": day, "ist_time": "11:00:00",
                "location": "RAIPUR", "unit": "1 KGS", "price": 100.0, "change_raw": 0.0,
                "change_sign": "=", "formatted_date": day, "formatted_time": "11:00",
            }
        )
    return rows


def spot_rows(name: str) -> list[dict]:
    rows, _warnings = parse_archive(json.loads((FIXTURES / "mcx_spot" / f"{name}.json").read_text("utf-8")))
    return rows


def yahoo_rows(name: str, key: str):
    frame = pd.read_csv(FIXTURES / "yahoo" / name, index_col="Date", parse_dates=True)
    return frame_to_rows(frame, key, TODAY)


def load_everything(conn):
    """Store all fixtures; returns the inserted counts (spot sessions, bars, actions)."""
    spot = (
        spot_rows("known_dates_trimmed")
        + spot_rows("pre2016_trimmed")
        + synthetic_sessions()
    )
    inserted = store_sessions(conn, spot).inserted
    bars_total = actions_total = 0
    for name, key in (("INR_X.csv", INR), ("actions_VEDL_NS.csv", VEDL)):
        bars, actions, _warn = yahoo_rows(name, key)
        bars_total += store_bars(conn, bars).inserted
        actions_total += store_actions(conn, actions).inserted
    return inserted, bars_total, actions_total


@pytest.fixture
def loaded(tmp_db):
    load_everything(tmp_db)
    return tmp_db


def test_sunday_session_is_on_the_calendar_and_series_share_it(loaded):
    aligned = history.load_aligned(loaded, [SPOT, INR])
    cal = history.load_calendar(loaded)
    assert pd.Timestamp("2026-11-08") in cal  # a real Sunday MCX session (330.15 RAIPUR)
    assert pd.Timestamp("2019-03-04") not in cal  # a holiday absent from the spot archive
    assert aligned[SPOT].index.equals(cal) and aligned[INR].index.equals(cal)
    assert aligned[SPOT].loc["2026-11-08", "fresh_value"] == pytest.approx(330.15)


def test_stored_bhavcopy_day_joins_the_calendar(loaded):
    loaded.execute(
        "INSERT INTO mcx_bhavcopy_days (trade_date, status, source, futcom_rows) "
        "VALUES ('2026-12-15', 'stored', 'page', 74), ('2026-12-16', 'no_data', 'past_date', 0)"
    )
    cal = history.load_calendar(loaded)
    assert pd.Timestamp("2026-12-15") in cal  # a stored day counts
    assert pd.Timestamp("2026-12-16") not in cal  # a no_data day is not a trading day


def test_inr_saturday_lands_on_next_mcx_day(loaded):
    # 2026-12-12 is a Saturday; the Monday 2026-12-14 session is SYNTHETIC (see SYNTHETIC_DAYS).
    cal = history.load_calendar(loaded)
    assert pd.Timestamp("2026-12-12") not in cal
    inr = history.load_aligned(loaded, [INR])[INR]
    assert inr.loc["2026-12-14", "fresh"]
    assert inr.loc["2026-12-14", "fresh_value"] == pytest.approx(92.419998, abs=1e-4)
    assert inr.loc["2026-12-11", "fresh_value"] == pytest.approx(92.746002, abs=1e-4)


def test_vedl_break_blanks_return_not_price(loaded):
    aligned = history.load_aligned(loaded, [VEDL])[VEDL]
    returns = history.load_returns(loaded, [VEDL])[VEDL]
    assert aligned.loc["2026-04-30", "fresh_value"] == pytest.approx(271.55, abs=1e-2)
    assert np.isnan(returns.loc["2026-04-30"])  # seeded break (D-06)
    assert np.isfinite(returns.loc["2026-04-29"])
    assert returns.loc["2026-04-29"] == pytest.approx(773.6 / 739.3 - 1, abs=1e-4)
    nxt = returns.loc["2026-05-04"]  # next fresh day, with the 11.00 dividend added
    assert np.isfinite(nxt)
    assert nxt == pytest.approx((294.65 + 11.0) / 271.55 - 1, abs=1e-3)


def test_location_switch_returns_blank_prices_intact(loaded):
    aligned = history.load_aligned(loaded, [SPOT])[SPOT]
    returns = history.load_returns(loaded, [SPOT])[SPOT]
    assert aligned.loc["2019-02-28", "fresh_value"] == pytest.approx(134.75)
    assert aligned.loc["2019-03-01", "fresh_value"] == pytest.approx(152.30)
    assert aligned.loc["2021-03-01", "fresh_value"] == pytest.approx(175.10)
    assert np.isnan(returns.loc["2019-03-01"]) and np.isnan(returns.loc["2021-03-01"])
    spot_obs = history.load_series_obs(loaded, SPOT)[0]
    assert spot_obs.loc["2019-02-28"] == pytest.approx(134.75)
    # a day after the break the return is a real one again: 2019-03-05 vs 2019-03-01
    assert returns.loc["2019-03-05"] == pytest.approx(151.3 / 152.3 - 1, abs=1e-6)


def test_load_returns_is_one_wide_frame_on_the_shared_index(loaded):
    keys = [SPOT, INR, VEDL]
    wide = history.load_returns(loaded, keys)
    assert list(wide.columns) == keys
    assert wide.index.equals(history.load_calendar(loaded))
    # the near-month futures series is a different quantity: the loader has no way to name it
    assert "near_month" not in Path(history.__file__).read_text("utf-8")


def test_unknown_series_is_refused(loaded):
    with pytest.raises(ValueError):
        history.load_returns(loaded, ["yahoo:NOPE"])


def test_start_window_drops_older_observations(loaded):
    aligned = history.load_aligned(loaded, [SPOT], start="2021-01-01")[SPOT]
    assert aligned.index.min() >= pd.Timestamp("2021-01-01")
    assert pd.Timestamp("2019-03-01") not in aligned.index


def test_second_ingestion_inserts_nothing_and_output_is_identical(loaded):
    before = history.load_aligned(loaded, [SPOT, INR, VEDL])
    returns_before = history.load_returns(loaded, [SPOT, INR, VEDL])
    spot = spot_rows("known_dates_trimmed") + spot_rows("pre2016_trimmed") + synthetic_sessions()
    assert store_sessions(loaded, spot).inserted == 0
    for name, key in (("INR_X.csv", INR), ("actions_VEDL_NS.csv", VEDL)):
        bars, actions, _warn = yahoo_rows(name, key)
        assert store_bars(loaded, bars).inserted == 0
        assert store_actions(loaded, actions).inserted == 0
    assert loaded.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 0
    after = history.load_aligned(loaded, [SPOT, INR, VEDL])
    for key in before:
        pd.testing.assert_frame_equal(before[key], after[key])
    pd.testing.assert_frame_equal(returns_before, history.load_returns(loaded, [SPOT, INR, VEDL]))


def test_history_module_contains_no_sql_statements():
    source = Path(history.__file__).read_text("utf-8")
    assert not re.search(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", source, flags=re.IGNORECASE)
