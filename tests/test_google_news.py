"""Google News headline archive (plan 02-11): URL, parser, insert-only store, the pipeline step.

Feed bytes come from tests/fixtures/rss/gnews.xml and small in-memory feeds through a fake
session; databases and guard state live in tmp_path. No request leaves this process.

The destructive statement below (DELETE) lives only in this test file on purpose; the static scan
in test_no_destructive_sql.py reads src/ only.

Research tool for personal use, not investment advice.
"""

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mcx_research import paths
from mcx_research.config import load_watchlist
from mcx_research.db import connect
from mcx_research.loaders.google_news import (
    RESULT_CAP,
    HeadlineRow,
    build_url,
    is_google_news_url,
    parse_feed,
)
from mcx_research.loaders.guards import make_guards
from mcx_research.pipeline import update
from mcx_research.pipeline.news import run_news
from mcx_research.pipeline.update import EXIT_FAILED, EXIT_OK, EXIT_PARTIAL, Deps, run_update
from mcx_research.store.news import NewsInsertReport, insert_headlines
from mcx_research.store.runs import start_run
from mcx_research.store.watchlist import enabled_items, sync_seed

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "rss" / "gnews.xml"
GNEWS_BYTES = FIXTURE.read_bytes()
MIGRATION_006 = ROOT / "src" / "mcx_research" / "store" / "migrations" / "006_news.sql"
SOURCE_NOTE = ROOT / "docs" / "sources" / "google_news.md"

FETCHED_AT = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)
QUERIES = [
    "MCX aluminium",
    "aluminium price India",
    "India aluminium import duty",
    "India metal import duty policy",
    "RBI monetary policy",
]
RBI_URL = "https://rbi.org.in/pressreleases_rss.xml"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def feed_xml(items=()):
    """A small Google-style RSS feed. Each item: dict(title, guid, link, pub, outlet, href)."""
    parts = ['<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>t</title>']
    for it in items:
        parts.append("<item>")
        parts.append(f"<title>{it['title']}</title>")
        if it.get("link"):
            parts.append(f"<link>{it['link']}</link>")
        if it.get("guid"):
            parts.append(f'<guid isPermaLink="false">{it["guid"]}</guid>')
        if it.get("pub"):
            parts.append(f"<pubDate>{it['pub']}</pubDate>")
        if it.get("outlet"):
            parts.append(f'<source url="{it.get("href", "https://example.test")}">{it["outlet"]}</source>')
        parts.append("</item>")
    parts.append("</channel></rss>")
    return "".join(parts).encode("utf-8")


EMPTY_FEED = feed_xml([])


def item(n, title=None, outlet="Outlet", pub="Fri, 11 Dec 2026 18:31:57 GMT"):
    return {
        "title": f"{title or f'Story {n}'} - {outlet}",
        "guid": f"TOKEN{n:04d}",
        "link": f"https://news.google.com/rss/articles/TOKEN{n:04d}?oc=5",
        "pub": pub,
        "outlet": outlet,
    }


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/xml; charset=UTF-8", location=None):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        if location is not None:
            self.headers["location"] = location
        self.url = ""


class FakeSession:
    """Answers each GET from ``routes`` (URL -> response, exception, or callable) and records it."""

    def __init__(self, routes=None, default=None):
        self.routes = dict(routes or {})
        self.default = default
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        value = self.routes.get(url, self.default)
        if callable(value):
            value = value()
        if isinstance(value, Exception):
            raise value
        if value is None:
            raise AssertionError(f"unexpected GET {url}")
        return value


class Clock:
    """A steady clock that only moves when the guards sleep (so spacing is observable)."""

    def __init__(self):
        self.now = 1_800_000_000.0
        self.sleeps: list[float] = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def search_url(query):
    return build_url(query, 7)


