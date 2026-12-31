@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Workspace Python is missing. Stage its dependencies before a strict run.
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m aegisub_ai.workspace_guard %*
exit /b %errorlevel%
