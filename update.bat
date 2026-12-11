@echo off
REM Fetches all enabled data sources. Safe to schedule nightly in Task Scheduler.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run run.bat once first to set up the environment.
    exit /b 1
)
if not exist logs mkdir logs
".venv\Scripts\python.exe" -m mcx_research.pipeline.update >> logs\update.log 2>&1
