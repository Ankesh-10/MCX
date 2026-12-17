"""The nightly MCX bhavcopy step and its place in the update pipeline (plan 02-10). Offline.

The MCX session is a fake that serves tests/fixtures/mcx_bhavcopy/page_trimmed.html (or an
error) and counts its GETs; the guard state, the raw archive and the database live in tmp_path;
time is a fake clock, so "08:00 IST on Saturday 2026-12-12" is a plain argument.

The 30-day catch-up that follows a new snapshot (plan 02-12) is switched off here, so these
tests keep measuring the page step alone; it has its own tests in tests/test_bhavcopy_catchup.py.

Research tool for personal use, not investment advice.
"""

import dataclasses
import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mcx_research.config import load_watchlist
from mcx_research.db import connect
from mcx_research.loaders.guards import MCX_HARD_COOLDOWN_S, MCX_SOFT_COOLDOWN_S, make_guards
from mcx_research.loaders.mcx_bhavcopy import BhavcopyValidationError, parse_page
from mcx_research.pipeline import bhavcopy as step
from mcx_research.pipeline import update
from mcx_research.pipeline.bhavcopy import (
    BHAVCOPY_PAGE_URL,
    MAX_NO_NEW_DATE_FETCHES_PER_DAY,
    expected_session,
    possible_gap_days,
    run_bhavcopy,
)
from mcx_research.pipeline.common import RunContext
from mcx_research.pipeline.update import EXIT_OK, EXIT_PARTIAL, Deps, run_update

# Plan 03-07 added steps; these runs keep their original meaning (bhavcopy plus the feeds).
ORIGINAL_STEPS = ("mcx_bhavcopy", "feeds", "google_news")
from mcx_research.store.futures import latest_trade_date, near_month, store_snapshot
from mcx_research.store.runs import count_fetches_since, log_fetch, start_run
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import sync_seed

IST = ZoneInfo("Asia/Kolkata")
FIXTURES = Path(__file__).parent / "fixtures"
PAGE = (FIXTURES / "mcx_bhavcopy" / "page_trimmed.html").read_bytes()
SNAPSHOT_DAY = "2026-12-11"
FEED_FIXTURES = {
    "https://rbi.org.in/pressreleases_rss.xml": "rbi_press.xml",
    "https://rbi.org.in/notifications_rss.xml": "rbi_notifications.xml",
    "https://www.sebi.gov.in/sebirss.xml": "sebi.xml",
    "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3": "pib.xml",
}

WATCHLIST = {"instruments": {"mcx_aluminium": {"source": "mcx", "symbol": "ALUMINIUM", "enabled": True}}}


