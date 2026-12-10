# Version 2: Keyboard Dynamic Repeat + Analog Mouse Bridge (Terminal)

This is the second version where Xbox/ViGEmBus was removed in favor of pure native Windows Keyboard and Mouse control (no extra driver required).

## Key Improvements over Version 1:
- **Left Stick (`WASD`) Dynamic Repeat:** Holding the stick forward continuously types (`wwwwww...`), with typing speed increasing smoothly the further the stick is pushed (`KeyRepeatManager`).
- **Right Stick Analog Mouse with Expo Curve:** Converts Pitch & Roll into smooth mouse cursor movement with an exponential curve (`expo=2.4`) to tame sensitive/cheap joystick potentiometers.
- **Mouse Clicks:** `SW1 (CH5)` = Left Click, `SW2 (CH6)` = Right Click.

## Files:
- `rc_gamepad.py`: Terminal bridge script.
- `Run_Version_2.bat`: 1-click Administrator launcher.

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
