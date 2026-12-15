@echo off
REM Fetches all enabled data sources. Safe to schedule in Task Scheduler.
REM Does not sync the environment: nightly runs must not depend on PyPI.
REM Arguments are passed through, for example: update.bat --started-by scheduler
REM Exit codes: 0 ok, 1 partial, 2 failed or no environment, 3 skipped (another update is running).
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist logs mkdir logs
if not exist ".venv\Scripts\python.exe" (
    echo update.bat: .venv missing, run run.bat once first
    echo %date% %time% update.bat: .venv missing, run run.bat once first >> logs\update.log
    exit /b 2
)
".venv\Scripts\python.exe" -X utf8 -m mcx_research.pipeline.update %* >> logs\update.log 2>&1
exit /b %errorlevel%
