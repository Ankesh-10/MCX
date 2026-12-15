"""Static checks of the Task Scheduler registration script (D-09, UPD-02).

Nothing here registers, starts or removes a scheduled task.
"""

import re
import shutil
import subprocess

import pytest

from mcx_research.paths import ROOT

SCRIPT = ROOT / "scripts" / "register_nightly_task.ps1"
WRAPPER = ROOT / "register_task.bat"


def _script_text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_script_has_required_settings():
    text = _script_text()
    for needle in (
        "StartWhenAvailable",
        "AllowStartIfOnBatteries",
        "DontStopIfGoingOnBatteries",
        "RunOnlyIfNetworkAvailable",
        "MultipleInstances IgnoreNew",
        "ExecutionTimeLimit",
        "-AtLogOn",
        "LogonType Interactive",
        "RunLevel Limited",
        "--started-by scheduler",
        "Research tool for personal use, not investment advice",
    ):
        assert needle in text, needle


def test_default_times_are_d09():
    text = _script_text()
    match = re.search(r"\[string\[\]\]\$Times\s*=\s*@\(([^)]*)\)", text)
    assert match, "Times parameter default not found"
    times = re.findall(r"'([^']*)'", match.group(1))
    assert times == ["08:00", "14:00", "20:30"]


def test_no_credentials_or_wake():
    text = _script_text()
    for banned in ("-Password", "-Credential", "S4U", "WakeToRun", "Highest"):
        assert banned not in text, banned


def test_script_is_ascii():
    # Windows PowerShell 5.1 reads a BOM-less file as ANSI; keep it ASCII.
    _script_text().encode("ascii")


def test_script_parses():
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if powershell is None:
        pytest.skip("PowerShell is not on PATH")
    command = (
        "$errs = $null; $tokens = $null; "
        "[void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{SCRIPT}', [ref]$tokens, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { $_.Message }; exit 1 } else { exit 0 }"
    )
    result = subprocess.run(
        [powershell, "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_wrapper_calls_script():
    text = WRAPPER.read_text(encoding="utf-8")
    for needle in ("-NoProfile", "-ExecutionPolicy Bypass", "-File", r"scripts\register_nightly_task.ps1", "%*"):
        assert needle in text, needle
