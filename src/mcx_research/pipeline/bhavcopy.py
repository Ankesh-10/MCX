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
8. the 30-day catch-up (D-02, D-03), a few past dates through the date-wise endpoint, newest
   first, inside the MCX request budget (``run_catchup``): after a NEW snapshot was stored, and
   (Ankesh, 2026-12-16, 02-REVIEW WR-06) on the later daily runs whose page step skipped with
   ``snapshot_stored``, so the budget of the day is used and a backlog drains faster. At most 4
   per run and never more than the 12 MCX requests of the IST day (the RateGuard cap), with the
   same reserve, spacing and cooldowns. The D-01 retry on 2026-12-15 showed that endpoint
   answers past dates, so it is built.

A 403, a 404 or a page without the bhavcopy-data div starts the long MCX cooldown; 429, 5xx,
a timeout or a connection error start the short one. Either way ``ctx.mcx_stopped`` is set and
the rest of the run (the feeds) goes on. The catch-up follows the same etiquette and never
asks twice for one date in a run.

No SQL here: storage is in ``store/futures.py`` and ``store/runs.py``.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

from mcx_research import paths
from mcx_research.loaders.guards import MCX_SOFT_COOLDOWN_S
from mcx_research.loaders.http_fetch import fetch, is_mcx_url
from mcx_research.loaders.mcx_bhavcopy import (
    EMPTY_FAILED_REASON,
    PER_DATE_REASONS,
    BhavcopyValidationError,
    parse_page,
    parse_past_response,
)
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.rawstore import save_gz
from mcx_research.pipeline.runlog import one_line
from mcx_research.store.futures import (
    latest_trade_date,
    record_no_data,
    record_unusable,
    store_snapshot,
    stored_days,
    unusable_attempts,
)
from mcx_research.store.runs import count_fetches_since
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import enabled_items

__all__ = [
    "BHAVCOPY_PAGE_URL",
    "CATCHUP_MAX_PER_RUN",
    "CATCHUP_RESERVE",
    "CATCHUP_SOURCE",
    "CATCHUP_WINDOW_DAYS",
    "MAX_NO_NEW_DATE_FETCHES_PER_DAY",
    "MIN_REQUESTS_LEFT",
    "PAGE_HEADERS",
    "PAGE_TIMEOUT_S",
    "PAST_URL",
    "catchup_candidates",
    "retryable_unusable",
    "expected_session",
    "possible_gap_days",
    "run_bhavcopy",
    "run_catchup",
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

# D-03 catch-up. The endpoint, parameter names and the dd/mm/yyyy format are exactly what the
# 2026-12-15 retry used (docs/sources/mcx_bhavcopy.md, "Retry result").
CATCHUP_SOURCE = "mcx_bhavcopy_catchup"
CATCHUP_WINDOW_DAYS = 30
CATCHUP_MAX_PER_RUN = 4
CATCHUP_RESERVE = 2  # requests kept back for a later page fetch or a manual probe
# 02-REVIEW WR-01: an unusable answer (truncated, wrong day, odd format) may be a passing server
# problem, so the date is asked again after a few days, a few times, before it is given up.
UNUSABLE_RETRY_AFTER_DAYS = 3
UNUSABLE_MAX_ATTEMPTS = 3
PAST_URL = BHAVCOPY_PAGE_URL + "/GetDateWiseBhavCopy"
PAST_INSTRUMENT = "FUTCOM"
PAST_DATE_FORMAT = "%d/%m/%Y"
PAST_HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": BHAVCOPY_PAGE_URL,
}
PAST_TIMEOUT_S = 60  # the answer is about 57 KB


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
    """Fetch, archive, validate and store today's snapshot, then catch up on missed past dates.

    The first result is the page; the catch-up results, if any, follow it. The catch-up runs
    after a NEW snapshot and on a run whose page step skipped because today's snapshot is
    already stored (``snapshot_stored``; Ankesh, 2026-12-16, WR-06). It never runs when the page
    step failed, was blocked, showed no new date or skipped for any other reason, nor while the
    MCX guard is cooling down or ``ctx.mcx_stopped`` is set.
    """
    page = _run(ctx)
    results = [page]
    new_snapshot = page.status == "ok" and page.reason is None
    later_run = page.status == "skipped" and page.reason == "snapshot_stored"
    if (new_snapshot or later_run) and not ctx.mcx_stopped:
        today = datetime.fromtimestamp(ctx.clock(), IST).date()
        try:
            if later_run and ctx.guards["mcx"].next_allowed_at() > ctx.clock():
                return results  # MCX is cooling down from an earlier run: ask nothing
            catchup = run_catchup(ctx, today)
            if later_run:
                # nothing to ask on a later run: the old-gap note was already logged by the first run
                catchup = [r for r in catchup if r.reason != "no_candidates"]
            results.extend(catchup)
        except Exception as exc:  # the page result must survive whatever the catch-up does
            ctx.mcx_stopped = True
            results.append(StepResult(
                source=CATCHUP_SOURCE, status="error", reason="catchup_crashed",
                message=one_line(f"{type(exc).__name__}: {exc}"),
            ))
    return results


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
            rows_new=report.inserted, rows_changed=report.revised + report.filled,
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
        rows_new=report.inserted, rows_changed=report.revised + report.filled,
        min_date=snapshot.trade_date, max_date=snapshot.trade_date, raw_file=raw_file,
    )


