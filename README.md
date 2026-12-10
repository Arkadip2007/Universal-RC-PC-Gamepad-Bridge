# Version 1: Xbox 360 Virtual Gamepad + Keyboard Fallback (Terminal)

This is the very first version built for bridging the RC Receiver over USB serial to Windows.

## What is inside:
- `rc_gamepad.py`: Emulates a virtual Xbox 360 controller via ViGEmBus (`pyvjoystick`), or falls back to Keyboard (`WASD` + Arrow keys) if the driver is not installed. Includes interactive COM port selection.
- `ViGEmBus_Setup.exe`: Official ViGEmBus driver installer required for genuine Xbox 360 Gamepad mode (`joy.cpl`).
- `Run_Version_1.bat`: 1-click Administrator launcher.

## How to Run:
1. (Optional, for Xbox 360 mode) Double-click `ViGEmBus_Setup.exe` and install the driver.
2. Double-click `Run_Version_1.bat` and select your Arduino COM port.

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
