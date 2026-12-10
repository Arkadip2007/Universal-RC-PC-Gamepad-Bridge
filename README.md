# Version 5: RC Serial GamePad Studio (Betaflight-Style Multi-Lane Range Mapper)

This is Version 5 — a complete commercial-grade PySide6 Windows application combining the **Betaflight-style `1000–2000` overlapping range slider UI** (inspired by `FS-i6X GamePad Studio`) with our **Arduino NRF24 Receiver Serial COM Port** protocol (`[RCV] T:.. | Y:.. | P:.. | R:.. | CH5:.. | CH6:.. | CH7:..`).

## Features:
1. **7 Channels with Multi-Lane `1000–2000` Range Sliders:**
   - `CH-1`: Throttle (`T`)
   - `CH-2`: Yaw (`Y`)
   - `CH-3`: Pitch (`P`)
   - `CH-4`: Roll (`R`)
   - `CH-5`: Aux SW1 (`CH5`)
   - `CH-6`: Aux SW2 (`CH6`)
   - `CH-7`: Dual Combo (`CH7` — active when SW1 & SW2 are both ON)
   - Click **`+ ADD`** on any channel to bind multiple overlapping or side-by-side keys/mouse actions. Drag edges to resize, drag pill body to slide, double-click to rebind!

2. **Interactive Register Dialog & Inspector Bar:**
   - Bind any keyboard key/combo (`W`, `Shift+W`, `Space`, `Enter`, etc.), Mouse Movement (`Up/Down/Left/Right`), Mouse Clicks (`Left/Right/Middle`), or Mouse Scroll (`Up/Down`).
   - Fine-tune each binding in the bottom Inspector bar: **`Hold`** vs **`Tap (Pulse)`**, **`Speed`**, **`Expo`** (smooth taper curve `1.0–3.5` for cheap potentiometers), **`Proportional`**, **`Min/Max`**, **`Color`**, and **`Enabled`**.

3. **Monitor & Calibration Tab:**
   - Live Mode-2 dual stick gimbals, aux switch badges, live Arduino Serial log console, and 1-click **Analog Calibration** (`min / center / max`, `Deadzone`, `Invert`).

4. **Profile Manager & Global Hotkey:**
   - Save separate game profiles under `profiles/*.json` (`Save` / `Ctrl+S` with unsaved-changes guard).
   - Global **`F12`** hotkey to pause/resume output inside full-screen games.
   - Minimizes cleanly to System Tray or exits completely (`X`).

## How to Run:
Double-click **`Run_Version_5.bat`** (automatically elevates to Administrator and launches cleanly with no CMD window).

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
