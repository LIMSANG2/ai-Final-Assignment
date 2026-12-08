@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" goto deps
python -m venv .venv
if errorlevel 1 goto failed
:deps
if exist ".venv\youngsik-app-v1.ok" goto launch
".venv\Scripts\python.exe" -m pip install -r requirements-app.txt
if errorlevel 1 goto failed
type nul > ".venv\youngsik-app-v1.ok"
:launch
".venv\Scripts\python.exe" launch.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Setup or startup failed. Please check the message above.
pause
exit /b 1
