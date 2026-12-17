"""The Yahoo step offline: seed, first full fetch, overlap refetch, NaN safety, split re-base,
rate-limit stop and isolation. A scripted fake stands in for the fetch; nothing touches Yahoo.

Research tool for personal use, not investment advice.
"""

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from mcx_research.config import load_watchlist
from mcx_research.loaders.guards import make_guards
from mcx_research.loaders.yahoo import YahooNoData, YahooRateLimited
from mcx_research.pipeline.common import RunContext
from mcx_research.pipeline.yahoo import OVERLAP_ROWS, rebase_needed, run_yahoo
from mcx_research.store import prices
from mcx_research.store.runs import start_run
from mcx_research.store.watchlist import enabled_items, sync_seed

FIXTURES = Path(__file__).parent / "fixtures" / "yahoo"
SIX = ["INR=X", "HINDALCO.NS", "NATIONALUM.NS", "VEDL.NS", "^CNXMETAL", "^NSEI"]


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 17, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()

    def __call__(self):
        return self.now


def fixture_frame(name):
    return pd.read_csv(FIXTURES / name, index_col="Date", parse_dates=True)


def make_frame(closes: dict, dividends: dict | None = None, splits: dict | None = None):
    days = sorted(set(closes) | set(dividends or {}) | set(splits or {}))
    return pd.DataFrame(
        {
            "Open": [1.0 for _ in days],
            "High": [1.0 for _ in days],
            "Low": [1.0 for _ in days],
            "Close": [closes.get(d, float("nan")) for d in days],
            "Volume": [100] * len(days),
            "Dividends": [(dividends or {}).get(d, 0.0) for d in days],
            "Stock Splits": [(splits or {}).get(d, 0.0) for d in days],
        },
        index=pd.to_datetime(days),
    )


class Fake:
    """Scripted fetch: per symbol a frame, a list of frames (one per call) or an exception."""

    def __init__(self, script=None):
        self.script = script or {}
        self.calls: list[tuple] = []

    def __call__(self, symbol, exchange_tz, *, start=None):
        self.calls.append((symbol, exchange_tz, start))
        entry = self.script.get(symbol)
        if isinstance(entry, list):
            entry = entry.pop(0)
        if isinstance(entry, Exception):
            raise entry
        if entry is None:
            return fixture_frame("actions_VEDL_NS.csv")
        return entry


class Env:
    def __init__(self, tmp_path, conn):
        self.conn = conn
        self.clock = Clock()
        self.guards = make_guards(tmp_path / "rate_state.json", clock=self.clock, sleep=lambda s: None, carry_over=False)
        self.state_path = tmp_path / "rate_state.json"

    def run(self, fake):
        ctx = RunContext(
            conn=self.conn, run_id=start_run(self.conn, "cli"), session=None, guards=self.guards,
            started_by="cli", log=logging.getLogger("test"), clock=self.clock, yahoo_history=fake,
        )
        return run_yahoo(ctx)


@pytest.fixture
def env(tmp_path, tmp_db):
    sync_seed(tmp_db, load_watchlist())
    return Env(tmp_path, tmp_db)


def only(env, *symbols):
    """Disable every yahoo instrument except the named symbols (the watchlist is the truth in the DB)."""
    for item in enabled_items(env.conn, "instrument", "yahoo"):
        if item.params["symbol"] not in symbols:
            env.conn.execute("UPDATE watchlist_items SET enabled = 0 WHERE item_id = ?", (item.item_id,))


def closes(conn, key):
    return {r["trade_date"]: r["close"] for r in prices.read_series(conn, key)}


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ----------------------------------------------------------------------------- Task 1

def test_seed_has_exactly_six_yahoo_instruments(tmp_db):
    sync_seed(tmp_db, load_watchlist())
    items = enabled_items(tmp_db, "instrument", "yahoo")
    assert [i.params["symbol"] for i in items] == SIX


