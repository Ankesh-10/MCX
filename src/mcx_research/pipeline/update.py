"""Entry point for update.bat: `python -m mcx_research.pipeline.update [--started-by cli|scheduler|ui]`.

One update runs at a time: the run takes `data/update.lock` before any work, and a second run
logs "another update is running" and exits with code 3 without touching a source or the
database. Every run writes a start line and an end line to the log, so runs can be told apart
in logs/update.log. The update never prompts for input (it runs unattended under Task Scheduler).

``--steps a,b`` runs only the named steps (names from STEPS, validated before the lock), in STEPS
order, under the same lock, run row and guards. It is how the first MCX spot backfill can start
at once (``--steps mcx_spot,yahoo``) instead of waiting for the nightly order.

Exit codes: 0 all ok, 1 partial (some source failed), 2 failed or crashed, 3 skipped because
another run holds the lock.

A run that starts before the network is back (Task Scheduler's "run as soon as possible after a
missed start" fires right after wake, often before Wi-Fi) waits up to 300 s for it, then ends as
failed with the reason ``no_network`` and fetches nothing. The wait is a bare TCP connect to
news.google.com:443 every 15 s: no HTTP request and no contact with MCX.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from mcx_research import FRAMING_LINE, db, paths
from mcx_research.config import load_watchlist
from mcx_research.filelock import FileLock
from mcx_research.loaders.guards import make_guards
from mcx_research.paths import UPDATE_LOCK
from mcx_research.pipeline.bhavcopy import run_bhavcopy
from mcx_research.pipeline.common import RunContext, StepResult
from mcx_research.pipeline.feeds import run_feeds
from mcx_research.pipeline.flags import run_flags
from mcx_research.pipeline.news import run_news
from mcx_research.pipeline.runlog import LOGGER_NAME, configure_logging, now_ist_text, one_line
from mcx_research.pipeline.spot import run_spot
from mcx_research.pipeline.yahoo import run_yahoo
from mcx_research.store.runs import finish_run, log_fetch, pid_alive, reap_stale_runs, start_run
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import sync_seed

__all__ = [
    "Deps",
    "RunContext",
    "STEPS",
    "StepResult",
    "default_network_probe",
    "main",
    "run_update",
    "wait_for_network",
]

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_FAILED = 2
EXIT_LOCKED = 3

STARTED_BY_CHOICES = ("cli", "scheduler", "ui")

USER_AGENT = "mcx-research/0.2 (personal research tool)"

# The run-start network wait (RESEARCH Pattern 5): probe every 15 s for up to 300 s.
# Several independent hosts (02-REVIEW WR-03): one name failing to resolve or being filtered must
# not stop the whole run. Bare TCP connects to hosts the run uses anyway; MCX is never probed.
NETWORK_PROBE_ADDRESSES = (
    ("news.google.com", 443),
    ("www.rbi.org.in", 443),
    ("www.sebi.gov.in", 443),
)
NETWORK_PROBE_ADDRESS = NETWORK_PROBE_ADDRESSES[0]
NETWORK_PROBE_TIMEOUT_S = 5
NETWORK_DEADLINE_S = 300.0
NETWORK_INTERVAL_S = 15.0


# --------------------------------------------------------------------------- #
# Production defaults. Every path is looked up through the `paths` module when the default
# is CALLED, never bound at import, so the test-suite redirect (tests/conftest.py) makes an
# accidental default run land in a temporary folder instead of data/mcx_research.db.
# --------------------------------------------------------------------------- #


def _default_connect():
    return db.connect(paths.DB_PATH)


def _default_session():
    import requests

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def _default_guards(clock, sleep):
    return make_guards(paths.RATE_STATE, clock=clock, sleep=sleep)


def _default_mcx_session():
    """The MCX session: mcxdata's browser-impersonating session, as the spike runner builds it.

    Creating it makes the warm-up GET, so the MCX step calls guards["mcx"].acquire() first.
    """
    from mcxdata.session import get_session, reset_session

    # mcxdata caches one session per process and the run closes its session at the end, so a
    # second run in the same process (the Phase 4 update button) would get a closed session.
    # Dropping the cache first gives every run its own session and warm-up (02-REVIEW WR-05).
    reset_session()
    session, _kind = get_session()
    reset_session()
    return session


def default_network_probe() -> bool:
    """True when a TCP connection to any of NETWORK_PROBE_ADDRESSES opens, tried in order.

    A bare connect: no HTTP request is sent and MCX is never contacted. Looked up through the
    module globals when a run starts, so the test suite can replace it."""
    for address in NETWORK_PROBE_ADDRESSES:
        try:
            connection = socket.create_connection(address, timeout=NETWORK_PROBE_TIMEOUT_S)
        except OSError:
            continue
        try:
            connection.close()
        except OSError:
            pass
        return True
    return False


def wait_for_network(
    probe: Callable[[], bool],
    *,
    deadline_s: float = NETWORK_DEADLINE_S,
    interval_s: float = NETWORK_INTERVAL_S,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Call ``probe`` until it returns True or ``deadline_s`` seconds have passed. Never raises.

    A probe that returns False or raises counts as "offline"; the wait is ``interval_s`` between
    probes. With the defaults that is a probe at 0 s, 15 s, ... 300 s (21 probes, 20 sleeps).
    """
    started = clock()
    while True:
        try:
            if probe():
                return True
        except Exception:
            pass  # any probe failure means "not online yet"
        if clock() - started + interval_s > deadline_s:
            return False
        sleep(interval_s)


