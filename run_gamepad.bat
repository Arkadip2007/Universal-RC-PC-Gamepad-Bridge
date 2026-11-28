@echo off
title RC Receiver to PC Keyboard & Mouse Bridge - v1

:: Check for Administrative rights and self-elevate
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
python rc_gamepad.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] Program exited with code %ERRORLEVEL%.
    pause
)
