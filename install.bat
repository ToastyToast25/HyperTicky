REM ===== install.bat =====
@echo off
title HyperTicky Pro - Installation
color 0B
echo.
echo ============================================================================
echo  HyperTicky Pro v2.0 - Enterprise Discord Ticket Bot
echo  Installation Script for Windows
echo ============================================================================
echo.

REM Administrator check
net session >nul 2>&1
if errorlevel 1 (
    echo [!] WARNING: Running without administrator privileges
    echo Some features may require elevated permissions
    echo.
)

REM Check Python installation
echo [1/6] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo [✗] Python is not installed or not in PATH
    echo.
    echo Please install Python 3.8+ from https://python.org
    echo Make sure to check "Add Python to PATH" during installation
    echo.
    pause
    exit /b 1
)

REM Get Python version
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo [✓] Found Python %PYTHON_VERSION%

REM Check Python version (basic check)
python -c "import sys; exit(0 if sys.version_info >= (3, 8) else 1)" 2>nul
if errorlevel 1 (
    echo [✗] Python 3.8+ required. Current version: %PYTHON_VERSION%
    pause
    exit /b 1
)

echo.
echo [2/6] Creating virtual environment...
if exist "venv" (
    echo [!] Virtual environment already exists. Removing...
    rmdir /s /q venv
)

python -m venv venv
if errorlevel 1 (
    echo [✗] Failed to create virtual environment
    pause
    exit /b 1
)

echo [✓] Virtual environment created

echo.
echo [3/6] Activating virtual environment...
call venv\Scripts\activate.bat
echo [✓] Virtual environment activated

echo.
echo [4/6] Upgrading pip...
python -m pip install --upgrade pip --quiet
echo [✓] Pip upgraded

echo.
echo [5/6] Installing dependencies...
echo This may take a few minutes...
python -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [✗] Failed to install some dependencies
    echo Trying again with verbose output...
    python -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo [✓] Dependencies installed successfully

echo.
echo [6/6] Finalizing installation...

REM Create directories
if not exist "logs" mkdir logs
if not exist "backups" mkdir backups

REM Create launch script
echo @echo off > start_hyperticky.bat
echo call venv\Scripts\activate.bat >> start_hyperticky.bat
echo python main.py >> start_hyperticky.bat
echo pause >> start_hyperticky.bat

echo [✓] Installation complete!

echo.
echo ============================================================================
echo  Installation Complete!
echo ============================================================================
echo.
echo Next steps:
echo 1. Edit config.json5 with your bot token and server settings
echo 2. Configure your Discord bot permissions
echo 3. Run start_hyperticky.bat to start the bot
echo.
echo For support: https://support.hyperticky.com
echo Documentation: https://docs.hyperticky.com
echo.
echo ============================================================================
pause