# --------------------------------------------------------------------------- #
# D-03: the 30-day catch-up through the date-wise endpoint
# --------------------------------------------------------------------------- #


def catchup_candidates(
    today: date, stored: set[str], window_days: int = CATCHUP_WINDOW_DAYS
) -> list[date]:
    """Weekdays from ``today - window_days`` up to yesterday that have no ledger row, newest first.

    ``stored`` holds the ledger dates not to ask (stored, no_data, and unusable dates that are
    not due a retry; see ``retryable_unusable``). Newest first closes the gaps nearest current data.
    """
    days: list[date] = []
    day = today - timedelta(days=1)
    first = today - timedelta(days=window_days)
    while day >= first:
        if day.weekday() < 5 and day.isoformat() not in stored:
            days.append(day)
        day -= timedelta(days=1)
    return days


def retryable_unusable(conn, today: date) -> set[str]:
    """Unusable dates due another attempt: fewer than UNUSABLE_MAX_ATTEMPTS so far, and the last
    one at least UNUSABLE_RETRY_AFTER_DAYS before ``today`` (02-REVIEW WR-01)."""
    due: set[str] = set()
    for iso, (attempts, last) in unusable_attempts(conn).items():
        try:
            waited = (today - date.fromisoformat(last)).days
        except ValueError:
            waited = UNUSABLE_RETRY_AFTER_DAYS
        if attempts < UNUSABLE_MAX_ATTEMPTS and waited >= UNUSABLE_RETRY_AFTER_DAYS:
            due.add(iso)
    return due


def _dates_text(days: list[str]) -> str:
    shown = ", ".join(days[:MAX_GAP_DAYS_SHOWN])
    if len(days) > MAX_GAP_DAYS_SHOWN:
        shown += f" and {len(days) - MAX_GAP_DAYS_SHOWN} more"
    return shown


def _old_gap_days(known: set[str], stored_only: set[str], window_start: date) -> list[str]:
    """Weekdays between the first stored day and the window that have no ledger row."""
    if not stored_only:
        return []
    day = date.fromisoformat(min(stored_only)) + timedelta(days=1)
    gaps: list[str] = []
    while day < window_start:
        if day.weekday() < 5 and day.isoformat() not in known:
            gaps.append(day.isoformat())
        day += timedelta(days=1)
    return gaps


def _cresult(day: date | None, status: str, reason: str | None = None, message: str | None = None, **fields) -> StepResult:
    return StepResult(
        source=CATCHUP_SOURCE, status=status, reason=reason, message=message,
        label=day.isoformat() if day else None, **fields,
    )


def _save_past_raw(ctx: RunContext, day: date, body: bytes, suffix: str) -> tuple[str, str]:
    root = ctx.raw_root if ctx.raw_root is not None else paths.RAW_DIR
    return save_gz(
        body, root=root, stem=f"bhavcopy_past_{day.isoformat()}", suffix=suffix,
        now=datetime.fromtimestamp(ctx.clock(), timezone.utc),
    )


