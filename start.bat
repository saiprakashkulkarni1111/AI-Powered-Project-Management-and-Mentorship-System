@echo off
title AI Scope Definition Agent - Universal Boundary Control
cls
echo =================================================================
echo        AI SCOPE DEFINITION AGENT - ONE-CLICK LAUNCHER
echo =================================================================
echo.

:: Detect virtual environment python if available, else system python
if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else (
    set "PY_CMD=python"
)

echo [*] Starting server on http://localhost:8000 ...
echo [*] Press CTRL+C at any time to stop the server.
echo.

%PY_CMD% run.py

pause
