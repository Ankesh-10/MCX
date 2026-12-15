"""Politeness guard for free sources: per-source throttle, daily cap and block cooldown.

MCX blocks bursts (RESEARCH Pitfall 1: calls 1-2 succeed, calls 3+ within seconds return
403, then 404). The guard keeps its state in one JSON file, so separate runs share the cap
and a block recorded by one run is honoured by the next. It makes no network calls itself.

The daily cap counts per IST calendar day (the day rolls over at 00:00 IST, 18:30 UTC).
An unreadable state file makes the guard refuse everything: when it cannot tell how many
requests were already made, it is safer to make none.

Several processes (the nightly run, the spike runner, later the app's update button) share one
state file. Every read-modify-write runs under an exclusive lock on the sidecar file
"<state>.lock" (see mcx_research.filelock), so no process can overwrite another's count or block.
A lock that cannot be obtained within lock_wait_s makes the guard refuse (fail closed).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from mcx_research.filelock import FileLock

IST = ZoneInfo("Asia/Kolkata")


class GuardRefused(RuntimeError):
    """Raised when a request must not be made now (cap used up, blocked, or state unreadable)."""


def _ist_date(now: float) -> str:
    return datetime.fromtimestamp(now, IST).date().isoformat()


def _fresh_entry() -> dict:
    return {
        "ist_date": None,
        "count": 0,
        "last_request_at": None,
        "blocked_until": 0.0,
        "last_block_reason": None,
    }


class RateGuard:
    """Throttle, daily cap and block cooldown for one named source, persisted on disk."""

    def __init__(
        self,
        state_path: Path,
        name: str,
        *,
        min_interval_s: float,
        block_cooldown_s: float,
        daily_cap: int | None = None,
        lock_wait_s: float = 120.0,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.state_path = Path(state_path)
        self.name = name
        self.min_interval_s = min_interval_s
        self.daily_cap = daily_cap
        self.block_cooldown_s = block_cooldown_s
        self.lock_wait_s = lock_wait_s
        self._clock = clock
        self._sleep = sleep

    # -- state file -------------------------------------------------------------------

    def _load(self) -> dict:
        if not self.state_path.exists():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GuardRefused(
                f"rate-guard state file {self.state_path} is unreadable ({exc}); "
                "refusing every request until it is fixed or removed"
            ) from exc
        if not isinstance(data, dict):
            raise GuardRefused(
                f"rate-guard state file {self.state_path} is not a JSON object; refusing every request"
            )
        return data

    def _save(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=self.state_path.parent, prefix=self.state_path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(state, fh, indent=2)
                fh.write("\n")
            self._replace_with_retry(tmp_name)
        except BaseException:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _replace_with_retry(self, tmp_name: str) -> None:
        """os.replace, retried briefly: Windows refuses the swap while another process has the target open."""
        for attempt in range(5):
            try:
                os.replace(tmp_name, self.state_path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05)

    @contextmanager
    def _locked(self):
        """Hold the cross-process lock on the sidecar file, or refuse (fail closed)."""
        lock = FileLock(
            self.state_path.with_name(self.state_path.name + ".lock"), wait_s=self.lock_wait_s
        )
        if not lock.acquire():
            raise GuardRefused(
                f"rate-guard state {self.state_path} is locked by another process "
                f"(waited {self.lock_wait_s:g} s); refusing the request"
            )
        try:
            yield
        finally:
            lock.release()

    def _entry(self, state: dict) -> dict:
        entry = _fresh_entry()
        entry.update(state.get(self.name) or {})
        return entry

    def _count_today(self, entry: dict, now: float) -> int:
        return int(entry["count"]) if entry["ist_date"] == _ist_date(now) else 0

    # -- public API -------------------------------------------------------------------

    def acquire(self) -> None:
        """Wait out the minimum interval, then count one request. Raises GuardRefused when not allowed.

        The request is counted and saved BEFORE returning, so a crash after the request
        still counts it. The whole load-decide-sleep-save runs under the cross-process lock;
        the sleep is at most min_interval_s, so other processes wait only that long.
        """
        with self._locked():
            state = self._load()
            entry = self._entry(state)
            now = self._clock()

            if entry["blocked_until"] and entry["blocked_until"] > now:
                left = entry["blocked_until"] - now
                raise GuardRefused(
                    f"{self.name} is blocked ({entry['last_block_reason']}); {left:.0f} s of cooldown left"
                )
            if self.daily_cap is not None and self._count_today(entry, now) >= self.daily_cap:
                raise GuardRefused(
                    f"{self.name} daily cap of {self.daily_cap} requests used up for IST date "
                    f"{_ist_date(now)}; allowed again from {self._next_midnight_text(now)}"
                )

            last = entry["last_request_at"]
            if last is not None and self.min_interval_s > 0:
                # A clock that stepped backwards (last > now) counts as "requested just now":
                # the wait is then min_interval_s, never longer (WR-03).
                elapsed = max(0.0, now - last)
                wait = min(self.min_interval_s, self.min_interval_s - elapsed)
                if wait > 0:
                    self._sleep(wait)
                    now = self._clock()

            today = _ist_date(now)
            count = self._count_today(entry, now)
            entry["ist_date"] = today
            entry["count"] = count + 1
            entry["last_request_at"] = now
            state[self.name] = entry
            self._save(state)

    def record_block(self, reason: str, *, cooldown_s: float | None = None) -> None:
        """Start a block cooldown (persisted, so it holds across separate runs).

        cooldown_s None means the guard's block_cooldown_s. A shorter cooldown never shortens
        one that is already running.
        """
        cooldown = self.block_cooldown_s if cooldown_s is None else cooldown_s
        with self._locked():
            state = self._load()
            entry = self._entry(state)
            until = self._clock() + cooldown
            if until >= float(entry["blocked_until"] or 0.0):
                entry["blocked_until"] = until
                entry["last_block_reason"] = reason
            state[self.name] = entry
            self._save(state)

    def remaining_today(self) -> int | None:
        """Requests left on the current IST day, or None when there is no daily cap."""
        if self.daily_cap is None:
            return None
        with self._locked():
            entry = self._entry(self._load())
        return max(0, self.daily_cap - self._count_today(entry, self._clock()))

    def next_allowed_at(self) -> float:
        """Epoch seconds from which a request is allowed again (now if neither blocked nor capped). Read only."""
        with self._locked():
            entry = self._entry(self._load())
        now = self._clock()
        when = now
        if entry["blocked_until"] and entry["blocked_until"] > when:
            when = entry["blocked_until"]
        if self.daily_cap is not None and self._count_today(entry, now) >= self.daily_cap:
            when = max(when, self._next_midnight(now))
        return when

    # -- helpers ----------------------------------------------------------------------

    @staticmethod
    def _next_midnight(now: float) -> float:
        day = datetime.fromtimestamp(now, IST).date() + timedelta(days=1)
        return datetime.combine(day, dtime(0, 0), tzinfo=IST).timestamp()

    def _next_midnight_text(self, now: float) -> str:
        return datetime.fromtimestamp(self._next_midnight(now), IST).strftime("%Y-%m-%d %H:%M IST")
