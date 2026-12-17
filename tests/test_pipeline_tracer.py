"""Tracer slice of the update pipeline: RBI press releases from the TOML seed to the
announcements table, end to end, offline (plan 02-06).

Feed bytes come from tests/fixtures/rss/rbi_press.xml through a fake session. Databases and
guard state live in tmp_path. Every Deps built here overrides connect, except
test_default_deps_follow_redirected_paths, which relies on the conftest redirect.

The destructive statements below live only in this test file on purpose; the static scan in
test_no_destructive_sql.py reads src/ only.

Research tool for personal use, not investment advice.
"""

import io
import sqlite3
from pathlib import Path

import pytest

from mcx_research import paths
from mcx_research.db import connect, load_migrations
from mcx_research.loaders import rss_feeds
from mcx_research.loaders.guards import make_guards
from mcx_research.pipeline import feeds as feeds_module
from mcx_research.pipeline import update
from mcx_research.pipeline.update import (
    EXIT_FAILED,
    EXIT_OK,
    EXIT_PARTIAL,
    Deps,
    RunContext,
    StepResult,
    run_update,
)
from mcx_research.store.announcements import AnnouncementRow, insert_announcements
from mcx_research.store.runs import finish_run, log_fetch, start_run
from mcx_research.store.watchlist import enabled_items, sync_seed


# these tests count the feeds' own log rows and exit codes; the MCX step has its own tests
pytestmark = pytest.mark.usefixtures("feeds_only_steps")

RBI_URL = "https://rbi.org.in/pressreleases_rss.xml"
FIXTURE = Path(__file__).parent / "fixtures" / "rss" / "rbi_press.xml"
RBI_BYTES = FIXTURE.read_bytes()
MIGRATION_004 = (
    Path(__file__).resolve().parents[1]
    / "src" / "mcx_research" / "store" / "migrations" / "004_pipeline_core.sql"
)

HTML_PAGE = b"<html><head><title>Access Denied</title></head></html>"


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/xml", location=None):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        if location is not None:
            self.headers["location"] = location
        self.url = ""


