# Universal RC PC Gamepad Bridge (Python + Tkinter + PyDirectInput)

[![CI](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/ci.yml)
[![Release](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/release.yml/badge.svg)](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/actions/workflows/release.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![GUI Framework](https://img.shields.io/badge/GUI-Tkinter%20(ttk)-2b2d42)](#technology-stack--framework)
[![Hardware Repo](https://img.shields.io/badge/Hardware%20%26%20Firmware-Universal--RC--Transmitter--Receiver-00979D)](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)

A Windows desktop application that reads live 6/7-channel RC Receiver telemetry over USB Serial and translates it into customizable **Keyboard (`DirectInput` scancodes)** and **Analog Mouse** controls for PC games—such as car racing games (*Need for Speed / NFS*), shooters, simulators, or desktop control.

> **Companion Repository (Arduino Transmitter & Receiver Hardware/Firmware):**
> Looking for the 2.4 GHz Arduino Uno/Nano + nRF24L01+ Transmitter & Receiver firmware, wiring pinouts, or pre-compiled `.hex` packages?
> Visit the synchronized hardware repository: **[Universal-RC-Transmitter-Receiver](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)**.

---

## Live Gameplay Demo (Click Image to Watch on YouTube)

[![Game Play with DIY controller | Home maid universal Transmitter and Receiver](docs/images/nfs_gameplay_demo.jpg)](https://youtu.be/wHDnRV4UjGA?si=zFA34A4zPVoEdpAl)

> **Click the photo above to watch the full Need for Speed (NFS) gameplay demo on YouTube** using the Mode 2 Arduino Uno R3 Transmitter, USB-connected Arduino Nano Receiver, and `v2.0.0` PC Gamepad Bridge.

---

## Download Releases (No Python Setup Required)

Choose your preferred version directly from **[Releases](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/releases)** (built automatically via GitHub Actions):

| Version | Edition | Status | Download Assets |
| :--- | :--- | :--- | :--- |
| **`v2.0.0`** *(Recommended)* | **GUI Configurator (`app_gui.py`)** | Production Release | Standalone `Universal-RC-Gamepad-Configurator-v2.0.0-win64.exe` & Portable `.zip` |
| **`v1.0.0`** | **Terminal CLI (`rc_gamepad.py`)** | Legacy Release | Lightweight console `Universal-RC-Gamepad-CLI-v1.0.0-win64.exe` & `.zip` |

---

## Companion Ecosystem (2 Synchronized Repositories)

| Repository | Purpose | Tech Stack | Release Packages |
| :--- | :--- | :--- | :--- |
| **[Universal-RC-Transmitter-Receiver](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)** | 2.4 GHz wireless RC transmitter & receiver firmware, PWM/Aux outputs, LED menu UI, RF sync, & telemetry | Arduino C++ (`ATmega328P`), `RF24`, `TM1637`, `Servo`, `EEPROM` | Pre-compiled `.hex` (Uno/Nano) + `.zip` sketches |
| **[Universal-RC-PC-Gamepad-Bridge](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge)** *(This Repo)* | Windows bridge converting Receiver USB serial telemetry into customizable Keyboard & Mouse inputs for PC games | Python 3, **Tkinter (`ttk`)**, `PySerial`, `PyDirectInput`, Win32 `ctypes` | Standalone Windows `.exe` + Portable `.zip` |

### End-to-End Architecture

```text
[ Mode 2 TX: Arduino Uno R3 ] ──(2.4 GHz nRF24L01+ Auto-Ack)──▶ [ RX: Arduino Nano ]
   (Universal-RC-Transmitter-Receiver)                              │
                                                        USB Serial @ 115200 baud
                                                   (Toggled on TX via D5 x 6 clicks)
                                                                    │
                                                                    ▼
                                                 [ Universal-RC-PC-Gamepad-Bridge (PC) ]
                                                    • Parses 10 sub-channels + CH7
                                                    • Emulates DirectInput Keys & Win32 Mouse
                                                                    │
                                                                    ▼
                                                    PC Games (e.g., Need for Speed / Racing / FPS)
```

---

## GUI Preview (`app_gui.py`)

![Universal RC Gamepad Configurator v2](docs/images/gui_v2_configurator.png)

---

## Compatible Controller & Receiver Hardware

Designed to pair directly with **[Universal-RC-Transmitter-Receiver](https://github.com/Arkadip2007/Universal-RC-Transmitter-Receiver)** (or any microcontroller outputting the `[RCV]` USB serial format):

| Mode 2 Transmitter (Arduino Uno R3 + nRF24L01+ PA+LNA) | USB Receiver (Arduino Nano + nRF24L01+ PA+LNA) |
| :---: | :---: |
| ![Transmitter Hardware](docs/images/transmitter_labeled.jpg) | ![Receiver Hardware](docs/images/receiver_hardware.jpg) |

---

## Technology Stack & Framework

Built in **Python 3** (tested on **Python 3.12**) using:
- **GUI Framework**: `tkinter` and `tkinter.ttk` (Python standard library) with dark theme styling and Windows High-DPI awareness (`shcore.SetProcessDpiAwareness(1)`).
- **Serial Communication**: `pyserial` (`115200` baud default, background worker thread + non-blocking `queue.Queue` feeding a ~25 Hz GUI refresh ticker).
- **Keyboard Emulation**: `PyDirectInput` (`keyDown` / `keyUp` hardware scan codes for continuous hold in DirectX / full-screen PC games).
- **Mouse Emulation**: Native Windows `ctypes.windll.user32.mouse_event` with sub-pixel floating-point accumulators and exponential taper curves (`intensity ** expo * mouse_speed`).
- **Configuration Persistence**: JSON profile auto-save (`profile_default.json`, stored beside `app_gui.py` or beside the standalone `.exe`).

---

## Default Channel Mapping & Car Racing (NFS) Setup

The default saved profile ([`profile_default.json`](profile_default.json), backed up in [`profiles/nfs_racing_wasd_default.json`](profiles/nfs_racing_wasd_default.json)) splits the 6 receiver channels into **10 sub-channels**:

| Stick / Switch | Sub-Channel | Trigger Condition | Default Bound Action | Racing / NFS Usage & Remapping Tip |
| :--- | :--- | :--- | :--- | :--- |
| **Left Stick (Up)** | `throttle_up` | `T > 1500` | `Key: W` | Accelerate / Gas (or remap to `Up Arrow`) |
| **Left Stick (Down)** | `throttle_down` | `T < 1500` | `Key: S` | Brake / Reverse (or remap to `Down Arrow`) |
| **Left Stick (Left)** | `yaw_left` | `Y < 1500` | `Key: A` | Steer Left (or remap to `Left Arrow`) |
| **Left Stick (Right)** | `yaw_right` | `Y > 1500` | `Key: D` | Steer Right (or remap to `Right Arrow`) |
| **Right Stick (Up)** | `pitch_up` | `P > 1500` | `Mouse: Move Up` | Free-look / cursor (or **REGISTER** `Shift` / Nitrous) |
| **Right Stick (Down)** | `pitch_down` | `P < 1500` | `Mouse: Move Down` | Free-look / cursor (or **REGISTER** `Space` / Handbrake) |
| **Right Stick (Left)** | `roll_left` | `R < 1500` | `Mouse: Move Left` | Free-look / cursor (or **REGISTER** Gear Down / Look Left) |
| **Right Stick (Right)** | `roll_right` | `R > 1500` | `Mouse: Move Right` | Free-look / cursor (or **REGISTER** Gear Up / Look Right) |
| **Aux Switch 1** | `aux_sw1` | `CH5 == 1` | `Mouse: Left Click` | Menu click (or **REGISTER** Handbrake / Nitrous) |
| **Aux Switch 2** | `aux_sw2` | `CH6 == 1` | `Mouse: Right Click` | Menu right-click (or **REGISTER** Camera / Reset Car) |
| **Dual Switch** | `DUAL (CH7)` | `SW1 && SW2` | Status indicator in GUI | Displayed as `DUAL (CH7): ON/OFF` in live telemetry bar |

**Tuned Profile Defaults (`profile_default.json`):** `Mouse Speed: 30.0` | `Expo (Taper): 2.5` | `Deadzone: 50` µs.

---

## Serial Telemetry Protocol & Firmware Compatibility

The PC bridge reads `115200` baud USB serial telemetry lines formatted as:

```text
[RCV] T:1500 | Y:1500 | P:1500 | R:1500 | CH5:0 | CH6:0 | CH7:0
```

| Firmware Version (Hardware Repo) | Receiver USB Serial Support | How to Enable Telemetry Stream |
| :--- | :--- | :--- |
| **`v7.0.0`** *(Recommended)* | Yes (`20 ms` / ~50 Hz stream) | Muted on boot; press **D5 x 6 clicks** on Transmitter to toggle `rxSerialActive` ON |
| **`v1.0.0`** | No continuous `[RCV]` stream | Upgrade firmware to **`v7.0.0`** |

---

## Quick Start (From Source or Release)

### Option A: Download Release Package (Recommended)
1. Download `Universal-RC-Gamepad-Configurator-v2.0.0-win64.exe` (or the `.zip` bundle) from **[Releases](https://github.com/Arkadip2007/Universal-RC-PC-Gamepad-Bridge/releases)**.
2. Plug in your Arduino Nano Receiver via USB and press **D5 x 6 clicks** on the Transmitter.
3. Right-click the `.exe` -> **Run as administrator** (required so DirectX / full-screen games like *Need for Speed* accept synthetic inputs).

### Option B: Run From Python Source
```bash
pip install -r requirements.txt
```
Double-click [`run_app.bat`](run_app.bat) (auto-elevates to Administrator) or run `python app_gui.py` in an Administrator terminal.

---

## Repository Structure & Release Workflow

```text
Universal-RC-PC-Gamepad-Bridge/
├── .github/
│   ├── release.yml                    # Categorized PR rules for release notes
│   ├── scripts/generate_release_notes.py
│   └── workflows/
│       ├── ci.yml                     # Syntax, JSON validation & unit tests on PRs
│       └── release.yml                # PyInstaller Windows .exe/.zip build + auto UAT/Release notes
├── docs/images/
│   ├── nfs_gameplay_demo.jpg          # Clickable YouTube gameplay demo preview
│   ├── gui_v2_configurator.png        # GUI Configurator v2 screenshot
│   ├── transmitter_labeled.jpg        # Compatible Transmitter hardware photo
│   └── receiver_hardware.jpg          # Compatible Receiver hardware photo
├── drivers/ViGEmBus_Setup.exe         # Optional virtual Xbox 360 bus driver (not required by current KBM bridge)
├── profiles/nfs_racing_wasd_default.json
├── tests/test_bridge.py
├── CONTRIBUTING.md                    # Protected main -> PR -> UAT Pre-release -> Release guide
├── app_gui.py                         # GUI Configurator application
├── profile_default.json               # Active saved mapping profile
├── requirements.txt
└── run_app.bat                        # 1-click Admin launcher
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the protected `main` branch rules and how feature PRs on `development` automatically roll into UAT Pre-releases and Production Releases.
