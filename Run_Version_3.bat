@echo off
title Version 3 - Game-Ready Keyboard & Mouse Bridge (Terminal)

:: Adjust mouse speed here if needed (e.g. 7.0 for slower, 10.0 for normal, 15.0 for faster)
set MOUSE_SPEED=10.0

:: Self-elevate to Administrator for full Game access
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
echo ======================================================================
echo   VERSION 3: RC RECEIVER -> GAME-READY KEYBOARD & MOUSE BRIDGE
echo ======================================================================
echo.

python rc_gamepad.py --mouse-speed %MOUSE_SPEED% %*

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] Program exited with code %ERRORLEVEL%.
    pause
)
