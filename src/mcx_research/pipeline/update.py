"""Entry point for update.bat: `python -m mcx_research.pipeline.update [--started-by cli|scheduler|ui]`.

One update runs at a time: the run takes `data/update.lock` before any work, and a second run
logs "another update is running" and exits with code 3 without touching a source or the
database. Every run writes a start line and an end line to the log, so runs can be told apart
in logs/update.log. The update never prompts for input (it runs unattended under Task Scheduler).

Exit codes: 0 all ok, 1 partial (some source failed), 2 failed or crashed, 3 skipped because
another run holds the lock.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from mcx_research import FRAMING_LINE
from mcx_research.config import load_watchlist
from mcx_research.filelock import FileLock
from mcx_research.paths import UPDATE_LOCK
from mcx_research.pipeline.runlog import configure_logging, now_ist_text

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_FAILED = 2
EXIT_LOCKED = 3

STARTED_BY_CHOICES = ("cli", "scheduler", "ui")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mcx_research.pipeline.update",
        description="Fetch all enabled data sources into the local database. " + FRAMING_LINE,
    )
    parser.add_argument(
        "--started-by",
        choices=STARTED_BY_CHOICES,
        default="cli",
        help="who started this run (written to the log and the fetch log)",
    )
    return parser


def _default_run(started_by: str) -> int:
    """The run that main() uses when none is passed. Looked up at call time so tests can
    replace it. Placeholder until plan 02-06 points it at the real pipeline."""
    watchlist = load_watchlist()
    enabled = [k for k, v in watchlist.get("instruments", {}).items() if v.get("enabled")]
    print(f"Watchlist loaded ({len(enabled)} instruments enabled). Loaders not built yet.")
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    lock_path: Path = UPDATE_LOCK,
    run: Callable[[str], int] | None = None,
    stream=None,
) -> int:
    """Run one update under the run lock and return the exit code (0, 1, 2 or 3)."""
    args = build_parser().parse_args(argv)  # argparse errors exit here, before the lock
    logger = configure_logging(stream)

    lock = FileLock(lock_path, wait_s=0)
    try:
        acquired = lock.acquire()
    except Exception:
        logger.exception("could not take the update lock %s", lock_path)
        return EXIT_FAILED
    if not acquired:
        logger.info(
            "another update is running (lock %s held); this run is skipped (started_by=%s pid=%s)",
            lock_path,
            args.started_by,
            os.getpid(),
        )
        return EXIT_LOCKED

    started = time.monotonic()
    code = EXIT_FAILED
    try:
        logger.info(
            "=== update start %s started_by=%s pid=%s ===",
            now_ist_text(),
            args.started_by,
            os.getpid(),
        )
        logger.info(FRAMING_LINE)
        try:
            # Looked up through the module globals at call time so tests can replace it.
            runner = run if run is not None else globals()["_default_run"]
            result = runner(args.started_by)
            code = result if result in (EXIT_OK, EXIT_PARTIAL, EXIT_FAILED) else EXIT_FAILED
            if code != result:
                logger.error("run returned an unexpected result %r; treated as failed", result)
        except Exception:
            logger.exception("update crashed")
            code = EXIT_FAILED
        logger.info(
            "=== update end %s exit=%s duration=%.1fs ===",
            now_ist_text(),
            code,
            time.monotonic() - started,
        )
    finally:
        lock.release()
    return code


if __name__ == "__main__":
    sys.exit(main())
