"""update.bat run for real (Windows only), against a copy in a temp folder with a stand-in module.

The static checks in test_update_entry.py read the batch file as text; these run it. They prove what
Task Scheduler depends on: the exit code of the Python module reaches the caller, arguments are forwarded,
output lands in logs\\update.log, a missing .venv exits 2 without prompting, and nothing waits on input.
No network and no real database: the module that runs is a stub placed first on PYTHONPATH.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="update.bat is a Windows batch file")


def _copy_bat(tmp_path: Path) -> Path:
    shutil.copy(ROOT / "update.bat", tmp_path / "update.bat")
    return tmp_path


def _run(folder: Path, *args: str, env_extra=None) -> subprocess.CompletedProcess:
    env = {**os.environ, **(env_extra or {})}
    return subprocess.run(
        ["cmd.exe", "/c", str(folder / "update.bat"), *args],
        cwd=str(ROOT),  # the bat must cd to its own folder, not rely on the caller's
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )


def _fake_venv(folder: Path) -> bool:
    """A .venv whose python.exe is a copy of this venv's launcher; False when that cannot work here."""
    scripts = folder / ".venv" / "Scripts"
    scripts.mkdir(parents=True)
    src = Path(sys.executable)
    shutil.copy(src, scripts / "python.exe")
    cfg = Path(sys.prefix) / "pyvenv.cfg"
    if not cfg.is_file():
        return False
    shutil.copy(cfg, folder / ".venv" / "pyvenv.cfg")
    return True


def _stub_module(folder: Path, exit_code: int) -> Path:
    pkg = folder / "stub" / "mcx_research" / "pipeline"
    pkg.mkdir(parents=True)
    (folder / "stub" / "mcx_research" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "update.py").write_text(
        "import sys\nprint('stub update args=' + ' '.join(sys.argv[1:]))\n" f"sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    return folder / "stub"


def test_missing_venv_exits_2_logs_and_does_not_prompt(tmp_path):
    folder = _copy_bat(tmp_path)
    done = _run(folder)
    assert done.returncode == 2
    assert ".venv missing" in done.stdout
    log = (folder / "logs" / "update.log").read_text(encoding="utf-8", errors="replace")
    assert ".venv missing" in log


@pytest.mark.parametrize("code", [0, 1, 3, 2])
def test_python_exit_code_and_arguments_reach_the_caller(tmp_path, code):
    folder = _copy_bat(tmp_path)
    if not _fake_venv(folder):
        pytest.skip("no pyvenv.cfg to clone a launcher venv from")
    stub = _stub_module(folder, code)
    done = _run(folder, "--started-by", "scheduler", env_extra={"PYTHONPATH": str(stub)})
    log_path = folder / "logs" / "update.log"
    # The only skip is the _fake_venv precondition above. From here a launcher that does not run the
    # stub, forward its output or hand back its exit code is a failure (02-REVIEW IN-R2).
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    assert "stub update" in log, (
        f"update.bat did not log the stub's output: exit={done.returncode} "
        f"stdout={done.stdout!r} stderr={done.stderr!r} log={log!r}"
    )
    assert done.returncode == code
    assert "stub update args=--started-by scheduler" in log  # argument forwarding + output redirected to the log