def make_deps(tmp_path, session, *, watchlist=None, clock=None):
    clock = clock or Clock()
    deps = Deps(
        connect=lambda: connect(tmp_path / "t.db"),
        session_factory=lambda: session,
        guards_factory=lambda c, s: make_guards(
            tmp_path / "rate_state.json", clock=c, sleep=s, carry_over=False
        ),
        load_watchlist=lambda: watchlist if watchlist is not None else searches_watchlist(),
        clock=clock,
        sleep=clock.sleep,
        mcx_session_factory=lambda: (_ for _ in ()).throw(AssertionError("no MCX session in this test")),
    )
    deps.test_clock = clock
    return deps


def searches_watchlist():
    """The real five searches from config/watchlist.toml (read only), and nothing else."""
    return {"searches": load_watchlist()["searches"]}


def rows(tmp_path, sql, args=()):
    conn = connect(tmp_path / "t.db")
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def gnews_state(tmp_path):
    return json.loads((tmp_path / "rate_state.json").read_text(encoding="utf-8"))["gnews"]


@pytest.fixture
def news_only(monkeypatch):
    monkeypatch.setattr(update, "STEPS", [("google_news", run_news)])


def two_searches(conn):
    sync_seed(
        conn,
        {
            "searches": {
                "a": {"query": "search a", "window_days": 7},
                "b": {"query": "search b", "window_days": 7},
            }
        },
    )
    items = enabled_items(conn, "search", "google_news")
    return items[0].item_id, items[1].item_id


def headline(n, *, title=None, outlet="Outlet", story_key=None, published_date_ist="2026-12-11"):
    title = title or f"Story {n}"
    return HeadlineRow(
        story_key=story_key or f"TOKEN{n:04d}",
        title=title,
        title_raw=f"{title} - {outlet}",
        title_key=f"{title.lower()}|{outlet.lower()}",
        outlet=outlet,
        outlet_url="https://example.test",
        link=f"https://news.google.com/rss/articles/TOKEN{n:04d}?oc=5",
        published_at="2026-12-11T18:31:57Z",
        published_date_ist=published_date_ist,
        age_days_at_fetch=0,
    )


# --------------------------------------------------------------------------- #
# Task 1: URL, parser
# --------------------------------------------------------------------------- #


def test_build_url():
    assert (
        build_url("MCX aluminium", 7)
        == "https://news.google.com/rss/search?q=MCX+aluminium+when%3A7d&hl=en-IN&gl=IN&ceid=IN:en"
    )
    assert "when%3A3d" in build_url("x", 3)


def test_is_google_news_url():
    assert is_google_news_url(build_url("x", 7))
    assert not is_google_news_url("http://news.google.com/rss/search?q=x")  # not https
    assert not is_google_news_url("https://example.com/rss/search?q=x")
    assert not is_google_news_url("https://news.google.com.evil.test/rss")
    assert not is_google_news_url("")


def test_parse_fixture():
    parsed = parse_feed(GNEWS_BYTES, fetched_at=FETCHED_AT)
    assert len(parsed) == 3
    first = parsed[0]
    token = re.search(r"/articles/([^?]+)\?oc=5", first.link).group(1)
    assert first.story_key == token
    assert first.title == "MCX Aluminium: Near-term picture is unclear"
    assert first.title_raw == "MCX Aluminium: Near-term picture is unclear - BusinessLine"
    assert first.outlet == "BusinessLine"
    assert first.outlet_url == "https://www.thehindubusinessline.com"
    assert first.published_at == "2026-09-29T07:00:00Z"
    assert first.published_date_ist == "2026-09-29"
    assert first.age_days_at_fetch == 74  # 29 Sep 07:00 to 12 Dec 12:00 is 74 days and 5 hours
    assert first.title_key == "mcx aluminium near term picture is unclear|businessline"
    for r in parsed:
        assert r.story_key == re.search(r"/articles/([^?]+)\?oc=5", r.link).group(1)
        assert r.title_raw.endswith(f" - {r.outlet}") and not r.title.endswith(f" - {r.outlet}")
        assert isinstance(r.age_days_at_fetch, int)


