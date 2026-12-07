@echo off
title AI Scope Agent - Standalone Frontend Server (Port 3000)
cls
echo =================================================================
echo        STARTING PURE HTML/CSS/JS FRONTEND (PORT 3000)
echo =================================================================
echo [*] Serving folder: frontend\
echo [*] Frontend URL : http://localhost:3000
echo [*] Connects to  : http://localhost:8000 (Make sure backend is running!)
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py"
) else (
    set "PY_CMD=python"
)

start "" http://localhost:3000
cd frontend
%PY_CMD% -m http.server 3000

pause
