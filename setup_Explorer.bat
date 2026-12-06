@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
call select_python.bat "%~1"
if errorlevel 1 exit /b 1
%FS_PY_CMD% -m venv .venv
if errorlevel 1 exit /b 1
:install
".venv\Scripts\python.exe" -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple -e .
exit /b %errorlevel%
