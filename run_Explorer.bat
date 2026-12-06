@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_Explorer.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m filesearch_explorer.launcher %*
pause
