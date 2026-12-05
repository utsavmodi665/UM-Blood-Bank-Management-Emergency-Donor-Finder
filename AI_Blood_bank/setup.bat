@echo off
REM One-time setup for Windows: virtual environment, dependencies, .env, database, admin account.
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10 or newer is required. Install it from https://www.python.org and tick "Add python.exe to PATH".
  exit /b 1
)

if not exist venv (
  python -m venv venv
  if errorlevel 1 exit /b 1
)
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 exit /b 1

if not exist .env (
  copy /y .env.example .env >nul
  for /f %%i in ('python -c "import secrets;print(secrets.token_hex(32))"') do set NEWKEY=%%i
  REM -Encoding ascii avoids a UTF-8 BOM, which would break the first line of .env
  powershell -NoProfile -Command "(Get-Content .env) -replace '^SECRET_KEY=.*', 'SECRET_KEY=%NEWKEY%' | Set-Content -Encoding ascii .env"
  echo Created .env with a freshly generated SECRET_KEY.
)

flask --app run:app init-db
if errorlevel 1 exit /b 1

echo.
echo Create the administrator account (skip with Ctrl+C if you already have one):
flask --app run:app create-admin

echo.
echo Setup finished. Start the application with run.bat
endlocal