def _past_fetch_failure(ctx: RunContext, day: date, fetched) -> StepResult:
    """A failed past-date request: record the block and never mark the date.

    A 404 is treated like a 403 (02-REVIEW CR-02): MCX's 404 is a block or URL-change signal,
    not proof that one date has no data, so the date stays askable for a later night. The body
    of a 404 is still kept as a raw file for diagnosis.
    """
    mcx = ctx.guards["mcx"]
    status = fetched.status
    if fetched.cooldown == "hard":
        if status == 404:
            raw_file = None
            if fetched.body:
                try:
                    raw_file, _ = _save_past_raw(ctx, day, fetched.body, ".html.gz")
                except OSError:
                    raw_file = None
            mcx.record_block("http_404")
            return _stop(ctx, _cresult(
                day, "blocked", "http_404", fetched.note, http_status=status, raw_file=raw_file,
            ))
        reason = f"http_{status}" if status not in (None, 200) else "html_instead_of_json"
        mcx.record_block(reason)
        return _stop(ctx, _cresult(day, "blocked", reason, fetched.note, http_status=status))
    if fetched.cooldown == "soft":
        if fetched.outcome in ("timeout", "disallowed_redirect", "too_many_redirects"):
            reason = fetched.outcome
        elif status is not None:
            reason = f"http_{status}"
        else:
            reason = "connection_error"
        mcx.record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)
        return _stop(ctx, _cresult(day, "error", reason, fetched.note, http_status=status))
    if fetched.outcome == "http_error" and status is not None:
        reason = f"http_{status}"
    elif fetched.outcome == "empty":
        reason = "empty_body"
    else:
        reason = fetched.outcome or "fetch_failed"
    return _stop(ctx, _cresult(day, "error", reason, fetched.note, http_status=status))


def _catchup_one(ctx: RunContext, day: date, today: date) -> tuple[StepResult, bool]:
    """Ask MCX for one past date once. Returns (result, keep_going)."""
    mcx = ctx.guards["mcx"]
    iso = day.isoformat()
    try:
        if ctx.has_mcx_session:
            session = ctx.mcx_session()
        else:
            # 02-REVIEW CR-R1: building the session makes the real warm-up GET, so count and space
            # it first, exactly like the page step does; a failed build is a soft cooldown.
            mcx.acquire()
            try:
                session = ctx.mcx_session()
            except GuardRefused:
                raise
            except Exception as exc:
                mcx.record_block("session_failed", cooldown_s=MCX_SOFT_COOLDOWN_S)
                return _stop(ctx, _cresult(
                    day, "error", "session_failed", one_line(f"{type(exc).__name__}: {exc}"),
                )), False
        fetched = fetch(
            session,
            PAST_URL,
            params={"InstrumentName": PAST_INSTRUMENT, "fromDate": day.strftime(PAST_DATE_FORMAT)},
            headers=PAST_HEADERS,
            expect="json",
            timeout=PAST_TIMEOUT_S,
            allowed=is_mcx_url,
            max_hops=0,
            before_request=mcx.acquire,
        )
    except GuardRefused as exc:
        return _stop(ctx, _cresult(day, "blocked", "guard_refused", one_line(exc))), False
    if fetched.outcome != "ok":
        return _past_fetch_failure(ctx, day, fetched), False

    # raw answer first (D-05), only then parse
    try:
        raw_file, raw_sha256 = _save_past_raw(ctx, day, fetched.body, ".json.gz")
    except OSError as exc:
        return _stop(ctx, _cresult(
            day, "error", "raw_save_failed", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status,
        )), False
    try:
        snapshot = parse_past_response(fetched.body, requested=day)
    except BhavcopyValidationError as exc:
        if exc.reason in PER_DATE_REASONS or exc.reason == "bad_value":
            # this date's rows cannot be used: remember it, and spend nothing more tonight
            record_unusable(
                ctx.conn, iso, reason=exc.reason, raw_file=raw_file, raw_sha256=raw_sha256,
                attempted_on=today.isoformat(),
            )
            return _cresult(
                day, "error", exc.reason, one_line(exc.message),
                http_status=fetched.status, raw_file=raw_file,
            ), False
        if exc.reason == EMPTY_FAILED_REASON:
            # 02-REVIEW WR-R1: a clean empty failed answer may be how MCX reports a holiday. No
            # cooldown: record one bounded attempt (retried after 3 days, 3 attempts at most), so
            # it cannot stall the older gaps. The first sighting still ends tonight's catch-up; a
            # date that failed this way before lets the run go on to the next older date.
            seen_before = iso in unusable_attempts(ctx.conn)
            record_unusable(
                ctx.conn, iso, reason=exc.reason, raw_file=raw_file, raw_sha256=raw_sha256,
                attempted_on=today.isoformat(),
            )
            return _cresult(
                day, "error", exc.reason, one_line(exc.message),
                http_status=fetched.status, raw_file=raw_file,
            ), seen_before
        # html_instead_of_json, not_json or anything unknown: the server state is wrong
        mcx.record_block(exc.reason)
        return _stop(ctx, _cresult(
            day, "blocked", exc.reason, one_line(exc.message),
            http_status=fetched.status, raw_file=raw_file,
        )), False
    except Exception as exc:
        return _stop(ctx, _cresult(
            day, "error", "parse_error", one_line(f"{type(exc).__name__}: {exc}"),
            http_status=fetched.status, raw_file=raw_file,
        )), False

    if snapshot is None:  # a valid empty answer: a holiday, never asked again
        record_no_data(ctx.conn, iso, raw_file=raw_file, raw_sha256=raw_sha256)
        return _cresult(
            day, "ok", "no_data", "MCX answered with no rows (holiday?)",
            http_status=fetched.status, rows_fetched=0, raw_file=raw_file,
        ), True
    report = store_snapshot(
        ctx.conn, snapshot, raw_file=raw_file, raw_sha256=raw_sha256,
        source="past_date", run_id=ctx.run_id,
    )
    return _cresult(
        day, "ok", None, "; ".join(snapshot.warnings) or None,
        http_status=fetched.status, rows_fetched=snapshot.futcom_count,
        rows_new=report.inserted, rows_changed=report.revised + report.filled,
        min_date=iso, max_date=iso, raw_file=raw_file,
    ), True


