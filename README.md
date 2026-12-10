# Version 3: Game-Ready Keyboard & Analog Mouse Bridge (Terminal)

This is the third version, upgraded specifically so controls work smoothly inside PC / DirectX games (not just Notepad).

## Key Improvements over Version 2:
- **Continuous Key-Hold (`KeyHoldManager`):** Holds keys (`W/A/S/D`) down continuously while deflected so game characters walk/drive smoothly without stuttering, while still pulsing for text editors.
- **Administrator Elevation:** Runs with Administrator rights so full-screen/DirectX games accept synthetic input.
- **Tuned Mouse Speed:** Default max mouse speed reduced from `26.0` to `10.0` (`expo=2.5`) for smooth 50Hz receiver telemetry (`SERIAL_STREAM_INTERVAL_MS = 20`).

## Files:
- `rc_gamepad.py`: Game-ready terminal bridge script.
- `Run_Version_3.bat`: 1-click Administrator launcher (edit `MOUSE_SPEED` inside to tune speed).

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
