"""The Google News step: every enabled search in the watchlist, one request each (DATA-05).

Google News keeps only recent items, so the headline archive has to be collected as it happens.
For one search: build the URL (English India edition, last N days), fetch through the shared
fetcher (the gnews guard before every hop, redirects only inside news.google.com), classify the
response BEFORE parsing, parse, then store each story once with the search that found it.

Every outcome comes back as a StepResult with a reason code and a one-line message. One failing
search never stops the next. An HTTP 429 is different: it means Google wants us to slow down, so
the cooldown is recorded on the guard and the rest of this run's searches are not requested.
Raw Google responses are not written to disk.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from mcx_research.loaders.google_news import RESULT_CAP, build_url, is_google_news_url, parse_feed
from mcx_research.loaders.http_fetch import fetch
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.loaders.rss_feeds import classify_feed
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.runlog import one_line
from mcx_research.store.news import insert_headlines
from mcx_research.store.watchlist import WatchItem, enabled_items

SOURCE = "google_news"
FETCH_TIMEOUT_S = 30
MAX_HOPS = 3
DEFAULT_WINDOW_DAYS = 7
MAX_WINDOW_DAYS = 365
CAP_MESSAGE = "at result cap; items may be missed"

# fetch outcomes that end the search before any classification
_FETCH_FAILURES = {
    "disallowed_redirect": "disallowed_redirect",
    "too_many_redirects": "too_many_redirects",
    "timeout": "timeout",
    "oversized": "oversized",
}


def _fetch_failure(fetched) -> tuple[str, str] | None:
    """(reason, message) when the fetch itself failed, else None (go on to classify)."""
    if fetched.outcome in _FETCH_FAILURES:
        return _FETCH_FAILURES[fetched.outcome], fetched.note
    if fetched.outcome in ("http_error", "blocked"):
        reason = f"http_{fetched.status}" if fetched.status is not None else "connection_error"
        return reason, fetched.note
    return None


def _window_days(params: dict) -> int | None:
    raw = params.get("window_days", DEFAULT_WINDOW_DAYS)
    try:
        days = int(raw)
    except (TypeError, ValueError):
        return None
    return days if 1 <= days <= MAX_WINDOW_DAYS else None


def _run_search(ctx: RunContext, item: WatchItem, query: str, result: StepResult) -> bool:
    """Fill ``result`` for one search. Returns True when Google refused (429 or 403): the guard
    cooldown is started and no more searches are sent this run (02-REVIEW WR-07). A 5xx stays an
    error for that one search, so one passing failure does not cost the other searches."""
    days = _window_days(item.params)
    if not query or days is None:
        result.status, result.reason = "error", "bad_search_params"
        result.message = "search has no query or an unusable window_days; not requested"
        return False

    guard = ctx.guards["gnews"]
    fetched = fetch(
        ctx.session,
        build_url(query, days),
        expect="xml",
        timeout=FETCH_TIMEOUT_S,
        allowed=is_google_news_url,
        max_hops=MAX_HOPS,
        before_request=guard.acquire,
    )
    result.http_status = fetched.status

    status = fetched.status
    if status in (403, 429):
        guard.record_block(f"HTTP {status} from Google News")
        result.status, result.reason = "blocked", f"http_{status}"
        result.message = f"Google News returned HTTP {status}; cooling down, no more searches this run"
        return True

    failure = _fetch_failure(fetched)
    if failure is not None:
        result.status, result.reason, result.message = "error", failure[0], failure[1]
        return False

    reason = classify_feed(fetched.status, fetched.content_type, fetched.body)
    if reason == "zero_entries":
        # a valid feed with no results is a normal answer for a narrow 7-day search
        result.rows_fetched, result.rows_new = 0, 0
        return False
    if reason is not None:
        result.status, result.reason = "error", reason
        result.message = f"response is not a usable feed ({reason})"
        return False

    fetched_at = datetime.fromtimestamp(ctx.clock(), timezone.utc)
    try:
        rows = parse_feed(fetched.body, fetched_at=fetched_at)
    except Exception as exc:
        result.status, result.reason = "error", "parse_error"
        result.message = one_line(f"{type(exc).__name__}: {exc}")
        return False

    result.rows_fetched = len(rows)
    if not rows:
        result.status, result.reason = "error", "no_usable_items"
        result.message = "feed had entries but none had a title and an id"
        return False

    report = insert_headlines(ctx.conn, rows, item_id=item.item_id, run_id=ctx.run_id, now=fetched_at)
    result.rows_new = report.new
    dates = sorted(r.published_date_ist for r in rows if r.published_date_ist)
    if dates:
        result.min_date, result.max_date = dates[0], dates[-1]
    if len(rows) >= RESULT_CAP:
        result.message = CAP_MESSAGE
    return False


def run_news(ctx: RunContext) -> list[StepResult]:
    """Run every enabled Google News search; one StepResult per search, in watchlist order."""
    results: list[StepResult] = []
    stopped_after: str | None = None  # the reason Google refused earlier in this run
    for item in enabled_items(ctx.conn, "search", "google_news"):
        query = str(item.params.get("query") or "").strip()
        result = StepResult(source=SOURCE, status="ok", item_id=item.item_id, label=one_line(query, 200))
        started = time.monotonic()
        if stopped_after is not None:
            code = stopped_after.removeprefix("http_")
            result.status, result.reason = "blocked", f"stopped_after_{code}"
            result.message = f"Google News answered HTTP {code} earlier in this run; not requested"
        else:
            try:
                if _run_search(ctx, item, query, result):
                    stopped_after = result.reason or "http_429"
            except GuardRefused as exc:
                result.status, result.reason, result.message = "blocked", "guard_refused", one_line(exc)
            except Exception as exc:
                result.status, result.reason = "error", "unexpected_error"
                result.message = one_line(f"{type(exc).__name__}: {exc}")
        result.duration_ms = int((time.monotonic() - started) * 1000)
        ctx.log.info(
            "news %s: %s%s rows_new=%s",
            one_line(query, 60),
            result.status,
            f" ({result.reason})" if result.reason else "",
            result.rows_new,
        )
        results.append(result)
    return results
