"""The nightly MCX bhavcopy step: today's snapshot, raw page first, validated, stored (D-02).

One StepResult per run. The order of work is fixed:

1. skip when no MCX instrument is enabled;
2. skip when the expected session (the latest weekday before today, IST) is already stored
   (D-09), so the 14:00, 20:30 and log-on runs cost MCX nothing;
3. skip when three fetches already showed no new date today;
4. refuse (without a request) while the MCX guard is cooling down or has fewer than two
   requests left today;
5. one warm-up plus one page request through the shared guard and fetcher, never retried;
6. save the raw page gzipped BEFORE parsing (D-05), then validate it with ``parse_page``;
7. store every FUTCOM row (D-04) and log weekdays that look missed (D-02).

A 403, a 404 or a page without the bhavcopy-data div starts the long MCX cooldown; 429, 5xx,
a timeout or a connection error start the short one. Either way ``ctx.mcx_stopped`` is set and
the rest of the run (the feeds) goes on.

No SQL here: storage is in ``store/futures.py`` and ``store/runs.py``.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

from mcx_research import paths
from mcx_research.loaders.guards import MCX_SOFT_COOLDOWN_S
from mcx_research.loaders.http_fetch import fetch, is_mcx_url
from mcx_research.loaders.mcx_bhavcopy import BhavcopyValidationError, parse_page
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.rawstore import save_gz
from mcx_research.pipeline.runlog import one_line
from mcx_research.store.futures import latest_trade_date, stored_days, store_snapshot
from mcx_research.store.runs import count_fetches_since
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import enabled_items

__all__ = [
    "BHAVCOPY_PAGE_URL",
    "MAX_NO_NEW_DATE_FETCHES_PER_DAY",
    "MIN_REQUESTS_LEFT",
    "PAGE_HEADERS",
    "PAGE_TIMEOUT_S",
    "expected_session",
    "possible_gap_days",
    "run_bhavcopy",
]

IST = ZoneInfo("Asia/Kolkata")

SOURCE = "mcx_bhavcopy"
BHAVCOPY_PAGE_URL = "https://www.mcxindia.com/market-data/bhavcopy"
# Same values as MCX_BHAV_HEADERS in scripts/source_spike.py (the proven spike request).
PAGE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": BHAVCOPY_PAGE_URL,
}
PAGE_TIMEOUT_S = 120  # the page is about 7 MB (RESEARCH Pitfall 14)
# One fetch that still shows a stored date per D-09 slot (14:00, 20:30, log-on); three stale
# fetches cost 6 of the 12 daily MCX requests (a fetch is a warm-up plus a page).
MAX_NO_NEW_DATE_FETCHES_PER_DAY = 3
MIN_REQUESTS_LEFT = 2  # a warm-up and the page
MAX_GAP_DAYS_SHOWN = 10


def expected_session(today: date) -> date:
    """The latest weekday strictly before ``today``: the session the page should now show."""
    day = today - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def possible_gap_days(
    previous: str | None, new: str, *, known_no_data: set[str] | frozenset[str] = frozenset()
) -> list[str]:
    """Weekdays strictly between two snapshot dates, minus dates known to have had no data.

    There is no trading calendar yet, so weekday holidays are listed too. ``previous`` is
    None for the very first snapshot: nothing precedes it, so no gap is reported.
    """
    if previous is None:
        return []
    first = date.fromisoformat(previous)
    last = date.fromisoformat(new)
    days: list[str] = []
    day = first + timedelta(days=1)
    while day < last:
        if day.weekday() < 5 and day.isoformat() not in known_no_data:
            days.append(day.isoformat())
        day += timedelta(days=1)
    return days


def _gap_text(days: list[str]) -> str:
    shown = ", ".join(days[:MAX_GAP_DAYS_SHOWN])
    if len(days) > MAX_GAP_DAYS_SHOWN:
        shown += f" and {len(days) - MAX_GAP_DAYS_SHOWN} more"
    return (
        f"possible missed trading days (weekday holidays included): {shown}; "
        "manual bhavcopy CSV import is the fallback (D-02)"
    )


def _result(status: str, reason: str | None = None, message: str | None = None, **fields) -> StepResult:
    return StepResult(source=SOURCE, status=status, reason=reason, message=message, **fields)


def _stop(ctx: RunContext, result: StepResult) -> StepResult:
    """A non-ok MCX outcome: nothing else in this run may ask MCX again."""
    ctx.mcx_stopped = True
    return result


def _failure(ctx: RunContext, fetched) -> StepResult:
    """Map a failed page fetch to its block record and StepResult (WR-06)."""
    mcx = ctx.guards["mcx"]
    if fetched.cooldown == "hard":
        reason = f"http_{fetched.status}" if fetched.status is not None else "html_instead_of_page"
        mcx.record_block(reason)
        return _stop(ctx, _result(
            "blocked", reason, fetched.note, http_status=fetched.status,
        ))
    if fetched.cooldown == "soft":
        if fetched.outcome in ("timeout", "disallowed_redirect", "too_many_redirects"):
            reason = fetched.outcome
        elif fetched.status is not None:
            reason = f"http_{fetched.status}"
        else:
            reason = "connection_error"
        mcx.record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)
        return _stop(ctx, _result("error", reason, fetched.note, http_status=fetched.status))
    if fetched.outcome == "http_error" and fetched.status is not None:
        reason = f"http_{fetched.status}"
    elif fetched.outcome == "empty":
        reason = "empty_body"
    else:
        reason = fetched.outcome or "fetch_failed"
    return _stop(ctx, _result("error", reason, fetched.note, http_status=fetched.status))


def run_bhavcopy(ctx: RunContext) -> list[StepResult]:
    """Fetch, archive, validate and store today's bhavcopy snapshot. Exactly one StepResult."""
    return [_run(ctx)]


