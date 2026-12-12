@echo off
setlocal
cd /d "%~dp0"
set "MAT_HOST=127.0.0.1"
if /I "%~1"=="lan" set "MAT_HOST=0.0.0.0"
if not exist ".venv\Scripts\python.exe" (
  where python >nul 2>&1
  if errorlevel 1 (
    echo Python 3.10 or later is required.
    pause
    exit /b 1
  )
  python -m venv .venv || goto failed
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, websockets, serial, matplotlib, esptool, mpremote, qrcode, dotenv; from google import genai" >nul 2>&1
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
".venv\Scripts\python.exe" -m pip check || goto failed
echo Open http://localhost:8000
echo Local IPv4 addresses:
powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } | ForEach-Object { Write-Output $_.IPAddress }"
if "%MAT_HOST%"=="0.0.0.0" echo LAN enabled. Use only on a trusted private network.
".venv\Scripts\python.exe" tools\dashboard.py --host %MAT_HOST% --port COM3
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. Review the error above.
pause
exit /b 1
