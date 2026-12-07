@echo off
title AI Scope Agent - Backend Connection Check
cls

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py"
) else (
    set "PY_CMD=python"
)

%PY_CMD% backend\check_backend.py
echo.
pause
