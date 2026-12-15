"""Types shared by update.py and the step modules (feeds, later bhavcopy and Google News).

They live here, not in update.py, so a step module can import them without importing update.py
(which imports the steps). update.py re-exports both names.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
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
    """Everything a step needs for one run."""

    conn: Any  # sqlite3.Connection (the type is not imported here: SQL stays in db.py and store/)
    run_id: int
    session: Any  # a requests-style session
    guards: dict  # name -> RateGuard, from loaders.guards.make_guards
    started_by: str
    log: logging.Logger
