@echo off
REM Starts the application with the waitress production server on http://127.0.0.1:8000
setlocal
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo Starting UM Blood Bank on http://127.0.0.1:8000  (Ctrl+C to stop)
waitress-serve --listen=127.0.0.1:8000 wsgi:app
endlocal