class FakeSession:
    """Serves queued-by-URL responses (or raises them) and records every GET."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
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


def rbi_session(body=RBI_BYTES, ctype="text/xml", status=200):
    return FakeSession({RBI_URL: FakeResponse(status, body, ctype)})


def make_deps(tmp_path, session, watchlist=None):
    return Deps(
        connect=lambda: connect(tmp_path / "t.db"),
        session_factory=lambda: session,
        guards_factory=lambda clock, sleep: make_guards(
            tmp_path / "rate_state.json", clock=clock, sleep=lambda s: None, carry_over=False
        ),
        # the tracer tests serve only the RBI press feed, so they seed only that feed (the real
        # config/watchlist.toml now lists four feeds; tests/test_rss_feeds.py covers those)
        load_watchlist=lambda: watchlist if watchlist is not None else feed_watchlist(),
        clock=FakeClock(),
        sleep=lambda s: None,
    )


def feed_watchlist(url=RBI_URL, name="rbi_press"):
    return {"feeds": {name: {"publisher": "RBI", "url": url, "enabled": True}}}


def rows(tmp_path, sql, args=()):
    conn = connect(tmp_path / "t.db")
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Task 1: the tracer
# --------------------------------------------------------------------------- #


def test_tracer_rbi_press_end_to_end(tmp_path):
    session = rbi_session()
    code = run_update("cli", deps=make_deps(tmp_path, session))
    assert code == EXIT_OK
    assert session.gets == [RBI_URL]

    ann = rows(tmp_path, "SELECT * FROM announcements ORDER BY announcement_id")
    assert len(ann) == 3
    assert {a["publisher"] for a in ann} == {"RBI"}
    assert {a["date_precision"] for a in ann} == {"time"}
    first = ann[0]
    assert first["published_raw"] == "Fri, 11 Dec 2026 19:10:00"
    assert first["published_at"] == "2026-12-11T13:40:00Z"  # 19:10 IST
    assert first["published_date"] == "2026-12-11"
    assert first["link"] == "http://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64189"
    assert first["link_key"] == "https://rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64189"
    assert "<" not in first["summary_text"] and "Variable Rate Repo" in first["summary_text"]
    assert len(first["summary_text"]) <= 2000

    log = rows(
        tmp_path,
        "SELECT l.*, w.item_key FROM fetch_log l JOIN watchlist_items w USING (item_id)",
    )
    assert len(log) == 1
    entry = log[0]
    assert entry["item_key"] == "feed:rbi_press" and entry["source"] == "rbi_press"
    assert (entry["status"], entry["rows_fetched"], entry["rows_new"], entry["http_status"]) == ("ok", 3, 3, 200)
    assert entry["min_date"] == entry["max_date"] == "2026-12-11"
    assert entry["label"] == RBI_URL

    runs = rows(tmp_path, "SELECT * FROM fetch_runs")
    assert len(runs) == 1
    assert runs[0]["status"] == "ok" and runs[0]["started_by"] == "cli" and runs[0]["finished_at"]

    seeded = rows(tmp_path, "SELECT * FROM watchlist_items WHERE item_key = 'feed:rbi_press'")
    assert len(seeded) == 1 and seeded[0]["origin"] == "seed" and seeded[0]["enabled"] == 1
    assert '"url": "https://rbi.org.in/pressreleases_rss.xml"' in seeded[0]["params"]


def test_tracer_second_run_adds_nothing(tmp_path):
    session = rbi_session()
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_OK
    assert run_update("scheduler", deps=make_deps(tmp_path, session)) == EXIT_OK

    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 3
    log = rows(tmp_path, "SELECT rows_fetched, rows_new FROM fetch_log ORDER BY log_id")
    assert [(r["rows_fetched"], r["rows_new"]) for r in log] == [(3, 3), (3, 0)]
    runs = rows(tmp_path, "SELECT started_by, status FROM fetch_runs ORDER BY run_id")
    assert [(r["started_by"], r["status"]) for r in runs] == [("cli", "ok"), ("scheduler", "ok")]
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM watchlist_items WHERE item_key = 'feed:rbi_press'")[0]["n"] == 1


def test_uniqueness_is_enforced_by_the_database(tmp_db):
    conn = tmp_db
    run_id = start_run(conn, "cli")
    conn.execute(
        "INSERT INTO announcements(publisher, link_key, link, title, date_precision, first_seen_at) "
        "VALUES ('RBI', 'k', 'l', 't', 'none', 'now')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO announcements(publisher, link_key, link, title, date_precision, first_seen_at) "
            "VALUES ('RBI', 'k', 'l2', 't2', 'none', 'now')"
        )
    row = AnnouncementRow("RBI", "k", "l3", "t3", None, None, None, None, "none")
    assert insert_announcements(conn, [row], item_id=None, run_id=run_id) == 0
    assert conn.execute("SELECT title FROM announcements WHERE link_key = 'k'").fetchone()[0] == "t"


def test_migration_header_states_guards():
    header = []
    for line in MIGRATION_004.read_text(encoding="utf-8").splitlines():
        if not line.startswith("--"):
            break
        header.append(line)
    text = "\n".join(header)
    assert "never edited" in text and "Additive statements only" in text and "D-10" in text
    assert max(m.number for m in load_migrations()) >= 4


def test_sync_seed_is_insert_only(tmp_db):
    watchlist = {
        "instruments": {"mcx_aluminium": {"source": "mcx", "symbol": "ALUMINIUM", "enabled": True},
                        "mcx_copper": {"source": "mcx", "symbol": "COPPER", "enabled": False}},
        "feeds": {"rbi_press": {"publisher": "RBI", "url": RBI_URL, "enabled": True}},
    }
    assert sync_seed(tmp_db, watchlist) == 3
    assert sync_seed(tmp_db, watchlist) == 0
    # a runtime change survives a later seed sync; a changed seed value does not overwrite it
    tmp_db.execute("UPDATE watchlist_items SET enabled = 0 WHERE item_key = 'feed:rbi_press'")
    watchlist["instruments"]["mcx_copper"]["enabled"] = True
    watchlist["feeds"]["rbi_press"]["url"] = "https://rbi.org.in/other.xml"
    assert sync_seed(tmp_db, watchlist) == 0
    assert enabled_items(tmp_db, "feed") == []
    assert [i.item_key for i in enabled_items(tmp_db, "instrument", "mcx")] == ["instrument:mcx_aluminium"]
    stored = tmp_db.execute("SELECT params FROM watchlist_items WHERE item_key = 'feed:rbi_press'").fetchone()[0]
    assert RBI_URL in stored


def test_classify_feed_checks_before_parsing():
    ok = rss_feeds.classify_feed
    assert ok(200, "text/xml", RBI_BYTES) is None
    assert ok(403, "text/html", HTML_PAGE) == "http_403"
    assert ok(200, "text/xml", b"") == "empty_body"
    assert ok(200, "text/xml", b"\xef\xbb\xbf \r\n") == "empty_body"
    assert ok(200, "text/html; charset=utf-8", RBI_BYTES) == "html_instead_of_feed"
    assert ok(200, "text/xml", b"\xef\xbb\xbf  <!DOCTYPE html><html></html>") == "html_instead_of_feed"
    assert ok(200, "text/xml", HTML_PAGE) == "html_instead_of_feed"
    assert ok(200, "text/xml", b"just some text") == "not_a_feed"
    assert ok(200, "text/xml", b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>') == "zero_entries"


def test_link_and_text_helpers():
    key = rss_feeds.normalise_link
    assert key("http://www.RBI.org.in/scripts/NotificationUser.aspx?Id=13785&Mode=0#top") == (
        "https://rbi.org.in/scripts/NotificationUser.aspx?Id=13785&Mode=0"
    )
    assert key("https://rbi.org.in/a") == key("http://www.rbi.org.in/a")
    text = rss_feeds.html_to_text("<table><tr><td>Rs&nbsp;5 &#8377; crore<br>next</td></tr></table>")
    assert text == "Rs 5 ₹ crore next"
    assert len(rss_feeds.html_to_text("<p>" + "word " * 1000 + "</p>")) <= 2000
    assert rss_feeds.check_feed_url(RBI_URL)
    assert not rss_feeds.check_feed_url("http://rbi.org.in/x")
    assert not rss_feeds.check_feed_url("https://example.org/x")
    assert not rss_feeds.check_feed_url("https://user@rbi.org.in/x")
    with pytest.raises(ValueError):
        rss_feeds.parse_feed("NOPE", RBI_BYTES)


# --------------------------------------------------------------------------- #
# Task 2: slice guards
# --------------------------------------------------------------------------- #


def test_delete_guards(tmp_path):
    run_update("cli", deps=make_deps(tmp_path, rbi_session()))
    conn = connect(tmp_path / "t.db")
    try:
        with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
            conn.execute("DELETE FROM watchlist_items")
        with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
            conn.execute("DELETE FROM announcements")
        with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
            conn.execute("REPLACE INTO announcements(announcement_id, publisher, link_key, link, title, "
                         "date_precision, first_seen_at) VALUES (1, 'RBI', 'x', 'x', 'x', 'none', 'now')")
        for column in ("item_key", "kind", "source", "origin", "created_at"):
            with pytest.raises(sqlite3.IntegrityError, match="identity is never rewritten"):
                conn.execute(f"UPDATE watchlist_items SET {column} = 'x' WHERE item_key = 'feed:rbi_press'")
        conn.execute("UPDATE watchlist_items SET enabled = 0 WHERE item_key = 'feed:rbi_press'")
        assert conn.execute("SELECT enabled FROM watchlist_items WHERE item_key = 'feed:rbi_press'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM announcements").fetchone()[0] == 3
    finally:
        conn.close()


def test_html_error_page_is_logged_not_parsed(tmp_path):
    code = run_update("cli", deps=make_deps(tmp_path, rbi_session(HTML_PAGE, "text/html")))
    assert code == EXIT_FAILED == 2
    log = rows(tmp_path, "SELECT * FROM fetch_log")
    assert len(log) == 1
    assert (log[0]["status"], log[0]["reason"], log[0]["http_status"]) == ("error", "html_instead_of_feed", 200)
    assert "Access Denied" not in (log[0]["message"] or "")  # no raw body in the log
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 0
    run = rows(tmp_path, "SELECT status, finished_at FROM fetch_runs")[0]
    assert run["status"] == "failed" and run["finished_at"]


def test_parser_exception_isolated(tmp_path, monkeypatch):
    def boom(publisher, body):
        raise ValueError("cannot parse\r\nFAKE LOG LINE")

    monkeypatch.setattr(feeds_module, "parse_feed", boom)
    code = run_update("cli", deps=make_deps(tmp_path, rbi_session()))
    assert code == EXIT_FAILED
    log = rows(tmp_path, "SELECT * FROM fetch_log")
    assert (log[0]["status"], log[0]["reason"]) == ("error", "parse_error")
    assert "\n" not in log[0]["message"] and "\r" not in log[0]["message"]
    assert rows(tmp_path, "SELECT finished_at, status FROM fetch_runs")[0]["finished_at"]


def test_step_crash_isolated(tmp_path, monkeypatch):
    def boom(ctx):
        raise RuntimeError("step blew up")

    monkeypatch.setattr(update, "STEPS", [("boom", boom), ("feeds", feeds_module.run_feeds)])
    code = run_update("cli", deps=make_deps(tmp_path, rbi_session()))
    assert code == EXIT_PARTIAL  # one bad result out of two
    log = rows(tmp_path, "SELECT source, status, reason, message FROM fetch_log ORDER BY log_id")
    assert [(r["source"], r["status"], r["reason"]) for r in log] == [
        ("boom", "error", "step_crashed"),
        ("rbi_press", "ok", None),
    ]
    assert "step blew up" in log[0]["message"]
    run = rows(tmp_path, "SELECT status, finished_at FROM fetch_runs")[0]
    assert run["status"] == "partial" and run["finished_at"]
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 3


def test_run_closed_even_when_setup_fails(tmp_path):
    deps = make_deps(tmp_path, rbi_session())
    deps.guards_factory = lambda clock, sleep: (_ for _ in ()).throw(RuntimeError("no guards"))
    with pytest.raises(RuntimeError, match="no guards"):
        run_update("cli", deps=deps)
    run = rows(tmp_path, "SELECT status, finished_at FROM fetch_runs")[0]
    assert run["status"] == "failed" and run["finished_at"]


def test_malformed_seed_does_not_stop_the_run(tmp_path):
    deps = make_deps(tmp_path, rbi_session())

    def broken():
        raise ValueError("bad toml")

    deps.load_watchlist = broken
    # the database has no feed item yet, so only the seed failure is logged
    assert run_update("cli", deps=deps) == EXIT_FAILED
    log = rows(tmp_path, "SELECT source, status, reason FROM fetch_log")
    assert [(r["source"], r["status"], r["reason"]) for r in log] == [("watchlist_seed", "error", "seed_unreadable")]


def test_disallowed_seed_url_not_fetched(tmp_path):
    session = FakeSession()
    watchlist = {
        "feeds": {
            "plain_http": {"publisher": "RBI", "url": "http://rbi.org.in/pressreleases_rss.xml"},
            "other_host": {"publisher": "RBI", "url": "https://example.org/feed.xml"},
        }
    }
    assert run_update("cli", deps=make_deps(tmp_path, session, watchlist)) == EXIT_FAILED
    assert session.gets == []  # no request was made for either
    log = rows(tmp_path, "SELECT source, status, reason FROM fetch_log ORDER BY log_id")
    assert [(r["source"], r["status"], r["reason"]) for r in log] == [
        ("plain_http", "error", "disallowed_url"),
        ("other_host", "error", "disallowed_url"),
    ]


def test_redirect_off_the_official_hosts_is_refused(tmp_path):
    session = FakeSession({RBI_URL: FakeResponse(302, b"", location="https://evil.example.com/feed.xml")})
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_FAILED
    assert session.gets == [RBI_URL]
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log")[0]
    assert (log["status"], log["reason"]) == ("error", "disallowed_redirect")


def test_failures_become_reasons_and_messages_are_one_line(tmp_path):
    session = FakeSession({RBI_URL: TimeoutError("read timed out\r\nINJECTED LOG LINE")})
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_FAILED
    log = rows(tmp_path, "SELECT status, reason, message FROM fetch_log")[0]
    assert (log["status"], log["reason"]) == ("error", "timeout")
    assert "\n" not in log["message"] and "\r" not in log["message"] and len(log["message"]) <= 300

    session = rbi_session(b"oops", "text/plain", status=503)
    assert run_update("cli", deps=make_deps(tmp_path, session)) == EXIT_FAILED
    assert rows(tmp_path, "SELECT reason FROM fetch_log ORDER BY log_id DESC LIMIT 1")[0]["reason"] == "http_503"


def test_guard_refusal_is_blocked_not_a_crash(tmp_path):
    deps = make_deps(tmp_path, rbi_session())
    # the rss guard is cooling down from an earlier block: the item is "blocked", the run goes on
    clock = FakeClock()
    guards = make_guards(tmp_path / "rate_state.json", clock=clock, sleep=lambda s: None, carry_over=False)
    guards["rss"].record_block("test block", cooldown_s=10**9)
    deps.clock = clock
    assert run_update("cli", deps=deps) == EXIT_FAILED
    log = rows(tmp_path, "SELECT status, reason FROM fetch_log")[0]
    assert (log["status"], log["reason"]) == ("blocked", "guard_refused")
    assert deps.session_factory().gets == []


def test_log_fetch_cuts_message_to_one_line(tmp_db):
    run_id = start_run(tmp_db, "ui")
    log_fetch(tmp_db, run_id, source="x", status="error", message="a\r\nb " + "z" * 500, label="u\nv")
    finish_run(tmp_db, run_id, "failed")
    row = tmp_db.execute("SELECT message, label FROM fetch_log").fetchone()
    assert "\n" not in row["message"] and len(row["message"]) <= 300 and row["label"] == "u v"
    assert tmp_db.execute("SELECT status, finished_at FROM fetch_runs").fetchone()["finished_at"]


def test_default_deps_follow_redirected_paths(tmp_path):
    # Production defaults, redirected by tests/conftest.py (and the session guard there fails the
    # run if the live database file changes).
    live_data = paths.ROOT / "data"
    deps = Deps()
    conn = deps.connect()
    try:
        opened = Path(conn.execute("PRAGMA database_list").fetchone()["file"]).resolve()
    finally:
        conn.close()
    assert opened == Path(paths.DB_PATH).resolve()
    assert tmp_path.parent in opened.parents  # pytest's temporary folder
    assert live_data.resolve() not in opened.parents

    guards = deps.guards_factory(deps.clock, lambda s: None)
    guards["rss"].acquire()
    state = Path(paths.RATE_STATE).resolve()
    assert guards["rss"].state_path == paths.RATE_STATE
    assert state.exists() and tmp_path.parent in state.parents
    assert live_data.resolve() not in state.parents


def test_main_default_run_is_run_update_without_touching_data(tmp_path, monkeypatch):
    calls = []

    def spy(started_by="cli", *, deps=None):
        calls.append((started_by, deps))
        return EXIT_PARTIAL

    monkeypatch.setattr(update, "run_update", spy)
    stream = io.StringIO()
    code = update.main(["--started-by", "cli"], lock_path=tmp_path / "update.lock", stream=stream)
    assert code == EXIT_PARTIAL
    assert calls == [("cli", None)]


def test_step_result_and_context_shapes():
    assert [f for f in StepResult.__dataclass_fields__] == [
        "source", "status", "reason", "message", "item_id", "label", "http_status", "rows_fetched",
        "rows_new", "rows_changed", "min_date", "max_date", "raw_file", "duration_ms",
    ]
    assert [StepResult("s", st).bad for st in ("ok", "skipped", "empty", "error", "blocked")] == [
        False, False, True, True, True,
    ]
    # the first six are the plan 02-06 contract; the rest serve the MCX step (plan 02-10)
    assert list(RunContext.__dataclass_fields__)[:6] == [
        "conn", "run_id", "session", "guards", "started_by", "log",
    ]
    assert list(RunContext.__dataclass_fields__)[6:] == [
        "clock", "raw_root", "mcx_session_factory", "mcx_stopped", "_mcx_session",
        "yahoo_history",
    ]
    assert list(Deps.__dataclass_fields__) == [
        "connect", "session_factory", "guards_factory", "load_watchlist", "clock", "sleep",
        "mcx_session_factory", "raw_root", "network_probe",  # network_probe: plan 02-13
        "pid_alive",  # IN-F1: injectable liveness check for the stale-run reaper
        "yahoo_history",  # plan 03-07: injectable Yahoo fetch, handed on to RunContext
    ]
    # (the step order itself is tested in tests/test_bhavcopy_step.py::test_steps_order)
