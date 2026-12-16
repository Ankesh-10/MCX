"""Storage for MCX futures: contract rows, the per-date ledger and the near-month query.

Every FUTCOM contract row of a validated bhavcopy snapshot is one row keyed by
(trade_date, symbol, expiry_date) (D-04). Contracts go through the fill-only upsert, so the
newest real value wins and each replaced value is appended to value_revisions (N1); storing
the same snapshot twice reports every contract unchanged (UPD-05).

The ledger mcx_bhavcopy_days holds each trade date once. status is stored (real rows),
no_data (the past-date answer was empty; record_no_data) or unusable (the answer failed
validation; record_unusable, which counts attempts so the catch-up can retry). A
non-stored row is upgraded to stored when real rows for that date arrive; a stored row is
never changed by a ledger write. latest_trade_date reads stored rows only, so a date that
yielded no usable data can never make the skip rule or the possible-gap message treat it as
captured. Rows are never deleted (D-10 triggers in migration 005).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import re
import sqlite3

from mcx_research.loaders.mcx_bhavcopy import BhavSnapshot
from mcx_research.store.upsert import UpsertReport, upsert_rows

CONTRACT_KEYS = ("trade_date", "symbol", "expiry_date")
# The 19 value columns. The column-default fetch timestamp is deliberately not listed.
CONTRACT_VALUES = (
    "open",
    "high",
    "low",
    "close",
    "previous_close",
    "volume",
    "quantity_thousands",
    "value",
    "open_interest",
    "traded",
    "instrument_name",
    "raw_symbol",
    "raw_date",
    "raw_expiry",
    "raw_volume_text",
    "date_display",
    "sltt",
    "strike_price",
    "option_type",
)

_LEDGER_UPSERT = """
INSERT INTO mcx_bhavcopy_days (trade_date, status, source, futcom_rows, raw_file, raw_sha256)
VALUES (?, 'stored', ?, ?, ?, ?)
ON CONFLICT(trade_date) DO UPDATE SET
    status = 'stored',
    source = excluded.source,
    futcom_rows = excluded.futcom_rows,
    raw_file = excluded.raw_file,
    raw_sha256 = excluded.raw_sha256,
    note = CASE
        WHEN mcx_bhavcopy_days.note IS NULL OR mcx_bhavcopy_days.note = ''
            THEN 'was ' || mcx_bhavcopy_days.status
        ELSE 'was ' || mcx_bhavcopy_days.status || ': ' || mcx_bhavcopy_days.note
    END
WHERE mcx_bhavcopy_days.status <> 'stored'
"""


def store_snapshot(
    conn: sqlite3.Connection,
    snapshot: BhavSnapshot,
    *,
    raw_file: str | None,
    raw_sha256: str | None,
    source: str = "page",
    run_id: int | str | None = None,
) -> UpsertReport:
    """Store every contract row of a validated snapshot, then record the ledger row.

    The contract upsert runs in its own transaction and the ledger write in a second short
    one, so a crash in between loses only the ledger row, never data; re-running the same
    snapshot completes it. raw_file is the path relative to data/raw.
    """
    report = upsert_rows(
        conn,
        "mcx_futures_contracts",
        CONTRACT_KEYS,
        CONTRACT_VALUES,
        snapshot.rows,
        run_id=None if run_id is None else str(run_id),
    )
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            _LEDGER_UPSERT,
            (snapshot.trade_date, source, snapshot.futcom_count, raw_file, raw_sha256),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return report


def _record_ledger_only(
    conn: sqlite3.Connection,
    trade_date: str,
    *,
    status: str,
    note: str,
    raw_file: str | None,
    raw_sha256: str | None,
) -> bool:
    """Insert a past_date ledger row for a day that yielded no contract rows.

    ON CONFLICT DO NOTHING: an existing row of any status is left alone, so a stored day is
    never downgraded. Returns True only when a row was added.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "INSERT INTO mcx_bhavcopy_days "
            "(trade_date, status, source, futcom_rows, raw_file, raw_sha256, note) "
            "VALUES (?, ?, 'past_date', 0, ?, ?, ?) ON CONFLICT(trade_date) DO NOTHING",
            (trade_date, status, raw_file, raw_sha256, note),
        )
        added = cur.rowcount == 1
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return added


def record_no_data(
    conn: sqlite3.Connection, trade_date: str, *, raw_file: str | None, raw_sha256: str | None
) -> bool:
    """The past-date answer for this day was a valid but empty list (a holiday): never ask again."""
    return _record_ledger_only(
        conn, trade_date, status="no_data", note="empty answer", raw_file=raw_file, raw_sha256=raw_sha256
    )


_ATTEMPTS_NOTE = re.compile(r"; attempts=(\d+); last=(\d{4}-\d{2}-\d{2})$")


_LATER_RAW_NOTE = re.compile(r"; later raw files: (.*?); attempts=\d+; last=\d{4}-\d{2}-\d{2}$")


def _unusable_note(reason: str, attempts: int, attempted_on: str, later_raw: list[str] | None = None) -> str:
    raw_part = f"; later raw files: {', '.join(later_raw)}" if later_raw else ""
    return f"{reason}{raw_part}; attempts={attempts}; last={attempted_on}"