def test_ist_date_comes_from_the_ist_calendar():
    body = feed_xml([item(1, pub="Fri, 11 Dec 2026 18:31:57 GMT"), item(2, pub="Fri, 11 Dec 2026 18:29:00 GMT")])
    a, b = parse_feed(body, fetched_at=FETCHED_AT)
    assert (a.published_at, a.published_date_ist) == ("2026-12-11T18:31:57Z", "2026-12-12")
    assert (b.published_at, b.published_date_ist) == ("2026-12-11T18:29:00Z", "2026-12-11")
    assert a.age_days_at_fetch == 0


def test_story_key_fallback():
    body = feed_xml(
        [{"title": "No id - Outlet", "link": "https://news.google.com/rss/articles/ABC123?oc=5", "outlet": "Outlet"}]
    )
    (row,) = parse_feed(body, fetched_at=FETCHED_AT)
    assert row.story_key == "https://news.google.com/rss/articles/ABC123"
    assert row.published_at is None and row.published_date_ist is None and row.age_days_at_fetch is None


def test_entry_with_no_key_or_title_is_skipped():
    body = feed_xml([{"title": "No id and no link - Outlet", "outlet": "Outlet"}, item(2)])
    assert [r.story_key for r in parse_feed(body, fetched_at=FETCHED_AT)] == ["TOKEN0002"]


def test_suffix_stripped_only_when_it_matches_and_line_breaks_removed():
    other = {"title": "Plain headline - Some Other Outlet", "guid": "T1", "link": "https://x.test/1", "outlet": "Outlet"}
    broken = {"title": "Line one&#10;line two&#13; - Outlet", "guid": "T2", "link": "https://x.test/2", "outlet": "Outlet"}
    no_source = {"title": "No source - Outlet", "guid": "T3", "link": "https://x.test/3"}
    a, b, c = parse_feed(feed_xml([other, broken, no_source]), fetched_at=FETCHED_AT)
    assert a.title == a.title_raw == "Plain headline - Some Other Outlet"
    assert b.title == "Line one line two" and "\n" not in b.title_raw and "\r" not in b.title_raw
    assert c.title == c.title_raw == "No source - Outlet" and c.outlet is None


# --------------------------------------------------------------------------- #
# Task 1: the insert-only store
# --------------------------------------------------------------------------- #


def test_same_story_two_searches_stored_once(tmp_db):
    parsed = parse_feed(GNEWS_BYTES, fetched_at=FETCHED_AT)
    a, b = two_searches(tmp_db)
    run_1 = start_run(tmp_db, "cli")
    first_time = datetime(2026, 12, 12, 12, 0, 0, tzinfo=timezone.utc)
    r1 = insert_headlines(tmp_db, parsed, item_id=a, run_id=run_1, now=first_time)
    assert r1 == NewsInsertReport(new=3, hits_added=3, fetched=3)

    run_2 = start_run(tmp_db, "cli")
    later = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)
    r2 = insert_headlines(tmp_db, parsed, item_id=b, run_id=run_2, now=later)
    assert r2 == NewsInsertReport(new=0, hits_added=3, fetched=3)

    assert tmp_db.execute("SELECT COUNT(*) FROM news_headlines").fetchone()[0] == 3
    assert tmp_db.execute("SELECT COUNT(*) FROM news_headline_hits").fetchone()[0] == 6
    for row in tmp_db.execute("SELECT * FROM news_headlines"):
        assert row["first_fetched_at"] == "2026-12-12T12:00:00Z"  # the first insert's time
        assert row["first_run_id"] == run_1
        hits = tmp_db.execute(
            "SELECT item_id FROM news_headline_hits WHERE headline_id = ? ORDER BY item_id", (row["headline_id"],)
        ).fetchall()
        assert [h[0] for h in hits] == [a, b]
    stored = tmp_db.execute("SELECT * FROM news_headlines ORDER BY headline_id").fetchone()
    assert stored["published_at"] == "2026-09-29T07:00:00Z"
    assert stored["published_date_ist"] == "2026-09-29"


