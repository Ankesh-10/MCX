"""fetch_runs and fetch_log writers: one row per run, one row per source item per run (UPD-03).

Each call is its own short transaction (the connection runs in autocommit mode), so a crash
between a source's data write and its log line loses only the log line, never data. Text going
into the log is untrusted (titles, URLs, error messages), so it is cut to one line first.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime

from mcx_research.pipeline.runlog import one_line
from mcx_research.store.timeutil import utc_text

MESSAGE_LIMIT = 300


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
