"""The official-feeds step: every enabled feed item in the watchlist, each isolated (UPD-03).

For one feed item: check the seed URL, fetch through the shared fetcher (rss guard before every
hop, redirects only to official https hosts), classify the response BEFORE parsing, parse, then
store each announcement once. Every outcome, good or bad, comes back as a StepResult with a
reason code and a one-line message; nothing here raises to the caller for a single bad feed.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import time

from mcx_research.loaders.http_fetch import fetch
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.loaders.rss_feeds import FeedLanguageError, check_feed_url, classify_feed, parse_feed
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.runlog import one_line
from mcx_research.store.announcements import count_for_item, insert_announcements, stored_link_keys
from mcx_research.store.watchlist import WatchItem, enabled_items

FETCH_TIMEOUT_S = 30
MAX_HOPS = 3

# fetch outcomes that end the item before any classification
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


def _run_item(ctx: RunContext, item: WatchItem, name: str) -> StepResult:
    url = str(item.params.get("url") or "")
    result = StepResult(source=name, status="ok", item_id=item.item_id, label=url)

    if not check_feed_url(url):
        result.status, result.reason = "error", "disallowed_url"
        result.message = "feed URL is not https on an official host; not requested"
        return result

    fetched = fetch(
        ctx.session,
        url,
        expect="xml",
        timeout=FETCH_TIMEOUT_S,
        allowed=check_feed_url,
        max_hops=MAX_HOPS,
        before_request=ctx.guards["rss"].acquire,
    )
    result.http_status = fetched.status

    failure = _fetch_failure(fetched)
    if failure is not None:
        result.status, result.reason, result.message = "error", failure[0], failure[1]
        return result

    reason = classify_feed(fetched.status, fetched.content_type, fetched.body)
    if reason is not None:
        # zero entries is "empty" (bad, but not an error page); every other reason is an error
        result.status = "empty" if reason == "zero_entries" else "error"
        result.reason = reason
        result.message = f"response is not a usable feed ({reason})"
        return result

    try:
        rows = parse_feed(str(item.params.get("publisher") or ""), fetched.body)
    except FeedLanguageError as exc:
        result.status, result.reason = "error", "not_english"
        result.message = one_line(exc)
        return result
    except Exception as exc:
        result.status, result.reason = "error", "parse_error"
        result.message = one_line(f"{type(exc).__name__}: {exc}")
        return result

    result.rows_fetched = len(rows)
    if not rows:
        result.status, result.reason = "empty", "zero_entries"
        result.message = "feed parsed but held no usable items"
        return result

    # The feeds keep only a short window (RBI 10 items). When the feed already has stored rows and
    # none of the fetched links is among them, items probably scrolled out between runs; say so
    # in the log but keep the status ok (RESEARCH Pitfall 9).
    if count_for_item(ctx.conn, item.item_id) > 0 and not (
        {r.link_key for r in rows} & stored_link_keys(ctx.conn, item.item_id)
    ):
        result.message = "no overlap with stored items; items may have been missed"

    result.rows_new = insert_announcements(ctx.conn, rows, item_id=item.item_id, run_id=ctx.run_id)
    dates = sorted(r.published_date for r in rows if r.published_date)
    if dates:
        result.min_date, result.max_date = dates[0], dates[-1]
    return result


def run_feeds(ctx: RunContext) -> list[StepResult]:
    """Run every enabled feed item; one StepResult per item, in watchlist order."""
    results: list[StepResult] = []
    for item in enabled_items(ctx.conn, "feed"):
        name = item.item_key.split(":", 1)[-1]
        started = time.monotonic()
        try:
            result = _run_item(ctx, item, name)
        except GuardRefused as exc:
            result = StepResult(
                source=name, status="blocked", reason="guard_refused", message=one_line(exc),
                item_id=item.item_id, label=str(item.params.get("url") or ""),
            )
        except Exception as exc:
            result = StepResult(
                source=name, status="error", reason="unexpected_error",
                message=one_line(f"{type(exc).__name__}: {exc}"),
                item_id=item.item_id, label=str(item.params.get("url") or ""),
            )
        result.duration_ms = int((time.monotonic() - started) * 1000)
        ctx.log.info(
            "feed %s: %s%s rows_new=%s",
            one_line(name, 60),
            result.status,
            f" ({result.reason})" if result.reason else "",
            result.rows_new,
        )
        results.append(result)
    return results
