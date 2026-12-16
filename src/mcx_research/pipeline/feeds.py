"""The official-feeds step: every enabled feed item in the watchlist, each isolated (UPD-03).

For one feed item: check the seed URL, fetch through the shared fetcher (rss guard before every
hop, redirects only to official https hosts), classify the response BEFORE parsing, parse, then
store each announcement once. A 403 or 429 from a host starts that host's own cooldown
(a persisted per-host guard ``rss:<host>``) and the host's other feeds are not asked again this
run; the other hosts go on (02-REVIEW WR-07). A 5xx stays an error for that one feed: it is
usually passing, and stopping the host's other feeds would break UPD-03 isolation. Every outcome, good or bad, comes back as a StepResult with a
reason code and a one-line message; nothing here raises to the caller for a single bad feed.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import time
from urllib.parse import urlsplit

from mcx_research.loaders.http_fetch import fetch
from mcx_research.loaders.rate_guard import GuardRefused, RateGuard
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


def _host_of(url: str) -> str:
    """The host of ``url``, or "" when it has none or cannot be parsed (``https://[::1`` raises
    ValueError). A bad seed URL is then caught by check_feed_url as that one item's error."""
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def is_server_refusal(status: int | None) -> bool:
    """403 or 429: the host is refusing us, so back off (02-REVIEW WR-07)."""
    return status in (403, 429)


def _host_guard(ctx: RunContext, host: str) -> RateGuard | None:
    """A per-host block guard next to the shared rss guard, or None when the rss guard has no
    state file (a test double). No spacing or cap of its own: it only holds a host's cooldown."""
    rss = ctx.guards["rss"]
    state_path = getattr(rss, "state_path", None)
    if state_path is None or not host:
        return None
    return RateGuard(
        state_path, f"rss:{host}", min_interval_s=0,
        block_cooldown_s=getattr(rss, "block_cooldown_s", 300), clock=ctx.clock,
        sleep=lambda _s: None,
    )


def _run_item(
    ctx: RunContext, item: WatchItem, name: str, host_guard: RateGuard | None = None
) -> StepResult:
    url = str(item.params.get("url") or "")
    result = StepResult(source=name, status="ok", item_id=item.item_id, label=url)

    if not check_feed_url(url):
        result.status, result.reason = "error", "disallowed_url"
        result.message = "feed URL is not https on an official host; not requested"
        return result

    rss_acquire = ctx.guards["rss"].acquire

    def before_request() -> None:
        if host_guard is not None:
            host_guard.acquire()  # refuses while this host is cooling down
        rss_acquire()

    fetched = fetch(
        ctx.session,
        url,
        expect="xml",
        timeout=FETCH_TIMEOUT_S,
        allowed=check_feed_url,
        max_hops=MAX_HOPS,
        before_request=before_request,
    )
    result.http_status = fetched.status

    if is_server_refusal(fetched.status):
        host = _host_of(url)
        if host_guard is not None:
            host_guard.record_block(f"HTTP {fetched.status} from {host}")
        result.status, result.reason = "blocked", f"http_{fetched.status}"
        result.message = f"{host} answered HTTP {fetched.status}; cooling down, its other feeds wait"
        return result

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
    host_guards: dict[str, RateGuard | None] = {}
    refused_hosts: dict[str, str] = {}  # host -> reason it refused earlier in this run
    for item in enabled_items(ctx.conn, "feed"):
        name = item.item_key.split(":", 1)[-1]
        url = str(item.params.get("url") or "")
        host = _host_of(url)
        started = time.monotonic()
        try:
            if host in refused_hosts:
                result = StepResult(
                    source=name, status="blocked", reason=f"stopped_after_{refused_hosts[host]}",
                    message=f"{host} refused earlier in this run; not requested",
                    item_id=item.item_id, label=url,
                )
            else:
                if host not in host_guards:
                    host_guards[host] = _host_guard(ctx, host)
                result = _run_item(ctx, item, name, host_guards[host])
                if result.status == "blocked" and is_server_refusal(result.http_status):
                    refused_hosts[host] = result.reason or "refusal"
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
