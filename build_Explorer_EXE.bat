@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call setup_Explorer.bat
if errorlevel 1 goto end
".venv\Scripts\python.exe" build_Explorer_EXE.py
:end
pause
