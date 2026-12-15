"""Official feeds (RBI, SEBI, PIB): classify, then parse.

A response is classified BEFORE it is parsed (Pitfall 1): feedparser does not flag an HTML
error page (it returns version "" and zero entries without raising), so an "Access Denied" page
with HTTP 200 would otherwise be stored as "an empty feed, ok". classify_feed checks the status,
the body, HTML markers and the feed version first and returns a reason code for anything that
is not a feed.

No sqlite3 and no network in this module; the fetch is http_fetch.fetch and the storing is
store/announcements.py. Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import feedparser

from mcx_research.store.announcements import AnnouncementRow

IST = ZoneInfo("Asia/Kolkata")

RSS_ALLOWED_HOSTS = frozenset(
    {"pib.gov.in", "www.pib.gov.in", "rbi.org.in", "www.rbi.org.in", "www.sebi.gov.in"}
)

SUMMARY_LIMIT = 2000
_BOM = b"\xef\xbb\xbf"
_BLOCK_TAGS = {"p", "br", "tr", "li", "div", "table", "ol", "ul", "h1", "h2", "h3", "h4", "td", "th"}


def check_feed_url(url: str) -> bool:
    """True for an https URL on one of the official hosts, without credentials in it."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        return parts.scheme == "https" and host in RSS_ALLOWED_HOSTS and not parts.username
    except ValueError:
        return False


def classify_feed(status: int | None, content_type: str, body: bytes) -> str | None:
    """None when ``body`` is a feed with entries, else a reason code.

    Order: HTTP status, empty body, HTML markers (content type or a body starting with
    <!doctype html / <html after a BOM and whitespace), then feedparser's ``version`` (empty =
    not a feed), then at least one entry.
    """
    if status != 200:
        return f"http_{status}" if status is not None else "http_none"
    if not body or not body.strip(_BOM + b" \t\r\n"):
        return "empty_body"
    head = body.lstrip(_BOM + b" \t\r\n")[:15].lower()
    if "html" in (content_type or "").lower() or head.startswith((b"<!doctype html", b"<html")):
        return "html_instead_of_feed"
    parsed = feedparser.parse(body)
    if not parsed.get("version"):
        return "not_a_feed"
    if not parsed.get("entries"):
        return "zero_entries"
    return None


def normalise_link(url: str) -> str:
    """Dedup key for a link: https, lower-case host without a leading "www.", no fragment.

    Path and query are kept (the ids live in the query of RBI and PIB links), so a scheme or
    "www." flip cannot create a duplicate. The original link is stored separately.
    """
    parts = urlsplit((url or "").strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if parts.port:
        host = f"{host}:{parts.port}"
    key = f"https://{host}{parts.path}"
    if parts.query:
        key += f"?{parts.query}"
    return key


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in _BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(markup: str | None, limit: int = SUMMARY_LIMIT) -> str:
    """Strip tags, unescape entities, collapse whitespace and cap at ``limit`` characters."""
    if not markup:
        return ""
    extractor = _TextExtractor()
    try:
        extractor.feed(markup)
        extractor.close()
        text = "".join(extractor.parts)
    except Exception:  # malformed markup: fall back to a crude strip, never raise
        text = re.sub(r"<[^>]*>", " ", markup)
    text = " ".join(html.unescape(text).split())
    return text[:limit].rstrip()


class FeedLanguageError(ValueError):
    """The feed is not in English (PIB serves a Hindi feed when the URL lacks ``&reg=3``)."""


def _clean_title(title: str | None) -> str:
    return " ".join((title or "").split())


def parse_rbi(body: bytes) -> list[AnnouncementRow]:
    """RBI press-release or notification feed -> announcement rows.

    The feed's dates have no time zone and feedparser gives published_parsed None, so the raw
    string is parsed here and read as Asia/Kolkata (an assumption recorded in
    docs/sources/rbi_rss.md). published_at is UTC, published_date is the IST date.
    """
    parsed = feedparser.parse(body)
    rows: list[AnnouncementRow] = []
    for entry in parsed.get("entries", []):
        link = (entry.get("link") or "").strip()
        if not link:
            continue
        raw = entry.get("published")
        published_at = published_date = None
        precision = "none"
        if raw:
            try:
                moment = parsedate_to_datetime(raw)
            except (TypeError, ValueError):
                moment = None
            if moment is not None:
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=IST)
                published_at = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                published_date = moment.astimezone(IST).date().isoformat()
                precision = "time"
        rows.append(
            AnnouncementRow(
                publisher="RBI",
                link_key=normalise_link(link),
                link=link,
                title=_clean_title(entry.get("title")) or "(no title)",
                summary_text=html_to_text(entry.get("summary")) or None,
                published_raw=raw or None,
                published_at=published_at,
                published_date=published_date,
                date_precision=precision,
            )
        )
    return rows


def parse_sebi(body: bytes) -> list[AnnouncementRow]:
    """SEBI feed -> announcement rows.

    pubDate is a date with an offset and no time ("11 Dec, 2026 +0530"), which feedparser does not
    understand, so it is parsed here. published_at stays None (no time of day is given) and the
    date precision is "date". An unreadable date keeps the raw text with precision "none".
    """
    parsed = feedparser.parse(body)
    rows: list[AnnouncementRow] = []
    for entry in parsed.get("entries", []):
        link = (entry.get("link") or "").strip()
        if not link:
            continue
        raw = (entry.get("published") or "").strip() or None
        published_date = None
        precision = "none"
        if raw:
            try:
                published_date = datetime.strptime(raw, "%d %b, %Y %z").date().isoformat()
                precision = "date"
            except ValueError:
                pass
        rows.append(
            AnnouncementRow(
                publisher="SEBI",
                link_key=normalise_link(link),
                link=link,
                title=_clean_title(entry.get("title")) or "(no title)",
                summary_text=html_to_text(entry.get("summary")) or None,
                published_raw=raw,
                published_at=None,
                published_date=published_date,
                date_precision=precision,
            )
        )
    return rows


def _mostly_non_ascii(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if ord(c) > 127) * 2 > len(letters)


def parse_pib(body: bytes) -> list[AnnouncementRow]:
    """PIB all-ministry press-release feed -> announcement rows, unfiltered.

    The feed carries no dates, so published_* stay None with precision "none" (first_seen_at is the
    date). Raises FeedLanguageError when the first title is not English. Phase 8 filters by topic
    at read time; nothing is dropped here.
    """
    parsed = feedparser.parse(body)
    entries = parsed.get("entries", [])
    if entries and _mostly_non_ascii(_clean_title(entries[0].get("title"))):
        raise FeedLanguageError("first title is not English; the feed URL may have landed on Hindi")
    rows: list[AnnouncementRow] = []
    for entry in entries:
        link = (entry.get("link") or "").strip()
        if not link:
            continue
        rows.append(
            AnnouncementRow(
                publisher="PIB",
                link_key=normalise_link(link),
                link=link,
                title=_clean_title(entry.get("title")) or "(no title)",
                summary_text=None,
                published_raw=None,
                published_at=None,
                published_date=None,
                date_precision="none",
            )
        )
    return rows


_PARSERS = {"RBI": parse_rbi, "SEBI": parse_sebi, "PIB": parse_pib}


def parse_feed(publisher: str, body: bytes) -> list[AnnouncementRow]:
    """Dispatch on the publisher (RBI, SEBI, PIB); ValueError for anything else."""
    parser = _PARSERS.get(publisher)
    if parser is None:
        raise ValueError(f"no parser for publisher {publisher!r}")
    return parser(body)
