"""Isolation across every source, and the network wait at the start of a run (plan 02-13, UPD-03). Offline.

Plan 03-07 added three steps (mcx_spot, yahoo, move_flags) to the nightly order. This module's
original matrix, counts and exit-code assertions were written for the three original steps, so
``World.run`` restricts its runs to ORIGINAL_STEPS through run_update's ``steps`` argument; no
assertion was changed. The new steps have their own isolation tests at the end of the module,
which run with ``steps`` set to the step under test plus the steps that must survive.

ROADMAP criterion 3, shown in tests: for every source (the MCX bhavcopy, each official feed, a
Google News search) and every way of failing (timeout, HTTP 500, an HTML page instead of data, a
parser exception, a guard refusal), the other sources still store their rows, the failing source's
reason is in fetch_log, and the run ends partial. When every source fails the run ends failed.

Also here: a run that starts before the network is back waits for it (300 s, a probe every 15 s on
a fake clock), and ends failed with the reason ``no_network`` if it never comes.

``World`` builds one complete fake outside world (the MCX session, the HTTP session for the feeds
and Google, guard state, clock) with every path passed in. tests/test_update_concurrency.py reuses
it in child processes, where no conftest guard exists, so nothing here reads a production default.

Research tool for personal use, not investment advice.
"""

import json
import socket
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from mcx_research.config import load_watchlist
from mcx_research.db import connect
from mcx_research.loaders.google_news import build_url
from mcx_research.loaders.guards import make_guards
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.pipeline import bhavcopy as bhavcopy_step
from mcx_research.pipeline import feeds as feeds_step
from mcx_research.pipeline import news as news_step
from mcx_research.pipeline import update
from mcx_research.loaders.yahoo import YahooRateLimited
from mcx_research.pipeline.bhavcopy import BHAVCOPY_PAGE_URL, PAST_URL
from mcx_research.pipeline.spot import SPOT_URL
from mcx_research.pipeline.update import (
    EXIT_FAILED,
    EXIT_OK,
    EXIT_PARTIAL,
    Deps,
    default_network_probe,  # imported at collection time: the real function, before conftest replaces it
    run_update,
    wait_for_network,
)

IST = ZoneInfo("Asia/Kolkata")
FIXTURES = Path(__file__).parent / "fixtures"
PAGE = (FIXTURES / "mcx_bhavcopy" / "page_trimmed.html").read_bytes()
GNEWS = (FIXTURES / "rss" / "gnews.xml").read_bytes()
JSON_TYPE = "application/json; charset=utf-8"
SPOT_BODY = (FIXTURES / "mcx_spot" / "known_dates_trimmed.json").read_bytes()
YAHOO_FIXTURES = {  # one real-shaped frame per seeded ticker (NALCO reuses the Hindalco frame)
    "INR=X": "INR_X.csv",
    "HINDALCO.NS": "HINDALCO_NS.csv",
    "NATIONALUM.NS": "HINDALCO_NS.csv",
    "VEDL.NS": "actions_VEDL_NS.csv",
    "^CNXMETAL": "CNXMETAL.csv",
    "^NSEI": "NSEI.csv",
}
EMPTY_PAST = json.dumps(
    {"IsSuccess": True, "Message": "Request was successful", "Data": [], "Metadata": None}
).encode()

FEED_FILES = {
    "rbi_press": ("https://rbi.org.in/pressreleases_rss.xml", "rbi_press.xml", 3),
    "rbi_notifications": ("https://rbi.org.in/notifications_rss.xml", "rbi_notifications.xml", 2),
    "sebi": ("https://www.sebi.gov.in/sebirss.xml", "sebi.xml", 3),
    "pib_press": ("https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3", "pib.xml", 3),
}
FEED_URLS = {name: spec[0] for name, spec in FEED_FILES.items()}
FEED_BODIES = {name: (FIXTURES / "rss" / spec[1]).read_bytes() for name, spec in FEED_FILES.items()}
FEED_ROWS = {name: spec[2] for name, spec in FEED_FILES.items()}
QUERIES = [
    "MCX aluminium",
    "aluminium price India",
    "India aluminium import duty",
    "India metal import duty policy",
    "RBI monetary policy",
]
ORIGINAL_STEPS = ("mcx_bhavcopy", "feeds", "google_news")  # the steps this module's matrix was written for
FAILING_SEARCH = 2  # the third search is the one that fails in the matrix
SNAPSHOT_ROWS = 74  # FUTCOM rows in page_trimmed.html
HEADLINES = 3  # items in gnews.xml
DATA_TABLES = (
    "mcx_futures_contracts",
    "mcx_bhavcopy_days",
    "announcements",
    "news_headlines",
    "news_headline_hits",
    "value_revisions",
)


