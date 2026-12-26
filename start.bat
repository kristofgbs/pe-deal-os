@echo off
:: PE Deal OS — one-command start (Windows). Needs Python 3.11+ only.
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>&1
  if errorlevel 1 (
    echo Python 3.11+ is required. Install it from https://www.python.org/downloads/ and run start.bat again.
    pause
    exit /b 1
  )
  set "PY=python"
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Setting up the Python environment ^(first run only^)...
  %PY% -m venv backend\.venv
  if errorlevel 1 (
    echo Could not create the Python environment.
    pause
    exit /b 1
  )
)

set "VENV_PY=backend\.venv\Scripts\python.exe"

"%VENV_PY%" -m pip install -q --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 (
  echo Installing dependencies failed. Check your internet connection and run start.bat again.
  pause
  exit /b 1
)

:: The web interface ships prebuilt in frontend\dist (served by the backend).
if not exist "frontend\dist\index.html" (
  where npm >nul 2>&1
  if errorlevel 1 (
    echo frontend\dist is missing and Node.js is not installed. Install Node.js 18+ or restore frontend\dist.
    pause
    exit /b 1
  )
  pushd frontend
  call npm install --silent
  call npm run build
  popd
)

"%VENV_PY%" backend\run.py
if errorlevel 1 pause
