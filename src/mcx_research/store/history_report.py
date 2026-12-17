"""Read-only history report: what is stored per series, open review flags and recent fetches.

Command: python -m mcx_research.store.history_report [--db PATH]

The database is opened read-only (SQLite mode=ro) and only SELECTs run, so the report never
writes, never migrates and never creates a file. If the database has not been migrated to the
history schema yet, it says so and exits with 1. Research tool for personal use, not
investment advice.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

from mcx_research import FRAMING_LINE
from mcx_research.paths import DB_PATH
from mcx_research.store import series as series_store

FETCH_SOURCES = ("mcx_spot_backfill", "mcx_spot", "yahoo", "move_flags")
FETCH_LIMIT = 12
_SPOT_KIND = "spot"


def open_readonly(path: Path) -> sqlite3.Connection:
    """Open an existing database file read-only. Raises FileNotFoundError if it is missing."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"database not found: {path}")
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _spot_stats(conn: sqlite3.Connection, product: str) -> dict:
    daily = conn.execute(
        "SELECT COUNT(*) AS n, MIN(trade_date) AS first_date, MAX(trade_date) AS last_date "
        "FROM v_mcx_spot_daily WHERE product = ?",
        (product,),
    ).fetchone()
    raw = conn.execute(
        "SELECT COUNT(*) AS sessions, COUNT(DISTINCT location) AS locations "
        "FROM mcx_spot_sessions WHERE product = ?",
        (product,),
    ).fetchone()
    names = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT location FROM mcx_spot_sessions WHERE product = ? ORDER BY location",
            (product,),
        )
    ]
    return {
        "rows": daily["n"],
        "first_date": daily["first_date"],
        "last_date": daily["last_date"],
        "sessions": raw["sessions"],
        "locations": raw["locations"],
        "location_names": names,
    }


def _bar_stats(conn: sqlite3.Connection, series_key: str) -> dict:
    row = conn.execute(
        "SELECT COUNT(*) AS n, MIN(trade_date) AS first_date, MAX(trade_date) AS last_date "
        "FROM series_daily WHERE series_key = ?",
        (series_key,),
    ).fetchone()
    return {"rows": row["n"], "first_date": row["first_date"], "last_date": row["last_date"]}


def _action_counts(conn: sqlite3.Connection, series_key: str) -> dict[str, int]:
    rows = conn.execute(
        "SELECT kind, COUNT(*) AS n FROM corporate_actions WHERE series_key = ? GROUP BY kind",
        (series_key,),
    ).fetchall()
    return {r["kind"]: r["n"] for r in rows}


def _recent_fetches(conn: sqlite3.Connection, limit: int = FETCH_LIMIT) -> list[dict]:
    marks = ",".join("?" for _ in FETCH_SOURCES)
    rows = conn.execute(
        "SELECT l.source, l.label, l.status, l.reason, l.rows_new, l.rows_changed, "
        "l.started_at, r.finished_at "
        "FROM fetch_log l JOIN fetch_runs r ON r.run_id = l.run_id "
        f"WHERE l.source IN ({marks}) ORDER BY l.log_id DESC LIMIT ?",
        (*FETCH_SOURCES, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def summary(conn: sqlite3.Connection) -> dict:
    """Everything the report prints, as plain data. Only SELECTs."""
    series_rows = []
    for s in series_store.list_series(conn):
        if s["kind"] == _SPOT_KIND:
            stats = _spot_stats(conn, s["symbol"])
        else:
            stats = _bar_stats(conn, s["series_key"])
        series_rows.append(
            {
                "series_key": s["series_key"],
                "display_name": s["display_name"],
                "unit": s["unit"],
                "kind": s["kind"],
                **stats,
                "actions": _action_counts(conn, s["series_key"]),
            }
        )
    open_flags = series_store.list_flags(conn, "open")
    active_breaks = conn.execute("SELECT COUNT(*) FROM return_breaks WHERE active = 1").fetchone()[0]
    return {
        "series": series_rows,
        "open_flags": open_flags,
        "active_breaks": active_breaks,
        "fetches": _recent_fetches(conn),
    }


def _fmt(value: object) -> str:
    return "-" if value is None else str(value)


def render(data: dict) -> list[str]:
    lines = [FRAMING_LINE, "", "Stored series"]
    for s in data["series"]:
        lines.append(
            f"- {s['display_name']} [{s['series_key']}] ({s['unit']}): {s['rows']} days, "
            f"{_fmt(s['first_date'])} to {_fmt(s['last_date'])}"
        )
        if s["kind"] == _SPOT_KIND:
            lines.append(
                f"    raw sessions {s['sessions']}, locations {s['locations']}"
                + (f" ({', '.join(s['location_names'])})" if s["location_names"] else "")
            )
        if s["actions"]:
            lines.append("    corporate actions: " + ", ".join(f"{k} {n}" for k, n in sorted(s["actions"].items())))
    lines.append("")
    lines.append(f"Active breaks: {data['active_breaks']}")
    lines.append(f"Open review flags: {len(data['open_flags'])}")
    for f in data["open_flags"]:
        lines.append(
            f"- {f['series_key']} | {f['flag_date']} | {f['move_pct']:+.1f}% | threshold {f['threshold_pct']:g}%"
        )
    lines.append("")
    lines.append(f"Last {FETCH_LIMIT} fetch results (newest first)")
    if not data["fetches"]:
        lines.append("- none yet")
    for r in data["fetches"]:
        lines.append(
            f"- {_fmt(r['finished_at'] or r['started_at'])} | {r['source']} | {_fmt(r['label'])} | "
            f"{r['status']} | {_fmt(r['reason'])} | new {_fmt(r['rows_new'])} | changed {_fmt(r['rows_changed'])}"
        )
    return lines


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="history_report", description=FRAMING_LINE)
    parser.add_argument("--db", type=Path, default=DB_PATH, help="database file")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _build_parser().parse_args(argv)
    try:
        conn = open_readonly(args.db)
    except (FileNotFoundError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        try:
            data = summary(conn)
        except sqlite3.OperationalError as exc:
            print(
                f"error: the database has no history tables yet ({exc}). "
                "Run update.bat once so it is brought up to date, then run this again.",
                file=sys.stderr,
            )
            return 1
    finally:
        conn.close()
    for line in render(data):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
