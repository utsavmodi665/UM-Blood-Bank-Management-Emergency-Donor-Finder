@echo off
REM Development server with auto-reload and debugger (never expose this to the internet).
setlocal
cd /d "%~dp0"
call venv\Scripts\activate.bat
set FLASK_DEBUG=true
python run.py
endlocal