def fixture_yahoo(symbol, exchange_tz, *, start=None):
    """The fake Yahoo fetch: a committed fixture frame per ticker, never a request."""
    return pd.read_csv(FIXTURES / "yahoo" / YAHOO_FIXTURES[symbol], index_col="Date", parse_dates=True)


def ist(year, month, day, hour=8, minute=0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


def search_url(query: str) -> str:
    return build_url(query, 7)


def always_online() -> bool:
    return True


# --------------------------------------------------------------------------- #
# The fake outside world
# --------------------------------------------------------------------------- #


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/xml"):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        self.url = ""


class SimClock:
    """Epoch seconds that only move when something sleeps, so waits are observable and instant."""

    def __init__(self, moment: datetime):
        self.now = moment.timestamp()
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class HttpSession:
    """The feeds and the five Google searches, by URL. A route holds a response or an exception."""

    def __init__(self, routes: dict):
        self.routes = dict(routes)
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        if url not in self.routes:
            raise AssertionError(f"unexpected GET {url}")
        item = self.routes[url]
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        pass


class McxSession:
    """The MCX site: the page answer for the bhavcopy page, an empty answer (a holiday) for any past
    date and, since plan 03-07, ``spot_answer`` for the spot archive (None: not expected)."""

    def __init__(self, page_answer, spot_answer=None):
        self.page_answer = page_answer
        self.spot_answer = spot_answer
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        if url == BHAVCOPY_PAGE_URL:
            if isinstance(self.page_answer, Exception):
                raise self.page_answer
            return self.page_answer
        if url == PAST_URL:
            return FakeResponse(200, EMPTY_PAST, JSON_TYPE)
        if url == SPOT_URL and self.spot_answer is not None:
            if isinstance(self.spot_answer, Exception):
                raise self.spot_answer
            return self.spot_answer
        raise AssertionError(f"unexpected MCX GET {url}")

    def close(self):
        pass


class RefusingGuard:
    """A real guard, except that its Nth acquire() raises GuardRefused (as if the guard said no)."""

    def __init__(self, real, refuse_on: int):
        self._real = real
        self._refuse_on = refuse_on
        self.calls = 0

    def acquire(self):
        self.calls += 1
        if self.calls == self._refuse_on:
            raise GuardRefused("refused by the test guard")
        return self._real.acquire()

    def __getattr__(self, name):
        return getattr(self._real, name)


def default_routes() -> dict:
    routes = {FEED_URLS[name]: FakeResponse(200, FEED_BODIES[name]) for name in FEED_URLS}
    routes.update({search_url(q): FakeResponse(200, GNEWS) for q in QUERIES})
    return routes


class World:
    """One database, one guard state file, one raw folder, one clock and both fake sessions."""

    def __init__(
        self,
        db_path,
        state_path,
        raw_root,
        *,
        moment: datetime | None = None,
        watchlist: dict | None = None,
        mcx_answer=None,
        probe=always_online,
    ):
        self.db_path = Path(db_path)
        self.state_path = Path(state_path)
        self.raw_root = Path(raw_root)
        self.clock = SimClock(moment or ist(2026, 12, 12))
        self.watchlist = watchlist if watchlist is not None else load_watchlist()
        self.mcx_answer = mcx_answer if mcx_answer is not None else FakeResponse(200, PAGE, "text/html")
        self.probe = probe
        self.http = HttpSession(default_routes())
        self.mcx_sessions: list[McxSession] = []
        self.refuse: dict[str, int] = {}  # guard name -> which acquire() call is refused
        self.steps: tuple[str, ...] | None = ORIGINAL_STEPS  # None: every step in STEPS
        self.spot_answer = FakeResponse(200, SPOT_BODY, JSON_TYPE)  # the spot archive, every request
        self.yahoo_history = fixture_yahoo  # the Yahoo fetch; replace it to make Yahoo fail

    @classmethod
    def in_(cls, tmp_path, **kwargs):
        return cls(tmp_path / "t.db", tmp_path / "rate_state.json", tmp_path / "raw", **kwargs)

    def _guards(self, clock, sleep):
        guards = make_guards(self.state_path, clock=clock, sleep=sleep, carry_over=False)
        for name, nth in self.refuse.items():
            guards[name] = RefusingGuard(guards[name], nth)
        return guards

    def _mcx_session(self):
        session = McxSession(self.mcx_answer, self.spot_answer)
        self.mcx_sessions.append(session)
        return session

    def deps(self) -> Deps:
        return Deps(
            connect=lambda: connect(self.db_path),
            session_factory=lambda: self.http,
            guards_factory=self._guards,
            load_watchlist=lambda: self.watchlist,
            clock=self.clock,
            sleep=self.clock.sleep,
            mcx_session_factory=self._mcx_session,
            raw_root=self.raw_root,
            network_probe=self.probe,
            yahoo_history=self.yahoo_history,
        )

    def run(self, started_by: str = "cli") -> int:
        return run_update(started_by, deps=self.deps(), steps=self.steps)

    def rows(self, sql: str, args=()) -> list[dict]:
        return query_rows(self.db_path, sql, args)

    def counts(self) -> dict[str, int]:
        return table_counts(self.db_path)


def query_rows(db_path, sql: str, args=()) -> list[dict]:
    conn = connect(db_path)
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def table_counts(db_path) -> dict[str, int]:
    conn = connect(db_path)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in DATA_TABLES}
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Making one source fail, in one way
# --------------------------------------------------------------------------- #

