"""The MCX spot step: a ledgered two-chunk backfill from 2005, then a nightly 14-day window.

Order of work in ``run_spot``:

1. skip when no ALUMINIUM MCX instrument is enabled, or when an earlier step already stopped MCX;
2. the backfill (D-03): the archive is asked as two proven ranges, 2005-01-01..2015-12-31 and
   2016-01-01..today (IST), never one combined range. MCX returns nothing before 2005-11-08, so
   the first range simply starts early (recorded assumption). Each chunk is saved raw (gzipped)
   BEFORE it is parsed, stored in one transaction by ``store_sessions``, and only then written to
   the ``history_backfill`` ledger. A crash between the two leaves a chunk to repeat harmlessly
   (the upsert is fill-only), and a crash after chunk 1 resumes at chunk 2 only;
3. the nightly window (D-01), only when no chunk was fetched in this run: the archive for
   ``latest stored date - 14 days`` .. today, so a missed night heals itself and a late
   correction is revised (and logged by the upsert).

Every request goes through the shared MCX ``RateGuard`` (10 s apart, 12 a day), the session
warm-up included, and the budget is checked before the first request. mcx-data's own fetch
functions are never called: their internal retries would bypass the daily cap. The recent-spot
endpoint is never used for storage (its change values differ from the archive's).

A block, an error or an empty answer sets ``ctx.mcx_stopped`` so the feeds still run and the
next run resumes at the same chunk. HTML, 403 and 404 start the long cooldown; 429, 5xx, a
timeout or a connection error start the short one.

Recorded assumptions:
- A5: the window is 14 days (``NIGHTLY_WINDOW_DAYS``), enough to cover a missed week and a late
  correction while staying one request.
- A6: the window is due after 18:30 IST (MCX publishes the day's last session by then) when no
  window fetch succeeded today, or at any hour when the latest stored date is older than the
  expected session (the latest weekday before today). One successful window fetch ends the day.

No SQL here: storage is in ``store/spot.py``, ``store/series.py`` and ``store/runs.py``.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import json
from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

from mcx_research import paths
from mcx_research.loaders.guards import MCX_SOFT_COOLDOWN_S
from mcx_research.loaders.http_fetch import fetch, is_mcx_url
from mcx_research.loaders.mcx_spot import SpotValidationError, parse_archive
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.pipeline.bhavcopy import expected_session
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.rawstore import save_gz
from mcx_research.pipeline.runlog import one_line
from mcx_research.store.runs import count_fetches_since
from mcx_research.store.series import backfill_done, record_chunk
from mcx_research.store.spot import latest_spot_date, store_sessions
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import enabled_items

__all__ = [
    "BACKFILL_SOURCE",
    "CHUNKS",
    "NIGHTLY_WINDOW_DAYS",
    "SERIES_KEY",
    "SOURCE",
    "SPOT_URL",
    "run_spot",
]

IST = ZoneInfo("Asia/Kolkata")

SOURCE = "mcx_spot"
BACKFILL_SOURCE = "mcx_spot_backfill"
PRODUCT = "ALUMINIUM"
SERIES_KEY = "mcx_spot:ALUMINIUM"
SPOT_URL = "https://www.mcxindia.com/GetSpotMarketArchive"
SPOT_PAGE = "https://www.mcxindia.com/market-data/spot-market-price"
# D-03: two requested ranges. None means "today IST". Earliest date MCX returns is 2005-11-08.
CHUNKS = (("2005-01-01", "2015-12-31"), ("2016-01-01", None))
NIGHTLY_WINDOW_DAYS = 14
WINDOW_DUE_AFTER = dtime(18, 30)  # IST (assumption A6)
WINDOW_OK_REASON = "window_refreshed"
DATE_FORMAT = "%d/%m/%Y"
TIMEOUT_S = 60
HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": SPOT_PAGE,
}


def _result(source: str, label: str | None, status: str, reason: str | None = None,
            message: str | None = None, **fields) -> StepResult:
    return StepResult(source=source, label=label, status=status, reason=reason, message=message, **fields)


def _stop(ctx: RunContext, result: StepResult) -> StepResult:
    """A non-ok MCX outcome: nothing else in this run may ask MCX again."""
    ctx.mcx_stopped = True
    return result


def _failure(ctx: RunContext, source: str, label: str, fetched) -> StepResult:
    """Map a failed fetch to its block record and StepResult (same mapping as the bhavcopy step)."""
    mcx = ctx.guards["mcx"]
    if fetched.cooldown == "hard":
        reason = f"http_{fetched.status}" if fetched.status is not None else "html_instead_of_json"
        mcx.record_block(reason)
        return _stop(ctx, _result(source, label, "blocked", reason, fetched.note, http_status=fetched.status))
    if fetched.cooldown == "soft":
        if fetched.outcome in ("timeout", "disallowed_redirect", "too_many_redirects"):
            reason = fetched.outcome
        elif fetched.status is not None:
            reason = f"http_{fetched.status}"
        else:
            reason = "connection_error"
        mcx.record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)
        return _stop(ctx, _result(source, label, "error", reason, fetched.note, http_status=fetched.status))
    if fetched.outcome == "http_error" and fetched.status is not None:
        reason = f"http_{fetched.status}"
    elif fetched.outcome == "empty":
        reason = "empty_body"
    else:
        reason = fetched.outcome or "fetch_failed"
    return _stop(ctx, _result(source, label, "error", reason, fetched.note, http_status=fetched.status))


def _fetch_and_store(
    ctx: RunContext, source: str, from_iso: str, to_iso: str, *, empty_reason: str
) -> tuple[StepResult, int | None]:
    """One archive request, raw first, parse, one-transaction store.

    Returns (result, rows_stored); rows_stored is None unless the result is ok. The caller
    writes the ledger row (chunks only) after this returns.
    """
    label = f"{from_iso}..{to_iso}"
    mcx = ctx.guards["mcx"]
    try:
        if not ctx.has_mcx_session:
            # building the session makes the real warm-up GET: count and space it first
            mcx.acquire()
            try:
                session = ctx.mcx_session()
            except GuardRefused:
                raise
            except Exception as exc:
                mcx.record_block("session_failed", cooldown_s=MCX_SOFT_COOLDOWN_S)
                return _stop(ctx, _result(
                    source, label, "error", "session_failed", one_line(f"{type(exc).__name__}: {exc}"),
                )), None
        else:
            session = ctx.mcx_session()
        params = {
            "Product": PRODUCT,
            "Location": "ALL",
            "fromDate": date.fromisoformat(from_iso).strftime(DATE_FORMAT),
            "toDate": date.fromisoformat(to_iso).strftime(DATE_FORMAT),
            "Session": "0",
            "culture": "en",
        }
        fetched = fetch(
            session, SPOT_URL, params=params, headers=HEADERS, expect="json", timeout=TIMEOUT_S,
            allowed=is_mcx_url, max_hops=0, before_request=mcx.acquire,
        )
    except GuardRefused as exc:
        return _stop(ctx, _result(source, label, "blocked", "guard_refused", one_line(exc))), None
    if fetched.outcome != "ok":
        return _failure(ctx, source, label, fetched), None

    # raw body first (D-05); nothing is written to the database before this succeeds
    root = ctx.raw_root if ctx.raw_root is not None else paths.RAW_DIR
    try:
        raw_file, _sha = save_gz(
            fetched.body, root=root, subdir="mcx_spot", stem=f"spot_archive_{from_iso}_{to_iso}",
            suffix=".json.gz", now=datetime.fromtimestamp(ctx.clock(), timezone.utc),
        )
    except OSError as exc:
        return _stop(ctx, _result(
            source, label, "error", "raw_save_failed", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status,
        )), None
    try:
        rows, warnings = parse_archive(json.loads(fetched.body), PRODUCT)
    except SpotValidationError as exc:
        mcx.record_block(exc.reason)
        return _stop(ctx, _result(
            source, label, "blocked", exc.reason, one_line(exc.message),
            http_status=fetched.status, raw_file=raw_file,
        )), None
    except Exception as exc:
        return _stop(ctx, _result(
            source, label, "error", "parse_error", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status, raw_file=raw_file,
        )), None
    if not rows:
        return _stop(ctx, _result(
            source, label, "empty", empty_reason,
            one_line("; ".join(["MCX answered with no ALUMINIUM sessions", *warnings])),
            http_status=fetched.status, rows_fetched=0, raw_file=raw_file,
        )), None

    report = store_sessions(ctx.conn, rows, run_id=ctx.run_id)
    dates = [r["ist_date"] for r in rows]
    result = _result(
        source, label, "ok", None, one_line("; ".join(warnings)) if warnings else None,
        http_status=fetched.status, rows_fetched=len(rows), rows_new=report.inserted,
        rows_changed=report.revised + report.filled, min_date=min(dates), max_date=max(dates),
        raw_file=raw_file,
    )
    return result, len(rows)


def _budget_block(ctx: RunContext, source: str, label: str | None, needed: int) -> StepResult | None:
    """A blocked result when the guard cannot cover ``needed`` requests, else None."""
    mcx = ctx.guards["mcx"]
    left = mcx.remaining_today()
    if left is not None and left < needed:
        return _stop(ctx, _result(
            source, label, "blocked", "daily_cap",
            f"{left} MCX request(s) left today; this needs {needed}",
        ))
    allowed_at = mcx.next_allowed_at()
    if allowed_at > ctx.clock():
        wait = int(allowed_at - ctx.clock())
        return _stop(ctx, _result(
            source, label, "blocked", "guard_cooldown", f"MCX guard is cooling down for about {wait} s",
        ))
    return None


def _backfill(ctx: RunContext, today: date) -> tuple[list[StepResult], int]:
    """Fetch the chunks that have no ledger row. Returns (results, chunks fetched)."""
    pending = []
    for start, end in CHUNKS:
        if not backfill_done(ctx.conn, SERIES_KEY, start):
            pending.append((start, end or today.isoformat()))
    if not pending:
        return [], 0
    needed = len(pending) + (0 if ctx.has_mcx_session else 1)  # the warm-up is a counted request
    blocked = _budget_block(ctx, BACKFILL_SOURCE, f"{pending[0][0]}..{pending[0][1]}", needed)
    if blocked is not None:
        return [blocked], 0

    results: list[StepResult] = []
    fetched_count = 0
    for start, end in pending:
        result, stored = _fetch_and_store(ctx, BACKFILL_SOURCE, start, end, empty_reason="empty_chunk")
        results.append(result)
        if stored is None:
            break
        record_chunk(ctx.conn, SERIES_KEY, start, end, stored, result.raw_file, ctx.run_id)
        fetched_count += 1
    return results, fetched_count


def _window_due(ctx: RunContext, now_ist: datetime) -> bool:
    today = now_ist.date()
    midnight_ist = datetime.combine(today, dtime(0, 0), tzinfo=IST)
    if count_fetches_since(
        ctx.conn, source=SOURCE, reason=WINDOW_OK_REASON, since_utc=utc_text(midnight_ist)
    ) > 0:
        return False
    latest = latest_spot_date(ctx.conn, PRODUCT)
    if latest is None or latest < expected_session(today).isoformat():
        return True
    return now_ist.time() >= WINDOW_DUE_AFTER


def _window(ctx: RunContext, now_ist: datetime) -> StepResult:
    today = now_ist.date()
    if not _window_due(ctx, now_ist):
        return _result(SOURCE, None, "skipped", "not_due", "the nightly window is not due")
    latest = latest_spot_date(ctx.conn, PRODUCT)
    start = (
        (date.fromisoformat(latest) - timedelta(days=NIGHTLY_WINDOW_DAYS)).isoformat()
        if latest is not None else CHUNKS[1][0]
    )
    label = f"{start}..{today.isoformat()}"
    blocked = _budget_block(ctx, SOURCE, label, 1 if ctx.has_mcx_session else 2)
    if blocked is not None:
        return blocked
    result, _stored = _fetch_and_store(ctx, SOURCE, start, today.isoformat(), empty_reason="empty_window")
    if result.status == "ok":
        result.reason = WINDOW_OK_REASON
    return result


def run_spot(ctx: RunContext) -> list[StepResult]:
    """Backfill the two chunks not yet done, else refresh the nightly window when due."""
    if not enabled_items(ctx.conn, "instrument", "mcx") or not any(
        str(item.params.get("symbol", "")).upper() == PRODUCT
        for item in enabled_items(ctx.conn, "instrument", "mcx")
    ):
        return [_result(SOURCE, None, "skipped", "no_enabled_mcx_item",
                        "no enabled MCX ALUMINIUM instrument in the watchlist")]
    if ctx.mcx_stopped:
        return [_result(SOURCE, None, "skipped", "mcx_stopped",
                        "an earlier MCX step failed in this run")]

    now_ist = datetime.fromtimestamp(ctx.clock(), IST)
    results: list[StepResult] = []
    try:
        chunk_results, fetched_count = _backfill(ctx, now_ist.date())
        results.extend(chunk_results)
    except Exception as exc:  # a database or disk failure must not hide what already happened
        ctx.mcx_stopped = True
        results.append(_result(
            BACKFILL_SOURCE, None, "error", "spot_crashed", one_line(f"{type(exc).__name__}: {exc}")
        ))
        return results
    if ctx.mcx_stopped or fetched_count:
        return results  # chunk 2 already reaches today, or MCX is stopped
    try:
        results.append(_window(ctx, now_ist))
    except Exception as exc:
        ctx.mcx_stopped = True
        results.append(_result(
            SOURCE, None, "error", "spot_crashed", one_line(f"{type(exc).__name__}: {exc}")
        ))
    return results
