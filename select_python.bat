@echo off
rem Called by parent script. No installations; only supported x64 CPython.
set "FS_PY_CMD="
if "%~1"=="" goto auto
for %%V in (3.15 3.14 3.13 3.12) do if "%~1"=="%%V" goto explicit
echo [ERROR] Supported Python versions: 3.12, 3.13, 3.14, 3.15.
exit /b 1
:explicit
call :probe %~1
if defined FS_PY_CMD exit /b 0
goto missing
:auto
for %%V in (3.15 3.14 3.13 3.12) do if not defined FS_PY_CMD call :probe %%V
if defined FS_PY_CMD exit /b 0
:missing
echo [ERROR] No supported Windows x64 CPython runtime found.
echo Run py -0p to list installed runtimes. Install Python 3.12 x64 if needed.
exit /b 1
:probe
py -%~1 -c "import sys,platform; sys.exit(not(sys.implementation.name=='cpython' and sys.version_info[:2]==tuple(map(int,'%~1'.split('.'))) and sys.version_info.releaselevel=='final' and sys.platform=='win32' and sys.maxsize>2**32 and platform.machine().lower() in ('amd64','x86_64')))" >nul 2>&1
if not errorlevel 1 set "FS_PY_CMD=py -%~1"
if defined FS_PY_CMD exit /b 0
python -c "import sys,platform; sys.exit(not(sys.implementation.name=='cpython' and sys.version_info[:2]==tuple(map(int,'%~1'.split('.'))) and sys.version_info.releaselevel=='final' and sys.platform=='win32' and sys.maxsize>2**32 and platform.machine().lower() in ('amd64','x86_64')))" >nul 2>&1
if not errorlevel 1 set "FS_PY_CMD=python"
exit /b 0
