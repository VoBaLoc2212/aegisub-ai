@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run start.bat once to prepare the local Python environment.
    pause
    exit /b 1
)
if exist ".tools\torch-cu128\torch\__init__.py" (
    call workspace.bat --cuda -- -m aegisub_ai.backend --open-studio %*
) else (
    call workspace.bat -- -m aegisub_ai.backend --open-studio %*
)
if errorlevel 1 pause
