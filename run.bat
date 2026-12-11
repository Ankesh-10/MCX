@echo off
REM Double-click to open the app. First run creates .venv and installs packages.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo First run: setting up Python environment...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -e . || goto :error
)
".venv\Scripts\python.exe" -m streamlit run app\Home.py
goto :eof

:error
echo Setup failed. Check that Python 3.11+ is installed and on PATH.
pause
