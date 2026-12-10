# Version 4: Universal RC Gamepad Configurator (Graphical Windows App)

This is the latest graphical Windows desktop application (no terminal interaction required).

## Key Improvements over Version 3:
- **Full Graphical Interface (`app_gui.py`):** Point-and-click Windows GUI with COM port dropdown, baud selector, Connect/Disconnect toggle, and live packet rate display.
- **10 Configurable Sub-Channels:** Splits the 4 self-centering joystick axes into 8 directional sub-channels (`Throttle Up/Down`, `Yaw Left/Right`, `Pitch Up/Down`, `Roll Left/Right`) plus 2 auxiliary switches (`SW1`, `SW2`).
- **One-Click `REGISTER` Feature:** Click `REGISTER` beside any channel and press any keyboard key or choose a mouse movement/click action.
- **Live Telemetry & LED Indicators:** Real-time 1000-2000 us progress bars and green LED dots for active channels.
- **Live Tuning Sliders & Saved Profile:** Adjust `Mouse Speed`, `Expo (Taper)`, and `Deadzone` live; automatically saved to `profile_default.json`.

## Files:
- `app_gui.py`: Main Windows GUI application.
- `profile_default.json`: Your saved channel mappings and tuning settings.
- `Run_Version_4_GUI.bat`: 1-click Administrator launcher.

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
