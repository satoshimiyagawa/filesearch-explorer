@echo off
setlocal
cd /d "%~dp0"
set "REVIEW="
set "REQUESTED=%~1"
if /i "%~1"=="--reviewed-lock" set "REVIEW=--reviewed-lock"
if defined REVIEW set "REQUESTED=%~2"
if not "%~3"=="" goto usage
if not defined REVIEW if not "%~2"=="" goto usage
call select_python.bat "%REQUESTED%"
if errorlevel 1 exit /b 1
%FS_PY_CMD% release_driver.py %REVIEW%
exit /b %errorlevel%
:usage
echo Usage: prepare_release.bat [--reviewed-lock] [3.12^|3.13^|3.14^|3.15]
exit /b 1
