@echo off
:: PE Deal OS — start backend + frontend (Windows)
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist ".logs" mkdir ".logs"
if not exist ".env" copy ".env.example" ".env" >nul

:: --- backend ---
cd backend
if not exist ".venv" (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
set MOCK_MODE=true
start "pe-os-backend" /b uvicorn main:app --host 127.0.0.1 --port 8000
cd ..

:: --- frontend ---
cd frontend
if not exist "node_modules" (
  npm install
)
start "pe-os-frontend" /b npm run dev -- --host 127.0.0.1
cd ..

echo PE Deal OS starting...
echo   backend : http://127.0.0.1:8000
echo   frontend: http://127.0.0.1:5173
echo.
echo Open http://127.0.0.1:5173 in your browser.
echo Logs are streamed to the console windows opened above.
echo Close those windows to stop the servers.
