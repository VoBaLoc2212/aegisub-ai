@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Run start.bat once to create the application environment.
    goto fail
)
"%PY%" -c "import torch" >nul 2>&1
if errorlevel 1 (
    "%PY%" -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
    if errorlevel 1 goto fail
)
"%PY%" -m aegisub_ai.v2 train %*
if errorlevel 1 goto fail
echo Training complete. See the candidate path printed above; no deployed model was changed.
pause
exit /b 0
:fail
echo Training failed. Check docs\ROMAJI.md and the error above.
pause
exit /b 1
