"""Repeated and overlapping runs create no duplicates (plan 02-13, UPD-05). Offline.

ROADMAP criterion 4, shown in tests: running the whole pipeline twice on the same content adds no
row the second time, and two overlapping runs either meet the run lock (the second exits 3) or,
if the lock were bypassed, still create no duplicate because every table has a unique key and
writes are insert-only or upsert.

Child processes: they inherit no pytest fixture, so none of conftest's guards reach them. ``child_run``
therefore takes every path as an argument (database, lock, raw folder, guard state), never relies on a
production default, and refuses non-loopback sockets itself before anything else happens. The
fixtures and the fake outside world are the ones tests/test_update_isolation.py builds.

The race test switches the 30-day catch-up off in the children: which past dates the catch-up asks
for depends on what the other run has already recorded, so its row count is a function of timing,
not of duplicates. The catch-up is exercised in the in-process runs here and in
tests/test_bhavcopy_catchup.py.

Research tool for personal use, not investment advice.
"""

import io
import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_update_isolation import (
    EXIT_OK,
    EXIT_PARTIAL,
    FEED_ROWS,
    HEADLINES,
    QUERIES,
    SNAPSHOT_ROWS,
    World,
    ist,
    query_rows,
    table_counts,
)

from mcx_research.db import connect
from mcx_research.pipeline import bhavcopy as bhavcopy_step
from mcx_research.pipeline import update
from mcx_research.pipeline.common import StepResult

TESTS_DIR = Path(__file__).resolve().parent
SRC_DIR = TESTS_DIR.parent / "src"
ENV = {**os.environ, "PYTHONPATH": str(SRC_DIR), "PYTHONUTF8": "1"}
CHILD_TIMEOUT_S = 60

CHILD = """
import sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import test_update_concurrency as t
sys.exit(t.child_main(sys.argv[3:]))
"""


# --------------------------------------------------------------------------- #
# The child side
# --------------------------------------------------------------------------- #


def _is_loopback(host) -> bool:
    if host is None or host in ("", b""):
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if not isinstance(host, str):
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def refuse_non_loopback() -> None:
    """Make this process refuse every non-loopback connection and DNS lookup (as conftest does)."""
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_create, real_getaddrinfo = socket.create_connection, socket.getaddrinfo

    def check(address) -> None:
        if isinstance(address, tuple) and address:
            host = address[0]
        elif isinstance(address, str | bytes):
            return  # a local (unix socket) path
        else:
            host = address
        if not _is_loopback(host):
            raise RuntimeError(f"network access in tests is blocked: {address!r}")

    def connect_(self, address, *a, **kw):
        check(address)
        return real_connect(self, address, *a, **kw)

    def connect_ex(self, address, *a, **kw):
        check(address)
        return real_connect_ex(self, address, *a, **kw)

    def create_connection(address, *a, **kw):
        check(address)
        return real_create(address, *a, **kw)

    def getaddrinfo(host, *a, **kw):
        check((host,))
        return real_getaddrinfo(host, *a, **kw)

    socket.socket.connect = connect_
    socket.socket.connect_ex = connect_ex
    socket.create_connection = create_connection
    socket.getaddrinfo = getaddrinfo


def wait_for_file(path, *, timeout: float = 30.0, alive=None) -> bool:
    """Poll for ``path``; stop early when ``alive()`` says the other side has died."""
    path = Path(path)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        if alive is not None and not alive():
            return path.exists()
        time.sleep(0.02)
    return path.exists()


