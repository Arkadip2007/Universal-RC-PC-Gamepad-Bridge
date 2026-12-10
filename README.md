# Version 6: RC Bridge Pro (Standalone Windows `.exe` + Original Carbon-Copper Studio UI)

This is Version 6 — a standalone Windows desktop executable (**`RC_Bridge_Pro_v6.exe`**) featuring an original **Carbon-Obsidian + Copper-Orange & Electric-Violet Sidebar Studio UI** designed specifically for our Arduino NRF24 RC Receiver.

## What Makes Version 6 Distinct & Pro-Grade:
1. **Standalone Native Windows `.exe` (`RC_Bridge_Pro_v6.exe`):**
   - Double-click **`RC_Bridge_Pro_v6.exe`** directly — built with PyInstaller (`--onefile --windowed --uac-admin`), custom Copper/Violet emblem icon, single-instance protection, and **zero CMD/terminal window**.
2. **Original Sidebar Studio Layout & Carbon-Copper Theme:**
   - **Left Navigation Rail:** Switch cleanly between `Range Mapper`, `Gimbals & Calibration`, and `Settings & Key Test`.
   - **Docked Serial Link Card:** Choose `COM Port`, `Baud`, `Auto-connect`, and see live packet `Hz` rate right inside the sidebar.
   - **Color-Coded Channel Cards & Capsule Range Pills:**
     - Left Stick (`CH-1/2`) in **Copper Orange**, Right Stick (`CH-3/4`) in **Electric Violet**, Aux (`CH-5/6/7`) in **Cyber Cyan**.
     - Rounded capsule pills (`1000–2000`) with circular grip dots, warm amber center (`1500`) ruler tick, and triangular pointer needle.
   - **Direct Color Swatch Picker & Quick Presets:**
     - Click color swatch dots directly in the Inspector bar.
     - Create blank profiles, **Starter (WASD + Mouse)**, or **Racing (Arrow Keys)** presets from `Manage ▾`.
3. **Full Per-Profile JSON Storage (`profiles/`):**
   - Separate `.json` file per game under `profiles/` beside `RC_Bridge_Pro_v6.exe` + `settings.json`.
   - Global `F12` pause/resume hotkey works inside full-screen DirectX games.

## How to Run:
Double-click **`RC_Bridge_Pro_v6.exe`**!

## Rebuilding the `.exe` (Developers):
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
```

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
