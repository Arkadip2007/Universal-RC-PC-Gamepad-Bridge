@echo off
title Version 1 - RC Xbox 360 Gamepad Bridge (Terminal)

:: Self-elevate to Administrator for full Game access
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
echo ======================================================================
echo       VERSION 1: RC RECEIVER -> XBOX 360 GAMEPAD BRIDGE
echo ======================================================================
echo.

python rc_gamepad.py %*

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] Program exited with code %ERRORLEVEL%.
    pause
)