def child_run(
    db_path, lock_path, raw_root, state_path, *, hold_file=None, release_file=None, ready_file=None, go_file=None
) -> int:
    """One update process: ``update.main`` under ``lock_path`` with the fake outside world.

    Every path is an argument. Options for the tests:

    - ``hold_file`` and ``release_file``: replace the sources with one step that writes
      ``hold_file`` (the lock is held and the run row exists) and then waits for ``release_file``;
    - ``ready_file`` and ``go_file``: say "imported and ready", then wait for ``go_file``, so two
      children start their runs at the same moment.

    Returns main's exit code.
    """
    refuse_non_loopback()
    try:  # self-check: the refusal works, before anything else runs (exit code 97 is not a run result)
        socket.create_connection(("192.0.2.1", 9), timeout=0.1)
    except RuntimeError:
        pass
    else:
        return 97

    world = World(db_path, state_path, raw_root)  # always-online probe, fake sessions, explicit paths

    if hold_file is not None:

        def hold_step(ctx):
            Path(hold_file).write_text("held", encoding="utf-8")
            wait_for_file(release_file, timeout=CHILD_TIMEOUT_S)
            return [StepResult(source="hold", status="ok")]

        update.STEPS[:] = [("hold", hold_step)]
    else:
        bhavcopy_step.run_catchup = lambda ctx, today: []  # see the module docstring

    if ready_file is not None:
        Path(ready_file).write_text("ready", encoding="utf-8")
    if go_file is not None and not wait_for_file(go_file, timeout=CHILD_TIMEOUT_S):
        return 98

    return update.main(
        ["--started-by", "scheduler"],
        lock_path=Path(lock_path),
        # the "hold" step is not a named step, so a held run takes every step in STEPS (just that one)
        run=lambda started_by: update.run_update(
            started_by, deps=world.deps(), steps=None if hold_file is not None else world.steps
        ),
        stream=io.StringIO(),
    )


def child_main(argv) -> int:
    db_path, lock_path, raw_root, state_path, options = argv
    return child_run(db_path, lock_path, raw_root, state_path, **json.loads(options))


# --------------------------------------------------------------------------- #
# The parent side
# --------------------------------------------------------------------------- #


def spawn(db_path, lock_path, raw_root, state_path, **options) -> subprocess.Popen:
    args = [str(TESTS_DIR), str(SRC_DIR), str(db_path), str(lock_path), str(raw_root), str(state_path)]
    return subprocess.Popen(
        [sys.executable, "-c", CHILD, *args, json.dumps({k: str(v) for k, v in options.items()})],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV,
    )


