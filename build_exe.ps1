$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# Generate custom Ocean-Blue & Sky-Blue emblem icon
.\.venv\Scripts\python.exe -c "
import os; os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from PySide6.QtWidgets import QApplication
from app.app_icon import ensure_ico_file
app = QApplication([])
ensure_ico_file(Path('assets/rc_bridge_v7_2_5.ico'))
print('Generated assets/rc_bridge_v7_2_5.ico')
"
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed with exit code $LASTEXITCODE" }

# Build standalone single-file Windows EXE with UAC Admin manifest and zero CMD window
.\.venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --uac-admin `
    --name "RC_Bridge_Studio_v7.2.5" `
    --icon "assets/rc_bridge_v7_2_5.ico" `
    --distpath "." `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebChannel `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.QtPdfWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtOpenGL `
    --exclude-module PySide6.QtSvg `
    main.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

if (Test-Path ".\dist") {
    Remove-Item ".\dist" -Recurse -Force -ErrorAction SilentlyContinue
}
if (Test-Path ".\build") {
    Remove-Item ".\build" -Recurse -Force -ErrorAction SilentlyContinue
}
if (Test-Path ".\RC_Bridge_Studio_v7.2.5.spec") {
    Remove-Item ".\RC_Bridge_Studio_v7.2.5.spec" -Force -ErrorAction SilentlyContinue
}
Write-Host "Build Complete: RC_Bridge_Studio_v7.2.5.exe"
