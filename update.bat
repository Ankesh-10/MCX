@echo off
REM Fetches all enabled data sources. Safe to schedule nightly in Task Scheduler.
REM Does not sync the environment: nightly runs must not depend on PyPI.
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
    echo Run run.bat once first to set up the environment.
    exit /b 1
)
if not exist logs mkdir logs
".venv\Scripts\python.exe" -X utf8 -m mcx_research.pipeline.update >> logs\update.log 2>&1
exit /b %errorlevel%
