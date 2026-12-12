@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.11 -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -c "import dotenv, uvicorn, psycopg, qrcode; from google import genai" >nul 2>&1
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
echo Agent: http://localhost:8000/
".venv\Scripts\python.exe" tools\dashboard.py --source wifi --host 0.0.0.0
