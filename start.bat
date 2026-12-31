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
if exist ".tools\torch-cu128\torch\lib\cublas64_12.dll" set "PATH=%CD%\.tools\torch-cu128\torch\lib;%PATH%"
if exist ".tools\torch-cu128\torch\__init__.py" set "PYTHONPATH=%CD%\.tools\torch-cu128;%PYTHONPATH%"
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Install Python 3.12 x64, check the Internet connection and see the error above.
pause
exit /b 1