SOURCES = ("mcx_bhavcopy", "rbi_press", "sebi", "pib_press", "google_news")
SHAPES = ("timeout", "http_500", "html_page", "parser_exception", "guard_refused")

# (status, reason) in fetch_log for each failure shape. An MCX HTML page is a block (the long
# cooldown); the same page from a feed or Google is an error.
EXPECTED_MCX = {
    "timeout": ("error", "timeout"),
    "http_500": ("error", "http_500"),
    "html_page": ("blocked", "no_bhavcopy_div"),
    "parser_exception": ("error", "parse_error"),
    "guard_refused": ("blocked", "guard_refused"),
}
EXPECTED_OTHER = {
    "timeout": ("error", "timeout"),
    "http_500": ("error", "http_500"),
    "html_page": ("error", "html_instead_of_feed"),
    "parser_exception": ("error", "parse_error"),
    "guard_refused": ("blocked", "guard_refused"),
}


def _failing_answer(shape: str, html: bytes):
    if shape == "timeout":
        return TimeoutError("read timed out")
    if shape == "http_500":
        return FakeResponse(500, b"internal error", "text/html")
    return FakeResponse(200, html, "text/html")


def inject(world: World, monkeypatch, source: str, shape: str) -> tuple[str, str]:
    """Make ``source`` fail in the way ``shape`` names; returns the (status, reason) it must log."""
    if source == "mcx_bhavcopy":
        if shape in ("timeout", "http_500", "html_page"):
            world.mcx_answer = _failing_answer(shape, b"<html><body>Just a moment...</body></html>")
        elif shape == "parser_exception":
            def boom(body, *, today):
                raise KeyError("Symbol")

            monkeypatch.setattr(bhavcopy_step, "parse_page", boom)
        else:
            world.refuse["mcx"] = 1  # the warm-up request is refused
        return EXPECTED_MCX[shape]

    if source == "google_news":
        url = search_url(QUERIES[FAILING_SEARCH])
        if shape in ("timeout", "http_500", "html_page"):
            world.http.routes[url] = _failing_answer(shape, b"<html><body>unusual traffic</body></html>")
        elif shape == "parser_exception":
            real, calls = news_step.parse_feed, []

            def flaky(body, *, fetched_at):
                calls.append(1)
                if len(calls) == FAILING_SEARCH + 1:
                    raise ValueError("boom\nsecond line")
                return real(body, fetched_at=fetched_at)

            monkeypatch.setattr(news_step, "parse_feed", flaky)
        else:
            world.refuse["gnews"] = FAILING_SEARCH + 1
        return EXPECTED_OTHER[shape]

    url = FEED_URLS[source]
    if shape in ("timeout", "http_500", "html_page"):
        world.http.routes[url] = _failing_answer(shape, b"<html><body>Access Denied</body></html>")
    elif shape == "parser_exception":
        real, target = feeds_step.parse_feed, FEED_BODIES[source]

        def flaky_feed(publisher, body):
            if body == target:
                raise KeyError("link")
            return real(publisher, body)

        monkeypatch.setattr(feeds_step, "parse_feed", flaky_feed)
    else:
        world.refuse["rss"] = list(FEED_URLS).index(source) + 1
    return EXPECTED_OTHER[shape]


