@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.audit_folder %*
pause
