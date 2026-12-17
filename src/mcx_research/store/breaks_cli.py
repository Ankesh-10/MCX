"""Return-break review command line (D-07). Only this tool turns a flag into a break.

Command: python -m mcx_research.store.breaks_cli [--db PATH]
  list-flags [--status open|confirmed_break|dismissed|all]
  | confirm SERIES_KEY DATE --reason TEXT
  | dismiss SERIES_KEY DATE [--note TEXT]
  | list-breaks
  | deactivate-break SERIES_KEY DATE

Nothing here deletes a row; a mistaken break is deactivated. Research tool for personal use,
not investment advice.
"""

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from mcx_research import FRAMING_LINE
from mcx_research.db import connect
from mcx_research.paths import DB_PATH
from mcx_research.store import series as series_store

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SOURCE_TEXT = "Ankesh review via breaks_cli"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="breaks_cli", description=FRAMING_LINE)
    parser.add_argument("--db", type=Path, default=DB_PATH, help="database file")
    sub = parser.add_subparsers(dest="command", required=True)
    lf = sub.add_parser("list-flags", help="list review flags")
    lf.add_argument("--status", default="open", choices=["open", "confirmed_break", "dismissed", "all"])
    cf = sub.add_parser("confirm", help="confirm a flag as a known break")
    cf.add_argument("series_key")
    cf.add_argument("date")
    cf.add_argument("--reason", required=True)
    dm = sub.add_parser("dismiss", help="dismiss a flag (not a break)")
    dm.add_argument("series_key")
    dm.add_argument("date")
    dm.add_argument("--note", default=None)
    sub.add_parser("list-breaks", help="list known breaks")
    db = sub.add_parser("deactivate-break", help="switch a mistaken break off (row stays)")
    db.add_argument("series_key")
    db.add_argument("date")
    return parser


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _build_parser().parse_args(argv)
    # connect() creates, migrates and seeds a new file, so a mistyped path must be refused first
    if not Path(args.db).is_file():
        return _fail(f"database not found: {args.db}")
    conn = connect(args.db)
    try:
        cmd = args.command
        if cmd == "list-flags":
            status = None if args.status == "all" else args.status
            flags = series_store.list_flags(conn, status)
            print(FRAMING_LINE)
            for f in flags:
                print(
                    f"{f['series_key']} | {f['flag_date']} | {f['move_pct']:+.1f}% | "
                    f"threshold {f['threshold_pct']:g}% | {f['status']}"
                )
            print(f"{len(flags)} {args.status} flags")
            return 0
        if cmd == "list-breaks":
            rows = conn.execute(
                "SELECT series_key, break_date, reason, origin, active FROM return_breaks "
                "ORDER BY series_key, break_date"
            ).fetchall()
            print(FRAMING_LINE)
            for r in rows:
                print(
                    f"{r['series_key']} | {r['break_date']} | {r['origin']} | "
                    f"{'active' if r['active'] else 'inactive'} | {r['reason']}"
                )
            print(f"{len(rows)} breaks")
            return 0
        # commands that write: validate the date and series before anything is written
        if not _ISO_DATE.match(args.date):
            return _fail(f"not an ISO date (YYYY-MM-DD): {args.date!r}")
        if series_store.get_series(conn, args.series_key) is None:
            return _fail(f"unknown series {args.series_key!r}")
        try:
            if cmd == "confirm":
                series_store.confirm_flag(conn, args.series_key, args.date, args.reason, SOURCE_TEXT)
                print(f"confirmed break: {args.series_key} {args.date}")
            elif cmd == "dismiss":
                series_store.dismiss_flag(conn, args.series_key, args.date, args.note)
                print(f"dismissed flag: {args.series_key} {args.date}")
            else:
                series_store.deactivate_break(conn, args.series_key, args.date)
                print(f"deactivated break: {args.series_key} {args.date}")
        except ValueError as exc:
            return _fail(str(exc))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