def stored_announcements(world: World) -> dict[str, int]:
    rows = world.rows(
        "SELECT w.item_key AS key, COUNT(*) AS n FROM announcements a "
        "JOIN watchlist_items w ON w.item_id = a.item_id GROUP BY w.item_key"
    )
    return {r["key"].split(":", 1)[-1]: r["n"] for r in rows}


# --------------------------------------------------------------------------- #
# UPD-03: the isolation matrix
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("source", SOURCES)
def test_isolation_matrix(tmp_path, monkeypatch, source, shape):
    world = World.in_(tmp_path)
    expected = inject(world, monkeypatch, source, shape)

    assert world.run() == EXIT_PARTIAL

    log = world.rows("SELECT source, label, status, reason, message FROM fetch_log ORDER BY log_id")
    if source == "google_news":
        failing = [r for r in log if r["source"] == source and r["label"] == QUERIES[FAILING_SEARCH]]
    else:
        failing = [r for r in log if r["source"] == source]
    assert len(failing) == 1
    assert (failing[0]["status"], failing[0]["reason"]) == expected
    assert failing[0]["message"]  # the reason comes with a sentence, and it is one line
    assert "\n" not in failing[0]["message"]

    # every other source logged a clean result
    others = [r for r in log if r is not failing[0]]
    assert others and {r["status"] for r in others} == {"ok"}, others
    logged = {r["source"] for r in log}
    assert {"mcx_bhavcopy", *FEED_URLS, "google_news"} <= logged

    # ... and stored its rows
    counts = world.counts()
    if source == "mcx_bhavcopy":
        assert counts["mcx_futures_contracts"] == 0 and counts["mcx_bhavcopy_days"] == 0
    else:
        assert counts["mcx_futures_contracts"] == SNAPSHOT_ROWS
    assert stored_announcements(world) == {
        name: rows for name, rows in FEED_ROWS.items() if name != source
    }
    searches_ok = len(QUERIES) - (1 if source == "google_news" else 0)
    assert counts["news_headlines"] == HEADLINES
    assert counts["news_headline_hits"] == HEADLINES * searches_ok

    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "partial"}]


def test_matrix_is_five_by_five():
    assert len(SOURCES) * len(SHAPES) == 25


def test_all_sources_fail(tmp_path):
    world = World.in_(tmp_path)
    world.mcx_answer = FakeResponse(500, b"internal error", "text/html")
    for url in FEED_URLS.values():
        world.http.routes[url] = TimeoutError("read timed out")
    for query in QUERIES:
        world.http.routes[search_url(query)] = FakeResponse(500, b"unavailable", "text/html")

    assert world.run() == EXIT_FAILED

    log = world.rows("SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    assert len(log) == 1 + len(FEED_URLS) + len(QUERIES)
    assert {r["status"] for r in log} == {"error"}
    assert [r["reason"] for r in log[:1]] == ["http_500"]
    assert {r["reason"] for r in log[1:5]} == {"timeout"}
    assert {r["reason"] for r in log[5:]} == {"http_500"}
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "failed"}]
    assert {t: n for t, n in world.counts().items() if t != "value_revisions"} == {
        t: 0 for t in DATA_TABLES if t != "value_revisions"
    }


