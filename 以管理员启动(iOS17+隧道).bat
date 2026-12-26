@echo off
setlocal
set "APP_DIR=%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
if not exist "%APP_DIR%.venv\Scripts\pythonw.exe" (
    echo [Error] Virtual environment .venv not found.
    echo Please run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)
cd /d "%APP_DIR%"
start "" "%APP_DIR%.venv\Scripts\pythonw.exe" "%APP_DIR%main.py"
