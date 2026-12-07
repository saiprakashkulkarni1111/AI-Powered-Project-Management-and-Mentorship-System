@echo off
title AI Scope Definition Agent - Quick Start
cls
echo =================================================================
echo        AI SCOPE DEFINITION AGENT - ONE-CLICK QUICK START
echo =================================================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py"
) else (
    set "PY_CMD=python"
)

echo [*] Launching Backend + Pure HTML/CSS/JS Frontend on http://localhost:8000 ...
echo [*] Edit .env in the root folder to configure your Gemini/OpenAI API keys.
echo [*] Press CTRL+C at any time to stop the server.
echo.

%PY_CMD% run.py

pause
