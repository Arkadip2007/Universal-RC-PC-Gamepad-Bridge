"""Automated unit tests for RC Bridge Pro v6."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.mapper import MappingEngine, compute_mouse_intensity, pack_binding_lanes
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


class TestVersion6Core(unittest.TestCase):
    def test_parse_telemetry_line(self) -> None:
        line = "[RCV] T:1250 | Y:1500 | P:1750 | R:1490 | CH5:1 | CH6:0 | CH7:1"
        parsed = parse_telemetry_line(line)
        self.assertEqual(parsed, (1250, 1500, 1750, 1490, 1, 0, 1))
        self.assertIsNone(parse_telemetry_line("[RCV] TELEMETRY STREAM ENABLED"))

    def test_calibration_mapping_and_deadzone(self) -> None:
        cal = ChannelCalibration(raw_min=1050, raw_center=1510, raw_max=1950, deadzone=30, invert=False)
        self.assertEqual(cal.map_to_rc(1510, "stick_center"), 1500)
        self.assertEqual(cal.map_to_rc(1520, "stick_center"), 1500)
        self.assertEqual(cal.map_to_rc(1050, "stick_center"), 1000)
        self.assertEqual(cal.map_to_rc(1950, "stick_center"), 2000)

        cal_inv = ChannelCalibration(raw_min=1000, raw_center=1500, raw_max=2000, deadzone=20, invert=True)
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

    def test_mouse_intensity_expo_curve(self) -> None:
        b_lin = RangeBinding("Mouse Move Right", 1550, 2000, mouse_proportional=True, mouse_expo=1.0)
        b_exp = RangeBinding("Mouse Move Right", 1550, 2000, mouse_proportional=True, mouse_expo=2.5)
        mid_val = 1775
        i_lin = compute_mouse_intensity(mid_val, b_lin)
        i_exp = compute_mouse_intensity(mid_val, b_exp)
        self.assertAlmostEqual(i_lin, 0.5, places=2)
        self.assertLess(i_exp, i_lin)
        self.assertAlmostEqual(compute_mouse_intensity(2000, b_exp), 1.0, places=3)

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
                7: ChannelConfig(7, True, [RangeBinding("Space", 1800, 2000, "tap", tap_ms=50)]),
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

    def test_profile_persistence_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = load_settings(root)
            s.serial_port = "COM5"
            s.baud_rate = 115200
            save_settings(s, root)
            reloaded = load_settings(root)
            self.assertEqual(reloaded.serial_port, "COM5")
            self.assertIn("Default", reloaded.profiles)
            self.assertEqual(len(reloaded.profiles["Default"].channels), 7)


if __name__ == "__main__":
    unittest.main()
