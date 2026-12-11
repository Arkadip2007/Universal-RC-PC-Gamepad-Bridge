# Version 7.2.3: RC Bridge Studio (`RC_Bridge_Studio_v7.2.3.exe`)

Mix-Up Editor UI & Exclusive Parent Suppression fixes:

## New in v7.2.3:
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
