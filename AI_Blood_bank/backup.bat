```bat
@echo off
setlocal

REM Move to the project directory
cd /d "%~dp0"

echo ========================================
echo   AI Blood Bank - Database Backup
echo ========================================
echo.

REM Check whether the virtual environment exists
if not exist "venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found!
    echo Expected: %CD%\venv\Scripts\python.exe
    pause
    exit /b 1
)

REM Check whether the backup script exists
if not exist "scripts\backup_db.py" (
    echo ERROR: scripts\backup_db.py not found!
    pause
    exit /b 1
)

REM Run backup using the virtual environment Python
venv\Scripts\python.exe scripts\backup_db.py

if errorlevel 1 (
    echo.
    echo ERROR: Database backup failed.
    pause
    exit /b 1
)

echo.
echo Database backup completed successfully!
echo Check your backups folder.
pause

endlocal
