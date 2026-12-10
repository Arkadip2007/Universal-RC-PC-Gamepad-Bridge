# Version 7.2: RC Bridge Studio (`RC_Bridge_Studio_v7.2.exe`)

Major upgrade transforming the mapper into a **Flexible Channel & Programmable Mix-Up Studio**:

## Key Features in v7.2:
1. **Animated Contextual Slide-Up Bottom Drawer (`SlidingEditorDrawer`):**
   - Hidden by default so the channel list gets maximum vertical space.
   - Click a **Pill**: smoothly slides up in **Pill Edit Mode**.
   - Click a **Channel Card**: smoothly slides up in **Channel Settings Mode** (rename, reorder Up/Down, toggle, edit Mix-Up rules, or delete channel).
   - Click any **empty workspace / empty canvas / `✕` / `Esc`**: smoothly slides back down and hides.
2. **Flexible Channel Ordering, Creation & Deletion (`+ Create Channel`):**
   - Freely reorder channels up/down (`▲` / `▼`) or delete channels at any time.
   - **`Available Hardware (X / 6)`** tab shows live unassigned physical transmitter inputs (out of **4 Analog + 2 Auxiliary**) with exact type breakdown.
3. **Unlimited Programmable Mix-Up Channels (`MixRule`):**
   - Combine 1 or more physical inputs (`AND` / `OR`) using **Range/Hold**, **Multi-Tap (+Hold)**, or **Start/Stop N-Tap Latch** (`1..100` taps to activate / deactivate — Double-Tap, Triple-Tap, up to 50+ taps).
   - **Priority & Conflict Modes:**
     - **`Exclusive (Suppress Parents)` + configurable `Observation Delay (ms)`:** holds off standalone parent triggers briefly so combos like `SW1 + SW2` (`CH-7`) never misfire premature single clicks (plus trailing release skew guard!).
     - **`Co-Exist (Keep Parents Active)`:** runs Mix-Up outputs simultaneously alongside active parent keys (e.g., holding Throttle `W` while triggering Mix-Up Nitro `X`).

## Credits & Attribution

- **Author & Creator:** ARKADIP
- **Co-developed with:** Antigravity
