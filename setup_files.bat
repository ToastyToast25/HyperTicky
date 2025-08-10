REM ============================================================================
REM HyperTicky Pro - Commercial Discord Ticket Bot
REM Setup Files Package v2.0
REM ============================================================================

REM ===== setup_files.bat =====
@echo off
title HyperTicky Pro - File Structure Setup
echo.
echo ============================================================================
echo  HyperTicky Pro v2.0 - Commercial File Structure Setup
echo ============================================================================
echo.

REM Create main directories
if not exist "cogs" (
    mkdir cogs
    echo [✓] Created cogs directory
)

if not exist "logs" (
    mkdir logs
    echo [✓] Created logs directory
)

if not exist "backups" (
    mkdir backups
    echo [✓] Created backups directory
)

REM Create essential files
echo. > cogs\__init__.py
echo [✓] Created cogs package marker

REM Check for required files
echo.
echo Checking required files...
echo.

set MISSING_FILES=0

if not exist "main.py" (
    echo [✗] MISSING: main.py - Core bot file
    set /a MISSING_FILES+=1
)

if not exist "config.py" (
    echo [✗] MISSING: config.py - Configuration manager
    set /a MISSING_FILES+=1
)

if not exist "database.py" (
    echo [✗] MISSING: database.py - Database abstraction
    set /a MISSING_FILES+=1
)

if not exist "commercial_licensing.py" (
    echo [✗] MISSING: commercial_licensing.py - License system
    set /a MISSING_FILES+=1
)

if not exist "config.json5" (
    echo [✗] MISSING: config.json5 - Bot configuration
    set /a MISSING_FILES+=1
)

if not exist "requirements.txt" (
    echo [✗] MISSING: requirements.txt - Python dependencies
    set /a MISSING_FILES+=1
)

REM Check cog files
set COG_FILES=tickets.py reports.py applications.py suggestions.py statistics.py priorities.py restart_recovery.py enhancements.py user_experience.py updater.py

for %%f in (%COG_FILES%) do (
    if exist "cogs\%%f" (
        echo [✓] Found: cogs\%%f
    ) else (
        echo [✗] MISSING: cogs\%%f
        set /a MISSING_FILES+=1
    )
)

echo.
if %MISSING_FILES% equ 0 (
    echo ============================================================================
    echo [✓] All required files are present! Ready for installation.
    echo ============================================================================
) else (
    echo ============================================================================
    echo [!] %MISSING_FILES% files are missing. Please ensure all files are uploaded.
    echo ============================================================================
)

echo.
echo Directory structure:
echo.
echo HyperTicky-Pro\
echo ├── main.py                 ^(Core bot application^)
echo ├── config.py               ^(Configuration manager^)
echo ├── database.py             ^(Database layer^)
echo ├── commercial_licensing.py ^(License system^)
echo ├── config.json5            ^(Bot settings^)
echo ├── requirements.txt        ^(Dependencies^)
echo ├── install.bat/install.sh  ^(Installation scripts^)
echo ├── run.bat/run.sh          ^(Run scripts^)
echo ├── logs\                   ^(Log files^)
echo ├── backups\                ^(Backup files^)
echo └── cogs\                   ^(Bot modules^)
echo     ├── __init__.py
echo     ├── tickets.py          ^(Ticket system^)
echo     ├── reports.py          ^(Reporting system^)
echo     ├── applications.py     ^(Staff applications^)
echo     ├── suggestions.py      ^(Community suggestions^)
echo     ├── statistics.py       ^(Real-time analytics^)
echo     ├── priorities.py       ^(Priority management^)
echo     ├── restart_recovery.py ^(System recovery^)
echo     ├── enhancements.py     ^(Advanced tools^)
echo     ├── user_experience.py  ^(FAQ & UX features^)
echo     └── updater.py          ^(Auto-update system^)
echo.
pause