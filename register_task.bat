@echo off
REM Research tool for personal use, not investment advice.
REM One-time setup of the nightly update in Task Scheduler. Double-click to register.
REM   register_task.bat -DryRun   show what would be registered, change nothing
REM   register_task.bat -Remove   remove the task
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\register_nightly_task.ps1" %*
set RC=%errorlevel%
if "%~1"=="" pause
exit /b %RC%