@dataclass
class Deps:
    """The outside world of one run; tests replace what they need."""

    connect: Callable = _default_connect
    session_factory: Callable = _default_session
    guards_factory: Callable = _default_guards  # (clock, sleep) -> {"mcx", "gnews", "rss", "yahoo"}
    load_watchlist: Callable = load_watchlist
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep
    mcx_session_factory: Callable = _default_mcx_session  # () -> warmed-up MCX session
    raw_root: Path | None = None  # None: paths.RAW_DIR, looked up when the MCX step saves a page
    network_probe: Callable[[], bool] | None = None  # None: default_network_probe, looked up at run start
    pid_alive: Callable[[int], bool] = pid_alive  # liveness of an older run row's process
    yahoo_history: Callable | None = None  # None: loaders.yahoo.fetch_daily, resolved by the Yahoo step


# Source order: mcx_bhavcopy -> mcx_spot -> yahoo -> move_flags -> feeds -> google_news.
# The bhavcopy goes first because its data cannot be recovered and the PC may sleep mid-run. The
# spot archive is second: it shares the MCX request budget, so when the budget is short it waits a
# day rather than starving the bhavcopy. Yahoo is third. move_flags reads what both data steps
# just stored, so it comes after them. Then the official feeds, and Google News last: the slowest
# (8 s between searches) and the one most likely to be rate-limited. Every step is isolated, so a
# failure never stops the others. Read at call time by run_update.
STEPS: list[tuple[str, Callable[[RunContext], list[StepResult]]]] = [
    ("mcx_bhavcopy", run_bhavcopy),
    ("mcx_spot", run_spot),
    ("yahoo", run_yahoo),
    ("move_flags", run_flags),
    ("feeds", run_feeds),
    ("google_news", run_news),
]


def _crash_result(name: str, exc: BaseException) -> StepResult:
    return StepResult(
        source=name,
        status="error",
        reason="step_crashed",
        message=one_line(f"{type(exc).__name__}: {exc}"),
    )


def _run_status(results: list[StepResult]) -> str:
    """ok, partial or failed. A skipped result did no work, so it neither makes a run bad nor
    counts as a source that succeeded: "failed" means every source that ran went wrong."""
    bad = sum(1 for r in results if r.bad)
    if bad == 0:
        return "ok"
    ran = sum(1 for r in results if r.status != "skipped")
    return "failed" if bad == ran else "partial"