def test_tracer_full_fetch_stores_bars_and_actions(env):
    only(env, "VEDL.NS")
    fake = Fake()
    (result,) = env.run(fake)
    assert result.source == "yahoo" and result.label == "VEDL.NS" and result.status == "ok"
    assert result.item_id is not None
    assert result.rows_new and result.rows_new == result.rows_fetched
    assert result.min_date and result.max_date
    stored = closes(env.conn, "yahoo:VEDL.NS")
    assert stored and "2026-05-01" not in stored
    actions = prices.read_actions(env.conn, "yahoo:VEDL.NS")
    assert any(a["kind"] == "dividend" for a in actions)
    assert fake.calls[0][2] is None  # full history


def test_fetch_gets_exchange_tz_from_series_row(env):
    only(env, "INR=X", "VEDL.NS")
    fake = Fake({"INR=X": make_frame({"2026-12-01": 85.0}), "VEDL.NS": make_frame({"2026-12-01": 500.0})})
    env.run(fake)
    assert fake.calls == [("INR=X", "Europe/London", None), ("VEDL.NS", "Asia/Kolkata", None)]


def test_invalid_symbol_is_not_requested(env):
    env.conn.execute("UPDATE watchlist_items SET params = '{\"symbol\": \"BAD SYMBOL;\"}' WHERE item_key = 'instrument:vedanta'")
    only(env, "BAD SYMBOL;")
    fake = Fake()
    (result,) = env.run(fake)
    assert result.status == "error" and result.reason == "invalid_symbol"
    assert fake.calls == []


# ----------------------------------------------------------------------------- Task 2

def _days(n, base=100.0):
    return {f"2026-12-{d:02d}": base + d for d in range(1, n + 1)}


def test_overlap_start_and_revisions(env):
    only(env, "VEDL.NS")
    first = _days(12)
    env.run(Fake({"VEDL.NS": make_frame(first)}))
    key = "yahoo:VEDL.NS"
    tenth = prices.nth_last_date(env.conn, key, OVERLAP_ROWS)
    assert tenth == "2026-12-03"
    revised = dict(first)
    revised["2026-12-12"] = 999.0  # one changed close
    revised["2026-12-13"] = 150.0  # one new day
    fake = Fake({"VEDL.NS": make_frame({d: v for d, v in revised.items() if d >= tenth})})
    (result,) = env.run(fake)
    assert fake.calls[0][2] == tenth
    assert result.rows_changed == 1 and result.rows_new == 1
    rev = env.conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0]
    assert rev == 1
    assert closes(env.conn, key)["2026-12-12"] == 999.0


def test_nan_close_never_overwrites_or_creates_a_row(env):
    only(env, "VEDL.NS")
    env.run(Fake({"VEDL.NS": make_frame(_days(12))}))
    key = "yahoo:VEDL.NS"
    before = closes(env.conn, key)
    revisions = count(env.conn, "value_revisions")
    frame = make_frame({d: v for d, v in _days(12).items() if d >= "2026-12-03"})
    frame.loc[pd.Timestamp("2026-12-12"), "Close"] = float("nan")
    frame.loc[pd.Timestamp("2026-12-14")] = [float("nan")] * 4 + [0, 0.0, 0.0]
    env.run(Fake({"VEDL.NS": frame}))
    after = closes(env.conn, key)
    assert after == before and "2026-12-14" not in after
    assert count(env.conn, "value_revisions") == revisions


def test_new_split_triggers_one_rebase(env):
    only(env, "VEDL.NS")
    env.run(Fake({"VEDL.NS": make_frame(_days(12))}))
    key = "yahoo:VEDL.NS"
    overlap = {d: v for d, v in _days(12).items() if d >= "2026-12-03"}
    rebased_full = {d: v / 2 for d, v in _days(12).items()}
    fake = Fake({"VEDL.NS": [make_frame(overlap, splits={"2026-12-10": 2.0}), make_frame(rebased_full, splits={"2026-12-10": 2.0})]})
    (result,) = env.run(fake)
    assert len(fake.calls) == 2 and fake.calls[1][2] is None
    assert "re-based after split" in result.message
    assert any(a["kind"] == "split" for a in prices.read_actions(env.conn, key))
    assert closes(env.conn, key)["2026-12-03"] == pytest.approx(103.0 / 2)
    # the re-base fetch was counted through the guard: 3 acquires in total (first run + 2)
    import json
    assert json.loads(env.state_path.read_text())["yahoo"]["count"] == 3


