"""Google News RSS search: build the request URL and turn the feed into headline rows.

One search is one URL, English (India) edition, limited to recent items with the `when:7d`
operator. A story keeps the same Google entry id whichever search finds it, so ``story_key`` is
that id (or, if an entry has none, its link without the query string). Titles are never used to
merge stories: the same title and outlet can be two real items, so ``title_key`` is kept for
later grouping only.

No sqlite3 and no network in this module; the fetch is http_fetch.fetch and the storing is
store/news.py.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote_plus, urlencode, urlsplit
from zoneinfo import ZoneInfo

import feedparser

GOOGLE_NEWS_HOST = "news.google.com"
RESULT_CAP = 100  # Google returns at most this many entries for one search

_IST = ZoneInfo("Asia/Kolkata")
_SEARCH_URL = f"https://{GOOGLE_NEWS_HOST}/rss/search"
_EDITION = (("hl", "en-IN"), ("gl", "IN"), ("ceid", "IN:en"))


@dataclass(frozen=True)
class HeadlineRow:
    story_key: str
    title: str  # the " - <outlet>" suffix removed
    title_raw: str  # as Google sent it (line breaks removed)
    title_key: str  # normalised title|outlet; NOT unique
    outlet: str | None
    outlet_url: str | None
    link: str
    published_at: str | None  # UTC "YYYY-MM-DDTHH:MM:SSZ"
    published_date_ist: str | None  # the Asia/Kolkata calendar date
    age_days_at_fetch: int | None  # whole days between published_at and the fetch


def build_url(query: str, window_days: int) -> str:
    """The Google News RSS search URL for ``query``, limited to the last ``window_days`` days."""
    q = f"{query} when:{int(window_days)}d"
    # hl, gl and ceid are written by hand: ceid's ":" must stay literal, as Google writes it
    head = urlencode({"q": q}, quote_via=quote_plus)
    tail = "&".join(f"{k}={v}" for k, v in _EDITION)
    return f"{_SEARCH_URL}?{head}&{tail}"


def is_google_news_url(url: str) -> bool:
    """True for an https URL on news.google.com (the only host a Google News fetch may reach)."""
    parts = urlsplit(url or "")
    return parts.scheme == "https" and (parts.hostname or "").lower() == GOOGLE_NEWS_HOST


def _normalise_title(text: str) -> str:
    """Case-folded, punctuation-free, single-spaced text (same rule as store.events.normalise_title,
    copied so the loaders do not import the store)."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(" " if unicodedata.category(ch)[0] in ("P", "S") else ch for ch in text)
    return " ".join(text.split())


def _one_line(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _story_key(entry) -> str:
    key = str(entry.get("id") or "").strip()
    if key:
        return key
    link = str(entry.get("link") or "").strip()
    parts = urlsplit(link)
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.netloc else ""


def _published(entry, fetched_at: datetime) -> tuple[str | None, str | None, int | None]:
    parsed = entry.get("published_parsed")
    if not parsed:
        return None, None, None
    try:
        moment = datetime(*parsed[:6], tzinfo=timezone.utc)  # feedparser gives GMT
    except (TypeError, ValueError):
        return None, None, None
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    age = int((fetched_at - moment).total_seconds() // 86400)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ"), moment.astimezone(_IST).date().isoformat(), age


def parse_feed(body: bytes, *, fetched_at: datetime) -> list[HeadlineRow]:
    """Headline rows from one Google News feed, in feed order.

    An entry with no usable key (no id and no link) or no title is skipped. ``fetched_at`` is
    when the feed was fetched (UTC; naive is read as UTC) and only feeds ``age_days_at_fetch``.
    """
    parsed = feedparser.parse(body)
    rows: list[HeadlineRow] = []
    for entry in parsed.get("entries") or []:
        story_key = _story_key(entry)
        title_raw = _one_line(entry.get("title"))
        if not story_key or not title_raw:
            continue
        source = entry.get("source") or {}
        outlet = _one_line(source.get("title")) or None
        outlet_url = _one_line(source.get("href")) or None
        title = title_raw
        if outlet and title_raw.endswith(f" - {outlet}") and len(title_raw) > len(outlet) + 3:
            title = title_raw[: -(len(outlet) + 3)].rstrip()
        published_at, published_date_ist, age = _published(entry, fetched_at)
        rows.append(
            HeadlineRow(
                story_key=story_key,
                title=title,
                title_raw=title_raw,
                title_key=f"{_normalise_title(title)}|{_normalise_title(outlet or '')}",
                outlet=outlet,
                outlet_url=outlet_url,
                link=_one_line(entry.get("link")) or story_key,
                published_at=published_at,
                published_date_ist=published_date_ist,
                age_days_at_fetch=age,
            )
        )
    return rows
