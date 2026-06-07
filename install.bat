@echo off
chcp 65001 >nul 2>&1
title YouTube Downloader - Setup

echo ============================================
echo   YouTube Downloader - Setup
echo ============================================
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    python3 --version >nul 2>&1
if %errorlevel% neq 0 (
        echo [ERROR] Python not found! Please install Python 3.8+
        echo         Download: https://www.python.org/downloads/
    pause
    exit /b 1
)
)

:: Try pip or pip3
pip --version >nul 2>&1
if %errorlevel% neq 0 (
    set PIP_CMD=pip3
) else (
    set PIP_CMD=pip
)

echo [1/2] Installing Python dependencies...
%PIP_CMD% install -r "%~dp0requirements.txt"
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies
pause
    exit /b 1
)

echo.
echo ============================================
echo   Setup complete! Starting downloader...
echo ============================================
echo.

:: Start
cd /d "%~dp0"
start http://127.0.0.1:5000
python main.py

pause

