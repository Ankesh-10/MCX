"""Tests for the Phase 2 code-review warnings WR-03 to WR-08 (02-REVIEW.md). All offline.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import inspect
import json
import socket

import pytest

import conftest
from mcx_research.loaders import http_fetch
from mcx_research.pipeline import update
from test_update_isolation import (
    EXIT_PARTIAL,
    FEED_URLS,
    QUERIES,
    FakeResponse,
    World,
    default_network_probe,
    search_url,
)

# --------------------------------------------------------------------------- #
# WR-03: the network wait probes several hosts
# --------------------------------------------------------------------------- #


def test_probe_tries_the_next_host_when_one_fails(monkeypatch):
    tried = []

    class Connection:
        def close(self):
            pass

    def connect(address, timeout=None):
        tried.append(address[0])
        if address[0] == "news.google.com":
            raise OSError("name does not resolve")
        return Connection()

    monkeypatch.setattr(socket, "create_connection", connect)
    assert default_network_probe() is True
    assert tried == ["news.google.com", "www.rbi.org.in"]


def test_probe_hosts_never_include_mcx():
    hosts = [host for host, _port in update.NETWORK_PROBE_ADDRESSES]
    assert len(hosts) >= 3 and all("mcxindia" not in h for h in hosts)


def test_probe_is_false_only_when_every_host_fails(monkeypatch):
    tried = []

    def refuse(address, timeout=None):
        tried.append(address)
        raise OSError("unreachable")

    monkeypatch.setattr(socket, "create_connection", refuse)
    assert default_network_probe() is False
    assert tried == list(update.NETWORK_PROBE_ADDRESSES)


# --------------------------------------------------------------------------- #
# WR-04: a failing fetch_log write does not stop the other steps
# --------------------------------------------------------------------------- #


def test_log_failure_does_not_stop_later_steps(tmp_path, monkeypatch):
    world = World.in_(tmp_path)
    real = update.log_fetch
    failed = []

    def flaky(conn, run_id, **kw):
        if kw.get("source") == "mcx_bhavcopy" and not failed:
            failed.append(kw["source"])
            raise __import__("sqlite3").OperationalError("database is locked")
        return real(conn, run_id, **kw)

    monkeypatch.setattr(update, "log_fetch", flaky)
    code = world.run()
    assert failed == ["mcx_bhavcopy"]
    assert code == 0  # every source still ran and succeeded; only one log row is missing
    logged = {r["source"] for r in world.rows("SELECT source FROM fetch_log")}
    assert {*FEED_URLS, "google_news"} <= logged
    assert world.counts()["news_headlines"] > 0
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "ok"}]


# --------------------------------------------------------------------------- #
# WR-05: each run builds its own MCX session
# --------------------------------------------------------------------------- #


def test_each_run_gets_a_fresh_mcx_session(monkeypatch):
    import mcxdata.session as mcx_session

    built = []

    class Session:
        closed = False

        def close(self):
            self.closed = True

    def build():
        session = Session()
        built.append(session)
        return session, "fake"

    monkeypatch.setattr(mcx_session, "_build_session", build)
    monkeypatch.setattr(mcx_session, "_SESSION", None)
    first = update._default_mcx_session()
    first.close()  # what RunContext.close_mcx_session does at the end of a run
    second = update._default_mcx_session()
    assert second is not first and not second.closed
    assert len(built) == 2
    assert mcx_session._SESSION is None  # no closed session left in the process-wide cache


# --------------------------------------------------------------------------- #
# WR-07: refusals start a cooldown
# --------------------------------------------------------------------------- #


def test_feed_403_cools_down_its_host_only(tmp_path):
    world = World.in_(tmp_path)
    world.http.routes[FEED_URLS["rbi_press"]] = FakeResponse(403, b"Forbidden", "text/html")

    assert world.run() == EXIT_PARTIAL
    log = {
        r["source"]: (r["status"], r["reason"])
        for r in world.rows("SELECT source, status, reason FROM fetch_log")
    }
    assert log["rbi_press"] == ("blocked", "http_403")
    assert log["rbi_notifications"] == ("blocked", "stopped_after_http_403")  # same host, not asked
    assert log["sebi"] == ("ok", None) and log["pib_press"] == ("ok", None)
    assert FEED_URLS["rbi_notifications"] not in world.http.gets

    state = json.loads(world.state_path.read_text(encoding="utf-8"))
    assert state["rss:rbi.org.in"]["blocked_until"] > world.clock.now
    assert state.get("rss:www.sebi.gov.in", {}).get("blocked_until", 0) in (0, 0.0)

    # a second run inside the cooldown does not ask the host at all
    world.http.gets.clear()
    world.http.routes[FEED_URLS["rbi_press"]] = FakeResponse(200, b"")  # would be wrong if asked
    world.run()
    assert FEED_URLS["rbi_press"] not in world.http.gets
    assert FEED_URLS["sebi"] in world.http.gets


def test_feed_5xx_stays_a_single_error(tmp_path):
    world = World.in_(tmp_path)
    world.http.routes[FEED_URLS["rbi_press"]] = FakeResponse(503, b"busy", "text/html")
    world.run()
    log = {
        r["source"]: (r["status"], r["reason"])
        for r in world.rows("SELECT source, status, reason FROM fetch_log")
    }
    assert log["rbi_press"] == ("error", "http_503")
    assert log["rbi_notifications"] == ("ok", None)


def test_google_403_stops_the_remaining_searches(tmp_path):
    world = World.in_(tmp_path)
    world.http.routes[search_url(QUERIES[1])] = FakeResponse(403, b"Forbidden", "text/html")
    world.run()
    log = [
        (r["status"], r["reason"])
        for r in world.rows("SELECT status, reason FROM fetch_log WHERE source = 'google_news' ORDER BY log_id")
    ]
    assert log[:2] == [("ok", None), ("blocked", "http_403")]
    assert set(log[2:]) == {("blocked", "stopped_after_403")}
    state = json.loads(world.state_path.read_text(encoding="utf-8"))
    assert state["gnews"]["blocked_until"] > world.clock.now


# --------------------------------------------------------------------------- #
# WR-08: the real HTTP libraries accept what fetch() passes
# --------------------------------------------------------------------------- #


def _fetch_kwargs():
    """The keyword arguments fetch() hands to session.get, captured from a recording session."""
    seen = {}

    class Recorder:
        def get(self, url, **kwargs):
            seen.update(kwargs)
            return FakeResponse(200, b"<rss></rss>", "text/xml")

    http_fetch.fetch(
        Recorder(), "https://www.sebi.gov.in/sebirss.xml", params={"a": "1"}, headers={"X": "y"},
        expect="xml", timeout=5, allowed=lambda url: True, max_hops=0,
    )
    return seen


def test_curl_cffi_session_accepts_fetch_arguments():
    from curl_cffi.requests import Session

    kwargs = _fetch_kwargs()
    assert kwargs["allow_redirects"] is False
    inspect.signature(Session.request).bind(None, "GET", "https://example.invalid/", **kwargs)


def test_requests_session_accepts_fetch_arguments():
    import requests

    inspect.signature(requests.Session.request).bind(
        None, "GET", "https://example.invalid/", **_fetch_kwargs()
    )


def test_scheduled_run_is_recognised_in_the_update_log(tmp_path, monkeypatch):
    log = tmp_path / "update.log"
    log.write_bytes(b"old line\n")
    offset = log.stat().st_size
    monkeypatch.setattr(conftest, "_LIVE_UPDATE_LOG", log)
    assert not conftest._scheduled_run_since(offset)
    with open(log, "ab") as handle:
        handle.write(b"=== update start 2026-12-16 08:00 IST started_by=scheduler pid=1 ===\n")
    assert conftest._scheduled_run_since(offset)
    assert not conftest._scheduled_run_since(log.stat().st_size)


@pytest.mark.parametrize("started_by", ["cli", "ui"])
def test_manual_runs_do_not_excuse_a_live_db_change(tmp_path, monkeypatch, started_by):
    log = tmp_path / "update.log"
    log.write_bytes(f"=== update start x started_by={started_by} pid=1 ===\n".encode())
    monkeypatch.setattr(conftest, "_LIVE_UPDATE_LOG", log)
    assert not conftest._scheduled_run_since(0)


# --------------------------------------------------------------------------- #
# Info items fixed alongside (IN-05, IN-07)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("text", ["inf", "-inf", "1e999", "nan", float("inf")])
def test_to_float_blanks_non_finite(text):
    from mcx_research.loaders.mcx_quirks import to_float

    assert to_float(text) is None
    assert to_float("1,234.5") == 1234.5


def test_register_script_dry_run_wins_over_remove_and_explains_failures():
    from pathlib import Path

    script = (Path(__file__).parents[1] / "scripts" / "register_nightly_task.ps1").read_text(encoding="ascii")
    dry_remove = script.index("if ($Remove -and $DryRun)")
    assert dry_remove < script.index("if ($Remove) {")  # checked before anything is removed
    assert "Unregister-ScheduledTask" not in script[dry_remove:script.index("if ($Remove) {")]
    assert "try {" in script and "Access is denied" in script
    assert "$root.Contains('&')" in script
