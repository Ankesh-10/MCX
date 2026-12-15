"""The project's politeness guards, all on one fixed state file (data/rate_state.json).

Every runner (the nightly update, the spike runner, later the app's update button) builds its
guards here, so the MCX daily cap and any block cooldown are shared whatever folder a run
writes its raw files to. The state used to live next to the spike's raw files; the first use
copies that legacy file across so the day's MCX count survives the move. It makes no network
calls.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from mcx_research.filelock import FileLock
from mcx_research.loaders.rate_guard import GuardRefused, RateGuard
from mcx_research.paths import LEGACY_RATE_STATE, RATE_STATE

MCX_HARD_COOLDOWN_S = 600  # 403, 404 on the MCX host, HTML where JSON was expected
MCX_SOFT_COOLDOWN_S = 120  # 429, 5xx, resets, timeouts (assumption A7 in 02-RESEARCH.md)
DEFAULT_COOLDOWN_S = 300


def carry_over_legacy_state(state_path: Path = RATE_STATE, legacy_path: Path = LEGACY_RATE_STATE) -> bool:
    """Copy the legacy guard state to ``state_path`` once. True when it copied, else False.

    Only copies when ``state_path`` does not exist and ``legacy_path`` does. Never deletes or
    changes the legacy file, never overwrites an existing state file.
    """
    state_path = Path(state_path)
    legacy_path = Path(legacy_path)
    lock = FileLock(state_path.with_name(state_path.name + ".lock"), wait_s=120.0)
    if not lock.acquire():
        raise GuardRefused(
            f"rate-guard state {state_path} is locked by another process; refusing the request"
        )
    try:
        if state_path.exists() or not legacy_path.exists():
            return False
        data = legacy_path.read_bytes()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=state_path.parent, prefix=state_path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp_name, state_path)
        except BaseException:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return True
    finally:
        lock.release()


def make_guards(
    state_path: Path = RATE_STATE,
    *,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    carry_over: bool | None = None,
) -> dict[str, RateGuard]:
    """The four source guards on one state file.

    carry_over None means "do the one-time legacy copy when state_path is the real RATE_STATE".
    Tests pass a temporary state_path, which never touches the real file.
    """
    state_path = Path(state_path)
    if carry_over is None:
        carry_over = state_path == RATE_STATE
    if carry_over:
        carry_over_legacy_state(state_path, LEGACY_RATE_STATE)
    kw = {"clock": clock, "sleep": sleep}
    return {
        "mcx": RateGuard(
            state_path, "mcx", min_interval_s=10, daily_cap=12, block_cooldown_s=MCX_HARD_COOLDOWN_S, **kw
        ),
        "gnews": RateGuard(state_path, "gnews", min_interval_s=8, block_cooldown_s=600, **kw),
        "rss": RateGuard(state_path, "rss", min_interval_s=3, block_cooldown_s=DEFAULT_COOLDOWN_S, **kw),
        "yahoo": RateGuard(state_path, "yahoo", min_interval_s=2, block_cooldown_s=DEFAULT_COOLDOWN_S, **kw),
    }
