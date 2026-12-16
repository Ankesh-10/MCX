"""A run killed mid-way (console closed, power cut) is closed by the next run (offline)."""

import logging
import os

import pytest

from mcx_research import db
from mcx_research.pipeline import update
from mcx_research.store import runs
from mcx_research.store.runs import finish_run, reap_stale_runs, start_run


def _deps(path, **kwargs):
    return update.Deps(
        connect=lambda: db.connect(path),
        session_factory=lambda: None,
        guards_factory=lambda clock, sleep: {},
        load_watchlist=lambda: {},
        network_probe=lambda: True,
        pid_alive=kwargs.pop("pid_alive", lambda pid: False),  # never probe a real pid
        **kwargs,
    )


def _dead(pid):
    return False


def _row(path, run_id):
    conn = db.connect(path)
    try:
        return dict(conn.execute("SELECT * FROM fetch_runs WHERE run_id = ?", (run_id,)).fetchone())
    finally:
        conn.close()


def test_stale_running_row_is_reaped_by_the_next_run(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(update, "STEPS", [])
    path = tmp_path / "stale.db"
    conn = db.connect(path)
    stale = start_run(conn, "scheduler", pid=34528)
    done = start_run(conn, "cli", pid=1)
    finish_run(conn, done, "ok")
    before = dict(conn.execute("SELECT * FROM fetch_runs WHERE run_id = ?", (stale,)).fetchone())
    conn.close()
    assert before["status"] == "running" and before["finished_at"] is None

    with caplog.at_level(logging.INFO, logger=update.LOGGER_NAME):
        assert update.run_update("cli", deps=_deps(path)) == update.EXIT_OK

    after = _row(path, stale)
    assert after["status"] == "failed"
    assert after["finished_at"] is not None
    assert after["note"].startswith("interrupted: process ended without finishing (reaped by run ")
    # the evidence of what ran is kept
    assert (after["started_at"], after["pid"], after["started_by"]) == (
        before["started_at"], 34528, "scheduler")
    # the finished run and the new run are untouched by the reaper
    assert _row(path, done)["note"] is None and _row(path, done)["status"] == "ok"
    new = _row(path, done + 1)
    assert new["status"] == "ok" and new["note"] is None
    assert after["note"].endswith(f"(reaped by run {new['run_id']})")
    infos = [r for r in caplog.records if r.levelno == logging.INFO and "ended without finishing" in r.message]
    assert len(infos) == 1 and f"run {stale} " in infos[0].message


def test_current_run_row_is_never_reaped(tmp_path):
    conn = db.connect(tmp_path / "own.db")
    older = start_run(conn, "cli", pid=1)
    current = start_run(conn, "cli", pid=2)
    newer = start_run(conn, "cli", pid=3)  # cannot exist under the lock; still never touched
    reaped = reap_stale_runs(conn, current, is_alive=_dead)
    assert [r[0] for r in reaped] == [older]
    rows = {r["run_id"]: r for r in conn.execute("SELECT * FROM fetch_runs")}
    assert rows[current]["status"] == "running" and rows[current]["finished_at"] is None
    assert rows[newer]["status"] == "running" and rows[newer]["finished_at"] is None
    assert rows[older]["status"] == "failed" and rows[older]["pid"] == 1
    # a second call finds nothing more to reap
    assert reap_stale_runs(conn, current, is_alive=_dead) == []
    conn.close()


def test_reaping_keeps_an_earlier_note(tmp_path):
    conn = db.connect(tmp_path / "note.db")
    stale = start_run(conn, "cli", pid=1)
    conn.execute("UPDATE fetch_runs SET note = 'manual note' WHERE run_id = ?", (stale,))
    current = start_run(conn, "cli", pid=2)
    reap_stale_runs(conn, current, is_alive=_dead)
    note = conn.execute("SELECT note FROM fetch_runs WHERE run_id = ?", (stale,)).fetchone()[0]
    assert note.startswith("manual note; interrupted: process ended without finishing")
    conn.close()


def _status(conn, run_id):
    row = conn.execute("SELECT status, finished_at, note FROM fetch_runs WHERE run_id = ?", (run_id,)).fetchone()
    return row["status"], row["finished_at"], row["note"]


def test_row_of_a_live_process_is_not_reaped(tmp_path):
    conn = db.connect(tmp_path / "live.db")
    live = start_run(conn, "scheduler", pid=4001)
    gone = start_run(conn, "scheduler", pid=4002)
    current = start_run(conn, "cli", pid=4003)
    asked = []

    def is_alive(pid):
        asked.append(pid)
        return pid == 4001

    reaped = reap_stale_runs(conn, current, is_alive=is_alive)
    assert [r[0] for r in reaped] == [gone]
    assert sorted(asked) == [4001, 4002]
    assert _status(conn, live) == ("running", None, None)
    assert _status(conn, gone)[0] == "failed"
    conn.close()


def test_row_of_the_current_process_is_not_reaped_and_not_probed(tmp_path):
    conn = db.connect(tmp_path / "own.db")
    mine = start_run(conn, "cli", pid=os.getpid())
    current = start_run(conn, "cli", pid=os.getpid())

    def explode(pid):
        raise AssertionError("must not probe the current process")

    assert reap_stale_runs(conn, current, is_alive=explode) == []
    assert _status(conn, mine) == ("running", None, None)
    conn.close()


def test_run_update_leaves_a_live_run_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "STEPS", [])
    path = tmp_path / "live_update.db"
    conn = db.connect(path)
    live = start_run(conn, "scheduler", pid=5001)
    gone = start_run(conn, "scheduler", pid=5002)
    conn.close()

    assert update.run_update("cli", deps=_deps(path, pid_alive=lambda pid: pid == 5001)) == update.EXIT_OK

    assert _row(path, live)["status"] == "running" and _row(path, live)["note"] is None
    assert _row(path, gone)["status"] == "failed"


def test_pid_alive_rejects_non_positive_pids_without_probing(monkeypatch):
    def explode(*args):
        raise AssertionError("must not probe")

    monkeypatch.setattr(runs, "_pid_alive_windows", explode)
    monkeypatch.setattr(runs, "_pid_alive_posix", explode)
    assert runs.pid_alive(0) is False and runs.pid_alive(-5) is False


@pytest.mark.parametrize(
    ("error", "expected"),
    [(ProcessLookupError(), False), (PermissionError(), True), (OSError("odd"), True)],
)
def test_posix_liveness_reads_the_kill_probe(monkeypatch, error, expected):
    def fake_kill(pid, sig):
        assert (pid, sig) == (777, 0)
        raise error

    monkeypatch.setattr(runs.os, "kill", fake_kill)  # fake: never signals a real pid
    assert runs._pid_alive_posix(777) is expected


def test_posix_liveness_true_when_the_probe_succeeds(monkeypatch):
    monkeypatch.setattr(runs.os, "kill", lambda pid, sig: None)
    assert runs._pid_alive_posix(777) is True


@pytest.mark.skipif(os.name != "nt", reason="Windows API path")
def test_windows_liveness_sees_this_process_alive():
    assert runs._pid_alive_windows(os.getpid()) is True
