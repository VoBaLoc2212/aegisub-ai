@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -m venv .venv
if not errorlevel 1 goto deps
:fallback
python -m venv .venv
if errorlevel 1 goto fail
:deps
if exist ".venv\ready-v1" goto run
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo ok> ".venv\ready-v1"
:run
chcp 65001 >nul
".venv\Scripts\python.exe" -X utf8 train_batch.py --interactive
set "status=%errorlevel%"
pause
exit /b %status%
:fail
echo Install Python 3.12 x64 and check your Internet connection.
pause
exit /b 1
