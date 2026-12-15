"""One shared HTTP fetcher for every Phase 2 loader (bhavcopy page, RSS feeds, Google News).

Rules (D-07, WR-06, WR-10):

- One GET per hop, with a timeout and a byte cap. Nothing in this module retries.
- No redirect is followed automatically (every GET passes allow_redirects=False). Each
  Location is resolved, then checked: it must be https and pass the caller's allowlist. At most
  ``max_hops`` redirects are followed. A refused redirect ends as outcome
  "disallowed_redirect" and its body is never read.
- On www.mcxindia.com, 403, 404 and HTML-where-JSON-was-expected are hard blocks (the caller
  records the long cooldown). 429, any 5xx, a timeout or a connection error are soft blocks
  (the caller records the short cooldown), so an unattended run does not keep hitting a
  struggling MCX server.
- JSON parsing and row counting stay with the caller.

No sqlite3 and no network import at module level. Research tool for personal use, not
investment advice.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

MCX_HOST = "www.mcxindia.com"
REDIRECT_STATUSES = (301, 302, 303, 307, 308)


def is_mcx_url(url: str) -> bool:
    return (urlparse(url).hostname or "").lower() == MCX_HOST


@dataclass
class Fetched:
    url: str  # as requested
    final_url: str  # the URL of the last response (or the last URL tried)
    status: int | None = None
    content_type: str = ""
    body: bytes = b""
    bytes_total: int = 0  # true length of the last body, even when body is truncated
    outcome: str = ""
    cooldown: str | None = None  # "hard", "soft" or None (only ever set on the MCX host)
    note: str = ""
    hops: int = 0  # redirects followed


def _header(headers, name: str) -> str:
    """Case-insensitive header lookup that works for dicts and for requests/curl_cffi headers."""
    if headers is None:
        return ""
    try:
        value = headers.get(name)
        if value is None:
            value = headers.get(name.title())
        if value is None:
            for key, val in headers.items():
                if str(key).lower() == name:
                    value = val
                    break
    except Exception:
        return ""
    return str(value or "")


def _same_host_https(first_url: str) -> Callable[[str], bool]:
    host = (urlparse(first_url).hostname or "").lower()

    def allowed(url: str) -> bool:
        p = urlparse(url)
        return p.scheme == "https" and (p.hostname or "").lower() == host

    return allowed


def fetch(
    session,
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    expect: str = "json",
    timeout: float = 30.0,
    max_bytes: int = 20_000_000,
    allowed: Callable[[str], bool] | None = None,
    max_hops: int = 3,
    before_request: Callable[[], None] | None = None,
) -> Fetched:
    """GET ``url`` (one request per hop, never retried) and classify the result.

    ``allowed`` takes a URL and returns True when a redirect may go there; None means the same
    host as ``url``, https only. ``before_request`` (for example ``guard.acquire``) runs before
    every GET, including each redirect hop, so hops are rate-limited too.
    """
    allowed_fn = allowed if allowed is not None else _same_host_https(url)
    result = Fetched(url=url, final_url=url)
    current = url
    send_params = params

    while True:
        mcx = is_mcx_url(current)
        if before_request is not None:
            before_request()
        try:
            resp = session.get(
                current, params=send_params, headers=headers, timeout=timeout, allow_redirects=False
            )
        except Exception as exc:  # one request per hop: classify, never retry
            timed_out = isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
            result.final_url = current
            result.status = None
            result.body = b""
            result.bytes_total = 0
            result.outcome = "timeout" if timed_out else "http_error"
            result.cooldown = "soft" if mcx else None
            result.note = f"{type(exc).__name__}: {exc}"[:300]
            return result

        status = int(resp.status_code)
        result.status = status
        result.content_type = _header(getattr(resp, "headers", None), "content-type")
        result.final_url = str(getattr(resp, "url", "") or current)

        if status in REDIRECT_STATUSES:
            location = _header(getattr(resp, "headers", None), "location").strip()
            if location:
                target = urljoin(current, location)
                result.body = b""
                result.bytes_total = 0
                if urlparse(target).scheme != "https" or not allowed_fn(target):
                    result.outcome = "disallowed_redirect"
                    result.cooldown = "soft" if mcx else None
                    result.note = f"HTTP {status} redirect refused: {target}"[:300]
                    return result
                if result.hops >= max_hops:
                    result.outcome = "too_many_redirects"
                    result.cooldown = "soft" if mcx else None
                    result.note = f"HTTP {status} redirect to {target} exceeds {max_hops} hop(s)"[:300]
                    return result
                result.hops += 1
                current = target
                send_params = None  # params belong to the first request only
                continue
            # a 3xx without Location falls through to the normal classification (not 200)

        raw = resp.content if isinstance(resp.content, bytes) else bytes(resp.content or b"")
        result.bytes_total = len(raw)
        oversized = len(raw) > max_bytes
        result.body = raw[:max_bytes] if oversized else raw

        if oversized:
            result.outcome = "oversized"
            result.note = f"body {len(raw)} bytes exceeds cap {max_bytes}; kept the first {max_bytes}"
            return result
        if mcx and status in (403, 404):
            result.outcome, result.cooldown, result.note = "blocked", "hard", f"HTTP {status}"
            return result
        if mcx and (status == 429 or 500 <= status <= 599):
            result.outcome, result.cooldown, result.note = "http_error", "soft", f"HTTP {status}"
            return result
        if status != 200:
            result.outcome, result.note = "http_error", f"HTTP {status}"
            return result

        if expect == "json" and mcx:
            head = raw.lstrip(b"\xef\xbb\xbf \t\r\n")[:15].lower()
            if "html" in result.content_type.lower() or head.startswith((b"<!doctype", b"<html")):
                result.outcome, result.cooldown = "blocked", "hard"
                result.note = "HTTP 200 but HTML where JSON was expected (challenge page?)"
                return result
        result.outcome = "ok" if raw else "empty"
        return result
