@echo off
setlocal
cd /d "%~dp0"

echo ==================================================
echo   PONDPROOF AI - One-Command Setup ^& Launcher
echo ==================================================

if not exist ".env" if exist ".env.example" (
    copy /Y ".env.example" ".env" >nul
    echo [Setup] Created .env from .env.example
)

set "PY_CMD=python"
if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else (
    echo [Setup] Creating Python virtual environment in .venv ...
    python -m venv .venv 2>nul
    if exist ".venv\Scripts\python.exe" (
        set "PY_CMD=.venv\Scripts\python.exe"
        ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
        ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    ) else (
        echo [Setup] Using global python environment...
    )
)

"%PY_CMD%" -c "import tornado, sklearn, reportlab, joblib; joblib.load('models/pond_nature_model.joblib')" 2>nul
if errorlevel 1 (
    echo [Setup] Installing Python dependencies from requirements.txt ...
    "%PY_CMD%" -m pip install -r requirements.txt
)

if /I "%~1"=="--wired" (
    set "COM_PORT=%~2"
    if "%COM_PORT%"=="" set "COM_PORT=COM7"
    echo [Launch] Starting PONDPROOF AI in Wired ESP32 mode on %COM_PORT% ...
    "%PY_CMD%" -u backend/server.py --wired --com-port "%COM_PORT%"
) else (
    echo [Launch] Starting PONDPROOF AI server on http://127.0.0.1:8000 ...
    "%PY_CMD%" -u backend/server.py %*
)
pause
