"""The Yahoo step: every enabled Yahoo instrument in the watchlist, each isolated (DATA-04).

For one ticker: the first fetch takes the whole history (period max); every later fetch starts at
the ticker's 10th most recent stored trade date (D-08), so a missing latest Close is filled and a
corrected value is revised once and logged in value_revisions. A NaN Close never makes a price row
and never overwrites a stored value. Real Close, Open, High, Low and Volume are stored; dividends
and splits go to corporate_actions; Adj Close is never stored (D-05).

Yahoo rewrites the whole past when a split happens, so the overlap is checked before it is stored:
a split not yet stored, or a constant stored/fetched price ratio on the overlap, triggers one full
re-fetch of that ticker in the same run, reported as "re-based after split". A one-time burst of
value_revisions rows per split is accepted (rare).

A Yahoo rate limit starts a block on the yahoo guard; the remaining tickers are reported blocked
and are not asked. One failing ticker never stops the others. Every outcome comes back as a
StepResult; nothing here raises to the caller for a single bad ticker. No raw file is saved (there
is no HTTP body to keep).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import math
import time
from datetime import datetime

from mcx_research.loaders.rate_guard import IST, GuardRefused
from mcx_research.loaders.yahoo import (
    YahooFetchError,
    YahooNoData,
    YahooRateLimited,
    frame_to_rows,
    validate_symbol,
)
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.runlog import one_line
from mcx_research.store import prices, series
from mcx_research.store.watchlist import WatchItem, enabled_items

OVERLAP_ROWS = 10  # D-08: refetch from the 10th most recent stored trade date
MIN_OVERLAP_FOR_RATIO = 3
RATIO_REL_TOL = 1e-6
RATIO_MIN_DEVIATION = 0.005


def _same_split(a: float, b: float) -> bool:
    return math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-9)


def rebase_needed(stored_rows: list[dict], fetched_bars: list[dict], fetched_actions: list[dict], stored_actions: list[dict]) -> bool:
    """True when Yahoo's history was re-based: a new split, or a constant price ratio on the overlap.

    A split in the fetched actions that is not among the stored splits (same date and value) means
    yes. Otherwise at least 3 overlapping dates must all show the same stored/fetched close ratio k
    (relative tolerance 1e-6) with abs(k - 1) > 0.005. Dividends never trigger a re-base.
    """
    stored_splits = [(a["action_date"], a["value"]) for a in stored_actions if a.get("kind") == "split"]
    for action in fetched_actions:
        if action.get("kind") != "split" or action.get("value") is None:
            continue
        if not any(d == action["action_date"] and v is not None and _same_split(v, action["value"]) for d, v in stored_splits):
            return True

    fetched = {b["trade_date"]: b["close"] for b in fetched_bars if b.get("close")}
    ratios = []
    for row in stored_rows:
        new = fetched.get(row["trade_date"])
        old = row.get("close")
        if new and old:
            ratios.append(float(old) / float(new))
    if len(ratios) < MIN_OVERLAP_FOR_RATIO:
        return False
    k = ratios[0]
    if abs(k - 1.0) <= RATIO_MIN_DEVIATION:
        return False
    return all(math.isclose(r, k, rel_tol=RATIO_REL_TOL) for r in ratios)


def _today_ist(ctx: RunContext):
    return datetime.fromtimestamp(ctx.clock(), IST).date()


def _fetcher(ctx: RunContext):
    if ctx.yahoo_history is not None:
        return ctx.yahoo_history
    from mcx_research.loaders.yahoo import fetch_daily  # lazy: no yfinance import until needed

    return fetch_daily


def _run_item(ctx: RunContext, item: WatchItem) -> StepResult:
    symbol = str(item.params.get("symbol") or "")
    result = StepResult(source="yahoo", status="ok", item_id=item.item_id, label=symbol)
    try:
        validate_symbol(symbol)
    except ValueError as exc:
        result.status, result.reason, result.message = "error", "invalid_symbol", one_line(exc)
        return result

    series_key = f"yahoo:{symbol}"
    row = series.ensure_series(ctx.conn, series_key, symbol, "yahoo")
    tz = row.get("exchange_tz") or "Asia/Kolkata"
    fetch = _fetcher(ctx)
    today = _today_ist(ctx)
    start = prices.nth_last_date(ctx.conn, series_key, OVERLAP_ROWS)
    full = start is None

    def pull(from_date: str | None):
        ctx.guards["yahoo"].acquire()
        df = fetch(symbol, tz, start=from_date)
        return frame_to_rows(df, series_key, today)

    try:
        bars, actions, warnings = pull(start)
    except YahooNoData as exc:
        if full:
            result.status, result.reason, result.message = "empty", exc.reason, one_line(exc)
        else:
            result.rows_fetched = result.rows_new = result.rows_changed = 0
            result.message = "no new rows from Yahoo"
        return result

    rebased = False
    if not full and rebase_needed(
        prices.read_series(ctx.conn, series_key, start=start),
        bars,
        actions,
        prices.read_actions(ctx.conn, series_key),
    ):
        try:
            bars, actions, warnings = pull(None)
        except YahooNoData as exc:
            result.status, result.reason, result.message = "error", exc.reason, one_line(f"re-base fetch failed: {exc}")
            return result
        rebased = True

    bar_report = prices.store_bars(ctx.conn, bars, run_id=ctx.run_id)
    action_report = prices.store_actions(ctx.conn, actions, run_id=ctx.run_id)
    result.rows_fetched = len(bars)
    result.rows_new = bar_report.inserted
    result.rows_changed = bar_report.filled + bar_report.revised
    if bars:
        result.min_date, result.max_date = bars[0]["trade_date"], bars[-1]["trade_date"]
    notes = []
    if rebased:
        notes.append("re-based after split")
    if action_report.inserted:
        notes.append(f"{action_report.inserted} new corporate action(s)")
    notes.extend(warnings)
    if notes:
        result.message = one_line("; ".join(notes))
    return result


def run_yahoo(ctx: RunContext) -> list[StepResult]:
    """Run every enabled Yahoo instrument; one StepResult per ticker, in watchlist order."""
    results: list[StepResult] = []
    rate_limited = False
    for item in enabled_items(ctx.conn, "instrument", "yahoo"):
        symbol = str(item.params.get("symbol") or "")
        started = time.monotonic()
        try:
            if rate_limited:
                result = StepResult(
                    source="yahoo", status="blocked", reason="stopped_after_rate_limited",
                    message="Yahoo rate-limited earlier in this run; not asked",
                    item_id=item.item_id, label=symbol,
                )
            else:
                result = _run_item(ctx, item)
        except YahooRateLimited as exc:
            rate_limited = True
            try:
                ctx.guards["yahoo"].record_block("rate_limited")
            except Exception:  # recording the block must not hide the outcome
                ctx.log.warning("could not record the yahoo block")
            result = StepResult(
                source="yahoo", status="blocked", reason="rate_limited", message=one_line(exc),
                item_id=item.item_id, label=symbol,
            )
        except GuardRefused as exc:
            result = StepResult(
                source="yahoo", status="blocked", reason="guard_refused", message=one_line(exc),
                item_id=item.item_id, label=symbol,
            )
        except YahooFetchError as exc:
            result = StepResult(
                source="yahoo", status="error", reason=exc.reason, message=one_line(exc),
                item_id=item.item_id, label=symbol,
            )
        except Exception as exc:
            result = StepResult(
                source="yahoo", status="error", reason="unexpected_error",
                message=one_line(f"{type(exc).__name__}: {exc}"), item_id=item.item_id, label=symbol,
            )
        result.duration_ms = int((time.monotonic() - started) * 1000)
        ctx.log.info(
            "yahoo %s: %s%s rows_new=%s", one_line(symbol, 40), result.status,
            f" ({result.reason})" if result.reason else "", result.rows_new,
        )
        results.append(result)
    return results
