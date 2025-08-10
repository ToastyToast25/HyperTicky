REM ===== run_script.bat =====
@echo off
title HyperTicky Pro - Discord Ticket Bot
color 0A
echo.
echo ============================================================================
echo  HyperTicky Pro v2.0 - Enterprise Discord Ticket Bot
echo  Copyright (c) 2024 HyperTicky Solutions
echo  https://hyperticky.com
echo ============================================================================
echo.
echo Starting HyperTicky Pro...
echo.

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo [✗] Python is not installed or not in PATH
    echo Please install Python 3.8+ from https://python.org
    echo.
    pause
    exit /b 1
)

REM Check if virtual environment exists
if exist "venv\Scripts\activate.bat" (
    echo [✓] Activating virtual environment...
    call venv\Scripts\activate.bat
) else (
    echo [!] Virtual environment not found. Run install.bat first.
)

REM Check if main.py exists
if not exist "main.py" (
    echo [✗] main.py not found! Please ensure all files are present.
    pause
    exit /b 1
)

REM Start the bot
echo [✓] Starting HyperTicky Pro...
python main.py

REM Handle exit
echo.
echo ============================================================================
echo HyperTicky Pro has stopped.
echo ============================================================================
pause