@echo off
setlocal
echo Starting FastAPI Backend for Video RAG Learning Assistant...
cd /d "%~dp0..\backend"

if exist venv\Scripts\python.exe (
    set "PYTHON_CMD=venv\Scripts\python.exe"
) else (
    set "PYTHON_CMD=python"
)

echo Using Python: %PYTHON_CMD%
"%PYTHON_CMD%" -c "import socket,sys; s=socket.socket(); s.settimeout(1); result=s.connect_ex(('127.0.0.1',8000)); s.close(); sys.exit(0 if result else 1)"
if errorlevel 1 (
    echo Backend port 8000 is already in use. Stop the existing backend before starting another instance.
    exit /b 1
)

"%PYTHON_CMD%" dev_server.py