def _rows(prefix_vals):
    return [{"trade_date": d, "close": v} for d, v in prefix_vals]


def test_rebase_needed_ratio_rule():
    stored = _rows([(f"2026-12-0{i}", 100.0 + i) for i in range(1, 6)])
    half = [{"trade_date": r["trade_date"], "close": r["close"] / 2} for r in stored]
    assert rebase_needed(stored, half, [], []) is True
    one_off = [dict(b) for b in half]
    one_off[2]["close"] = one_off[2]["close"] * 1.3
    assert rebase_needed(stored, one_off, [], []) is False
    assert rebase_needed(stored[:2], half[:2], [], []) is False
    same = [dict(r) for r in stored]
    assert rebase_needed(stored, same, [], []) is False
    # a dividend never triggers; a stored split does not trigger again
    div = [{"series_key": "x", "action_date": "2026-12-03", "kind": "dividend", "value": 1.0}]
    assert rebase_needed(stored, same, div, []) is False
    split = [{"series_key": "x", "action_date": "2026-12-03", "kind": "split", "value": 2.0}]
    assert rebase_needed(stored, same, split, split) is False
    assert rebase_needed(stored, same, split, []) is True


def test_half_price_overlap_triggers_rebase_in_step(env):
    only(env, "VEDL.NS")
    env.run(Fake({"VEDL.NS": make_frame(_days(12))}))
    overlap_half = {d: v / 2 for d, v in _days(12).items() if d >= "2026-12-03"}
    full_half = {d: v / 2 for d, v in _days(12).items()}
    fake = Fake({"VEDL.NS": [make_frame(overlap_half), make_frame(full_half)]})
    (result,) = env.run(fake)
    assert len(fake.calls) == 2 and "re-based after split" in result.message


def test_rate_limit_stops_the_rest(env):
    only(env, "INR=X", "HINDALCO.NS", "NATIONALUM.NS")
    fake = Fake({"INR=X": make_frame({"2026-12-01": 85.0}), "HINDALCO.NS": YahooRateLimited("limit"), "NATIONALUM.NS": make_frame({"2026-12-01": 200.0})})
    first, second, third = env.run(fake)
    assert first.status == "ok"
    assert (second.status, second.reason) == ("blocked", "rate_limited")
    assert (third.status, third.reason) == ("blocked", "stopped_after_rate_limited")
    assert [c[0] for c in fake.calls] == ["INR=X", "HINDALCO.NS"]
    assert env.guards["yahoo"].next_allowed_at() > env.clock()


def test_other_error_is_isolated(env):
    only(env, "INR=X", "HINDALCO.NS", "NATIONALUM.NS")
    fake = Fake({"INR=X": make_frame({"2026-12-01": 85.0}), "HINDALCO.NS": ValueError("boom"), "NATIONALUM.NS": make_frame({"2026-12-01": 200.0})})
    first, second, third = env.run(fake)
    assert (first.status, second.status, third.status) == ("ok", "error", "ok")
    assert second.reason == "unexpected_error"


def test_no_data_full_is_empty_overlap_is_not_bad(env):
    only(env, "VEDL.NS")
    (result,) = env.run(Fake({"VEDL.NS": YahooNoData("none")}))
    assert result.status == "empty"
    env.run(Fake({"VEDL.NS": make_frame(_days(12))}))
    (result,) = env.run(Fake({"VEDL.NS": YahooNoData("none")}))
    assert result.status == "ok" and result.rows_fetched == 0


def test_blocked_guard_marks_blocked_without_fetch(env):
    only(env, "VEDL.NS")
    env.guards["yahoo"].record_block("test")
    fake = Fake()
    (result,) = env.run(fake)
    assert (result.status, result.reason) == ("blocked", "guard_refused")
    assert fake.calls == []
