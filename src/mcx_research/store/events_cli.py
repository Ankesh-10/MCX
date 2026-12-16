"""Events command line.

Command: python -m mcx_research.store.events_cli [--db PATH] import [--csv PATH] | list
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mcx_research import FRAMING_LINE
from mcx_research.db import connect
from mcx_research.paths import DB_PATH, EVENTS_SEED
from mcx_research.store.events import import_events, list_events


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="events_cli", description=FRAMING_LINE)
    parser.add_argument("--db", type=Path, default=DB_PATH, help="database file")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="import the events CSV (idempotent)")
    imp.add_argument("--csv", type=Path, default=EVENTS_SEED, help="events CSV file")
    sub.add_parser("list", help="list stored events")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _build_parser().parse_args(argv)
    conn = connect(args.db)
    try:
        if args.command == "import":
            try:
                report = import_events(conn, args.csv)
            except (FileNotFoundError, ValueError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
            print(report.summary_line())
            for conflict in report.conflicts:
                print(f"conflict: {conflict}")
            for note in report.possible_duplicates:
                print(f"possible duplicate: {note}")
            for _line_no, reason in report.rejected:
                print(f"rejected: {reason}")
            return 1 if report.rejected else 0
        events = list_events(conn)
        print(FRAMING_LINE)
        if not events:
            print("No events stored yet (0 events)")
            return 0
        for ev in events:
            print(
                f"{ev['date']} | {ev['category'] or '-'} | {ev['title']} | "
                f"{ev['source_url'] or '-'}"
            )
        print(f"{len(events)} events")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
