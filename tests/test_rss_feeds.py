"""The four official feeds (RBI press releases, RBI notifications, SEBI, PIB): parsers on the
recorded fixtures, then whole runs through run_update with a fake session (plan 02-07). Offline.

Research tool for personal use, not investment advice.
"""

from pathlib import Path

import pytest

from mcx_research.db import connect
from mcx_research.loaders import rss_feeds
from mcx_research.loaders.guards import make_guards
from mcx_research.loaders.rss_feeds import FeedLanguageError, normalise_link, parse_feed
from mcx_research.pipeline.update import EXIT_FAILED, EXIT_OK, EXIT_PARTIAL, Deps, run_update


# these tests count the feeds' own log rows and exit codes; the MCX step has its own tests
pytestmark = pytest.mark.usefixtures("feeds_only_steps")

FIXTURES = Path(__file__).parent / "fixtures" / "rss"
RBI_PRESS = (FIXTURES / "rbi_press.xml").read_bytes()
RBI_NOTIF = (FIXTURES / "rbi_notifications.xml").read_bytes()
SEBI = (FIXTURES / "sebi.xml").read_bytes()
PIB = (FIXTURES / "pib.xml").read_bytes()

URLS = {
    "rbi_press": "https://rbi.org.in/pressreleases_rss.xml",
    "rbi_notifications": "https://rbi.org.in/notifications_rss.xml",
    "sebi": "https://www.sebi.gov.in/sebirss.xml",
    "pib_press": "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3",
}
PIB_FIRST_TITLE = "India’s Alang Ship Recycling Yards Move Towards EU-Approved List, a First for non-OECD country"


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/xml"):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        self.url = ""


class FakeSession:
    def __init__(self, routes):
        self.routes = dict(routes)
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        item = self.routes[url]
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        self.now += 60.0
        return self.now


def four_feed_session(**overrides):
    bodies = {"rbi_press": RBI_PRESS, "rbi_notifications": RBI_NOTIF, "sebi": SEBI, "pib_press": PIB}
    routes = {}
    for name, body in bodies.items():
        value = overrides.get(name, body)
        routes[URLS[name]] = value if isinstance(value, Exception) else FakeResponse(200, value)
    return FakeSession(routes)


def make_deps(tmp_path, session):
    # no load_watchlist override: the real config/watchlist.toml is the seed
    return Deps(
        connect=lambda: connect(tmp_path / "t.db"),
        session_factory=lambda: session,
        guards_factory=lambda clock, sleep: make_guards(
            tmp_path / "rate_state.json", clock=clock, sleep=lambda s: None, carry_over=False
        ),
        clock=FakeClock(),
        sleep=lambda s: None,
    )


def rows(tmp_path, sql, args=()):
    conn = connect(tmp_path / "t.db")
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Parsers
# --------------------------------------------------------------------------- #


def test_parse_sebi():
    parsed = parse_feed("SEBI", SEBI)
    assert len(parsed) == 3
    first = parsed[0]
    assert first.publisher == "SEBI"
    assert first.published_raw == "11 Dec, 2026 +0530"
    assert first.published_date == "2026-12-11"
    assert first.published_at is None
    assert first.date_precision == "date"
    assert first.title.startswith("Final Order in respect of Oro Financial")
    assert first.link_key.startswith("https://sebi.gov.in/enforcement/orders/dec-2026/")


def test_parse_sebi_unreadable_date_keeps_the_text():
    body = SEBI.replace(b"11 Dec, 2026 +0530", b"sometime last week", 1)
    first = parse_feed("SEBI", body)[0]
    assert first.published_raw == "sometime last week"
    assert (first.published_date, first.date_precision) == (None, "none")


