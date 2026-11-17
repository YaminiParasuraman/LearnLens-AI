@echo off
echo Starting FastAPI Backend for Video RAG Learning Assistant...
cd /d "%~dp0backend"

if exist venv\Scripts\python.exe (
    set "PYTHON_CMD=venv\Scripts\python.exe"
) else (
    set "PYTHON_CMD=python"
)

echo Using Python: %PYTHON_CMD%
"%PYTHON_CMD%" -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