def record_unusable(
    conn: sqlite3.Connection,
    trade_date: str,
    *,
    reason: str,
    raw_file: str | None,
    raw_sha256: str | None,
    attempted_on: str | None = None,
) -> bool:
    """The past-date answer for this day cannot be used; the reason is kept in the note.

    With ``attempted_on`` (an ISO date) the note also counts attempts
    (``"<reason>; attempts=N; last=<date>"``) and a repeat call for a day that is already
    unusable counts one more attempt, so the catch-up can ask again a few times (02-REVIEW
    WR-01, ``unusable_attempts``). The first raw_file and raw_sha256 stay; the raw files of
    later attempts are listed in the note ("later raw files: ...") so the ledger still points
    at every archived answer (02-REVIEW IN-R4). Without it the row is only
    inserted, never changed. A stored or no_data day is never touched. raw_file and raw_sha256
    may be None. A later real snapshot for the day upgrades the row to stored. Returns True when
    a row was added or an attempt was counted.
    """
    if attempted_on is None:
        return _record_ledger_only(
            conn, trade_date, status="unusable", note=reason, raw_file=raw_file, raw_sha256=raw_sha256
        )
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            "SELECT status, note, raw_file FROM mcx_bhavcopy_days WHERE trade_date = ?", (trade_date,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO mcx_bhavcopy_days "
                "(trade_date, status, source, futcom_rows, raw_file, raw_sha256, note) "
                "VALUES (?, 'unusable', 'past_date', 0, ?, ?, ?)",
                (trade_date, raw_file, raw_sha256, _unusable_note(reason, 1, attempted_on)),
            )
            changed = True
        elif row[0] == "unusable":
            match = _ATTEMPTS_NOTE.search(row[1] or "")
            attempts = int(match.group(1)) + 1 if match else 2
            stored_raw = row[2]
            prior = _LATER_RAW_NOTE.search(row[1] or "")
            later_raw = [name for name in prior.group(1).split(", ") if name] if prior else []
            kept_raw = stored_raw if stored_raw is not None else raw_file
            if raw_file is not None and raw_file != kept_raw and raw_file not in later_raw:
                later_raw.append(raw_file)
            # the first raw file and its hash are provenance: filled when still blank, never replaced
            conn.execute(
                "UPDATE mcx_bhavcopy_days SET note = ?, "
                "raw_file = CASE WHEN raw_file IS NULL THEN ? ELSE raw_file END, "
                "raw_sha256 = CASE WHEN raw_file IS NULL THEN ? ELSE raw_sha256 END "
                "WHERE trade_date = ? AND status = 'unusable'",
                (_unusable_note(reason, attempts, attempted_on, later_raw), raw_file, raw_sha256, trade_date),
            )
            changed = True
        else:
            changed = False
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return changed


def unusable_attempts(conn: sqlite3.Connection) -> dict[str, tuple[int, str]]:
    """Every unusable day: trade_date -> (attempts so far, ISO date of the last attempt).

    A row written without an attempt count counts as one attempt on the day it was first fetched.
    """
    out: dict[str, tuple[int, str]] = {}
    for trade_date, note, first in conn.execute(
        "SELECT trade_date, note, first_fetched_at FROM mcx_bhavcopy_days WHERE status = 'unusable'"
    ):
        match = _ATTEMPTS_NOTE.search(note or "")
        out[trade_date] = (int(match.group(1)), match.group(2)) if match else (1, str(first)[:10])
    return out


def latest_trade_date(conn: sqlite3.Connection, *, source: str | None = None) -> str | None:
    """Newest trade date whose ledger status is stored (no_data and unusable never count)."""
    sql = "SELECT MAX(trade_date) FROM mcx_bhavcopy_days WHERE status = 'stored'"
    params: tuple[str, ...] = ()
    if source is not None:
        sql += " AND source = ?"
        params = (source,)
    row = conn.execute(sql, params).fetchone()
    return row[0] if row and row[0] is not None else None


def stored_days(
    conn: sqlite3.Connection, since: str, *, statuses: set[str] | None = None
) -> set[str]:
    """Ledger dates on or after since; statuses None means any status."""
    rows = conn.execute(
        "SELECT trade_date, status FROM mcx_bhavcopy_days WHERE trade_date >= ?", (since,)
    ).fetchall()
    return {r[0] for r in rows if statuses is None or r[1] in statuses}


def near_month(
    conn: sqlite3.Connection, symbol: str, start: str | None = None, end: str | None = None
) -> list[dict]:
    """Near-month rows for one exact symbol, oldest first, with expiry_date so a roll shows.

    The view picks, per trade date, the nearest expiry on or after the date that traded
    (volume > 0) and holds open interest (> 0).
    """
    sql = (
        "SELECT trade_date, symbol, expiry_date, open, high, low, close, previous_close, "
        "volume, open_interest, value FROM v_mcx_near_month WHERE symbol = ?"
    )
    params: list[str] = [symbol]
    if start is not None:
        sql += " AND trade_date >= ?"
        params.append(start)
    if end is not None:
        sql += " AND trade_date <= ?"
        params.append(end)
    sql += " ORDER BY trade_date"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]