def test_parse_pib():
    parsed = parse_feed("PIB", PIB)
    assert len(parsed) == 3
    assert {r.publisher for r in parsed} == {"PIB"}
    assert all(r.published_raw is None and r.published_at is None and r.published_date is None for r in parsed)
    assert {r.date_precision for r in parsed} == {"none"}
    assert all(r.summary_text is None for r in parsed)
    assert parsed[0].link_key == "https://pib.gov.in/PressReleaseIframePage.aspx?PRID=2348782"
    assert parsed[0].title == PIB_FIRST_TITLE


def test_pib_non_english_first_title_is_flagged(tmp_path):
    hindi = "भारत के अलंग जहाज पुनर्चक्रण यार्ड यूरोपीय संघ की सूची की ओर".encode()
    body = PIB.replace(PIB_FIRST_TITLE.encode(), hindi, 1)
    assert hindi in body
    with pytest.raises(FeedLanguageError):
        parse_feed("PIB", body)

    session = four_feed_session(pib_press=body)
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log WHERE source = 'pib_press'")
    assert [(r["status"], r["reason"]) for r in log] == [("error", "not_english")]
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements WHERE publisher = 'PIB'")[0]["n"] == 0
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 8  # the others stored


def test_parse_rbi_notifications():
    parsed = parse_feed("RBI", RBI_NOTIF)
    assert len(parsed) == 2
    assert {r.date_precision for r in parsed} == {"time"}
    assert parsed[0].published_date == "2026-12-10"
    assert parsed[0].published_at == "2026-12-10T12:30:00Z"  # 18:00 IST


def test_parse_feed_unknown_publisher():
    with pytest.raises(ValueError):
        parse_feed("NOPE", RBI_PRESS)


def test_normalise_link_merges_scheme_and_www():
    a = normalise_link("http://www.rbi.org.in/Scripts/X.aspx?Id=1#top")
    b = normalise_link("https://rbi.org.in/Scripts/X.aspx?Id=1")
    assert a == b
    assert normalise_link("https://rbi.org.in/Scripts/X.aspx?Id=2") != b
    assert rss_feeds.normalise_link("https://www.sebi.gov.in/a.html") == "https://sebi.gov.in/a.html"


# --------------------------------------------------------------------------- #
# Whole runs
# --------------------------------------------------------------------------- #


def test_overlap_warning(tmp_path):
    session = four_feed_session()
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    first_run = rows(tmp_path, "SELECT source, message FROM fetch_log")
    assert all("no overlap" not in (r["message"] or "") for r in first_run)  # nothing stored before

    # same bytes again: every link is shared, no warning
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    second = rows(tmp_path, "SELECT message FROM fetch_log WHERE run_id = 2")
    assert len(second) == 4 and all("no overlap" not in (r["message"] or "") for r in second)

    # one new link and two shared links: still no warning
    partly = RBI_PRESS.replace(b"prid=64189", b"prid=99999")
    assert partly != RBI_PRESS
    assert run_update("cli", deps=make_deps(tmp_path, four_feed_session(rbi_press=partly))) == EXIT_OK
    third = rows(tmp_path, "SELECT message, rows_new FROM fetch_log WHERE run_id = 3 AND source = 'rbi_press'")
    assert third[0]["rows_new"] == 1 and "no overlap" not in (third[0]["message"] or "")

    # RBI press now answers with the notifications feed: nothing shared with what is stored
    jumped = four_feed_session(rbi_press=RBI_NOTIF)
    assert run_update("cli", deps=make_deps(tmp_path, jumped)) == EXIT_OK  # status stays ok
    fourth = rows(tmp_path, "SELECT status, message FROM fetch_log WHERE run_id = 4 AND source = 'rbi_press'")
    assert fourth[0]["status"] == "ok"
    assert "no overlap with stored items" in fourth[0]["message"]


