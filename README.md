# Universal RC PC Gamepad Bridge — RC Bridge Studio (`v7.2.6`)

[![CI](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/ci.yml)
[![Release](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/release.yml/badge.svg)](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/release.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![GUI Framework](https://img.shields.io/badge/GUI-PySide6%20(Qt%206)-38BDF8?logo=qt&logoColor=white)](#technology-stack--architecture)
[![Hardware Repo](https://img.shields.io/badge/Hardware%20%26%20Firmware-Universal--RC--Transmitter--Receiver-00979D)](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)

A Windows desktop application (**RC Bridge Studio `v7.2.6`**, Ocean-Blue Edition) that reads live Arduino RC Receiver telemetry over USB Serial (`115200` baud) and maps 6 physical inputs plus unlimited programmable **Mix-Up** channels to **Keyboard (`DirectInput` scancodes)**, **Analog Mouse Movement (15-pt PCHIP Spline Curves)**, **Mouse Clicks**, and **Curved Mouse Scroll** for PC games (*Minecraft*, *Need for Speed*, shooters, simulators, and more).

> **Companion Repository (Arduino Transmitter & Receiver Hardware/Firmware):**
> Looking for the 2.4 GHz Arduino Uno/Nano + nRF24L01+ Transmitter & Receiver firmware, wiring pinouts, or pre-compiled `.hex` packages?
> Visit the synchronized hardware repository: **[Universal-RC-Transmitter-Receiver](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)**.

---

## Live Gameplay Demo (Click Image to Watch on YouTube)

[![Game Play with DIY controller | Home maid universal Transmitter and Receiver](docs/images/nfs_gameplay_demo.jpg)](https://youtu.be/wHDnRV4UjGA?si=zFA34A4zPVoEdpAl)

> **Click the photo above to watch the full wireless gameplay demo on YouTube** using the Arduino Uno R3 Transmitter, USB-connected Arduino Nano Receiver, and PC Gamepad Bridge.

---

## RC Bridge Studio `v7.2.6` Screenshots

| Flexible Channel Mapper & Multi-Lane Mix-Up Studio | Programmable Mix-Up Logic & Dual-Handle Threshold Slider |
| :---: | :---: |
| ![RC Bridge Studio v7.2.6 Mapper](docs/images/studio_v7_2_6_mapper.png) | ![RC Bridge Studio v7.2.6 Mix-Up Dialog](docs/images/studio_v7_2_6_mixup.png) |

---

## Download Pre-Built Releases (No Python Required)

Every major version from the earliest Terminal ViGEmBus prototype (`v1.0.0`) through **`RC Bridge Studio v7.2.6`** is preserved cleanly as its own Pull Request and downloadable Windows package on **[Releases](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/releases)**:

| Release | Edition / UI | Key Milestones |
| :--- | :--- | :--- |
| **`v7.2.6`** *(Latest)* | **RC Bridge Studio (Ocean Blue)** | Includes `v7.2.1`–`v7.2.6`: `0 ms` fast-path + `winmm.timeBeginPeriod(1)` + `250 Hz` polling, `ThresholdRangeSlider`, Analog Mix-Up (`Follow Stick`), curved Scroll, `CONNECT`/red `DISCONNECT` sync + `D5 x6` warnings, inline Mix-Up pencil rename (`✎`) |
| **`v7.2.0`** | **Flexible Channels & Mix-Up Studio** | Slide-up `SlidingEditorDrawer`, `+ Create Channel`, `Available Hardware (X/6)`, unlimited `MixRule` (`AND`/`OR`, Multi-Tap, N-Tap Latch `1..100`, `Exclusive` + Observation Delay, `Co-Exist`) |
| **`v7.1.0`** | **Blue Studio Refinement** | MS-Paint-style `ColorPickerDialog`, conditional Tap settings (`Delay 1000 ms`, `∞ Loop` / `N-Tap`), Curve `+ Add`/`Delete Point` controls |
| **`v7.0.0`** | **Blue Studio (PySide6)** | Ocean-Blue animated `AnimatedPillButton` UI, 15-pt PCHIP `MouseCurveDialog` with live tracer, oscilloscope Mode-2 gimbals, zero-deadzone calibration |
| **`v6.0.0`** | **Pro Studio (Carbon-Copper)** | Sidebar Studio UI, capsule pills, `build_exe.ps1` standalone PyInstaller `.exe`, `Starter`/`Racing` presets |
| **`v5.0.0`** | **PySide6 Studio Configurator** | Betaflight-style `1000–2000` multi-lane sliders, Monitor & Calibration tab, `F12` global hotkey, System Tray |
| **`v4.0.0`** | **Tkinter GUI Configurator** | 10 fixed sub-channels, 1-click `REGISTER` dialog, live gauges, `profile_default.json` |
| **`v3.0.0`** | **Game-Ready Terminal CLI** | Continuous `KeyHoldManager` for DirectX games, UAC elevation, tuned mouse speed (`10.0`) |
| **`v2.0.0`** | **Typing & Mouse Terminal CLI** | Native keyboard dynamic repeat (`KeyRepeatManager`) + Expo analog mouse (removed ViGEmBus requirement) |
| **`v1.0.0`** | **Xbox 360 Virtual Gamepad CLI** | Original ViGEmBus (`pyvjoystick`) virtual Xbox 360 controller + Keyboard fallback (`ViGEmBus_Setup.exe` included in release) |

---

## Compatible Controller & Receiver Hardware

Pairs directly with **[Universal-RC-Transmitter-Receiver](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)** (or any microcontroller sending the `[RCV]` USB serial stream):

| Mode 2 Transmitter (Arduino Uno R3 + TM1637) | USB Receiver (Arduino Nano + nRF24L01+ PA+LNA) | Live TX–RX Link (`44:49`) |
| :---: | :---: | :---: |
| ![Transmitter Hardware](docs/images/transmitter_menu_ch5e.jpg) | ![Receiver Hardware](docs/images/receiver_side.jpg) | ![TX and RX Live](docs/images/transmitter_receiver_live.jpg) |

---

## Companion Ecosystem & Architecture

```text
[ Mode 2 TX: Arduino Uno R3 ] ──(2.4 GHz nRF24L01+ Auto-Ack)──▶ [ RX: Arduino Nano ]
   (Universal-RC-Transmitter-Receiver)                              │
                                                        USB Serial @ 115200 baud
                                                   (Toggled on TX via D5 x 6 clicks)
                                                                    │
                                                                    ▼
                                                 [ RC Bridge Studio v7.2.6 (PC) ]
                                                    • Event-driven serial wakeup + 250 Hz engine
                                                    • 6 Hardware inputs + Unlimited Mix-Up Rules
                                                    • DirectInput Scancodes & Win32 Mouse/Scroll
                                                                    │
                                                                    ▼
                                                    PC Games (Minecraft / Need for Speed / FPS / Sims)
```

---

## Technology Stack & Architecture

- **GUI Framework**: **PySide6 (Qt 6)** with Midnight-Blue / Ocean-Blue QSS styling, animated buttons (`AnimatedPillButton`), slide-up drawer (`SlidingEditorDrawer`), custom `QPainter` gimbals, dual-handle `ThresholdRangeSlider`, `ColorPickerDialog`, and `MouseCurveDialog` (PCHIP spline curve editor).
- **Zero-Latency Input Engine (`app/mapper.py`, `app/input_win32.py`)**:
  - Event-driven `_packet_event` wakeup on serial arrival, `winmm.timeBeginPeriod(1)` 1 ms Windows timer, `pydirectinput.PAUSE = 0.0`, and `0 ms` fast-path when no Exclusive Mix-Ups exist.
  - `PyDirectInput` keyboard scancodes + Windows `user32.mouse_event` sub-pixel mouse movement, clicks, and curved mouse scroll.
- **Serial Telemetry (`app/serial_reader.py`)**: Parses `115200` baud `[RCV] T:... | Y:... | P:... | R:... | CH5:... | CH6:... | CH7:...` lines, detects `Failsafe` / `Muted (D5 x6)` states, and enforces atomic two-way `CONNECT` / red `DISCONNECT` sync.
- **Testing (`tests/test_core.py`)**: 17 automated unit tests covering telemetry parsing, calibration, lane packing, 15-pt curves, Mix-Up suppression, N-Tap latches, analog Mix-Ups, and serial UI state sync.

---

## Installation & Quick Start (Terminal Setup)

### Option A: Download Standalone `.exe` (Easiest)
1. Download **`RC_Bridge_Studio_v7.2.6.exe`** (or `Universal-RC-PC-Gamepad-Bridge-v7.2.6-win64.zip`) from **[Releases](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/releases)**.
2. Plug in your Arduino Nano Receiver via USB and press **D5 x 6 clicks** on the Transmitter to enable serial telemetry.
3. Double-click the `.exe` (auto-requests Administrator UAC for DirectX / full-screen games).

### Option B: Run From Python Source (Terminal Commands)
```powershell
# 1. Clone the repository
git clone https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge.git
cd Universal-RC-PC-Gamepad-Bridge

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. Run RC Bridge Studio (run terminal as Administrator for full-screen games)
python main.py
```

#### Run Unit Tests & Build Standalone `.exe`
```powershell
# Run automated unit tests (17 tests)
$env:QT_QPA_PLATFORM = "offscreen"
python -B -m unittest tests.test_core -v

# Build standalone Windows .exe using PyInstaller
pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
```

---

## Game Profiles (`presets/` vs `.gitignore`)

To keep personal COM ports (`settings.json`) and custom local game profiles (`profiles/*.json`) out of Git commits, **`settings.json`**, **`profiles/`**, **`.venv/`**, and compiled **`.exe` / `build/` / `dist/`** artifacts are excluded in [`.gitignore`](.gitignore).

- On first launch, `RC Bridge Studio` automatically generates `profiles/Default.json` and `settings.json` beside the executable/script.
- Ready-to-use reference game presets are included under [`presets/`](presets/):
  - [`presets/Default.json`](presets/Default.json) — `WASD` + Mouse Aim + `Space` Mix-Up
  - [`presets/nfs.json`](presets/nfs.json) — Need for Speed (`Up/Down/Left/Right` + `Q/X` + `Enter/Esc`)
  - [`presets/Minecraft.json`](presets/Minecraft.json) — 11 channels (Sprint, Jump, Sneak `"Jhuke Thaka"`, Analog `SW2+Pitch` Quick Inventory Scroll)
  - [`presets/Minecraft AntiGravity.json`](presets/Minecraft%20AntiGravity.json) — 14 channels (Full Mix-Up layout: Hotbar Scroll, Inventory `E`, Offhand `F`, Drop `Q`, Camera `F5`, Sneak `Shift`)

To use a preset, copy any `.json` file from `presets/` into `profiles/` (or click **`Manage ▾ → Import Profile`** inside the app).

---

## Repository Structure

```text
Universal-RC-PC-Gamepad-Bridge/
├── .github/
│   ├── release.yml
│   ├── scripts/generate_release_notes.py
│   └── workflows/
│       ├── ci.yml                     # Syntax, JSON presets & 17 unit tests on Windows CI
│       └── release.yml                # PyInstaller .exe/.zip builder + auto PR release notes
├── app/                               # Core PySide6 application package
│   ├── widgets/                       # Animated buttons, drawer, curve editor, color picker, gimbals, range bars
│   ├── app_icon.py
│   ├── input_win32.py                 # PyDirectInput + Win32 mouse/scroll + 1 ms timer
│   ├── main_window.py
│   ├── mapper.py                      # MappingEngine (0 ms fast-path, Mix-Ups, PCHIP curves)
│   ├── models.py                      # Channel models, MixRule, calibration, JSON persistence
│   └── serial_reader.py               # 115200 baud [RCV] parser & link diagnostics
├── assets/                            # Ocean-Blue app icon (.ico)
├── docs/images/                       # Studio v7.2.6 screenshots, gameplay thumbnail & new HW photos
├── presets/                           # Reference game profiles (Default, nfs, Minecraft, Minecraft AntiGravity)
├── tests/test_core.py                 # 17 unit tests
├── .gitignore                         # Ignores .venv/, profiles/, settings.json, build/, dist/, *.exe
├── CONTRIBUTING.md                    # Protected main branch & GitFlow PR -> Release workflow
├── README.md
├── build_exe.ps1                      # Local PyInstaller --onefile --windowed --uac-admin builder
├── main.py                            # Single-instance launcher
└── requirements.txt                   # Clean runtime dependencies (PySide6, pyserial, PyDirectInput)
```

---

## Credits & Attribution

- **Author & Creator:** **ARKADIP**
- **Co-developed with:** Antigravity
- See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the protected `main` branch rules and how feature PRs on `development` automatically build and publish Releases.