def _run(ctx: RunContext) -> StepResult:
    # (1) nothing to collect when no MCX instrument is switched on
    if not enabled_items(ctx.conn, "instrument", "mcx"):
        return _result("skipped", "no_enabled_mcx_item", "no enabled MCX instrument in the watchlist")

    now = ctx.clock()
    today = datetime.fromtimestamp(now, IST).date()

    # (2) D-09: the expected session is already stored, so MCX is not asked at all
    latest = latest_trade_date(ctx.conn)
    expected = expected_session(today)
    if latest is not None and latest >= expected.isoformat():
        return _result(
            "skipped", "snapshot_stored",
            f"snapshot for {latest} is stored (expected session {expected.isoformat()})",
        )

    # (3) a page that still shows an old date is a fetch with no new date; three per IST day
    midnight_ist = datetime.combine(today, dtime(0, 0), tzinfo=IST)
    if (
        count_fetches_since(
            ctx.conn, source=SOURCE, reason="no_new_date", since_utc=utc_text(midnight_ist)
        )
        >= MAX_NO_NEW_DATE_FETCHES_PER_DAY
    ):
        return _result(
            "skipped", "no_new_date_cap",
            f"{MAX_NO_NEW_DATE_FETCHES_PER_DAY} fetches today already showed no new date",
        )

    mcx = ctx.guards["mcx"]
    try:
        # (4) refuse before any request
        left = mcx.remaining_today()
        if left is not None and left < MIN_REQUESTS_LEFT:
            return _stop(ctx, _result(
                "blocked", "daily_cap",
                f"{left} MCX request(s) left today; a fetch needs {MIN_REQUESTS_LEFT}",
            ))
        allowed_at = mcx.next_allowed_at()
        if allowed_at > ctx.clock():
            wait = int(allowed_at - ctx.clock())
            return _stop(ctx, _result(
                "blocked", "guard_cooldown", f"MCX guard is cooling down for about {wait} s",
            ))

        # (5) one warm-up (counted first, as the spike runner does), one page GET, no retry
        mcx.acquire()
        try:
            session = ctx.mcx_session()
        except GuardRefused:
            raise
        except Exception as exc:
            mcx.record_block("session_failed", cooldown_s=MCX_SOFT_COOLDOWN_S)
            return _stop(ctx, _result(
                "error", "session_failed", one_line(f"{type(exc).__name__}: {exc}"),
            ))
        fetched = fetch(
            session,
            BHAVCOPY_PAGE_URL,
            headers=PAGE_HEADERS,
            expect="html",
            timeout=PAGE_TIMEOUT_S,
            allowed=is_mcx_url,
            max_hops=0,
            before_request=mcx.acquire,
        )
    except GuardRefused as exc:
        return _stop(ctx, _result("blocked", "guard_refused", one_line(exc)))

    # (6) failed fetch: record the right block and stop asking MCX in this run
    if fetched.outcome != "ok":
        return _failure(ctx, fetched)

    # (7) raw page first (D-05); only then parse
    root = ctx.raw_root if ctx.raw_root is not None else paths.RAW_DIR
    try:
        raw_file, raw_sha256 = save_gz(
            fetched.body, root=root, now=datetime.fromtimestamp(now, timezone.utc)
        )
    except OSError as exc:
        return _stop(ctx, _result(
            "error", "raw_save_failed", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status,
        ))
    try:
        snapshot = parse_page(fetched.body, today=today)
    except BhavcopyValidationError as exc:
        if exc.reason == "no_bhavcopy_div":
            mcx.record_block("no_bhavcopy_div")
            return _stop(ctx, _result(
                "blocked", exc.reason, one_line(exc.message),
                http_status=fetched.status, raw_file=raw_file,
            ))
        return _stop(ctx, _result(
            "error", exc.reason, one_line(exc.message), http_status=fetched.status, raw_file=raw_file,
        ))
    except Exception as exc:
        return _stop(ctx, _result(
            "error", "parse_error", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status, raw_file=raw_file,
        ))

    # (8) an already stored date: a fetch with no new date; storing again is idempotent and
    # picks up corrected values (N1)
    if latest is not None and snapshot.trade_date <= latest:
        report = store_snapshot(
            ctx.conn, snapshot, raw_file=raw_file, raw_sha256=raw_sha256, run_id=ctx.run_id
        )
        return _result(
            "ok", "no_new_date",
            f"page still shows {snapshot.trade_date}, already stored (latest stored {latest})",
            http_status=fetched.status, rows_fetched=snapshot.futcom_count,
            rows_new=report.inserted, rows_changed=report.revised,
            min_date=snapshot.trade_date, max_date=snapshot.trade_date, raw_file=raw_file,
        )

    # (9) a new session: store it, then say which weekdays between look missed
    report = store_snapshot(
        ctx.conn, snapshot, raw_file=raw_file, raw_sha256=raw_sha256, run_id=ctx.run_id
    )
    parts: list[str] = []
    if latest is not None:
        known_no_data = stored_days(ctx.conn, latest, statuses={"no_data"})
        gap = possible_gap_days(latest, snapshot.trade_date, known_no_data=known_no_data)
        if gap:
            parts.append(_gap_text(gap))
    parts.extend(snapshot.warnings)
    return _result(
        "ok", None, "; ".join(parts) or None,
        http_status=fetched.status, rows_fetched=snapshot.futcom_count,
        rows_new=report.inserted, rows_changed=report.revised,
        min_date=snapshot.trade_date, max_date=snapshot.trade_date, raw_file=raw_file,
    )