def test_all_four_feeds_in_one_run(tmp_path):
    session = four_feed_session()
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    assert session.gets == [URLS[n] for n in ("rbi_press", "rbi_notifications", "sebi", "pib_press")]

    by_publisher = {
        r["publisher"]: r["n"]
        for r in rows(tmp_path, "SELECT publisher, COUNT(*) AS n FROM announcements GROUP BY publisher")
    }
    assert by_publisher == {"RBI": 5, "SEBI": 3, "PIB": 3}
    assert sum(by_publisher.values()) == 11
    log = rows(tmp_path, "SELECT source, status, rows_fetched, rows_new FROM fetch_log ORDER BY log_id")
    assert [(r["source"], r["status"], r["rows_fetched"], r["rows_new"]) for r in log] == [
        ("rbi_press", "ok", 3, 3),
        ("rbi_notifications", "ok", 2, 2),
        ("sebi", "ok", 3, 3),
        ("pib_press", "ok", 3, 3),
    ]
    pib = rows(tmp_path, "SELECT first_seen_at, date_precision, published_date FROM announcements WHERE publisher = 'PIB'")
    assert all(r["date_precision"] == "none" and r["published_date"] is None and r["first_seen_at"] for r in pib)

    # UPD-05: the same bytes again add nothing
    assert run_update("scheduler", deps=make_deps(tmp_path, session)) == EXIT_OK
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 11
    again = rows(tmp_path, "SELECT rows_fetched, rows_new FROM fetch_log WHERE run_id = 2 ORDER BY log_id")
    assert [(r["rows_fetched"], r["rows_new"]) for r in again] == [(3, 0), (2, 0), (3, 0), (3, 0)]


def test_one_feed_timing_out_leaves_the_others(tmp_path):
    session = four_feed_session(sebi=TimeoutError("read timed out"))
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    log = {
        r["source"]: r
        for r in rows(tmp_path, "SELECT source, status, reason, rows_new FROM fetch_log")
    }
    assert (log["sebi"]["status"], log["sebi"]["reason"]) == ("error", "timeout")
    assert all(log[n]["status"] == "ok" for n in ("rbi_press", "rbi_notifications", "pib_press"))
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 8
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements WHERE publisher = 'SEBI'")[0]["n"] == 0
    assert rows(tmp_path, "SELECT status FROM fetch_runs")[0]["status"] == "partial"


def test_one_feed_answering_an_error_page_leaves_the_others(tmp_path):
    session = four_feed_session()
    session.routes[URLS["sebi"]] = FakeResponse(200, b"<html><body>Access Denied</body></html>", "text/html")
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_PARTIAL
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log WHERE source = 'sebi'")
    assert [(r["status"], r["reason"]) for r in log] == [("error", "html_instead_of_feed")]
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 8


def test_all_feeds_failing_is_a_failed_run(tmp_path):
    err = TimeoutError("nope")
    session = four_feed_session(rbi_press=err, rbi_notifications=err, sebi=err, pib_press=err)
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_FAILED


def test_unfiltered_pib(tmp_path):
    # items from any ministry or topic are all stored, in feed order
    extra = (
        b"<item><title>Cabinet approves new mining policy for bauxite and aluminium</title>"
        b"<link>https://pib.gov.in/PressReleaseIframePage.aspx?PRID=2348700</link></item>"
        b"<item><title>Cricket team felicitated by the Sports Minister</title>"
        b"<link>https://pib.gov.in/PressReleaseIframePage.aspx?PRID=2348699</link></item></channel>"
    )
    body = PIB.replace(b"</channel>", extra, 1)
    assert run_update("cli", deps=make_deps(tmp_path, four_feed_session(pib_press=body))) == EXIT_OK
    stored = [r["title"] for r in rows(tmp_path, "SELECT title FROM announcements WHERE publisher = 'PIB' ORDER BY announcement_id")]
    assert len(stored) == 5
    assert any("Cricket" in t for t in stored) and any("bauxite" in t for t in stored)
    assert any("Public Sector Banks" in t for t in stored)
    fetched = rows(tmp_path, "SELECT rows_fetched FROM fetch_log WHERE source = 'pib_press'")[0]["rows_fetched"]
    assert fetched == 5
