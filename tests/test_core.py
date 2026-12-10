"""Automated unit tests for RC Bridge Studio v7.1 (Tap Delay/Count, Color Picker, Curve Graph)."""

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
    Profile,
    RangeBinding,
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


class TestVersion7Core(unittest.TestCase):
    def test_parse_telemetry_line(self) -> None:
        line = "[RCV] T:1250 | Y:1500 | P:1750 | R:1490 | CH5:1 | CH6:0 | CH7:1"
        parsed = parse_telemetry_line(line)
        self.assertEqual(parsed, (1250, 1500, 1750, 1490, 1, 0, 1))
        self.assertIsNone(parse_telemetry_line("[RCV] TELEMETRY STREAM ENABLED"))

    def test_calibration_mapping_without_deadzone(self) -> None:
        cal = ChannelCalibration(raw_min=1050, raw_center=1510, raw_max=1950, invert=False)
        self.assertEqual(cal.map_to_rc(1510, "stick_center"), 1500)
        # Ensure small movements near center are NOT clipped by any hidden deadzone!
        self.assertGreater(cal.map_to_rc(1525, "stick_center"), 1500)
        self.assertEqual(cal.map_to_rc(1050, "stick_center"), 1000)
        self.assertEqual(cal.map_to_rc(1950, "stick_center"), 2000)

        cal_inv = ChannelCalibration(raw_min=1000, raw_center=1500, raw_max=2000, invert=True)
        self.assertEqual(cal_inv.map_to_rc(2000, "stick_center"), 1000)
        self.assertEqual(cal_inv.map_to_rc(1000, "stick_center"), 2000)

    def test_calibration_session_bounds(self) -> None:
        sess = CalibrationSession()
        sess.start([1510, 1495, 1500, 1505])
        sess.update([1510, 1495, 1500, 1505])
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

    def test_custom_curve_evaluation_monotonic_and_presets(self) -> None:
        lin = CURVE_PRESETS["Linear"]
        self.assertAlmostEqual(evaluate_curve(lin, 0.0, smooth=True), 0.0, places=3)
        self.assertAlmostEqual(evaluate_curve(lin, 0.5, smooth=True), 0.5, places=3)
        self.assertAlmostEqual(evaluate_curve(lin, 1.0, smooth=True), 1.0, places=3)

        step = CURVE_PRESETS["Step Boost"]
        prev = -1.0
        for i in range(101):
            y = evaluate_curve(step, i / 100.0, smooth=True)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(y, 1.0)
            self.assertGreaterEqual(y, prev - 1e-6)
            prev = y

        # Piecewise linear mode matches point values exactly
        custom = [[0.0, 0.1], [0.5, 0.2], [1.0, 1.0]]
        self.assertAlmostEqual(evaluate_curve(custom, 0.25, smooth=False), 0.15, places=3)
        self.assertAlmostEqual(evaluate_curve(custom, 0.75, smooth=False), 0.60, places=3)

        # 15-point dense curve evaluates smoothly & within bounds
        pts_15 = [[i / 14.0, (i / 14.0) ** 1.5] for i in range(15)]
        for x in (0.0, 0.12, 0.5, 0.87, 1.0):
            val = evaluate_curve(pts_15, x, smooth=True)
            self.assertGreaterEqual(val, 0.0)
            self.assertLessEqual(val, 1.0)

    def test_mouse_intensity_follows_custom_curve(self) -> None:
        b = RangeBinding(
            "Mouse Move Right",
            1500,
            2000,
            mouse_proportional=True,
            mouse_curve=[[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]],
            mouse_curve_smooth=False,
        )
        self.assertAlmostEqual(compute_mouse_intensity(1750, b), 0.2, places=3)
        self.assertAlmostEqual(compute_mouse_intensity(2000, b), 1.0, places=3)

    def test_racing_preset_structure(self) -> None:
        p = build_racing_preset("NFS")
        self.assertEqual(p.name, "NFS")
        self.assertEqual(len(p.channels), 7)
        self.assertEqual(p.channels[1].bindings[0].key, "Up")
        self.assertEqual(p.channels[4].bindings[0].key, "Right")

    def test_engine_hold_tap_mouse_and_disconnect(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        moves: list[tuple[int, int]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        def fake_move(dx, dy):
            moves.append((dx, dy))

        prof = Profile(
            name="Test",
            channels={
                1: ChannelConfig(1, True, [RangeBinding("W", 1580, 2000, "hold")]),
                3: ChannelConfig(3, True, [RangeBinding("Mouse Move Up", 1560, 2000, "hold", mouse_speed=10, mouse_proportional=False)]),
                7: ChannelConfig(7, True, [RangeBinding("Space", 1800, 2000, "tap", tap_delay_ms=1000, tap_count=1, tap_ms=50)]),
            },
        ).ensure_all_channels()
        settings = AppSettings(active_profile="Test", profiles={"Test": prof}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=fake_move, clock=clk)

        ch = {1: 1800, 2: 1500, 3: 1800, 4: 1500, 5: 1000, 6: 1000, 7: 1000}
        engine.process_frame(ch, settings, True, True)
        self.assertIn((("W",), True), events)
        self.assertEqual(moves[-1], (0, -10))

        events.clear()
        clk.advance(0.02)
        ch[7] = 2000
        engine.process_frame(ch, settings, True, True)
        self.assertIn((("Space",), True), events)

        events.clear()
        clk.advance(0.06)
        engine.process_frame(ch, settings, True, True)
        self.assertIn((("Space",), False), events)

        events.clear()
        engine.process_frame(ch, settings, True, False)
        self.assertIn((("W",), False), events)

    def test_tap_continuous_loop_default_1000ms(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        tap_b = RangeBinding("W", 1580, 2000, "tap")
        self.assertEqual(tap_b.tap_delay_ms, 1000)
        self.assertEqual(tap_b.tap_count, 0)

        prof = Profile(
            name="TapLoop",
            channels={1: ChannelConfig(1, True, [tap_b])},
        ).ensure_all_channels()
        settings = AppSettings(active_profile="TapLoop", profiles={"TapLoop": prof}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        ch = {1: 1500}
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [])

        # Enter range at t=0.05 -> immediate tap #1
        clk.advance(0.05)
        ch[1] = 1900
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("W",), True)])

        # Pulse releases cleanly at +0.05s
        events.clear()
        clk.advance(0.05)
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("W",), False)])

        # Before 1000ms elapsed -> nothing fires
        events.clear()
        clk.advance(0.85)
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [])

        # At 1000ms interval (+0.10s total +1.00s) -> tap #2 fires automatically!
        clk.advance(0.10)
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("W",), True)])

        # Leave range -> release cleanly and stop further taps
        events.clear()
        clk.advance(0.05)
        ch[1] = 1500
        engine.process_frame(ch, settings, True, True)
        self.assertEqual(events, [(("W",), False)])

    def test_tap_fixed_count_n_times_and_large_count(self) -> None:
        events: list[tuple[tuple[str, ...], bool]] = []
        clk = FakeClock()

        def fake_send(tokens, press):
            events.append((tuple(tokens), press))

        b_triple = RangeBinding("F", 1800, 2000, "tap", tap_delay_ms=200, tap_count=3)
        b_big = RangeBinding("G", 1800, 2000, "tap", tap_delay_ms=20, tap_count=2000).normalized()
        self.assertEqual(b_big.tap_count, 2000)

        prof = Profile(
            name="TapCount",
            channels={5: ChannelConfig(5, True, [b_triple])},
        ).ensure_all_channels()
        settings = AppSettings(active_profile="TapCount", profiles={"TapCount": prof}).ensure_defaults()
        engine = MappingEngine(sender=fake_send, mouse_mover=lambda dx, dy: None, clock=clk)

        ch = {5: 1000}
        engine.process_frame(ch, settings, True, True)

        # Enter switch ON at t=0.05 -> expect exact 3 presses spaced by 200ms
        ch[5] = 2000
        for _ in range(12):
            clk.advance(0.05)
            engine.process_frame(ch, settings, True, True)

        presses = [e for e in events if e[1] is True]
        releases = [e for e in events if e[1] is False]
        self.assertEqual(len(presses), 3)
        self.assertEqual(len(releases), 3)

        # Exit range and re-enter -> triggers another 3 taps
        events.clear()
        ch[5] = 1000
        clk.advance(0.05)
        engine.process_frame(ch, settings, True, True)
        ch[5] = 2000
        for _ in range(12):
            clk.advance(0.05)
            engine.process_frame(ch, settings, True, True)
        self.assertEqual(len([e for e in events if e[1] is True]), 3)

    def test_profile_and_curve_persistence_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = load_settings(root)
            s.serial_port = "COM5"
            custom_curve = [[0.0, 0.0], [0.4, 0.15], [0.8, 0.9], [1.0, 1.0]]
            s.profiles["Default"].channels[3].bindings[0].mouse_curve = custom_curve
            s.profiles["Default"].channels[1].bindings[0].color = "#FF4D8D"
            s.profiles["Default"].channels[1].bindings[0].tap_delay_ms = 2500
            s.profiles["Default"].channels[1].bindings[0].tap_count = 3
            save_settings(s, root)
            reloaded = load_settings(root)
            self.assertEqual(reloaded.serial_port, "COM5")
            self.assertEqual(reloaded.profiles["Default"].channels[3].bindings[0].mouse_curve, custom_curve)
            self.assertEqual(reloaded.profiles["Default"].channels[1].bindings[0].color, "#FF4D8D")
            self.assertEqual(reloaded.profiles["Default"].channels[1].bindings[0].tap_delay_ms, 2500)
            self.assertEqual(reloaded.profiles["Default"].channels[1].bindings[0].tap_count, 3)


if __name__ == "__main__":
    unittest.main()