def run_catchup(ctx: RunContext, today: date) -> list[StepResult]:
    """Fill recently missed bhavcopy days, newest first, a few per run (D-03).

    Call after the page step stored a new snapshot, or on a later run of a day whose snapshot is
    already stored (WR-06, 2026-12-16). Whatever the run, at most
    min(CATCHUP_MAX_PER_RUN, requests left today - CATCHUP_RESERVE) MCX requests are sent, each
    once, through the shared guard; when this run has no MCX session yet, its warm-up is one of
    them (02-REVIEW CR-R1). A holiday answer (no rows) is remembered and the next date
    is tried. Any block (403, 404, a failed envelope), an error or an unusable answer stops the
    catch-up for the run; an unusable date is asked again later (``retryable_unusable``).
    """
    if ctx.mcx_stopped:
        return []
    mcx = ctx.guards["mcx"]
    window_start = today - timedelta(days=CATCHUP_WINDOW_DAYS)
    known = stored_days(ctx.conn, "0000-01-01")
    stored_only = stored_days(ctx.conn, "0000-01-01", statuses={"stored"})
    candidates = catchup_candidates(today, known - retryable_unusable(ctx.conn, today))
    old_gaps = _old_gap_days(known, stored_only, window_start)
    old_note = (
        f"gaps older than {CATCHUP_WINDOW_DAYS} days are left (D-03): {_dates_text(old_gaps)}"
        if old_gaps else None
    )

    left = mcx.remaining_today()
    budget = CATCHUP_MAX_PER_RUN if left is None else min(CATCHUP_MAX_PER_RUN, left - CATCHUP_RESERVE)
    if not ctx.has_mcx_session:
        # 02-REVIEW CR-R1: the session is built on the first past request, and that is a real,
        # counted warm-up GET. It comes out of this run's budget, so warm-up + past dates never
        # exceed it (nor the reserve arithmetic of the daily cap).
        budget -= 1
    if not candidates or budget <= 0:
        if not candidates:
            if old_note is None:
                return []
            return [_cresult(None, "skipped", "no_candidates", old_note)]
        text = f"{left} MCX request(s) left today; the catch-up keeps {CATCHUP_RESERVE} in reserve"
        return [_cresult(None, "skipped", "catchup_budget", "; ".join(p for p in (text, old_note) if p))]

    results: list[StepResult] = []
    for day in candidates[:budget]:
        try:
            result, keep_going = _catchup_one(ctx, day, today)
        except Exception as exc:  # a database or disk failure must not hide earlier results
            ctx.mcx_stopped = True
            result = _cresult(
                day, "error", "catchup_crashed", one_line(f"{type(exc).__name__}: {exc}")
            )
            keep_going = False
        if old_note and not results:
            result.message = "; ".join(p for p in (result.message, old_note) if p)
        results.append(result)
        if not keep_going:
            break
    return results
