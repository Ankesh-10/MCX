"""A run killed mid-way (console closed, power cut) is closed by the next run (offline)."""

import logging

from mcx_research import db
from mcx_research.pipeline import update
from mcx_research.store.runs import finish_run, reap_stale_runs, start_run


def _deps(path, **kwargs):
    return update.Deps(
        connect=lambda: db.connect(path),
        session_factory=lambda: None,
        guards_factory=lambda clock, sleep: {},
        load_watchlist=lambda: {},
        network_probe=lambda: True,
        **kwargs,
    )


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
    reaped = reap_stale_runs(conn, current)
    assert [r[0] for r in reaped] == [older]
    rows = {r["run_id"]: r for r in conn.execute("SELECT * FROM fetch_runs")}
    assert rows[current]["status"] == "running" and rows[current]["finished_at"] is None
    assert rows[newer]["status"] == "running" and rows[newer]["finished_at"] is None
    assert rows[older]["status"] == "failed" and rows[older]["pid"] == 1
    # a second call finds nothing more to reap
    assert reap_stale_runs(conn, current) == []
    conn.close()


def test_reaping_keeps_an_earlier_note(tmp_path):
    conn = db.connect(tmp_path / "note.db")
    stale = start_run(conn, "cli")
    conn.execute("UPDATE fetch_runs SET note = 'manual note' WHERE run_id = ?", (stale,))
    current = start_run(conn, "cli")
    reap_stale_runs(conn, current)
    note = conn.execute("SELECT note FROM fetch_runs WHERE run_id = ?", (stale,)).fetchone()[0]
    assert note.startswith("manual note; interrupted: process ended without finishing")
    conn.close()
