@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist ".venv\Scripts\python.exe" goto local
where py >nul 2>&1
if not errorlevel 1 goto launcher
python -m aegisub_ai.setup_workspace %*
exit /b %errorlevel%
:launcher
py -3.12 -m aegisub_ai.setup_workspace %*
exit /b %errorlevel%
:local
".venv\Scripts\python.exe" -m aegisub_ai.setup_workspace %*
exit /b %errorlevel%
