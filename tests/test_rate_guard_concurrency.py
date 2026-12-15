"""Cross-process tests of FileLock and the rate guard's locked read-modify-write. Offline, small and fast."""

import json
import os
import subprocess
import sys
import time

import pytest

from mcx_research.filelock import FileLock
from mcx_research.loaders.rate_guard import GuardRefused, RateGuard
from mcx_research.paths import ROOT

ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}


def spawn(code: str, *args: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", code, *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV,
    )


def read_line(proc: subprocess.Popen, expected: str) -> None:
    line = proc.stdout.readline().strip()
    assert line == expected, f"child said {line!r}, stderr: {proc.stderr.read() if proc.poll() is not None else ''}"


HOLD = """
import sys, time
from pathlib import Path
from mcx_research.filelock import FileLock
lock = FileLock(Path(sys.argv[1]))
assert lock.acquire()
print("held", flush=True)
time.sleep(float(sys.argv[2]))
"""

CRASH = """
import os, sys
from pathlib import Path
from mcx_research.filelock import FileLock
assert FileLock(Path(sys.argv[1])).acquire()
print("held", flush=True)
os._exit(1)
"""

ACQUIRE_N = """
import sys
from pathlib import Path
from mcx_research.loaders.rate_guard import GuardRefused, RateGuard
g = RateGuard(Path(sys.argv[1]), "mcx", min_interval_s=0, daily_cap=10, block_cooldown_s=600)
ok = refused = 0
for _ in range(int(sys.argv[2])):
    try:
        g.acquire()
        ok += 1
    except GuardRefused:
        refused += 1
print(ok, refused, flush=True)
"""

BLOCK = """
import sys
from pathlib import Path
from mcx_research.loaders.rate_guard import RateGuard
g = RateGuard(Path(sys.argv[1]), "mcx", min_interval_s=0, daily_cap=10, block_cooldown_s=600)
print("ready", flush=True)
g.record_block("HTTP 403")
print("done", flush=True)
"""


def finish(proc: subprocess.Popen, timeout: float = 20) -> str:
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise
    return out


def test_filelock_excludes_a_second_holder(tmp_path):
    path = tmp_path / "x.lock"
    child = spawn(HOLD, str(path), "30")
    try:
        read_line(child, "held")
        assert FileLock(path, wait_s=0).acquire() is False
    finally:
        child.kill()
        child.communicate()
    lock = FileLock(path, wait_s=5)
    assert lock.acquire() is True
    lock.release()


def test_filelock_released_when_holder_crashes(tmp_path):
    path = tmp_path / "x.lock"
    child = spawn(CRASH, str(path))
    read_line(child, "held")
    child.communicate(timeout=20)
    assert child.returncode == 1
    with FileLock(path, wait_s=0) as got:
        assert got is True


def test_filelock_context_manager_releases(tmp_path):
    path = tmp_path / "x.lock"
    with FileLock(path) as got:
        assert got is True
        assert FileLock(path, wait_s=0).acquire() is False
    assert FileLock(path, wait_s=0).acquire() is True


def test_concurrent_acquires_respect_the_cap(tmp_path):
    state = tmp_path / "state.json"
    children = [spawn(ACQUIRE_N, str(state), "5") for _ in range(3)]
    ok = refused = 0
    for child in children:
        out = finish(child)
        assert child.returncode == 0
        a, b = out.split()
        ok += int(a)
        refused += int(b)
    assert (ok, refused) == (10, 5)
    assert json.loads(state.read_text(encoding="utf-8"))["mcx"]["count"] == 10


def test_block_survives_a_concurrent_acquire(tmp_path):
    state = tmp_path / "state.json"
    children = []

    def sleep_and_start_child(_seconds):
        # Guard A is inside acquire() holding the lock; another process records a block now.
        child = spawn(BLOCK, str(state))
        children.append(child)
        read_line(child, "ready")
        time.sleep(0.5)

    a = RateGuard(state, "mcx", min_interval_s=10, daily_cap=10, block_cooldown_s=600, sleep=sleep_and_start_child)
    a.acquire()  # first request, no sleep
    a.acquire()  # previous request is recent, so the injected sleep runs
    assert len(children) == 1
    finish(children[0])
    assert children[0].returncode == 0

    entry = json.loads(state.read_text(encoding="utf-8"))["mcx"]
    assert entry["blocked_until"] > time.time()
    assert entry["last_block_reason"] == "HTTP 403"
    fresh = RateGuard(state, "mcx", min_interval_s=0, daily_cap=10, block_cooldown_s=600)
    with pytest.raises(GuardRefused, match="blocked"):
        fresh.acquire()


def test_lock_wait_limit_refuses(tmp_path):
    state = tmp_path / "state.json"
    sidecar = tmp_path / "state.json.lock"
    child = spawn(HOLD, str(sidecar), "30")
    try:
        read_line(child, "held")
        g = RateGuard(state, "mcx", min_interval_s=0, block_cooldown_s=600, lock_wait_s=0.2)
        with pytest.raises(GuardRefused, match="locked by another process"):
            g.acquire()
    finally:
        child.kill()
        child.communicate()
    assert not state.exists()  # nothing was written
