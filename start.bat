
@echo off
title AEGIS LAW - AI Legal Intelligence Platform
cd /d "%~dp0"
echo ================================================================
echo               AEGIS LAW - AI Legal Assistant
echo ================================================================
echo Launching Application at: http://127.0.0.1:8000
echo Default Admin: admin@aegislaw.in / Aegis@Admin2026
echo Press Ctrl+C in this terminal window anytime to stop the server.
echo ================================================================
echo.

set PYTHON_SYS="C:\Users\Vikas\AppData\Local\Python\pythoncore-3.12-64\python.exe"

if exist %PYTHON_SYS% (
    %PYTHON_SYS% run_server.py
) else (
    python run_server.py
)

pause
