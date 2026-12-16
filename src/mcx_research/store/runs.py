"""fetch_runs and fetch_log writers: one row per run, one row per source item per run (UPD-03).

Each call is its own short transaction (the connection runs in autocommit mode), so a crash
between a source's data write and its log line loses only the log line, never data. Text going
into the log is untrusted (titles, URLs, error messages), so it is cut to one line first.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from collections.abc import Callable
from datetime import datetime

from mcx_research.pipeline.runlog import one_line
from mcx_research.store.timeutil import utc_text

MESSAGE_LIMIT = 300
_REAPED_NOTE = "interrupted: process ended without finishing (reaped by run {run})"


def start_run(
    conn: sqlite3.Connection, started_by: str, *, pid: int | None = None, now: datetime | None = None
) -> int:
    """Open a run row with status 'running' and return its run_id."""
    cur = conn.execute(
        "INSERT INTO fetch_runs(started_at, started_by, status, pid) VALUES (?,?, 'running', ?)",
        (utc_text(now), started_by, os.getpid() if pid is None else pid),
    )
    return int(cur.lastrowid)


def log_fetch(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    source: str,
    item_id: int | None = None,
    label: str | None = None,
    started_at: str | None = None,
    duration_ms: int | None = None,
    status: str,
    reason: str | None = None,
    message: str | None = None,
    http_status: int | None = None,
    rows_fetched: int | None = None,
    rows_new: int | None = None,
    rows_changed: int | None = None,
    min_date: str | None = None,
    max_date: str | None = None,
    raw_file: str | None = None,
) -> None:
    """Write one fetch_log row. Message, reason and label are cut to one line (300 chars)."""
    conn.execute(
        "INSERT INTO fetch_log(run_id, item_id, source, label, started_at, duration_ms, status, "
        "reason, message, http_status, rows_fetched, rows_new, rows_changed, min_date, max_date, "
        "raw_file) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            run_id,
            item_id,
            source,
            None if label is None else one_line(label, MESSAGE_LIMIT),
            started_at or utc_text(),
            duration_ms,
            status,
            None if reason is None else one_line(reason, 60),
            None if message is None else one_line(message, MESSAGE_LIMIT),
            http_status,
            rows_fetched,
            rows_new,
            rows_changed,
            min_date,
            max_date,
            raw_file,
        ),
    )


def count_fetches_since(conn: sqlite3.Connection, *, source: str, reason: str, since_utc: str) -> int:
    """How many fetch_log rows of ``source`` carry ``reason`` and started at or after ``since_utc``.

    ``since_utc`` is a "YYYY-MM-DDTHH:MM:SSZ" text (see store.timeutil.utc_text); the stored
    started_at values use the same format, so the text comparison is a time comparison.
    """
    row = conn.execute(
        "SELECT COUNT(*) FROM fetch_log WHERE source = ? AND reason = ? AND started_at >= ?",
        (source, reason, since_utc),
    ).fetchone()
    return int(row[0])


def finish_run(conn: sqlite3.Connection, run_id: int, status: str, *, now: datetime | None = None) -> None:
    """Close a run row: set finished_at and the final status."""
    conn.execute(
        "UPDATE fetch_runs SET finished_at = ?, status = ? WHERE run_id = ?",
        (utc_text(now), status, run_id),
    )


_STILL_ACTIVE = 259  # GetExitCodeProcess value of a process that has not exited
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_INVALID_PARAMETER = 87


def _pid_alive_windows(pid: int) -> bool:
    """Windows liveness check. os.kill(pid, 0) must never be used here: on Windows it terminates."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
    if not handle:
        # Only ERROR_INVALID_PARAMETER (87, "no such process") proves the process is gone.
        # Access denied means it exists; any other error is unknown, so treated as alive.
        return ctypes.get_last_error() != _ERROR_INVALID_PARAMETER
    try:
        code = ctypes.c_uint32()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True  # cannot tell: treat as alive
        return code.value == _STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _pid_alive_posix(pid: int) -> bool:
    try:
        os.kill(pid, 0)  # signal 0 only checks existence on POSIX
    except ProcessLookupError:
        return False
    except OSError:
        return True  # PermissionError: the process exists but belongs to someone else
    return True


def pid_alive(pid: int) -> bool:
    """True if a process with this pid is running. Conservative: when unsure, answer True.

    A pid that is not a positive integer cannot be a real process, so it counts as gone. A dead
    process whose pid was reused by an unrelated live one also reads as alive (its row is then
    left alone, never wrongly closed).
    """
    if pid <= 0:
        return False
    return _pid_alive_windows(pid) if sys.platform == "win32" else _pid_alive_posix(pid)


def reap_stale_runs(
    conn: sqlite3.Connection,
    current_run_id: int,
    *,
    now: datetime | None = None,
    is_alive: Callable[[int], bool] = pid_alive,
) -> list[tuple[int, str, int | None]]:
    """Close every older run row whose process is gone but left at status 'running', no finished_at.

    A row is reaped only when its stored pid is not the current process and ``is_alive(pid)`` is
    False, so a live run is never touched even if the caller forgot the run lock (a row with no
    pid cannot be proven alive and is reaped). The row becomes 'failed' (the fetch_runs CHECK
    allows only running, ok, partial and failed; widening it would mean rebuilding the table,
    which the additive-only migration rule forbids) with finished_at set to now and a note saying
    why. started_at, pid and any earlier note are kept. The current run's own row and any newer
    row are never changed. Returns (run_id, started_at, pid) of each reaped run.
    """
    at = utc_text(now)
    own_pid = os.getpid()
    reaped: list[tuple[int, str, int | None]] = []
    conn.execute("BEGIN IMMEDIATE")
    try:
        stale = conn.execute(
            "SELECT run_id, started_at, pid FROM fetch_runs "
            "WHERE status = 'running' AND finished_at IS NULL AND run_id < ? ORDER BY run_id",
            (current_run_id,),
        ).fetchall()
        for run_id, started_at, pid in stale:
            if pid is not None and (pid == own_pid or is_alive(int(pid))):
                continue  # its process is still running (or is this one): not stale
            conn.execute(
                "UPDATE fetch_runs SET status = 'failed', finished_at = ?, "
                "note = CASE WHEN note IS NULL OR note = '' THEN ? ELSE note || '; ' || ? END "
                "WHERE run_id = ? AND status = 'running' AND finished_at IS NULL",
                (at, _REAPED_NOTE.format(run=current_run_id), _REAPED_NOTE.format(run=current_run_id), run_id),
            )
            reaped.append((int(run_id), str(started_at), pid))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return reaped
