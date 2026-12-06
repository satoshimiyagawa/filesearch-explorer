@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.inspect_db --benchmark
pause
