"""The update entry point: one run at a time, exit codes, --started-by, start/end log lines.

Every main() call here passes run= or replaces ``_default_run``; none reaches the production
default, which (from plan 02-06) opens the database. Lock files live in tmp_path only.

Research tool for personal use, not investment advice.
"""

import io
import os
import subprocess
import sys
import time

import pytest

from mcx_research import FRAMING_LINE
from mcx_research.paths import ROOT
from mcx_research.pipeline import update
from mcx_research.pipeline.runlog import configure_logging, now_ist_text, one_line

ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}

HOLD = """
import sys, time
from pathlib import Path
from mcx_research.filelock import FileLock
lock = FileLock(Path(sys.argv[1]))
assert lock.acquire()
print("held", flush=True)
time.sleep(float(sys.argv[2]))
"""


class Spy:
    def __init__(self, code: int = 0):
        self.code = code
        self.calls: list[str] = []

    def __call__(self, started_by: str) -> int:
        self.calls.append(started_by)
        return self.code


def run_main(tmp_path, argv=("--started-by", "cli"), run=None):
    stream = io.StringIO()
    code = update.main(list(argv), lock_path=tmp_path / "update.lock", run=run, stream=stream)
    return code, stream.getvalue()


def test_second_run_exits_3_while_locked(tmp_path):
    lock_path = tmp_path / "update.lock"
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(lock_path), "30"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV,
    )
    try:
        assert child.stdout.readline().strip() == "held"
        spy = Spy()
        stream = io.StringIO()
        started = time.monotonic()
        code = update.main(["--started-by", "scheduler"], lock_path=lock_path, run=spy, stream=stream)
        assert time.monotonic() - started < 2
    finally:
        child.kill()
        child.communicate()
    assert code == update.EXIT_LOCKED == 3
    assert spy.calls == []
    assert "another update is running" in stream.getvalue()


@pytest.mark.parametrize("result", [0, 1, 2])
def test_run_result_becomes_exit_code(tmp_path, result):
    spy = Spy(result)
    code, _ = run_main(tmp_path, run=spy)
    assert code == result
    assert spy.calls == ["cli"]


def test_unexpected_run_result_counts_as_failed(tmp_path):
    code, log = run_main(tmp_path, run=lambda started_by: 7)
    assert code == update.EXIT_FAILED
    assert "exit=2" in log


def test_crash_returns_2_and_releases_lock(tmp_path):
    def boom(started_by):
        raise RuntimeError("boom")

    code, log = run_main(tmp_path, run=boom)
    assert code == update.EXIT_FAILED
    assert "Traceback" in log and "RuntimeError: boom" in log
    end_lines = [ln for ln in log.splitlines() if "update end" in ln]
    assert len(end_lines) == 1 and "exit=2" in end_lines[0]

    spy = Spy(0)
    code2, _ = run_main(tmp_path, run=spy)
    assert code2 == 0
    assert spy.calls == ["cli"]


def test_start_and_end_lines(tmp_path):
    code, log = run_main(tmp_path, argv=("--started-by", "scheduler"), run=Spy(0))
    assert code == 0
    lines = log.splitlines()
    starts = [ln for ln in lines if "update start" in ln]
    ends = [ln for ln in lines if "update end" in ln]
    assert len(starts) == 1 and "started_by=scheduler" in starts[0] and "pid=" in starts[0]
    assert "IST" in starts[0]
    assert len(ends) == 1 and "exit=0" in ends[0] and "duration=" in ends[0]
    assert any(FRAMING_LINE in ln for ln in lines)
    assert lines.index(starts[0]) < lines.index(ends[0])


def test_started_by_choices(tmp_path):
    lock_path = tmp_path / "update.lock"
    spy = Spy()
    with pytest.raises(SystemExit) as info:
        update.main(["--started-by", "robot"], lock_path=lock_path, run=spy, stream=io.StringIO())
    assert info.value.code == 2
    assert spy.calls == []
    assert not lock_path.exists()  # rejected before the lock was taken


def test_started_by_defaults_to_cli(tmp_path):
    spy = Spy()
    run_main(tmp_path, argv=(), run=spy)
    assert spy.calls == ["cli"]


def test_default_run_is_looked_up_at_call_time(tmp_path, monkeypatch):
    spy = Spy(1)
    monkeypatch.setattr(update, "_default_run", spy)
    code, _ = run_main(tmp_path, argv=("--started-by", "cli"))
    assert code == 1
    assert spy.calls == ["cli"]


def test_configure_logging_does_not_duplicate_handlers():
    first, second = io.StringIO(), io.StringIO()
    configure_logging(first)
    logger = configure_logging(second)
    logger.info("hello")
    ours = [h for h in logger.handlers if getattr(h, "_mcx_update_handler", False)]
    assert len(ours) == 1
    assert "hello" in second.getvalue() and first.getvalue() == ""


def test_one_line_collapses_and_cuts():
    assert one_line("a\n  b\r\n\tc") == "a b c"
    assert one_line(ValueError("x\ny")) == "x y"
    assert len(one_line("z" * 1000, limit=50)) <= 50


def test_now_ist_text_shape():
    text = now_ist_text()
    assert text.endswith(" IST") and len(text) == len("2026-01-01 00:00:00 IST")


def test_update_bat_forwards_args_and_never_syncs():
    bat = (ROOT / "update.bat").read_text(encoding="utf-8")
    assert "-m mcx_research.pipeline.update %*" in bat
    assert "PYTHONUTF8=1" in bat
    assert "-X utf8" in bat
    assert "exit /b 2" in bat
    assert "logs\\update.log" in bat
    assert "uv sync" not in bat and "pip install" not in bat


def test_update_module_never_prompts():
    for name in ("update.py", "runlog.py"):
        source = (ROOT / "src" / "mcx_research" / "pipeline" / name).read_text(encoding="utf-8")
        assert "input(" not in source and "sys.stdin" not in source
