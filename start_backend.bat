@echo off
title AI Scope Agent - Backend API Server (Port 8000)
cls
echo =================================================================
echo          STARTING BACKEND API SERVER (PORT 8000)
echo =================================================================
echo [*] Env file: .env (root folder)
echo [*] API Docs: http://localhost:8000/docs
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py"
) else (
    set "PY_CMD=python"
)

%PY_CMD% -c "import fastapi, uvicorn" >nul 2>nul
if %errorlevel% neq 0 (
    echo [*] Installing required packages from backend\requirements.txt ...
    %PY_CMD% -m pip install -r backend\requirements.txt
)

cd backend
%PY_CMD% -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

pause
