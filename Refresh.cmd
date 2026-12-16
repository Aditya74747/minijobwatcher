@echo off
setlocal
cd /d "%~dp0"
python -B tracker.py
if errorlevel 1 (
  echo Refresh incomplete. See the message above.
  pause
  exit /b 1
)
start "" "Stuttgart jobs.html"