def test_later_fetch_never_changes_the_stored_row(tmp_db):
    a, b = two_searches(tmp_db)
    insert_headlines(tmp_db, [headline(1, title="Original title")], item_id=a, run_id=None, now=FETCHED_AT)
    changed = headline(1, title="Edited title", outlet="Other")
    report = insert_headlines(tmp_db, [changed], item_id=b, run_id=None, now=datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert report.new == 0
    row = tmp_db.execute("SELECT title, outlet, first_fetched_at FROM news_headlines").fetchone()
    assert (row["title"], row["outlet"], row["first_fetched_at"]) == ("Original title", "Outlet", "2026-12-12T12:00:00Z")


def test_same_title_different_ids_kept(tmp_db):
    a, _ = two_searches(tmp_db)
    rows_in = [headline(1, title="Same title", outlet="Same outlet"), headline(2, title="Same title", outlet="Same outlet")]
    report = insert_headlines(tmp_db, rows_in, item_id=a, run_id=None)
    assert report.new == 2
    keys = [r[0] for r in tmp_db.execute("SELECT title_key FROM news_headlines")]
    assert len(keys) == 2 and keys[0] == keys[1]  # same title_key, not unique
    index = {r["name"]: r for r in tmp_db.execute("PRAGMA index_list(news_headlines)")}
    assert index["idx_news_headlines_title_key"]["unique"] == 0


def test_rerun_adds_nothing(tmp_db):
    parsed = parse_feed(GNEWS_BYTES, fetched_at=FETCHED_AT)
    a, _ = two_searches(tmp_db)
    insert_headlines(tmp_db, parsed, item_id=a, run_id=None)
    again = insert_headlines(tmp_db, parsed, item_id=a, run_id=None)
    assert again == NewsInsertReport(new=0, hits_added=0, fetched=3)
    assert tmp_db.execute("SELECT COUNT(*) FROM news_headline_hits").fetchone()[0] == 3


def test_duplicate_inside_one_batch_is_stored_once(tmp_db):
    a, _ = two_searches(tmp_db)
    report = insert_headlines(tmp_db, [headline(1), headline(1)], item_id=a, run_id=None)
    assert (report.new, report.hits_added) == (1, 1)


def test_failed_batch_rolls_back(tmp_db):
    a, _ = two_searches(tmp_db)
    bad = headline(2, published_date_ist="not-a-date")
    with pytest.raises(sqlite3.IntegrityError):
        insert_headlines(tmp_db, [headline(1), bad], item_id=a, run_id=None)
    assert tmp_db.execute("SELECT COUNT(*) FROM news_headlines").fetchone()[0] == 0
    assert not tmp_db.in_transaction


def test_delete_guard_news(tmp_db):
    a, _ = two_searches(tmp_db)
    insert_headlines(tmp_db, [headline(1)], item_id=a, run_id=None)
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        tmp_db.execute("DELETE FROM news_headline_hits")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        tmp_db.execute("DELETE FROM news_headlines")
    assert tmp_db.execute("SELECT COUNT(*) FROM news_headlines").fetchone()[0] == 1


def test_migration_006_header():
    text = MIGRATION_006.read_text(encoding="utf-8")
    head = "\n".join(line for line in text.splitlines() if line.startswith("--"))
    assert "never edited" in head
    assert "Additive statements only" in head
    assert "D-10" in head
    assert text.count("news_headlines_no_delete") == 1
    assert text.count("news_headline_hits_no_delete") == 1


# --------------------------------------------------------------------------- #
# Task 2: the step
# --------------------------------------------------------------------------- #


def test_steps_order_ends_with_news():
    assert [name for name, _ in update.STEPS] == [
        "mcx_bhavcopy", "mcx_spot", "yahoo", "move_flags", "feeds", "google_news",
    ]
    assert dict(update.STEPS)["google_news"] is run_news


def test_five_searches_seeded(tmp_db):
    sync_seed(tmp_db, load_watchlist())
    items = enabled_items(tmp_db, "search", "google_news")
    assert [i.params["query"] for i in items] == QUERIES
    assert {i.params["window_days"] for i in items} == {7}


def test_news_step_stores_and_logs(tmp_path, news_only):
    routes = {
        search_url(QUERIES[0]): FakeResponse(200, GNEWS_BYTES),
        search_url(QUERIES[1]): FakeResponse(200, EMPTY_FEED),
        search_url(QUERIES[2]): FakeResponse(200, GNEWS_BYTES),
        search_url(QUERIES[3]): FakeResponse(200, EMPTY_FEED),
        search_url(QUERIES[4]): FakeResponse(200, EMPTY_FEED),
    }
    session = FakeSession(routes)
    deps = make_deps(tmp_path, session)
    assert run_update("cli", deps=deps) == EXIT_OK
    assert session.gets == [search_url(q) for q in QUERIES]
    assert deps.test_clock.sleeps == [8.0] * 4  # the gnews guard keeps 8 s between searches

    assert len(rows(tmp_path, "SELECT * FROM news_headlines")) == 3
    assert len(rows(tmp_path, "SELECT * FROM news_headline_hits")) == 6  # two searches found all three

    log = rows(tmp_path, "SELECT * FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert [r["label"] for r in log] == QUERIES
    assert {r["status"] for r in log} == {"ok"}
    assert [r["rows_fetched"] for r in log] == [3, 0, 3, 0, 0]
    assert [r["rows_new"] for r in log] == [3, 0, 0, 0, 0]  # the third search found only known stories
    assert log[0]["min_date"] == "2026-06-02" and log[0]["max_date"] == "2026-09-29"
    assert log[1]["min_date"] is None
    assert all(r["http_status"] == 200 and r["item_id"] for r in log)

    # a second run adds no headline and no hit
    assert run_update("cli", deps=make_deps(tmp_path, FakeSession(routes))) == EXIT_OK
    assert len(rows(tmp_path, "SELECT * FROM news_headlines")) == 3
    assert len(rows(tmp_path, "SELECT * FROM news_headline_hits")) == 6


def test_429_stops_remaining_searches(tmp_path):
    routes = {
        search_url(QUERIES[0]): FakeResponse(200, GNEWS_BYTES),
        search_url(QUERIES[1]): FakeResponse(429, b"x" * 1100, ctype="text/html"),
    }
    session = FakeSession(routes)
    feed_session = FakeSession(
        {RBI_URL: FakeResponse(200, (ROOT / "tests" / "fixtures" / "rss" / "rbi_press.xml").read_bytes())}
    )

    class Both:  # one session for the feed and for Google, recording the order
        gets: list[str] = []

        def get(self, url, **kw):
            self.gets.append(url)
            return (feed_session if url == RBI_URL else session).get(url, **kw)

        def close(self):
            pass

    both = Both()
    watchlist = searches_watchlist()
    watchlist["feeds"] = {"rbi_press": {"publisher": "RBI", "url": RBI_URL, "enabled": True}}
    deps = make_deps(tmp_path, both, watchlist=watchlist)
    clock = deps.test_clock
    assert run_update("cli", deps=deps, steps=("mcx_bhavcopy", "feeds", "google_news")) == EXIT_PARTIAL  # the original steps

    google_gets = [u for u in both.gets if u != RBI_URL]
    assert google_gets == [search_url(QUERIES[0]), search_url(QUERIES[1])]  # nothing after the 429

    log = rows(tmp_path, "SELECT source, label, status, reason, http_status FROM fetch_log ORDER BY log_id")
    news = [r for r in log if r["source"] == "google_news"]
    assert [(r["status"], r["reason"]) for r in news] == [
        ("ok", None),
        ("blocked", "http_429"),
        ("blocked", "stopped_after_429"),
        ("blocked", "stopped_after_429"),
        ("blocked", "stopped_after_429"),
    ]
    assert news[1]["http_status"] == 429 and news[2]["http_status"] is None
    # the other sources are unaffected
    assert [(r["source"], r["status"]) for r in log if r["source"] != "google_news"] == [
        ("mcx_bhavcopy", "skipped"),
        ("rbi_press", "ok"),
    ]
    assert len(rows(tmp_path, "SELECT * FROM announcements")) == 3
    assert len(rows(tmp_path, "SELECT * FROM news_headlines")) == 3  # the first search was kept

    # the cooldown is on the guard: 600 s from the 429
    assert gnews_state(tmp_path)["blocked_until"] == clock.now + 600
    assert "429" in gnews_state(tmp_path)["last_block_reason"]


def test_next_run_inside_the_cooldown_makes_no_request(tmp_path, news_only):
    first = FakeSession(default=FakeResponse(429, b"slow down", ctype="text/html"))
    deps = make_deps(tmp_path, first)
    assert run_update("cli", deps=deps) == EXIT_FAILED
    assert len(first.gets) == 1

    second = FakeSession()  # any GET would raise
    deps2 = make_deps(tmp_path, second, clock=deps.test_clock)
    assert run_update("cli", deps=deps2) == EXIT_FAILED
    assert second.gets == []
    log = rows(tmp_path, "SELECT reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert [r["reason"] for r in log[-5:]] == ["guard_refused"] * 5


def test_html_instead_of_feed_is_error(tmp_path, news_only):
    html = b"<html><head><title>Sorry</title></head><body>unusual traffic</body></html>"
    session = FakeSession(
        {search_url(QUERIES[0]): FakeResponse(200, html, ctype="text/html")},
        default=FakeResponse(200, EMPTY_FEED),
    )
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    assert len(session.gets) == 5  # the next searches still ran
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert (log[0]["status"], log[0]["reason"]) == ("error", "html_instead_of_feed")
    assert {r["status"] for r in log[1:]} == {"ok"}
    assert rows(tmp_path, "SELECT * FROM news_headlines") == []


def test_one_failed_search_does_not_stop_the_next(tmp_path, news_only):
    session = FakeSession(
        {
            search_url(QUERIES[0]): TimeoutError("read timed out"),
            search_url(QUERIES[1]): FakeResponse(503, b"unavailable", ctype="text/html"),
            search_url(QUERIES[2]): FakeResponse(200, b"this is not a feed", ctype="text/plain"),
        },
        default=FakeResponse(200, GNEWS_BYTES),
    )
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    assert len(session.gets) == 5
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert [(r["status"], r["reason"]) for r in log] == [
        ("error", "timeout"),
        ("error", "http_503"),
        ("error", "not_a_feed"),
        ("ok", None),
        ("ok", None),
    ]
    assert len(rows(tmp_path, "SELECT * FROM news_headlines")) == 3
    # no 429, so no cooldown was recorded
    assert gnews_state(tmp_path)["blocked_until"] == 0.0


def test_result_cap_message(tmp_path, news_only):
    capped = feed_xml([item(n) for n in range(RESULT_CAP)])
    near = feed_xml([item(1000 + n) for n in range(RESULT_CAP - 1)])
    session = FakeSession(
        {search_url(QUERIES[0]): FakeResponse(200, capped), search_url(QUERIES[1]): FakeResponse(200, near)},
        default=FakeResponse(200, EMPTY_FEED),
    )
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    log = rows(tmp_path, "SELECT rows_fetched, rows_new, message FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert log[0]["message"] == "at result cap; items may be missed"
    assert (log[0]["rows_fetched"], log[0]["rows_new"]) == (100, 100)
    assert log[1]["message"] is None and log[1]["rows_fetched"] == 99


def test_redirect_off_google_refused(tmp_path, news_only):
    other = FakeResponse(302, b"", location="https://example.com/consent")
    session = FakeSession({search_url(QUERIES[0]): other}, default=FakeResponse(200, EMPTY_FEED))
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    assert "https://example.com/consent" not in session.gets  # never requested
    assert len(session.gets) == 5
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert (log[0]["status"], log[0]["reason"]) == ("error", "disallowed_redirect")
    assert {r["status"] for r in log[1:]} == {"ok"}


def test_redirect_inside_google_is_followed_through_the_guard(tmp_path, news_only):
    target = "https://news.google.com/rss/search?q=moved"
    session = FakeSession(
        {
            search_url(QUERIES[0]): FakeResponse(302, b"", location=target),
            target: FakeResponse(200, GNEWS_BYTES),
        },
        default=FakeResponse(200, EMPTY_FEED),
    )
    deps = make_deps(tmp_path, session)
    assert run_update("cli", deps=deps) == EXIT_OK
    assert session.gets[:2] == [search_url(QUERIES[0]), target]
    assert len(rows(tmp_path, "SELECT * FROM news_headlines")) == 3
    assert len(deps.test_clock.sleeps) == 5  # the hop was spaced like every other request


def test_disabled_search_and_bad_params_make_no_request(tmp_path, news_only):
    watchlist = {
        "searches": {
            "on": {"query": "RBI monetary policy", "window_days": 7, "enabled": True},
            "off": {"query": "never fetched", "window_days": 7, "enabled": False},
            "bad_window": {"query": "bad window", "window_days": 0, "enabled": True},
            "no_query": {"query": "", "window_days": 7, "enabled": True},
        }
    }
    session = FakeSession({search_url("RBI monetary policy"): FakeResponse(200, EMPTY_FEED)})
    assert run_update("cli", deps=make_deps(tmp_path, session, watchlist=watchlist)) == EXIT_PARTIAL
    assert session.gets == [search_url("RBI monetary policy")]
    log = rows(tmp_path, "SELECT label, status, reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert [(r["status"], r["reason"]) for r in log] == [
        ("ok", None),
        ("error", "bad_search_params"),
        ("error", "bad_search_params"),
    ]


def test_no_searches_means_no_rows(tmp_path, news_only):
    session = FakeSession()
    deps = make_deps(tmp_path, session, watchlist={"searches": {}})
    assert run_update("cli", deps=deps) == EXIT_OK
    assert session.gets == []
    assert rows(tmp_path, "SELECT * FROM fetch_log") == []


def test_raw_google_responses_are_not_stored(tmp_path, news_only):
    session = FakeSession(default=FakeResponse(200, GNEWS_BYTES))
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    assert [p for p in paths.RAW_DIR.rglob("*") if p.is_file()] == []
    assert [p for p in tmp_path.rglob("*.xml*")] == []
    log = rows(tmp_path, "SELECT raw_file FROM fetch_log WHERE source = 'google_news'")
    assert {r["raw_file"] for r in log} == {None}
    source = (ROOT / "src" / "mcx_research" / "pipeline" / "news.py").read_text(encoding="utf-8")
    assert "save_gz" not in source


def test_crash_inside_a_search_is_isolated(tmp_path, news_only, monkeypatch):
    from mcx_research.pipeline import news as news_module

    real = news_module.parse_feed
    calls = []

    def flaky(body, *, fetched_at):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("boom\nsecond line")
        return real(body, fetched_at=fetched_at)

    monkeypatch.setattr(news_module, "parse_feed", flaky)
    session = FakeSession(default=FakeResponse(200, GNEWS_BYTES))
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    log = rows(tmp_path, "SELECT status, reason, message FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    assert (log[0]["status"], log[0]["reason"]) == ("error", "parse_error")
    assert "\n" not in log[0]["message"]
    assert {r["status"] for r in log[1:]} == {"ok"}


def test_source_note_carries_the_dated_correction():
    text = SOURCE_NOTE.read_text(encoding="utf-8")
    assert text.count("Phase 2 correction") == 1
    assert "2026-12-12" in text and "same entry id" in text
    assert "differs between queries (research" not in text
