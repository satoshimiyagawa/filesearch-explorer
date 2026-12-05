@echo off
cd /d "%~dp0"
python audit_folder.py %*
pause