def finish(proc: subprocess.Popen) -> tuple[int, str]:
    """Join a child (60 s at most) and return (exit code, its stderr)."""
    try:
        _, err = proc.communicate(timeout=CHILD_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        _, err = proc.communicate()
        pytest.fail(f"child did not finish within {CHILD_TIMEOUT_S} s; stderr: {err[-500:]}")
    return proc.returncode, err


def kill_all(procs) -> None:
    for proc in procs:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


# --------------------------------------------------------------------------- #
# The tests
# --------------------------------------------------------------------------- #


def test_double_run_adds_nothing(tmp_path):
    world = World.in_(tmp_path)
    assert world.run() == EXIT_OK  # Saturday 2026-12-12: stores Friday's snapshot, catches up the holidays
    first = world.counts()
    assert first["mcx_futures_contracts"] == SNAPSHOT_ROWS
    assert first["announcements"] == sum(FEED_ROWS.values())
    assert first["news_headlines"] == HEADLINES and first["news_headline_hits"] == HEADLINES * len(QUERIES)
    assert first["mcx_bhavcopy_days"] > 1  # the stored day plus the catch-up's ledger rows

    world.clock.now = ist(2026, 12, 15, 8, 0).timestamp()  # Tuesday: MCX has to be asked again
    assert world.run("scheduler") == EXIT_OK
    assert world.counts() == first  # not one row more, in any table (value_revisions included)
    assert first["value_revisions"] == 0

    second = world.rows(
        "SELECT source, reason, rows_fetched, rows_new, rows_changed FROM fetch_log WHERE run_id = 2 ORDER BY log_id"
    )
    assert len(second) == 1 + 4 + len(QUERIES)
    assert second[0]["source"] == "mcx_bhavcopy" and second[0]["reason"] == "no_new_date"
    assert second[0]["rows_fetched"] == SNAPSHOT_ROWS
    assert [r["rows_new"] for r in second] == [0] * len(second)
    assert all(r["rows_changed"] in (None, 0) for r in second)


def test_overlap_meets_the_lock(tmp_path):
    db, lock, raw, state = tmp_path / "t.db", tmp_path / "update.lock", tmp_path / "raw", tmp_path / "state.json"
    held, release = tmp_path / "held", tmp_path / "release"
    holder = spawn(db, lock, raw, state, hold_file=held, release_file=release)
    procs = [holder]
    try:
        assert wait_for_file(held, alive=lambda: holder.poll() is None), "the first run never took the lock"
        second = spawn(db, lock, raw, state)  # started while the first holds the lock
        procs.append(second)
        code_second, _ = finish(second)
        assert code_second == update.EXIT_LOCKED == 3
        release.write_text("go", encoding="utf-8")  # now let the first run end
        code_first, err = finish(holder)
        assert code_first == EXIT_OK, err
    finally:
        kill_all(procs)

    runs = query_rows(db, "SELECT status, started_by FROM fetch_runs")
    assert runs == [{"status": "ok", "started_by": "scheduler"}]  # the second run left no trace
    assert sum(table_counts(db).values()) == 0


def test_overlap_without_lock_no_duplicates(tmp_path):
    db, raw, state = tmp_path / "t.db", tmp_path / "raw", tmp_path / "state.json"
    go = tmp_path / "go"
    connect(db).close()  # a migrated database exists before the race starts

    procs = []
    try:
        for n in (1, 2):  # separate lock files: the lock is simulated as having failed
            procs.append(
                spawn(db, tmp_path / f"lock{n}", raw, state, ready_file=tmp_path / f"ready{n}", go_file=go)
            )
        for n, proc in enumerate(procs, start=1):
            assert wait_for_file(tmp_path / f"ready{n}", alive=lambda p=proc: p.poll() is None), f"child {n} died"
        go.write_text("go", encoding="utf-8")
        results = [finish(proc) for proc in procs]
    finally:
        kill_all(procs)

    for code, err in results:
        assert code in (EXIT_OK, EXIT_PARTIAL), err
    runs = query_rows(db, "SELECT status FROM fetch_runs")
    assert len(runs) == 2 and {r["status"] for r in runs} <= {"ok", "partial"}  # both ran, both closed

    # the same content, run once, in a database of its own: the overlapping pair must match it
    solo_dir = tmp_path / "solo"
    solo_dir.mkdir()
    solo = World.in_(solo_dir)
    real_catchup = bhavcopy_step.run_catchup
    bhavcopy_step.run_catchup = lambda ctx, today: []  # as in the children
    try:
        assert solo.run() == EXIT_OK
    finally:
        bhavcopy_step.run_catchup = real_catchup
    assert table_counts(db) == solo.counts()
    assert table_counts(db)["mcx_futures_contracts"] == SNAPSHOT_ROWS

    conn = connect(db)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchall()[0][0] == "ok"
    finally:
        conn.close()


def test_same_story_two_searches_once_end_to_end(tmp_path, monkeypatch):
    from mcx_research.pipeline.news import run_news

    monkeypatch.setattr(update, "STEPS", [("google_news", run_news)])
    searches = {
        "search_a": {"query": QUERIES[0], "window_days": 7},
        "search_b": {"query": QUERIES[1], "window_days": 7},
    }
    world = World.in_(tmp_path, watchlist={"searches": searches})
    world.steps = None  # STEPS is replaced above by the one step under test
    assert world.run() == EXIT_OK
    assert len(world.http.gets) == 2  # one request per search, nothing else

    headlines = world.rows("SELECT headline_id, published_at, first_fetched_at FROM news_headlines")
    assert len(headlines) == HEADLINES == 3
    assert world.rows("SELECT COUNT(*) AS n FROM news_headline_hits") == [{"n": 6}]
    for row in headlines:
        assert row["published_at"] and row["first_fetched_at"]
        hits = world.rows(
            "SELECT COUNT(DISTINCT item_id) AS n FROM news_headline_hits WHERE headline_id = ?",
            (row["headline_id"],),
        )
        assert hits == [{"n": 2}]  # found by both searches, stored once

    log = world.rows("SELECT label, rows_fetched, rows_new FROM fetch_log ORDER BY log_id")
    assert [(r["rows_fetched"], r["rows_new"]) for r in log] == [(3, 3), (3, 0)]