def test_skipped_is_not_failure(tmp_path):
    world = World.in_(tmp_path)
    assert world.run() == EXIT_OK  # stores the snapshot for Friday 2026-12-11
    assert world.run("scheduler") == EXIT_OK  # same day: the page is not asked again (WR-06: the catch-up continues)

    mcx = world.rows(
        "SELECT status, reason FROM fetch_log WHERE source = 'mcx_bhavcopy' ORDER BY log_id"
    )
    assert [(r["status"], r["reason"]) for r in mcx] == [("ok", None), ("skipped", "snapshot_stored")]
    # WR-06 (2026-12-16): the second run asks no page, only past dates; run 1 asked 4 after the page.
    # CR-R1: the second run builds a new MCX session, whose warm-up takes one of its 4 requests: 3 dates
    catchup = world.rows("SELECT label FROM fetch_log WHERE source = 'mcx_bhavcopy_catchup' ORDER BY log_id")
    assert len(catchup) == 7 and len({r["label"] for r in catchup}) == 7
    assert [url for session in world.mcx_sessions for url in session.gets].count(BHAVCOPY_PAGE_URL) == 1
    assert world.rows("SELECT status FROM fetch_runs ORDER BY run_id") == [{"status": "ok"}] * 2


def test_failed_mcx_leaves_a_clean_error_for_the_next_night(tmp_path):
    """A source that failed once does not poison the next run: the next night stores the snapshot."""
    world = World.in_(tmp_path)
    world.mcx_answer = FakeResponse(500, b"internal error", "text/html")
    assert world.run() == EXIT_PARTIAL
    assert world.counts()["mcx_futures_contracts"] == 0

    world.mcx_answer = FakeResponse(200, PAGE, "text/html")
    world.clock.now = ist(2026, 12, 13, 8, 0).timestamp()  # well past the 120 s soft cooldown
    assert world.run() == EXIT_OK
    assert world.counts()["mcx_futures_contracts"] == SNAPSHOT_ROWS


# --------------------------------------------------------------------------- #
# UPD-03: the network wait
# --------------------------------------------------------------------------- #


def test_offline_run_fails_cleanly(tmp_path):
    world = World.in_(tmp_path)
    probes: list[int] = []

    def offline() -> bool:
        probes.append(len(world.clock.sleeps))
        return False

    world.probe = offline
    started = world.clock.now
    assert world.run() == EXIT_FAILED

    assert world.clock.sleeps == [15.0] * 20  # a probe every 15 s ...
    assert world.clock.now - started == 300.0  # ... for 300 s
    assert probes == list(range(21))  # probe, sleep, probe, ... and one last probe at the deadline

    log = world.rows("SELECT source, status, reason, message, http_status FROM fetch_log")
    assert log == [
        {
            "source": "network",
            "status": "error",
            "reason": "no_network",
            "message": "no network after 300 s; nothing fetched",
            "http_status": None,
        }
    ]
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "failed"}]
    assert world.http.gets == [] and world.mcx_sessions == []  # no request of any kind
    assert set(world.counts().values()) == {0}  # no data row
    assert world.rows("SELECT COUNT(*) AS n FROM watchlist_items") == [{"n": 0}]  # not even the seed sync


def test_network_comes_back(tmp_path):
    world = World.in_(tmp_path)
    probes: list[int] = []

    def comes_back() -> bool:
        probes.append(len(world.clock.sleeps))
        return len(probes) >= 3

    world.probe = comes_back
    assert world.run() == EXIT_OK

    assert probes[:3] == [0, 1, 2]  # offline, offline, online
    assert world.clock.sleeps[:2] == [15.0, 15.0]  # exactly two waits
    assert len(probes) == 3  # not probed again once the run goes on
    assert world.rows("SELECT COUNT(*) AS n FROM fetch_log WHERE source = 'network'") == [{"n": 0}]
    assert world.counts()["mcx_futures_contracts"] == SNAPSHOT_ROWS
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "ok"}]


