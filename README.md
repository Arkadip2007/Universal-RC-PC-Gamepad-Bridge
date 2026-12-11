# Version 7.2.6: RC Bridge Studio (`RC_Bridge_Studio_v7.2.6.exe`)

Mix-Up Inline Pencil Rename (`✎`) & Analog Mix-Up Dialog Layout Polish:

## New in v7.2.6:
1. **Inline Mix-Up Channel Rename (`✎`) inside `Edit Mix-Up Rules`:**
   - Added a **`✎`** pencil edit button right next to the dialog title header (`Programmable Rules & Priority — MIX-X (Name)`).
   - Click `✎` to edit the Mix-Up name directly in place (press `Enter`, click `✓`, or click **`Apply Mix-Up Rules`**), immediately syncing the Channel Card and bottom Drawer.
2. **Analog Mix-Up Mode Row Polish:**
   - Adjusted dropdown & hint labels (`Digital (Switch 1000 / 2000)`, `Analog (Follow Stick 1000–2000)`, `Idle 1500 · Active follows Stick`) and expanded minimum dialog width to prevent label truncation.

## Carried Forward from v7.2.5:
1. **Fixed `CONNECT` / Red `DISCONNECT` Button Desync Bug ([main_window.py](app/main_window.py), [serial_reader.py](app/serial_reader.py)):**
   - Fixed a startup/polling race condition where the button stayed blue **`CONNECT`** (and COM dropdowns stayed unlocked) even after the Receiver was connected as **`Live`** or **`Muted`**.
   - `_connect_serial()` now pushes an instant connected snapshot to the engine loop, and `_on_tick()` enforces strict two-way state sync (`port_open == True` always guarantees red **`DISCONNECT`**).
2. **Clearer Red `DISCONNECT` Styling & TX `D5 x6` Prompt ([animated_button.py](app/widgets/animated_button.py)):**
   - Enhanced the red `danger` button palette so **`DISCONNECT`** stands out clearly in crimson red.
   - Added live warning banners both in the serial sidebar and in the top workspace ribbon (`tx_alert_badge`):
     - **Suddenly lost TX link (`Failsafe`):** vivid crimson **`⚠ TX CONNECTION LOST · Signal Cut (Failsafe)`** (and instant `release_all()` failsafe).
     - **Connected while TX Off / Serial Muted:** amber **`⚠ TX Off or Serial Muted · Press TX D5 x6`**.

## Carried Forward from v7.2.4:
1. **Digital Mix-Up vs Analog Mix-Up (`Follow Stick 1000–2000`):**
   - Switch between **`Digital Mix-Up (Switch 1000 / 2000)`** and **`Analog Mix-Up (Follow Stick 1000–2000)`** inside Create Channel & Edit Mix-Up Rules.
   - Example (`SW2 + Pitch = Smooth Scroll`): when `SW2` (`CH-6`) is inactive, the Analog Mix-Up stays at neutral `1500` while `CH-3 Pitch` aims normally (`0 ms` lag); holding `SW2` mirrors `CH-3`'s full `1000–2000` stick travel into the Mix-Up channel while optionally blocking `CH-3` / `CH-6` under **`Exclusive -> Block Selected Parents`**.
2. **Continuous Speed & Curve Graph for `Mouse Scroll Up / Down`:**
   - **`Mouse Scroll Up`** and **`Mouse Scroll Down`** now share the exact **`Max [..] sc`** speed spinbox, **`Curve`** proportional toggle, and interactive **`∿ Curve Graph`** (`15`-point PCHIP spline editor) — working on both **Analog Sticks / Analog Mix-Ups** and **Digital Switches (`SW1`/`SW2`)**.

## Carried Forward from v7.2.3:
1. **Interactive Dual-Handle `ThresholdRangeSlider` inside Mix-Up Conditions:**
   - Added a glowing Ocean-Blue dual-handle slider (`1000–2000` with `1500` center marker) directly beside **`Active Threshold: Min / Max`**.
   - Drag either Min/Max handle or slide the highlighted middle range band smoothly; live-synced with `Min`/`Max` spinboxes.
2. **Fixed `Exclusive` Parent Suppression Persistence Bug & Clarified UI:**
   - Fixed the bug where `MixRuleEditorWidget` cleared later condition checkboxes (`CH-5`, `CH-6`, etc.) during initialization when loading multi-condition Mix-Up rules.
   - Renamed section cleanly to **`Block Selected Parents:`** (Checked = Mute parent key while Mix-Up triggers; Unchecked = Keep parent active) with live blocking summary (`Blocking: ... | Active: ...`).

## Carried Forward from v7.2.2:
1. **Zero-Latency Direct Input Pipeline (0 ms Mix-Up Fast-Path & Instant USB Wakeup):**
   - **Pure `0 ms` Fast-Path:** When a profile has no active Mix-Up rules (or uses `Co-Exist` Mix-Ups only), condition evaluation and Mix-Up observation buffers are bypassed completely; unused serial `CH7` from firmware is also ignored by Range Mapper.
   - **Event-Driven Serial Wakeup (`_packet_event`):** The engine worker wakes within sub-millisecond latency the instant a parsed `[RCV]` packet arrives instead of waiting for periodic polling ticks.
   - **Windows 1 ms High-Resolution Timer & Direct Key Injection:** Uses `winmm.timeBeginPeriod(1)` and `pydirectinput.PAUSE = 0.0` (`_pause=False`) to eliminate Windows `15.6 ms` wait jitter, plus **`250 Hz`** polling option in Settings.
2. **Channel Card Visual Refinements:**
   - **Rounded-Square `▲` / `▼` Reorder Buttons (`21x18`, `radius=6`):** Proportional crisp rounded squares instead of flat bars.
   - **Subtle Top-Right Corner `✕` Delete Button (`16x16`):** Tucked cleanly into the card's true top-right corner, faint by default and glowing crimson on hover.

## Carried Forward from v7.2.x:
- **Animated Contextual Slide-Up Bottom Drawer (`SlidingEditorDrawer`)** for Pill Edit & Channel Settings.
- **Flexible Channel Ordering, Creation & Deletion (`+ Create Channel`)** with **`Available Hardware (X / 6)`** tracker.
- **Unlimited Programmable Mix-Up Channels (`MixRule`)** with `AND`/`OR`, **Multi-Tap (+Hold)**, **Start/Stop N-Tap Latch (`1..100`)**, **`Exclusive + Observation Delay (ms)`**, and **`Co-Exist`**.

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