def run_update(
    started_by: str = "cli", *, deps: Deps | None = None, steps: Sequence[str] | None = None
) -> int:
    """One update: sync the watchlist, run every step isolated, log each result, close the run.

    A failing source or a crashing step becomes a fetch_log row with a reason and never stops
    the others. The run row is always closed (finish_run in finally). Returns the exit code.

    Call it only while holding the update lock (main() does), so two updates never overlap. As a
    second line of defence the stale-run reaper touches only older 'running' rows whose process
    is gone (stored pid not alive and not this process), so a caller that forgot the lock cannot
    mark a live run interrupted.

    ``steps`` limits the run to the named steps (kept in STEPS order); None runs all of them. An
    unknown name raises ValueError before anything is opened.
    """
    deps = deps if deps is not None else Deps()
    selected = list(STEPS)  # looked up at call time so tests can replace STEPS
    if steps is not None:
        known = [name for name, _ in selected]
        unknown = [name for name in steps if name not in known]
        if unknown:
            raise ValueError(f"unknown step(s): {', '.join(unknown)}; known: {', '.join(known)}")
        selected = [(name, step) for name, step in selected if name in set(steps)]
    log = logging.getLogger(LOGGER_NAME)
    conn = deps.connect()
    session = None
    ctx = None
    run_id = None
    status = "failed"
    try:
        run_id = start_run(conn, started_by)

        # An older row still 'running' whose process is gone was killed (console closed, power
        # cut). Close it as failed with an "interrupted" note so the run list never shows a run
        # that never ends. Rows whose process is alive are left alone. Never stops the run.
        try:
            for stale_id, stale_started, stale_pid in reap_stale_runs(
                conn, run_id, is_alive=deps.pid_alive
            ):
                log.info(
                    "run %s (started %s, pid %s) ended without finishing; marked failed (interrupted)",
                    stale_id, stale_started, stale_pid,
                )
        except Exception:
            log.exception("could not close stale run rows")

        # No source is asked before the network is up (a run right after wake often starts
        # offline). Offline after the deadline: one "network" row says why, nothing else is
        # written, and the run ends failed (the finally block below closes the run row).
        probe = deps.network_probe or default_network_probe
        if not wait_for_network(
            probe,
            deadline_s=NETWORK_DEADLINE_S,
            interval_s=NETWORK_INTERVAL_S,
            clock=deps.clock,
            sleep=deps.sleep,
        ):
            log.error("no network after %d s; nothing fetched", int(NETWORK_DEADLINE_S))
            log_fetch(
                conn, run_id, source="network", status="error", reason="no_network",
                message=f"no network after {int(NETWORK_DEADLINE_S)} s; nothing fetched",
            )
            status = "failed"
            return EXIT_FAILED

        session = deps.session_factory()
        guards = deps.guards_factory(deps.clock, deps.sleep)
        ctx = RunContext(
            conn=conn, run_id=run_id, session=session, guards=guards, started_by=started_by, log=log,
            clock=deps.clock, raw_root=deps.raw_root, mcx_session_factory=deps.mcx_session_factory,
            yahoo_history=deps.yahoo_history,
        )
        results: list[StepResult] = []

        def record(result: StepResult, started_at: str, started: float) -> None:
            if result.duration_ms is None:
                result.duration_ms = int((time.monotonic() - started) * 1000)
            results.append(result)  # authoritative for the run status, logged or not
            try:
                log_fetch(
                    conn, run_id, source=result.source, item_id=result.item_id, label=result.label,
                    started_at=started_at, duration_ms=result.duration_ms, status=result.status,
                    reason=result.reason, message=result.message, http_status=result.http_status,
                    rows_fetched=result.rows_fetched, rows_new=result.rows_new,
                    rows_changed=result.rows_changed, min_date=result.min_date,
                    max_date=result.max_date, raw_file=result.raw_file,
                )
            except Exception:
                # a busy or full database while logging one result must not stop the other
                # steps (02-REVIEW WR-04); the run log file still has it
                log.exception(
                    "could not write the fetch_log row for %s (%s %s)",
                    result.source, result.status, result.reason or "",
                )

        # D-06: the TOML seed is copied into the database before any step. A broken seed file
        # must not stop the run: log it and carry on with what the database already holds.
        t0, at = time.monotonic(), utc_text()
        try:
            added = sync_seed(conn, deps.load_watchlist())
            log.info("watchlist seed synced (%s new item(s))", added)
        except Exception as exc:
            log.error("watchlist seed failed: %s", one_line(f"{type(exc).__name__}: {exc}"))
            failed_seed = _crash_result("watchlist_seed", exc)
            failed_seed.reason = "seed_unreadable"
            record(failed_seed, at, t0)

        for name, step in selected:
            t0, at = time.monotonic(), utc_text()
            try:
                step_results = step(ctx)
            except Exception as exc:
                log.exception("step %s crashed", name)
                step_results = [_crash_result(name, exc)]
            for result in step_results:
                record(result, at, t0)

        status = _run_status(results)
        log.info("run %s finished: %s (%s result(s))", run_id, status, len(results))
    finally:
        try:
            if run_id is not None:
                finish_run(conn, run_id, status)
        finally:
            if ctx is not None:
                ctx.close_mcx_session()
            close = getattr(session, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
            conn.close()
    return {"ok": EXIT_OK, "partial": EXIT_PARTIAL, "failed": EXIT_FAILED}[status]


def _parse_steps(text: str) -> list[str]:
    """argparse type for --steps: comma separated names, each one of STEPS (checked at parse time)."""
    known = [name for name, _ in STEPS]
    names = [part.strip() for part in text.split(",") if part.strip()]
    if not names:
        raise argparse.ArgumentTypeError(f"no step names given; choose from: {', '.join(known)}")
    unknown = [name for name in names if name not in known]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown step(s): {', '.join(unknown)}; choose from: {', '.join(known)}"
        )
    return names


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
    parser.add_argument(
        "--steps",
        type=_parse_steps,
        default=None,
        metavar="NAMES",
        help="run only these steps, comma separated, from: "
        + ", ".join(name for name, _ in STEPS)
        + " (default: all, in that order)",
    )
    return parser


def _default_run(started_by: str, steps: Sequence[str] | None = None) -> int:
    """The run that main() uses when none is passed: the real pipeline. main() looks this
    function up at call time, and this function looks up run_update at call time, so tests can
    replace either."""
    if steps is None:
        return run_update(started_by)
    return run_update(started_by, steps=steps)


def main(
    argv: Sequence[str] | None = None,
    *,
    lock_path: Path = UPDATE_LOCK,
    run: Callable[..., int] | None = None,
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
            if args.steps is None:
                result = runner(args.started_by)  # one-argument runners keep working
            else:
                result = runner(args.started_by, steps=args.steps)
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
