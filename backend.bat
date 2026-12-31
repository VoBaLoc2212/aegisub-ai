@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run start.bat once to create the project environment.
    pause
    exit /b 1
)
if exist ".tools\torch-cu128\torch\lib\cublas64_12.dll" set "PATH=%CD%\.tools\torch-cu128\torch\lib;%PATH%"
if exist ".tools\torch-cu128\torch\__init__.py" set "PYTHONPATH=%CD%\.tools\torch-cu128;%PYTHONPATH%"
".venv\Scripts\python.exe" -X utf8 -m aegisub_ai.backend %*
if errorlevel 1 pause
