@echo off
title Police-15, Calling Center, Airport, Karachi - HRMS Server
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Setting up for first time...
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
".venv\Scripts\python.exe" run_server.py %*
pause
