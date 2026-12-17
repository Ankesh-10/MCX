"""Types shared by update.py and the step modules (feeds, later bhavcopy and Google News).

They live here, not in update.py, so a step module can import them without importing update.py
(which imports the steps). update.py re-exports both names.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BAD_STATUSES = ("error", "blocked", "empty")


@dataclass
class StepResult:
    """What one source item (or one whole step) did. One fetch_log row is written per result."""

    source: str
    status: str  # ok | empty | skipped | error | blocked
    reason: str | None = None
    message: str | None = None
    item_id: int | None = None
    label: str | None = None
    http_status: int | None = None
    rows_fetched: int | None = None
    rows_new: int | None = None
    rows_changed: int | None = None
    min_date: str | None = None
    max_date: str | None = None
    raw_file: str | None = None
    duration_ms: int | None = None

    @property
    def bad(self) -> bool:
        """error, blocked and empty make a run partial or failed; ok and skipped do not."""
        return self.status in BAD_STATUSES


@dataclass
class RunContext:
    """Everything a step needs for one run.

    The last five fields serve the MCX step (and plan 02-12's catch-up, which reads
    ``mcx_session()`` and ``mcx_stopped``):

    - ``clock``: epoch seconds, the same clock the guards use (tests pass a fake one);
    - ``raw_root``: where raw archives go; None means ``paths.RAW_DIR`` looked up at call time;
    - ``mcx_session_factory``: builds the warmed-up MCX session (None means no MCX session);
    - ``mcx_stopped``: set once an MCX request failed or was refused, so nothing else in this
      run asks MCX again;
    - the cached session itself, created lazily by ``mcx_session()``.
    """

    conn: Any  # sqlite3.Connection (the type is not imported here: SQL stays in db.py and store/)
    run_id: int
    session: Any  # a requests-style session
    guards: dict  # name -> RateGuard, from loaders.guards.make_guards
    started_by: str
    log: logging.Logger
    clock: Callable[[], float] = time.time
    raw_root: Path | None = None
    mcx_session_factory: Callable[[], Any] | None = None
    mcx_stopped: bool = False
    _mcx_session: Any = field(default=None, repr=False)
    yahoo_history: Callable | None = None  # fetch(symbol, exchange_tz, *, start) -> frame; None = loaders.yahoo.fetch_daily

    def mcx_session(self) -> Any:
        """The MCX session, created once per run on first use.

        Creating it makes the warm-up GET, which is an MCX request: call
        ``guards["mcx"].acquire()`` first, so the warm-up is counted and rate-limited.
        """
        if self._mcx_session is None:
            if self.mcx_session_factory is None:
                raise RuntimeError("this run has no MCX session factory")
            self._mcx_session = self.mcx_session_factory()
        return self._mcx_session

    @property
    def has_mcx_session(self) -> bool:
        """True once ``mcx_session()`` has built the session (so its warm-up was already made)."""
        return self._mcx_session is not None

    def close_mcx_session(self) -> None:
        """Close the MCX session if this run created one. Never raises."""
        session, self._mcx_session = self._mcx_session, None
        close = getattr(session, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
