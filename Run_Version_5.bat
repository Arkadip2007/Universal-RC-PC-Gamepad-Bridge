@echo off
title RC Serial GamePad Studio - Version 5

:: Self-elevate to Administrator for DirectX / full-screen PC games (UIPI)
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo [!] Python virtual environment not found in .venv\Scripts\pythonw.exe
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0
