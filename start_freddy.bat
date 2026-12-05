@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo Failed to create virtual environment. Make sure Python 3.10+ is installed and on PATH.
        pause
        exit /b 1
    )
)

echo Installing / updating dependencies...
".venv\Scripts\pip.exe" install -r requirements.txt

echo Starting Freddy AI Voice Assistant at http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
