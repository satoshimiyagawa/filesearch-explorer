@echo off
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" call setup_Explorer.bat
if errorlevel 1 goto end
".venv\Scripts\python.exe" -m pip install -e ".[build]"
if errorlevel 1 goto end
".venv\Scripts\python.exe" -m scripts.build_Explorer_EXE
:end
pause
