import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class TestRCBridge(unittest.TestCase):
    def test_telemetry_regex_matches_receiver_stream(self):
        if os.path.exists(os.path.join(ROOT, "app_gui.py")):
            import app_gui as mod
        else:
            import rc_gamepad as mod

        sample = "[RCV] T:1750 | Y:1200 | P:1500 | R:1900 | CH5:1 | CH6:0 | CH7:1"
        m = mod.TELEMETRY_REGEX.search(sample)
        self.assertIsNotNone(m)
        self.assertEqual(m.group("t"), "1750")
        self.assertEqual(m.group("y"), "1200")
        self.assertEqual(m.group("p"), "1500")
        self.assertEqual(m.group("r"), "1900")
        self.assertEqual(m.group("ch5"), "1")
        self.assertEqual(m.group("ch6"), "0")
        self.assertEqual(m.group("ch7"), "1")

    def test_v2_gui_and_profiles_when_present(self):
        app_path = os.path.join(ROOT, "app_gui.py")
        if not os.path.exists(app_path):
            self.skipTest("v1 CLI release (no app_gui.py)")

        import app_gui

        self.assertEqual(len(app_gui.CHANNEL_DEFS), 10)
        self.assertEqual(app_gui.normalize_keysym("Return"), "enter")
        self.assertEqual(app_gui.normalize_keysym("Shift_L"), "shift")
        self.assertEqual(app_gui.normalize_keysym("W"), "w")

        profile_path = os.path.join(ROOT, "profile_default.json")
        self.assertTrue(os.path.exists(profile_path))
        with open(profile_path, "r", encoding="utf-8") as f:
            prof = json.load(f)

        self.assertIn("mappings", prof)
        self.assertIn("mouse_speed", prof)
        self.assertIn("expo", prof)
        self.assertIn("deadzone", prof)
        for ch in app_gui.CHANNEL_DEFS:
            self.assertIn(ch["id"], prof["mappings"])

    def test_v1_cli_controllers_when_present(self):
        cli_path = os.path.join(ROOT, "rc_gamepad.py")
        if not os.path.exists(cli_path):
            self.skipTest("v2 GUI release (no rc_gamepad.py)")

        import rc_gamepad

        kb = rc_gamepad.KeyboardWASDController(center=1500, deadzone=50)
        self.assertEqual(kb._calc_intensity(1530, target_up=True), 0.0)
        self.assertGreater(kb._calc_intensity(1800, target_up=True), 0.5)
        self.assertEqual(kb._calc_intensity(2000, target_up=True), 1.0)

        ms = rc_gamepad.MouseController(center=1500, deadzone=50, max_speed=10.0, expo=2.5)
        self.assertEqual(ms._calc_speed(1520), 0.0)
        self.assertAlmostEqual(ms._calc_speed(2000), 10.0)
        self.assertAlmostEqual(ms._calc_speed(1000), -10.0)


if __name__ == "__main__":
    unittest.main()