def test_run_uses_the_module_default_probe_when_none_is_given(tmp_path, monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(update, "default_network_probe", lambda: seen.append(1) or True)
    world = World.in_(tmp_path, probe=None)
    assert world.run() == EXIT_OK
    assert seen == [1]


def test_wait_for_network_returns_at_once_when_online():
    sleeps: list[float] = []
    assert wait_for_network(always_online, clock=lambda: 0.0, sleep=sleeps.append) is True
    assert sleeps == []


def test_wait_for_network_treats_a_raising_probe_as_offline():
    calls: list[int] = []

    def flaky() -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise OSError("network is unreachable")
        if len(calls) == 2:
            raise RuntimeError("anything at all")
        return True

    clock = SimClock(ist(2026, 12, 12))
    assert wait_for_network(flaky, clock=clock, sleep=clock.sleep) is True
    assert clock.sleeps == [15.0, 15.0]


def test_wait_for_network_gives_up_at_the_deadline():
    clock = SimClock(ist(2026, 12, 12))
    probes: list[float] = []

    def offline() -> bool:
        probes.append(clock.now)
        return False

    assert wait_for_network(offline, deadline_s=40, interval_s=15, clock=clock, sleep=clock.sleep) is False
    assert len(probes) == 3 and clock.sleeps == [15, 15]  # a probe at 0, 15 and 30 s; 45 s is past 40


def test_default_probe_is_a_bare_tcp_connect(monkeypatch):
    opened: list[tuple] = []

    class Connection:
        closed = False

        def close(self):
            self.closed = True

    connection = Connection()

    def fake_connect(address, timeout=None):
        opened.append((address, timeout))
        return connection

    monkeypatch.setattr(socket, "create_connection", fake_connect)
    assert default_network_probe() is True
    assert opened == [(("news.google.com", 443), 5)]  # no HTTP, no MCX host
    assert connection.closed


def test_default_probe_is_false_when_the_connect_fails(monkeypatch):
    def refuse(address, timeout=None):
        raise OSError("network is unreachable")

    monkeypatch.setattr(socket, "create_connection", refuse)
    assert default_network_probe() is False


# --------------------------------------------------------------------------- #
# Plan 03-07: the spot and Yahoo steps are isolated from every other step
# --------------------------------------------------------------------------- #


def _full_world(tmp_path) -> World:
    world = World.in_(tmp_path)
    world.steps = None  # every step, in STEPS order
    return world


def _assert_other_sources_stored(world: World, *, bhavcopy=True, spot=True, yahoo=True):
    counts = world.counts()
    assert (counts["mcx_futures_contracts"] == SNAPSHOT_ROWS) is bhavcopy
    spot_rows = world.rows("SELECT COUNT(*) AS n FROM mcx_spot_sessions")[0]["n"]
    assert (spot_rows > 0) is spot
    bars = world.rows("SELECT COUNT(*) AS n FROM series_daily")[0]["n"]
    assert (bars > 0) is yahoo
    assert stored_announcements(world) == FEED_ROWS
    assert counts["news_headlines"] == HEADLINES


def test_spot_crash_leaves_yahoo_feeds_and_news_stored(tmp_path, monkeypatch):
    def boom(ctx):
        raise RuntimeError("spot exploded")

    monkeypatch.setattr(
        update, "STEPS", [(name, boom if name == "mcx_spot" else step) for name, step in update.STEPS]
    )
    world = _full_world(tmp_path)

    assert world.run() == EXIT_PARTIAL

    log = world.rows("SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    crashed = [r for r in log if r["source"] == "mcx_spot"]
    assert [(r["status"], r["reason"]) for r in crashed] == [("error", "step_crashed")]
    assert {"yahoo", "move_flags", "google_news", *FEED_URLS} <= {r["source"] for r in log}
    _assert_other_sources_stored(world, spot=False)
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "partial"}]


def test_yahoo_rate_limit_leaves_feeds_and_news_stored(tmp_path):
    def limited(symbol, exchange_tz, *, start=None):
        raise YahooRateLimited("Too Many Requests")

    world = _full_world(tmp_path)
    world.yahoo_history = limited

    assert world.run() == EXIT_PARTIAL

    yahoo = world.rows("SELECT status, reason FROM fetch_log WHERE source = 'yahoo' ORDER BY log_id")
    assert yahoo and {r["status"] for r in yahoo} == {"blocked"}
    assert yahoo[0]["reason"] == "rate_limited"
    _assert_other_sources_stored(world, yahoo=False)
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "partial"}]


def test_spot_html_block_does_not_stop_yahoo(tmp_path):
    world = _full_world(tmp_path)
    world.spot_answer = FakeResponse(200, b"<html><body>Just a moment...</body></html>", "text/html")

    assert world.run() == EXIT_PARTIAL

    spot = world.rows("SELECT status, reason FROM fetch_log WHERE source LIKE 'mcx_spot%' ORDER BY log_id")
    assert spot and spot[0]["status"] == "blocked"
    yahoo = world.rows("SELECT status FROM fetch_log WHERE source = 'yahoo'")
    assert len(yahoo) == 6 and {r["status"] for r in yahoo} == {"ok"}
    _assert_other_sources_stored(world, spot=False)
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "partial"}]
