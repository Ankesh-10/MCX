@echo off
REM Research tool for personal use, not investment advice.
REM Double-click: installs the locked environment, imports the curated events, lists them.
cd /d "%~dp0"
set PYTHONUTF8=1
where uv >nul 2>nul
if errorlevel 1 goto :nouv
echo Setting up the Python environment from uv.lock...
uv sync --frozen --python 3.14 || goto :error
".venv\Scripts\python.exe" -X utf8 -m mcx_research.store.events_cli import || goto :error
".venv\Scripts\python.exe" -X utf8 -m mcx_research.store.events_cli list
echo.
echo The app pages arrive in a later phase. This window lists the curated events stored on this PC.
pause
goto :eof

:nouv
echo uv is not installed. Install it from https://docs.astral.sh/uv/ and run this again.
pause
exit /b 1

:error
echo Setup failed. Check that uv and Python 3.14 are installed.
pause
exit /b 1