def ist(year, month, day, hour=8, minute=0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


class Clock:
    """A settable clock: epoch seconds, fixed until the test moves it."""

    def __init__(self, moment: datetime | None = None):
        self.now = moment.timestamp() if moment else 0.0

    def set(self, moment: datetime) -> None:
        self.now = moment.timestamp()

    def __call__(self) -> float:
        return self.now


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/html", location=None):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        if location is not None:
            self.headers["location"] = location
        self.url = ""


def page(body: bytes = PAGE, status: int = 200) -> FakeResponse:
    return FakeResponse(status, body)


class FakeMcxSession:
    """Serves queued responses (or raises queued exceptions), then the page; counts GETs."""

    def __init__(self, queue):
        self.queue = list(queue)
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        item = self.queue.pop(0) if self.queue else page()
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        pass


class Env:
    """One database, one guard state file and one raw root; each run() is a fresh RunContext."""

    def __init__(self, tmp_path, conn, moment=None):
        self.tmp_path = tmp_path
        self.conn = conn
        self.clock = Clock(moment or ist(2026, 12, 12))
        self.guards = make_guards(
            tmp_path / "rate_state.json", clock=self.clock, sleep=lambda s: None, carry_over=False
        )
        self.raw_root = tmp_path / "raw"
        self.queue: list = []
        self.sessions: list[FakeMcxSession] = []
        self.factory_calls = 0
        self.factory_error: Exception | None = None
        self.ctx: RunContext | None = None

    def factory(self):
        self.factory_calls += 1
        if self.factory_error is not None:
            raise self.factory_error
        session = FakeMcxSession(self.queue)
        self.queue = []
        self.sessions.append(session)
        return session

    @property
    def gets(self) -> int:
        return sum(len(s.gets) for s in self.sessions)

    def mcx_state(self) -> dict:
        return json.loads((self.tmp_path / "rate_state.json").read_text(encoding="utf-8"))["mcx"]

    def run(self, moment: datetime, *queue):
        """One step run at ``moment``; the result is logged to fetch_log the way run_update does."""
        self.clock.set(moment)
        self.queue = list(queue)
        self.ctx = RunContext(
            conn=self.conn,
            run_id=start_run(self.conn, "cli"),
            session=None,
            guards=self.guards,
            started_by="cli",
            log=logging.getLogger("test"),
            clock=self.clock,
            raw_root=self.raw_root,
            mcx_session_factory=self.factory,
        )
        results = run_bhavcopy(self.ctx)
        assert len(results) == 1
        result = results[0]
        assert result.source == "mcx_bhavcopy"
        log_fetch(
            self.conn, self.ctx.run_id, source=result.source, started_at=utc_text(moment),
            status=result.status, reason=result.reason, message=result.message,
            http_status=result.http_status, rows_fetched=result.rows_fetched,
            rows_new=result.rows_new, rows_changed=result.rows_changed, min_date=result.min_date,
            max_date=result.max_date, raw_file=result.raw_file,
        )
        return result


@pytest.fixture(autouse=True)
def no_catchup(monkeypatch):
    """The page step alone: no past-date requests after a new snapshot (see tests/test_bhavcopy_catchup.py)."""
    monkeypatch.setattr(step, "run_catchup", lambda ctx, today: [])


@pytest.fixture
def env(tmp_path, tmp_db):
    sync_seed(tmp_db, WATCHLIST)
    return Env(tmp_path, tmp_db)


def seed_snapshot(conn, day: str):
    """Store the fixture's contracts as if the snapshot were for ``day`` (a real stored ledger row)."""
    snap = parse_page(PAGE, today=datetime(2026, 12, 12).date())
    moved = dataclasses.replace(
        snap, trade_date=day, rows=[{**row, "trade_date": day} for row in snap.rows]
    )
    store_snapshot(conn, moved, raw_file=None, raw_sha256=None)


def ledger_row(conn, day: str, status: str):
    conn.execute(
        "INSERT INTO mcx_bhavcopy_days(trade_date, status, source) VALUES (?, ?, 'past_date')",
        (day, status),
    )


def count(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# --------------------------------------------------------------------------- #
# Task 1: the step
# --------------------------------------------------------------------------- #


def test_first_run_stores_snapshot(env):
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("ok", None)
    assert (result.rows_fetched, result.rows_new) == (74, 74)
    assert result.min_date == result.max_date == SNAPSHOT_DAY
    assert result.raw_file.startswith("mcx_bhavcopy/2026-12/") and result.raw_file.endswith(".html.gz")
    assert (env.raw_root / result.raw_file).is_file()
    assert result.message is None  # first snapshot: nothing precedes it, no gap to report
    # warm-up plus one page request, both through the guard, one page GET on the session
    assert env.mcx_state()["count"] == 2
    assert env.sessions[0].gets == [BHAVCOPY_PAGE_URL]
    assert latest_trade_date(env.conn) == SNAPSHOT_DAY
    near = near_month(env.conn, "ALUMINIUM")
    assert [(r["trade_date"], r["expiry_date"]) for r in near] == [(SNAPSHOT_DAY, "2026-12-31")]
    ledger = env.conn.execute("SELECT status, raw_file, futcom_rows FROM mcx_bhavcopy_days").fetchall()
    assert [tuple(r) for r in ledger] == [("stored", result.raw_file, 74)]


def test_skip_when_expected_session_stored(env):
    assert env.run(ist(2026, 12, 12, 8, 0)).status == "ok"  # Saturday: expected session Friday 12-11
    calls, requests = env.factory_calls, env.mcx_state()["count"]
    for moment in (
        ist(2026, 12, 12, 14, 0),
        ist(2026, 12, 12, 20, 30),
        ist(2026, 12, 13, 9, 0),  # Sunday
        ist(2026, 12, 14, 8, 0),  # Monday, expected session is still Friday
    ):
        result = env.run(moment)
        assert (result.status, result.reason) == ("skipped", "snapshot_stored"), moment
        assert SNAPSHOT_DAY in result.message
        assert not result.bad
    assert env.factory_calls == calls and env.mcx_state()["count"] == requests  # no MCX request

    # Tuesday: the expected session is Monday 12-14, which is not stored, so MCX is asked again
    result = env.run(ist(2026, 12, 15, 8, 0))
    assert env.factory_calls == calls + 1 and env.gets == 2
    assert (result.status, result.reason) == ("ok", "no_new_date")  # the page still shows Friday


def test_expected_session():
    from datetime import date

    assert expected_session(date(2026, 12, 15)) == date(2026, 12, 14)  # Tuesday -> Monday
    assert expected_session(date(2026, 12, 14)) == date(2026, 12, 11)  # Monday -> Friday
    assert expected_session(date(2026, 12, 13)) == date(2026, 12, 11)  # Sunday -> Friday
    assert expected_session(date(2026, 12, 12)) == date(2026, 12, 11)  # Saturday -> Friday


def test_no_new_date_cap(env):
    env.run(ist(2026, 12, 12, 8, 0))  # stores Friday 12-11
    for hour, minute in ((8, 0), (14, 0), (20, 30)):
        result = env.run(ist(2026, 12, 15, hour, minute))  # the page still shows 12-11
        assert (result.status, result.reason, result.rows_new) == ("ok", "no_new_date", 0)
    assert MAX_NO_NEW_DATE_FETCHES_PER_DAY == 3
    midnight = utc_text(ist(2026, 12, 15, 0, 0))
    assert count_fetches_since(env.conn, source="mcx_bhavcopy", reason="no_new_date", since_utc=midnight) == 3
    gets = env.gets

    result = env.run(ist(2026, 12, 15, 22, 0))
    assert (result.status, result.reason) == ("skipped", "no_new_date_cap")
    assert env.gets == gets  # no MCX request

    # the cap is per IST day: the next day asks again
    result = env.run(ist(2026, 12, 16, 8, 0))
    assert (result.status, result.reason) == ("ok", "no_new_date")
    assert env.gets == gets + 1


def test_count_fetches_since_filters(tmp_db):
    run_id = start_run(tmp_db, "cli")
    for source, reason, at in (
        ("mcx_bhavcopy", "no_new_date", "2026-12-15T02:00:00Z"),
        ("mcx_bhavcopy", "no_new_date", "2026-12-14T02:00:00Z"),  # an earlier day
        ("mcx_bhavcopy", None, "2026-12-15T03:00:00Z"),  # another reason
        ("rbi_press", "no_new_date", "2026-12-15T03:00:00Z"),  # another source
    ):
        log_fetch(tmp_db, run_id, source=source, reason=reason, started_at=at, status="ok")
    assert count_fetches_since(
        tmp_db, source="mcx_bhavcopy", reason="no_new_date", since_utc="2026-12-15T00:00:00Z"
    ) == 1


def test_raw_saved_before_parse(env, monkeypatch):
    seen = {}

    def fake_parse(body, *, today):
        seen["files"] = [p for p in env.raw_root.rglob("*.html.gz")]
        raise BhavcopyValidationError("date_mismatch", "row Date and hdnUCDate disagree")

    monkeypatch.setattr(step, "parse_page", fake_parse)
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert len(seen["files"]) == 1  # the raw page existed when the parser was called
    assert (result.status, result.reason) == ("error", "date_mismatch")
    assert result.raw_file and (env.raw_root / result.raw_file).is_file()
    assert result.message == "row Date and hdnUCDate disagree"
    assert count(env.conn, "mcx_futures_contracts") == 0 and count(env.conn, "mcx_bhavcopy_days") == 0
    assert env.ctx.mcx_stopped


def test_real_gate_failure_keeps_raw_and_stores_nothing(env):
    bad = PAGE.replace(b'value="11/12/2026"', b'value="10/12/2026"')
    assert bad != PAGE
    result = env.run(ist(2026, 12, 12, 8, 0), page(bad))
    assert (result.status, result.reason) == ("error", "date_mismatch")
    assert (env.raw_root / result.raw_file).is_file()
    assert count(env.conn, "mcx_futures_contracts") == 0
    assert env.mcx_state()["blocked_until"] == 0.0  # a data problem is not a block


def test_unexpected_parser_crash_is_an_error_with_raw(env, monkeypatch):
    def boom(body, *, today):
        raise KeyError("Symbol")

    monkeypatch.setattr(step, "parse_page", boom)
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("error", "parse_error")
    assert (env.raw_root / result.raw_file).is_file()


def test_no_div_is_hard_block(env):
    result = env.run(ist(2026, 12, 12, 8, 0), page(b"<html><body>Just a moment...</body></html>"))
    assert (result.status, result.reason) == ("blocked", "no_bhavcopy_div")
    assert (env.raw_root / result.raw_file).is_file()  # the page that failed is kept
    assert env.mcx_state()["blocked_until"] == env.clock.now + MCX_HARD_COOLDOWN_S == env.clock.now + 600
    assert env.ctx.mcx_stopped and env.gets == 1
    assert count(env.conn, "mcx_futures_contracts") == 0


@pytest.mark.parametrize(
    ("answer", "status", "reason", "cooldown"),
    [
        (FakeResponse(403), "blocked", "http_403", MCX_HARD_COOLDOWN_S),
        (FakeResponse(404), "blocked", "http_404", MCX_HARD_COOLDOWN_S),
        (FakeResponse(429), "error", "http_429", MCX_SOFT_COOLDOWN_S),
        (FakeResponse(503), "error", "http_503", MCX_SOFT_COOLDOWN_S),
        (TimeoutError("read timed out"), "error", "timeout", MCX_SOFT_COOLDOWN_S),
        (ConnectionError("connection reset"), "error", "connection_error", MCX_SOFT_COOLDOWN_S),
    ],
)
def test_block_shapes(env, answer, status, reason, cooldown):
    result = env.run(ist(2026, 12, 12, 8, 0), answer)
    assert (result.status, result.reason) == (status, reason)
    assert result.bad
    assert env.gets == 1  # exactly one page GET: no retry
    assert env.ctx.mcx_stopped
    assert env.mcx_state()["blocked_until"] == env.clock.now + cooldown
    assert count(env.conn, "mcx_futures_contracts") == 0
    assert not list(env.raw_root.rglob("*.gz"))  # an error answer is not archived as a page

    # while the cooldown runs the next run makes no request at all
    gets, calls = env.gets, env.factory_calls
    result = env.run(ist(2026, 12, 12, 8, 1))
    assert (result.status, result.reason) == ("blocked", "guard_cooldown")
    assert env.gets == gets and env.factory_calls == calls
    # and after it, MCX is asked again
    env.run(ist(2026, 12, 12, 8, 12))
    assert env.factory_calls == calls + 1


def test_guard_cooldown_skips_request(env):
    env.guards["mcx"].record_block("earlier block", cooldown_s=300)
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("blocked", "guard_cooldown")
    assert env.factory_calls == 0 and env.gets == 0 and env.ctx.mcx_stopped
    assert env.mcx_state()["count"] == 0


def test_daily_cap_skips_request(env):
    for _ in range(11):  # 11 of the 12 requests used today: a fetch needs 2
        env.guards["mcx"].acquire()
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("blocked", "daily_cap")
    assert env.factory_calls == 0 and env.gets == 0
    assert env.mcx_state()["count"] == 11


def test_warmup_failure_is_an_error_and_a_soft_block(env):
    env.factory_error = RuntimeError("tls handshake failed\r\nINJECTED")
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("error", "session_failed")
    assert "\n" not in result.message and "\r" not in result.message
    assert env.mcx_state()["blocked_until"] == env.clock.now + MCX_SOFT_COOLDOWN_S
    assert env.ctx.mcx_stopped


def test_redirect_is_not_followed(env):
    result = env.run(
        ist(2026, 12, 12, 8, 0), FakeResponse(302, b"", location="https://www.mcxindia.com/elsewhere")
    )
    assert (result.status, result.reason) == ("error", "too_many_redirects")
    assert env.gets == 1


def test_possible_gap_message(env):
    seed_snapshot(env.conn, "2026-12-08")
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert result.status == "ok" and result.rows_new == 74
    assert "possible missed trading days (weekday holidays included): 2026-12-09, 2026-12-10" in result.message
    assert "manual bhavcopy CSV import" in result.message
    row = env.conn.execute("SELECT message FROM fetch_log ORDER BY log_id DESC LIMIT 1").fetchone()
    assert "possible missed trading days" in row["message"]


def test_no_gap_message_for_consecutive_days(env):
    seed_snapshot(env.conn, "2026-12-10")
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert result.status == "ok" and result.message is None


def test_possible_gap_days_rules():
    assert possible_gap_days(None, "2026-12-11") == []
    assert possible_gap_days("2026-12-10", "2026-12-11") == []
    assert possible_gap_days("2026-12-11", "2026-12-14") == []  # the weekend is not a gap
    assert possible_gap_days("2026-12-08", "2026-12-11") == ["2026-12-09", "2026-12-10"]
    assert possible_gap_days("2026-12-08", "2026-12-11", known_no_data={"2026-12-09"}) == ["2026-12-10"]
    assert possible_gap_days("2026-12-04", "2026-12-14") == [
        "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11",
    ]


@pytest.mark.parametrize("status", ["no_data", "unusable"])
def test_no_data_row_does_not_skip(env, status):
    seed_snapshot(env.conn, SNAPSHOT_DAY)
    ledger_row(env.conn, "2026-12-14", status)  # Monday: a ledger row, but no real data
    assert latest_trade_date(env.conn) == SNAPSHOT_DAY
    result = env.run(ist(2026, 12, 15, 8, 0))  # expected session: Monday 12-14
    assert (result.status, result.reason) != ("skipped", "snapshot_stored")
    assert env.gets == 1  # the page was requested


def test_gap_message_uses_stored_previous_date(env):
    seed_snapshot(env.conn, "2026-12-07")
    ledger_row(env.conn, "2026-12-09", "no_data")
    ledger_row(env.conn, "2026-12-10", "unusable")
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert result.status == "ok"
    # previous snapshot is the stored 12-07 (not the unusable 12-10); the known no_data day
    # 12-09 is left out; the unusable day stays listed because its data is still missing
    assert "(weekday holidays included): 2026-12-08, 2026-12-10;" in result.message
    assert "2026-12-09" not in result.message


def test_no_enabled_mcx_item_skips(env):
    env.conn.execute("UPDATE watchlist_items SET enabled = 0 WHERE item_key = 'instrument:mcx_aluminium'")
    result = env.run(ist(2026, 12, 12, 8, 0))
    assert (result.status, result.reason) == ("skipped", "no_enabled_mcx_item")
    assert env.factory_calls == 0 and env.gets == 0 and not result.bad


def test_same_page_stored_twice_changes_nothing(env):
    env.run(ist(2026, 12, 12, 8, 0))
    contracts = count(env.conn, "mcx_futures_contracts")
    result = env.run(ist(2026, 12, 15, 8, 0))  # the same page again, as a no-new-date fetch
    assert (result.status, result.reason, result.rows_new, result.rows_changed) == (
        "ok", "no_new_date", 0, 0,
    )
    assert count(env.conn, "mcx_futures_contracts") == contracts
    assert count(env.conn, "mcx_bhavcopy_days") == 1
    assert count(env.conn, "value_revisions") == 0


# --------------------------------------------------------------------------- #
# Task 2: the step inside run_update
# --------------------------------------------------------------------------- #


class TickClock:
    """A clock that moves one second per call, so guard waits and ordering stay realistic."""

    def __init__(self, moment: datetime):
        self.now = moment.timestamp()

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


class HttpSession:
    """Serves the four feed fixtures by URL."""

    def __init__(self):
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        return FakeResponse(200, (FIXTURES / "rss" / FEED_FIXTURES[url]).read_bytes(), "text/xml")

    def close(self):
        pass


def mcx_and_feeds_seed():
    """The real seed file without its Google News searches (those have tests/test_google_news.py)."""
    seed = load_watchlist()
    seed.pop("searches", None)
    return seed


def make_deps(tmp_path, mcx_queue, *, factory_error=None, clock=None):
    """Real seed file (mcx_aluminium and four feeds), fake MCX and HTTP sessions, tmp everything."""
    mcx_sessions: list[FakeMcxSession] = []

    def mcx_factory():
        if factory_error is not None:
            raise factory_error
        session = FakeMcxSession(mcx_queue)
        mcx_sessions.append(session)
        return session

    deps = Deps(
        connect=lambda: connect(tmp_path / "t.db"),
        session_factory=HttpSession,
        load_watchlist=mcx_and_feeds_seed,
        guards_factory=lambda clock, sleep: make_guards(
            tmp_path / "rate_state.json", clock=clock, sleep=lambda s: None, carry_over=False
        ),
        clock=clock or TickClock(ist(2026, 12, 12, 8, 0)),
        sleep=lambda s: None,
        mcx_session_factory=mcx_factory,
        raw_root=tmp_path / "raw",
    )
    return deps, mcx_sessions


def db_rows(tmp_path, sql, args=()):
    conn = connect(tmp_path / "t.db")
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def test_steps_order():
    names = [name for name, _ in update.STEPS]
    assert names[0] == "mcx_bhavcopy"  # first: its data cannot be recovered later
    assert "feeds" in names
    assert dict(update.STEPS)["mcx_bhavcopy"] is run_bhavcopy


def test_full_run_bhavcopy_and_feeds(tmp_path):
    deps, mcx_sessions = make_deps(tmp_path, [page()])
    assert run_update("cli", deps=deps, steps=ORIGINAL_STEPS) == EXIT_OK
    assert [s.gets for s in mcx_sessions] == [[BHAVCOPY_PAGE_URL]]

    log = db_rows(tmp_path, "SELECT source, status, reason, rows_new FROM fetch_log ORDER BY log_id")
    assert log[0] == {"source": "mcx_bhavcopy", "status": "ok", "reason": None, "rows_new": 74}  # MCX first
    assert [(r["source"], r["status"]) for r in log[1:]] == [
        ("rbi_press", "ok"), ("rbi_notifications", "ok"), ("sebi", "ok"), ("pib_press", "ok"),
    ]
    near = db_rows(tmp_path, "SELECT * FROM v_mcx_near_month WHERE symbol = 'ALUMINIUM'")
    assert [(r["trade_date"], r["expiry_date"]) for r in near] == [(SNAPSHOT_DAY, "2026-12-31")]
    assert list((tmp_path / "raw" / "mcx_bhavcopy").rglob("*.html.gz"))  # raw page archived
    assert db_rows(tmp_path, "SELECT status FROM fetch_runs")[0]["status"] == "ok"


def test_mcx_block_does_not_stop_feeds(tmp_path):
    deps, mcx_sessions = make_deps(tmp_path, [FakeResponse(403)])
    assert run_update("cli", deps=deps, steps=ORIGINAL_STEPS) == EXIT_PARTIAL
    assert mcx_sessions[0].gets == [BHAVCOPY_PAGE_URL]
    log = db_rows(tmp_path, "SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    assert (log[0]["source"], log[0]["status"], log[0]["reason"]) == ("mcx_bhavcopy", "blocked", "http_403")
    assert [r["status"] for r in log[1:]] == ["ok"] * 4
    assert db_rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] > 0
    assert db_rows(tmp_path, "SELECT status FROM fetch_runs")[0]["status"] == "partial"
    assert db_rows(tmp_path, "SELECT COUNT(*) AS n FROM mcx_futures_contracts")[0]["n"] == 0


def test_mcx_crash_is_isolated(tmp_path):
    deps, _ = make_deps(tmp_path, [], factory_error=RuntimeError("no mcx session today"))
    assert run_update("cli", deps=deps, steps=ORIGINAL_STEPS) == EXIT_PARTIAL
    log = db_rows(tmp_path, "SELECT source, status, reason, message FROM fetch_log ORDER BY log_id")
    assert (log[0]["source"], log[0]["status"]) == ("mcx_bhavcopy", "error")
    assert log[0]["reason"] in ("step_crashed", "session_failed")
    assert "no mcx session today" in log[0]["message"]
    assert [r["status"] for r in log[1:]] == ["ok"] * 4


def test_step_crash_inside_mcx_is_isolated(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("fetch exploded")

    monkeypatch.setattr(step, "fetch", boom)
    deps, _ = make_deps(tmp_path, [page()])
    assert run_update("cli", deps=deps, steps=ORIGINAL_STEPS) == EXIT_PARTIAL
    log = db_rows(tmp_path, "SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    assert (log[0]["source"], log[0]["status"], log[0]["reason"]) == ("mcx_bhavcopy", "error", "step_crashed")
    assert [r["status"] for r in log[1:]] == ["ok"] * 4


def test_second_run_same_day_costs_mcx_nothing(tmp_path):
    deps, first = make_deps(tmp_path, [page()])
    assert run_update("cli", deps=deps, steps=ORIGINAL_STEPS) == EXIT_OK
    state_after_first = (tmp_path / "rate_state.json").read_text(encoding="utf-8")

    deps, second = make_deps(tmp_path, [page()], clock=TickClock(ist(2026, 12, 12, 14, 0)))
    assert run_update("scheduler", deps=deps, steps=ORIGINAL_STEPS) == EXIT_OK
    assert second == []  # the MCX session was never even built
    assert json.loads((tmp_path / "rate_state.json").read_text(encoding="utf-8"))["mcx"]["count"] == 2
    assert state_after_first and len(first) == 1
    log = db_rows(tmp_path, "SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    mcx_rows = [(r["status"], r["reason"]) for r in log if r["source"] == "mcx_bhavcopy"]
    assert mcx_rows == [("ok", None), ("skipped", "snapshot_stored")]
    assert db_rows(tmp_path, "SELECT COUNT(*) AS n FROM mcx_futures_contracts")[0]["n"] == 74
