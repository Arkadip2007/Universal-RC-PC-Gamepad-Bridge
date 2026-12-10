# Version 7: RC Bridge Studio (Ocean Blue Animated UI + Interactive Mouse Curve Graph + `.exe`)

This is Version 7 — a standalone Windows executable (**`RC_Bridge_Studio_v7.exe`**) crafted in a **Deep Midnight Blue & Glowing Sky-Blue** theme with web-style animated buttons, deadzone-free gimbal calibration, and an interactive **Mouse Speed Curve Graph Editor** popup.

## Key Features in Version 7:
1. **Midnight-Blue, Sky-Blue & Ice-Cyan Animated UI:**
   - Custom **`AnimatedPillButton`** with smooth `QVariantAnimation` hover glow, gradient transition, press micro-motion, and diagonal shimmer sweep across buttons.
   - Left Sidebar Navigation + Docked Arduino Serial Link card.
2. **Interactive Mouse Speed Curve Graph Popup (`MouseCurveDialog`):**
   - Select any `Mouse Move` binding and click **`∿ Curve Graph`** (or right-click the pill -> `Edit Speed Curve Graph...`).
   - Drag control points directly on the 2D graph to shape exactly how speed scales across stick travel (`0%..100%`), double-click to add extra points, right-click to remove points, toggle **Smooth Spline (PCHIP)** vs **Linear Segments**, or pick presets (`Linear`, `Precision (Soft)`, `Aggressive`, `S-Curve`, `Step Boost`).
   - Includes a **live stick tracer dot** showing real-time speed on the curve as you move your joystick!
3. **Polished Dual Mode-2 Gimbals & Deadzone-Free Calibration:**
   - Dual concentric oscilloscope-style gimbals with fading motion trails and live `%` deflection.
   - Calibration maps raw joystick bounds cleanly to `1000..1500..2000` with **zero hidden deadzone** — your `1000–2000` range slider gaps control deadzones visually.
4. **Standalone `.exe` (`RC_Bridge_Studio_v7.exe`):**
   - Double-click **`RC_Bridge_Studio_v7.exe`** directly (`--onefile --windowed --uac-admin`, custom icon, zero CMD window).

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
