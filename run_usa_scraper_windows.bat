@echo off
setlocal
title USA Business Lead Scraper

cd /d "%~dp0"

echo.
echo ============================================================
echo   USA Business Lead Scraper - Windows Setup and Launcher
echo ============================================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python 3 was not found.
        echo Install Python from https://www.python.org/downloads/windows/
        echo During installation, select "Add Python to PATH".
        pause
        exit /b 1
    )
    set "PYTHON_CMD=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating the Python virtual environment...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto :failed
) else (
    echo [1/4] Virtual environment already exists.
)

set "VENV_PYTHON=%CD%\.venv\Scripts\python.exe"

echo [2/4] Installing required Python packages...
"%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :failed
"%VENV_PYTHON%" -m pip install -r requirements-usa.txt
if errorlevel 1 goto :failed

echo [3/4] Installing the Playwright Chromium browser...
"%VENV_PYTHON%" -m playwright install chromium
if errorlevel 1 goto :failed

echo [4/4] Starting the scraper...
echo.
echo Open this address in your browser:
echo http://127.0.0.1:5000
echo.
echo Keep this window open while using the scraper.
echo Press Ctrl+C here when you want to stop it.
echo.

start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:5000'"
"%VENV_PYTHON%" scraperusa.py

if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo [ERROR] Setup or startup failed. Read the message above for details.
pause
exit /b 1
