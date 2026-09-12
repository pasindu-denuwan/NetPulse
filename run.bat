@echo off
setlocal
title University Wi-Fi Connectivity Manager

echo ============================================================
echo   University Wi-Fi Connectivity Manager
echo ============================================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python is not found on your PATH.
    echo Please install Python 3.11 or 3.12 from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

:: Set proxy environment bypass for local execution
set NO_PROXY=*
set no_proxy=*
set HTTP_PROXY=
set HTTPS_PROXY=

echo Starting University Wi-Fi Connectivity Manager...
echo.
python -m src.app.main

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Application exited with code %ERRORLEVEL%.
    pause
)
