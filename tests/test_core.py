"""Automated unit tests for RC Bridge Studio v7.2 (Flexible Channels, Mix-Ups, N-Tap Latches, Observation Delay)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.mapper import (
    CURVE_PRESETS,
    MappingEngine,
    compute_mouse_intensity,
    evaluate_curve,
    pack_binding_lanes,
)
from app.models import (
    AppSettings,
    ChannelCalibration,
    ChannelConfig,
    MixCondition,
    MixRule,
    Profile,
    RangeBinding,
    build_default_profile,
    build_racing_preset,
    load_settings,
    save_settings,
)
from app.serial_reader import CalibrationSession, parse_telemetry_line


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class TestVersion72Core(unittest.TestCase):
    def test_parse_telemetry_line(self) -> None:
        line = "[RCV] T:1250 | Y:1500 | P:1750 | R:1490 | CH5:1 | CH6:0 | CH7:1"
        parsed = parse_telemetry_line(line)
        self.assertEqual(parsed, (1250, 1500, 1750, 1490, 1, 0, 1))
        self.assertIsNone(parse_telemetry_line("[RCV] TELEMETRY STREAM ENABLED"))

    def test_calibration_mapping_without_deadzone(self) -> None:
        cal = ChannelCalibration(raw_min=1050, raw_center=1510, raw_max=1950, invert=False)
        self.assertEqual(cal.map_to_rc(1510, "stick_center"), 1500)
        self.assertGreater(cal.map_to_rc(1525, "stick_center"), 1500)
        self.assertEqual(cal.map_to_rc(1050, "stick_center"), 1000)
        self.assertEqual(cal.map_to_rc(1950, "stick_center"), 2000)

    def test_calibration_session_bounds(self) -> None:
        sess = CalibrationSession()
        sess.start([1510, 1495, 1500, 1505])
        sess.update([1040, 1020, 1030, 1015])
        sess.update([1960, 1980, 1970, 1985])
        out = sess.finish({})
        self.assertEqual(out[1].raw_min, 1040)
        self.assertEqual(out[1].raw_max, 1960)

    def test_pack_binding_lanes_overlap(self) -> None:
        b1 = RangeBinding("W", 1580, 2000)
        b2 = RangeBinding("S", 1000, 1420)
        b3 = RangeBinding("Shift", 1850, 2000)
        placed, lanes = pack_binding_lanes([b1, b2, b3])
        self.assertEqual(lanes, 2)
        lane_map = {b.key: lane for lane, b in placed}
        self.assertEqual(lane_map["S"], lane_map["W"])
        self.assertNotEqual(lane_map["Shift"], lane_map["W"])

    def test_custom_curve_evaluation_monotonic_and_15_points(self) -> None:
        step = CURVE_PRESETS["Step Boost"]
        prev = -1.0
        for i in range(101):
            y = evaluate_curve(step, i / 100.0, smooth=True)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(y, 1.0)
            self.assertGreaterEqual(y, prev - 1e-6)
            prev = y

        pts_15 = [[i / 14.0, (i / 14.0) ** 1.5] for i in range(15)]
        self.assertAlmostEqual(evaluate_curve(pts_15, 1.0, smooth=True), 1.0, places=3)

        b = RangeBinding(
            "Mouse Move Right",
            1500,
            2000,
            mouse_proportional=True,
            mouse_curve=[[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]],
            mouse_curve_smooth=False,
        )
        self.assertAlmostEqual(compute_mouse_intensity(1750, b), 0.2, places=3)

    def test_available_hardware_and_flexible_reorder(self) -> None:
        p = build_default_profile("Flex")
        # Default uses all 6 physical channels + CH-7 mixup -> Available = 0
        self.assertEqual(p.available_counts(), (0, 0, 0))

        # Delete 1 Analog (CH-2) and 1 Aux (CH-6) -> Available = 2 (1 Analog, 1 Aux)
        p.delete_channel(2)
        p.delete_channel(6)
        self.assertEqual(p.available_counts(), (2, 1, 1))

        # Delete 2 more Analog -> Available = 4 (3 Analog, 1 Aux)
        p.delete_channel(3)
        p.delete_channel(4)
        self.assertEqual(p.available_counts(), (4, 3, 1))

        # Add CH-2 back & reorder cleanly
        ch2 = p.add_hardware_channel(2, "Custom Yaw")
        self.assertEqual(ch2.hardware_channel, 2)
        self.assertEqual(p.available_counts(), (3, 2, 1))

        orig_last = p.channel_order[-1]
        self.assertTrue(p.move_channel(orig_last, -1))
        self.assertEqual(p.channel_order[-2], orig_last)

    def test_exclusive_mixup_observation_window_stops_misfire(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        p = build_default_profile("ObsTest")
        # CH-5 (SW1) = Left Click Hold, CH-6 (SW2) = Right Click Hold, CH-7 MixUp = Exclusive 55ms -> Space Hold
        p.channels[7].bindings = [RangeBinding("Space", 1800, 2000, "hold")]
        settings = AppSettings(active_profile="ObsTest", profiles={"ObsTest": p}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        ch = {1: 1500, 2: 1500, 3: 1500, 4: 1500, 5: 1000, 6: 1000}
        engine.process_frame(ch, settings, True, True)

        # User hits SW1 at t=0.02s, SW2 arrives 30ms later at t=0.05s (< 55ms observation window!)
        clk.advance(0.02)
        ch[5] = 2000
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [], "SW1 must wait inside 55ms observation window!")

        clk.advance(0.03)
        ch[6] = 2000
        engine.process_frame(ch, settings, True, True)
        # Only Space presses; Mouse Left/Right NEVER misfired!
        self.assertEqual(events, [(("Space",), True)])

        # Trailing release skew: SW2 releases 20ms before SW1 -> ZERO ghost Mouse Left Click!
        events.clear()
        clk.advance(0.10)
        ch[6] = 1000
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("Space",), False)])

        events.clear()
        clk.advance(0.02)
        ch[5] = 1000
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [], "Trailing switch release skew must not fire ghost parent click!")

        # Single SW1 press held longer than 55ms -> fires Mouse Left Click normally!
        events.clear()
        clk.advance(0.05)
        ch[5] = 2000
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [])
        clk.advance(0.065)
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("Mouse Left Click",), True)])

    def test_coexist_mixup_nfs_w_plus_x_nitro(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        p = build_default_profile("NFS")
        # Add Co-Exist Mix-Up: Throttle 1800..2000 AND SW1 ON -> X (Nitro) without suppressing W!
        nitro_rule = MixRule(
            logic="AND",
            conditions=[
                MixCondition(source_hw=1, trigger="range", min_val=1800, max_val=2000),
                MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
            ],
            conflict_mode="coexist",
            observation_ms=0,
        )
        p.add_mixup_channel("NFS Nitro", nitro_rule, RangeBinding("X", 1800, 2000, "hold"))
        settings = AppSettings(active_profile="NFS", profiles={"NFS": p}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        ch = {1: 1500, 2: 1500, 3: 1500, 4: 1500, 5: 1000, 6: 1000}
        engine.process_frame(ch, settings, True, True)

        # Full throttle + SW1 -> BOTH W (CH-1) and X (MixUp) stay active simultaneously!
        clk.advance(0.02)
        ch[1] = 1900
        ch[5] = 2000
        engine.process_frame(ch, settings, True, True)
        # Wait past CH-7 55ms observation so SW1 also runs cleanly if needed, verify W & X are pressed right away!
        pressed_tokens = {tok for toks, press in events if press for tok in toks}
        self.assertIn("W", pressed_tokens)
        self.assertIn("X", pressed_tokens)
        self.assertNotIn(("W",), [toks for toks, press in events if not press])

    def test_programmable_ntap_latch_and_50_tap(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        p = Profile(name="Latch").ensure_normalized()
        # Start on Triple-Tap (3x), Stop on Double-Tap (2x)
        latch_rule = MixRule(
            logic="AND",
            conditions=[
                MixCondition(
                    source_hw=5,
                    trigger="latch_tap",
                    min_val=1800,
                    max_val=2000,
                    start_taps=3,
                    stop_taps=2,
                    tap_gap_ms=500,
                )
            ],
            conflict_mode="coexist",
        )
        p.add_mixup_channel("TripleStart_DoubleStop", latch_rule, RangeBinding("K", 1800, 2000, "hold"))

        # 50-tap start / 50-tap stop clamping & counting test
        big_rule = MixRule(
            logic="AND",
            conditions=[
                MixCondition(
                    source_hw=6,
                    trigger="latch_tap",
                    min_val=1800,
                    max_val=2000,
                    start_taps=50,
                    stop_taps=50,
                    tap_gap_ms=400,
                )
            ],
            conflict_mode="coexist",
        )
        ch_50 = p.add_mixup_channel("50TapMacro", big_rule, RangeBinding("L", 1800, 2000, "hold"))

        settings = AppSettings(active_profile="Latch", profiles={"Latch": p}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        ch = {1: 1500, 2: 1500, 3: 1500, 4: 1500, 5: 1000, 6: 1000}
        engine.process_frame(ch, settings, True, True)

        # Tap SW1 3 times -> latches K ON even after switch release!
        for _ in range(3):
            clk.advance(0.1)
            ch[5] = 2000
            engine.process_frame(ch, settings, True, True)
            clk.advance(0.1)
            ch[5] = 1000
            engine.process_frame(ch, settings, True, True)

        self.assertIn((("K",), True), events)
        self.assertNotIn((("K",), False), events)

        # Wait idle 1s -> K stays latched!
        clk.advance(1.0)
        engine.process_frame(ch, settings, True, True)
        self.assertNotIn((("K",), False), events)

        # Tap SW1 2 times -> turns K OFF!
        for _ in range(2):
            clk.advance(0.1)
            ch[5] = 2000
            engine.process_frame(ch, settings, True, True)
            clk.advance(0.1)
            ch[5] = 1000
            engine.process_frame(ch, settings, True, True)
        self.assertIn((("K",), False), events)

        # Verify 50-tap trigger on CH6 toggles L ON after exactly 50 quick taps!
        events.clear()
        for i in range(50):
            clk.advance(0.1)
            ch[6] = 2000
            engine.process_frame(ch, settings, True, True)
            if i < 49:
                self.assertEqual(engine.computed_channels[ch_50.channel_id], 1000)
            clk.advance(0.1)
            ch[6] = 1000
            engine.process_frame(ch, settings, True, True)
        self.assertIn((("L",), True), events)

    def test_profile_order_mixup_and_legacy_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = load_settings(root)
            prof = s.get_active_profile()
            prof.move_channel(7, -2)
            rule = MixRule(
                logic="OR",
                conditions=[MixCondition(source_hw=1, trigger="range", min_val=1700, max_val=2000)],
                conflict_mode="coexist",
                observation_ms=0,
            )
            mix = prof.add_mixup_channel("BoostTest", rule, RangeBinding("B", 1800, 2000, "tap", tap_delay_ms=1500, tap_count=3))
            save_settings(s, root)

            reloaded = load_settings(root)
            r_prof = reloaded.get_active_profile()
            self.assertEqual(r_prof.channel_order, prof.channel_order)
            self.assertIn(mix.channel_id, r_prof.channels)
            self.assertEqual(r_prof.channels[mix.channel_id].mix_rule.logic, "OR")
            self.assertEqual(r_prof.channels[mix.channel_id].bindings[0].tap_count, 3)

        # Test racing preset builds cleanly
        rp = build_racing_preset("NFS")
        self.assertEqual(len(rp.ordered_channels()), 7)

    def test_zero_latency_direct_fast_path_and_serial_ch7_ignored(self) -> None:
        """Profiles with zero Mix-Ups (like NFS) execute with 0 ms observation delay and ignore serial CH7."""
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        p = Profile(name="NFSDirect")
        for cid in (1, 3, 4):
            p.add_hardware_channel(cid)
        p.channels[1].bindings = [
            RangeBinding("Up", 1580, 2000, "hold"),
            RangeBinding("Down", 1000, 1420, "hold"),
        ]
        p.channels[3].bindings = [
            RangeBinding("X", 1580, 2000, "hold"),
            RangeBinding("Q", 1000, 1420, "hold"),
        ]
        p.channels[4].bindings = [
            RangeBinding("Right", 1580, 2000, "hold"),
            RangeBinding("Left", 1000, 1420, "hold"),
        ]
        settings = AppSettings(active_profile="NFSDirect", profiles={"NFSDirect": p}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        # Even if firmware serial packet reports CH7=2000 alongside analog inputs,
        # MappingEngine fires CH-1/CH-4 immediately on frame 1 with empty Mix-Up trackers and ignores serial CH7.
        ch = {1: 1850, 2: 1500, 3: 1500, 4: 1850, 5: 2000, 6: 2000, 7: 2000}
        active = engine.process_frame(ch, settings, True, True)
        self.assertEqual(engine._cond_states, {})
        self.assertEqual(engine._hw_obs_start, {})
        self.assertEqual(engine._hw_release_guard_until, {})
        self.assertEqual(engine.suppressed_hardware_ids, set())
        pressed = {tok for toks, press in events if press for tok in toks}
        self.assertEqual(pressed, {"Up", "Right"})
        self.assertEqual(len(active), 2)

        # Next frame returns to neutral -> immediate release
        events.clear()
        ch[1] = 1500
        ch[4] = 1500
        engine.process_frame(ch, settings, True, True)
        released = {tok for toks, press in events if not press for tok in toks}
        self.assertEqual(released, {"Up", "Right"})

    def test_serial_packet_event_wakeup(self) -> None:
        from app.serial_reader import SerialReceiverReader

        reader = SerialReceiverReader()
        reader.clear_packet_signal()
        self.assertFalse(reader.wait_for_packet(0.005))
        reader.wake()
        self.assertTrue(reader.wait_for_packet(0.05))
        reader.clear_packet_signal()
        self.assertFalse(reader.wait_for_packet(0.005))

    def test_mix_rule_editor_suppression_persistence_and_threshold_slider(self) -> None:
        """Verify selective Exclusive parent checkboxes (e.g. CH-5 only, or both CH-1 & CH-5) persist cleanly on reopen."""
        import os
        from PySide6.QtWidgets import QApplication
        from app.widgets.channel_builder import MixRuleEditorWidget

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])

        # Case 1: Both CH-1 & CH-5 suppressed cleanly persist on reopen
        r_both = MixRule(
            logic="AND",
            conditions=[
                MixCondition(source_hw=1, trigger="range", min_val=1800, max_val=2000),
                MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
            ],
            conflict_mode="exclusive",
            suppress_hw_ids=[1, 5],
            observation_ms=20,
        )
        ed1 = MixRuleEditorWidget(r_both)
        self.assertTrue(ed1._supp_checks[1].isChecked())
        self.assertTrue(ed1._supp_checks[5].isChecked())
        self.assertIn("Blocking: CH-1, CH-5", ed1.supp_hint_lbl.text())

        # Uncheck CH-1 leaving ONLY CH-5 checked -> rebuild -> reopen -> MUST persist ONLY CH-5!
        ed1._supp_checks[1].setChecked(False)
        saved_ch5_only = ed1.build_rule()
        self.assertEqual(saved_ch5_only.conflict_mode, "exclusive")
        self.assertEqual(saved_ch5_only.suppress_hw_ids, [5])

        ed2 = MixRuleEditorWidget(saved_ch5_only)
        ed2.show()
        self.assertFalse(ed2._supp_checks[1].isChecked())
        self.assertTrue(ed2._supp_checks[5].isChecked())
        self.assertTrue(ed2._supp_checks[1].isVisibleTo(ed2))
        self.assertTrue(ed2._supp_checks[5].isVisibleTo(ed2))
        self.assertIn("Blocking: CH-5", ed2.supp_hint_lbl.text())
        self.assertIn("Active: CH-1", ed2.supp_hint_lbl.text())

        # Case 2: Unchecking ALL parents switches cleanly to Co-Exist
        ed2._supp_checks[5].setChecked(False)
        saved_none = ed2.build_rule()
        self.assertEqual(saved_none.conflict_mode, "coexist")

        # Case 3: Slider <-> spinbox bidirectional sync on row 0
        row0 = ed2._rows[0]
        row0.range_slider.set_range(1620, 1940)
        row0.range_slider.rangeChanged.emit(1620, 1940)
        self.assertEqual(row0.min_spin.value(), 1620)
        self.assertEqual(row0.max_spin.value(), 1940)
        row0.min_spin.setValue(1550)
        self.assertEqual(row0.range_slider.values(), (1550, 1940))
        ed2.close()
        app.processEvents()

    def test_analog_mixup_follow_stick_and_continuous_curved_scroll(self) -> None:
        """Verify SW2 + Pitch Analog Mix-Up mirrors CH-3, suppresses CH-3/CH-6, and scrolls via speed/curve."""
        events: list[tuple[tuple[str, ...], bool]] = []
        moves: list[tuple[int, int]] = []
        scrolls: list[int] = []
        clk = FakeClock()

        p = build_default_profile("COD_IGI")
        # Hardware CH-3 = Mouse Move Up / Down; CH-6 (SW2) = R (Reload)
        p.channels[6].bindings = [RangeBinding("R", 1800, 2000, "hold")]
        # Analog Mix-Up: when SW2 (CH-6) ON, mirror CH-3 (Pitch) exclusively suppressing CH-3 & CH-6
        scroll_rule = MixRule(
            logic="AND",
            conditions=[MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000)],
            conflict_mode="exclusive",
            suppress_hw_ids=[3, 6],
            observation_ms=0,
            analog_source_hw=3,
        )
        amix = p.add_mixup_channel("Zoom/Weapon Scroll", scroll_rule)
        amix.bindings = [
            RangeBinding(
                "Mouse Scroll Up",
                1580,
                2000,
                "hold",
                mouse_speed=20,
                mouse_proportional=True,
                mouse_curve=[[0.0, 0.0], [1.0, 1.0]],
                mouse_curve_smooth=False,
            ),
            RangeBinding(
                "Mouse Scroll Down",
                1000,
                1420,
                "hold",
                mouse_speed=20,
                mouse_proportional=True,
                mouse_curve=[[0.0, 0.0], [1.0, 1.0]],
                mouse_curve_smooth=False,
            ),
        ]
        p.ensure_normalized()
        self.assertEqual(amix.kind, "stick_center")

        settings = AppSettings(active_profile="COD_IGI", profiles={"COD_IGI": p}).ensure_defaults()
        engine = MappingEngine(
            sender=lambda toks, pr: events.append((tuple(toks), pr)),
            mouse_mover=lambda dx, dy: moves.append((dx, dy)),
            clock=clk,
            scroll_sender=lambda n: scrolls.append(n),
        )

        # Idle frame (primed)
        ch = {1: 1500, 2: 1500, 3: 1500, 4: 1500, 5: 1000, 6: 1000}
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(engine.computed_channels[amix.channel_id], 1500)

        # SW2 OFF, Pitch tilted UP -> Mouse Move Up fires, ZERO scroll, ZERO lag!
        clk.advance(0.02)
        ch[3] = 1900
        engine.process_frame(ch, settings, True, True)
        self.assertTrue(any(dy < 0 for _dx, dy in moves))
        self.assertEqual(scrolls, [])
        self.assertEqual(engine.computed_channels[amix.channel_id], 1500)

        # Now hold SW2 (CH-6=2000) + Pitch full UP (CH-3=2000):
        # -> CH-3 & CH-6 are suppressed (no Mouse Move, no 'R'), and continuous Scroll Up fires!
        moves.clear()
        events.clear()
        clk.advance(0.02)
        ch[6] = 2000
        ch[3] = 2000
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(engine.computed_channels[amix.channel_id], 2000)
        self.assertIn(3, engine.suppressed_hardware_ids)
        self.assertIn(6, engine.suppressed_hardware_ids)
        self.assertEqual(moves, [])
        self.assertEqual(events, [])
        self.assertGreater(sum(scrolls), 0)

        # Hold longer -> rate-controlled continuous scroll notches keep arriving; full speed > slow tilt
        scrolls.clear()
        for _ in range(10):
            clk.advance(0.02)
            engine.process_frame(ch, settings, True, True)
        fast_count = sum(scrolls)
        self.assertGreaterEqual(fast_count, 4)

        # Now reverse Pitch DOWN (CH-3=1200) -> Scroll Down negative notches fire!
        scrolls.clear()
        clk.advance(0.02)
        ch[3] = 1200
        engine.process_frame(ch, settings, True, True)
        for _ in range(10):
            clk.advance(0.02)
            engine.process_frame(ch, settings, True, True)
        self.assertLess(sum(scrolls), 0)

    def test_analog_mixup_editor_roundtrip_and_suppression(self) -> None:
        """Verify MixRuleEditorWidget saves & reopens Analog Mix-Up with Follow Stick as suppressible parent."""
        import os
        from PySide6.QtWidgets import QApplication
        from app.widgets.channel_builder import MixRuleEditorWidget

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])

        r = MixRule(
            logic="AND",
            conditions=[MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000)],
            conflict_mode="exclusive",
            suppress_hw_ids=[3, 6],
            observation_ms=0,
            analog_source_hw=3,
        )
        ed = MixRuleEditorWidget(r)
        ed.show()
        self.assertEqual(ed.mix_type_combo.currentData(), "analog")
        self.assertEqual(ed.analog_src_combo.currentData(), 3)
        self.assertTrue(ed._supp_checks[3].isVisibleTo(ed))
        self.assertTrue(ed._supp_checks[6].isVisibleTo(ed))
        self.assertTrue(ed._supp_checks[3].isChecked())
        self.assertTrue(ed._supp_checks[6].isChecked())

        # Uncheck CH-6 so only CH-3 (Mouse Aim) is muted during scroll
        ed._supp_checks[6].setChecked(False)
        rebuilt = ed.build_rule()
        self.assertEqual(rebuilt.analog_source_hw, 3)
        self.assertEqual(rebuilt.suppress_hw_ids, [3])

        ed2 = MixRuleEditorWidget(rebuilt)
        self.assertTrue(ed2._supp_checks[3].isChecked())
        self.assertFalse(ed2._supp_checks[6].isChecked())
        ed.close()
        ed2.close()
        app.processEvents()

    def test_serial_connect_disconnect_button_two_way_sync(self) -> None:
        """Ensure Connect/Disconnect button always switches to red DISCONNECT whenever port_open is True."""
        import os
        from pathlib import Path
        from PySide6.QtWidgets import QApplication
        from app.main_window import MainWindow
        from app.models import default_settings_path
        from app.serial_reader import ReceiverSnapshot

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])

        settings_file = default_settings_path()
        orig_bytes = settings_file.read_bytes() if settings_file.exists() else None
        win = MainWindow()
        try:
            # Stop live background loop so we deterministically drive snapshots & _on_tick()
            win._poll_timer.stop()
            win._worker_stop.set()
            win.reader.wake()
            win._worker_thread.join(timeout=1.0)

            # Simulate stale False -> then True (Live) arriving in _on_tick() (the exact race bug!)
            win._sync_serial_ui_state(False)
            self.assertEqual(win.connect_btn.text(), "CONNECT")
            self.assertEqual(win.connect_btn._variant, "primary")

            win._latest_snap = ReceiverSnapshot(
                port_open=True,
                receiving_packets=True,
                port_name="COM5",
                baud_rate=115200,
                packet_hz=48.0,
            )
            win._on_tick()
            self.assertEqual(win.connect_btn.text(), "DISCONNECT")
            self.assertEqual(win.connect_btn._variant, "danger")
            self.assertFalse(win.port_combo.isEnabled())
            self.assertIn("Live (COM5)", win.conn_badge.text())
            self.assertFalse(win.tx_alert_badge.isVisibleTo(win))

            # Muted / TX Off state while port still open -> keeps red DISCONNECT and shows TX Off/Muted warning + D5 x6!
            win._latest_snap = ReceiverSnapshot(
                port_open=True,
                receiving_packets=False,
                port_name="COM5",
                baud_rate=115200,
                telemetry_muted=True,
            )
            win._on_tick()
            self.assertEqual(win.connect_btn.text(), "DISCONNECT")
            self.assertEqual(win.connect_btn._variant, "danger")
            self.assertIn("D5 x6", win.conn_badge.text())
            self.assertIn("D5 x6", win.tx_alert_badge.text())

            # TX Signal Lost / Failsafe -> keeps red DISCONNECT and shows prominent TX SIGNAL LOST alert!
            win._latest_snap = ReceiverSnapshot(
                port_open=True,
                receiving_packets=False,
                port_name="COM5",
                baud_rate=115200,
                in_failsafe=True,
            )
            win._on_tick()
            self.assertEqual(win.connect_btn.text(), "DISCONNECT")
            self.assertIn("SIGNAL LOST", win.conn_badge.text())
            self.assertIn("TX CONNECTION LOST", win.tx_alert_badge.text())

            # Port closes -> MUST revert to blue CONNECT and unlock dropdown!
            win._latest_snap = ReceiverSnapshot(port_open=False)
            win._on_tick()
            self.assertEqual(win.connect_btn.text(), "CONNECT")
            self.assertEqual(win.connect_btn._variant, "primary")
            self.assertTrue(win.port_combo.isEnabled())
            self.assertIn("Disconnected", win.conn_badge.text())
        finally:
            win._dirty = False
            win._perform_full_shutdown()
            win.close()
            if orig_bytes is not None:
                settings_file.write_bytes(orig_bytes)
            app.processEvents()

    def test_edit_mixup_dialog_inline_pencil_rename(self) -> None:
        """Verify clicking the pencil button inside EditMixRuleDialog renames the Mix-Up channel cleanly."""
        import os
        from PySide6.QtWidgets import QApplication
        from app.widgets.channel_builder import EditMixRuleDialog

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])

        ch = ChannelConfig(
            channel_id=13,
            name="Mix-Up #13",
            kind="stick_center",
            source_kind="mixup",
            mix_rule=MixRule(
                logic="AND",
                conditions=[MixCondition(source_hw=5, trigger="multi_tap", min_val=1800, max_val=2000, start_taps=2)],
                conflict_mode="exclusive",
                suppress_hw_ids=[2, 5],
                observation_ms=10,
                analog_source_hw=2,
            ),
        ).normalized()

        dlg = EditMixRuleDialog(ch)
        dlg.show()
        self.assertIn("Mix-Up #13", dlg.hdr_lbl.text())
        self.assertEqual(dlg.rename_btn.text(), "✎")
        self.assertFalse(dlg.name_edit.isVisibleTo(dlg))

        # Click pencil -> opens inline editor -> type new name -> Save applies directly!
        dlg.rename_btn.click()
        app.processEvents()
        self.assertTrue(dlg.name_edit.isVisibleTo(dlg))
        self.assertEqual(dlg.rename_btn.text(), "✓")
        dlg.name_edit.setText("Yaw Dual Scroll")
        dlg.rename_btn.click()
        app.processEvents()
        self.assertFalse(dlg.name_edit.isVisibleTo(dlg))
        self.assertIn("Yaw Dual Scroll", dlg.hdr_lbl.text())

        # Also verify editing without pressing ✓ first saves cleanly on Apply
        dlg.rename_btn.click()
        dlg.name_edit.setText("COD Sniper Yaw")
        dlg._save()
        self.assertEqual(ch.name, "COD Sniper Yaw")
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
