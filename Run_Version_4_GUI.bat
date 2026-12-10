@echo off
title Version 4 - Universal RC Gamepad Configurator (GUI)

:: Self-elevate to Administrator for full Game access
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
python app_gui.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] App exited with code %ERRORLEVEL%.
    pause
)
