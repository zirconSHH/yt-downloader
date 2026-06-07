@echo off
chcp 65001 >nul 2>&1
title YouTube Downloader

echo ============================================
echo   YouTube Downloader
echo ============================================
echo.

cd /d "%~dp0"

:: Check flask dependency
python -c "import flask" 2>nul
if %errorlevel% neq 0 (
    echo [INFO] First time setup? Please run install.bat first.
    echo.
    pause
    exit /b 1
)

python main.py

pause

