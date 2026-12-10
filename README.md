# Version 7.1: RC Bridge Studio (`RC_Bridge_Studio_v7.1.exe`)

Updated refinement of Version 7 based on UX testing:

## What Changed in v7.1:
1. **Cleaner Bottom Editing Bar (No `Dup` Button):**
   - Removed the redundant **`Dup`** button from the bottom pill editor bar while keeping channel `Delete` and editor `Del`.
2. **Smart Conditional Tap Settings (`Delay 1000 ms` + `∞ Loop` / `N-Times Tap`):**
   - When a binding is set to **`Hold`** (or no pill is selected), tap timing widgets stay **completely hidden** so there is zero dead/illogical UI.
   - Switching to **`Tap`** immediately opens two dedicated controls:
     - **`Delay (ms)`** (`15..600000 ms`, **default `1000 ms` / 1 sec**): controls exact interval between taps.
     - **`Tap Count`** (`∞ Loop` or `1..9999` taps): choose continuous repeating taps while held in range (`∞ Loop`, default) OR a fixed tap count per entry (`1x`, `3x`, `1000x`, `2000x`, etc.).
3. **Unlimited Custom Color Picker Popup (`ColorPickerDialog`):**
   - Replaced the fixed 6-color dots with a live color-swatch **`Color`** button that opens an interactive **MS-Paint-style Ocean Blue Color Studio Popup** featuring a 2D Saturation/Brightness spectrum, vertical Rainbow Hue slider, RGB & Hex inputs, quick swatches grid, and live pill preview.
4. **Interactive Curve Point Controls (`+ Add Point` & `Delete Point`):**
   - `MouseCurveDialog` now includes explicit **`+ Add Point`** and **`Delete Point`** buttons (plus point counter up to 15 points and selected-point readout), alongside double-click to add, right-click to remove, or pressing the **`Delete`** key.
5. **Crisp High-Contrast SpinBox Arrows:**
   - Applied Ocean-Blue Fusion `QPalette` and crisp Sky-Blue chevrons so spinbox up/down arrows render brightly everywhere.

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
