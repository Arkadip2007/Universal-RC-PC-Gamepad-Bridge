"""
==============================================================================
RC Receiver to Windows Gamepad Bridge
==============================================================================
Author: ARKADIP | Co-developed with Antigravity
Hardware: Arduino Nano / Uno running RC Receiver Firmware
Input Serial Stream Format:
  [RCV] T:1000 | Y:1500 | P:1500 | R:1500 | CH5:0 | CH6:0 | CH7:0
==============================================================================
"""

import sys
import os
import re
import time
import argparse
import serial
import serial.tools.list_ports

# Patch VGamepad.__del__ to prevent unhandled AttributeError on failed init
try:
    import pyvjoystick.vigem.device as dev
    _old_del = dev.VGamepad.__del__
    def _safe_del(self):
        if hasattr(self, '_bus_pointer') and hasattr(self, '_device_pointer'):
            try:
                _old_del(self)
            except Exception:
                pass
    dev.VGamepad.__del__ = _safe_del
except Exception:
    pass

# Check for pyvjoystick (Xbox 360 Controller emulation via ViGEmBus)
VIGEM_AVAILABLE = False
try:
    from pyvjoystick.vigem import VX360Gamepad, XUSB_BUTTON
    VIGEM_AVAILABLE = True
except Exception:
    VIGEM_AVAILABLE = False

# Check for pydirectinput (Keyboard emulation fallback)
DIRECTINPUT_AVAILABLE = False
try:
    import pydirectinput
    pydirectinput.PAUSE = 0.001
    pydirectinput.FAILSAFE = False
    DIRECTINPUT_AVAILABLE = True
except Exception:
    DIRECTINPUT_AVAILABLE = False

# Telemetry regex matching the receiver output format
TELEMETRY_REGEX = re.compile(
    r'T:(?P<t>\d+)\s*\|\s*'
    r'Y:(?P<y>\d+)\s*\|\s*'
    r'P:(?P<p>\d+)\s*\|\s*'
    r'R:(?P<r>\d+)\s*\|\s*'
    r'CH5:(?P<ch5>\d+)\s*\|\s*'
    r'CH6:(?P<ch6>\d+)\s*\|\s*'
    r'CH7:(?P<ch7>\d+)'
)


def get_available_ports():
    """Returns a list of available serial ports."""
    return list(serial.tools.list_ports.comports())


def prompt_select_port(preselected_port=None):
    """
    Displays all available COM ports and lets user select one.
    Includes options to refresh/rescan or enter manually.
    """
    if preselected_port:
        return preselected_port

    while True:
        ports = get_available_ports()

        print("\n" + "=" * 65)
        print("                 AVAILABLE SERIAL (COM) PORTS")
        print("=" * 65)

        if not ports:
            print(" [!] No COM ports detected!")
            print("     Make sure your Arduino Receiver is plugged in via USB.")
            print("-" * 65)
            print("  [R] Rescan / Refresh ports (or press Enter)")
            print("  [M] Enter COM port manually (e.g. COM3)")
            print("  [Q] Quit")
            print("=" * 65)

            choice = input("\nSelect option [R/M/Q] (default: R): ").strip().upper()

            if choice in ("", "R"):
                print("[*] Rescanning ports...")
                time.sleep(0.5)
                continue
            elif choice == "M":
                manual = input("Enter COM port name (e.g. COM3): ").strip().upper()
                if manual:
                    return manual
            elif choice == "Q":
                print("[*] Exiting.")
                sys.exit(0)
            else:
                print("[!] Invalid option. Try again.")
            continue

        for idx, p in enumerate(ports, 1):
            desc = p.description if p.description else "No description"
            print(f"  [{idx}] {p.device} - {desc}")

        print("-" * 65)
        print("  [R] Rescan / Refresh ports")
        print("  [M] Enter COM port manually")
        print("  [Q] Quit")
        print("=" * 65)

        choice = input(f"\nSelect a port [1-{len(ports)}, or R/M/Q]: ").strip()

        if not choice:
            continue

        upper_choice = choice.upper()
        if upper_choice == "R":
            print("[*] Rescanning ports...")
            time.sleep(0.5)
            continue
        elif upper_choice == "M":
            manual = input("Enter COM port name (e.g. COM3): ").strip().upper()
            if manual:
                return manual
        elif upper_choice == "Q":
            print("[*] Exiting.")
            sys.exit(0)
        elif choice.isdigit():
            port_num = int(choice)
            if 1 <= port_num <= len(ports):
                selected = ports[port_num - 1].device
                print(f"[✓] Selected: {selected}")
                return selected
            else:
                print(f"[!] Please enter a number between 1 and {len(ports)}.")
        elif choice.upper().startswith("COM"):
            return choice.upper()
        else:
            print("[!] Invalid input. Try again.")


def scale_stick(value, center=1500, deadzone=30, invert=False):
    """
    Scales 1000 - 2000 us RC pulse to -1.0 to +1.0 float with deadzone.
    """
    diff = value - center
    if abs(diff) <= deadzone:
        return 0.0

    sign = 1.0 if diff > 0 else -1.0
    effective_range = 500.0 - deadzone
    normalized = (abs(diff) - deadzone) / effective_range
    normalized = max(0.0, min(1.0, normalized))
    res = sign * normalized
    return -res if invert else res


class GamepadController:
    """Manages virtual Xbox 360 controller emulation via ViGEmBus."""

    def __init__(self):
        if not VIGEM_AVAILABLE:
            raise RuntimeError("pyvjoystick library not found!")
        try:
            self.pad = VX360Gamepad()
            print("[✓] Virtual Xbox 360 Controller connected!")
            print("    -> Games recognize a genuine Xbox 360 Gamepad.")
            print("    -> Zero keyboard/mouse interference.")
        except Exception as e:
            raise RuntimeError(
                f"ViGEmBus Driver not installed!\n"
                f"    To enable true Xbox 360 Gamepad mode, double-click\n"
                f"    'ViGEmBus_Setup.exe' in this folder and click Install.\n"
                f"    (Driver error: {e})"
            )

    def update(self, t, y, p, r, ch5, ch6, ch7, invert_pitch=False, invert_roll=False):
        # Throttle (T: 1000-2000) -> Left Stick Y (-1.0 to +1.0)
        # Yaw (Y: 1000-2000)      -> Left Stick X (-1.0 to +1.0)
        # Pitch (P: 1000-2000)    -> Right Stick Y (-1.0 to +1.0)
        # Roll (R: 1000-2000)     -> Right Stick X (-1.0 to +1.0)
        lx = scale_stick(y, center=1500, deadzone=25)
        ly = scale_stick(t, center=1500, deadzone=25)
        rx = scale_stick(r, center=1500, deadzone=25, invert=invert_roll)
        ry = scale_stick(p, center=1500, deadzone=25, invert=invert_pitch)

        self.pad.left_joystick_float(lx, ly)
        self.pad.right_joystick_float(rx, ry)

        # Buttons
        if ch5:
            self.pad.press_button(XUSB_BUTTON.XUSB_GAMEPAD_A)
        else:
            self.pad.release_button(XUSB_BUTTON.XUSB_GAMEPAD_A)

        if ch6:
            self.pad.press_button(XUSB_BUTTON.XUSB_GAMEPAD_B)
        else:
            self.pad.release_button(XUSB_BUTTON.XUSB_GAMEPAD_B)

        if ch7:
            self.pad.press_button(XUSB_BUTTON.XUSB_GAMEPAD_X)
        else:
            self.pad.release_button(XUSB_BUTTON.XUSB_GAMEPAD_X)

        self.pad.update()
        return lx, ly, rx, ry


class KeyboardController:
    """
    Fallback Keyboard Controller.
    Prevents holding keys down when stick is idle/resting.
    """

    def __init__(self):
        if not DIRECTINPUT_AVAILABLE:
            raise RuntimeError("pydirectinput library not found!")
        print("[*] Running in Keyboard Emulation Mode.")
        print("    [NOTE] Double-click 'ViGEmBus_Setup.exe' to enable true Xbox Gamepad mode.")
        self.pressed_keys = set()

    def _sync_key(self, key, should_press):
        if should_press and key not in self.pressed_keys:
            try:
                pydirectinput.keyDown(key)
                self.pressed_keys.add(key)
            except Exception:
                pass
        elif not should_press and key in self.pressed_keys:
            try:
                pydirectinput.keyUp(key)
                self.pressed_keys.discard(key)
            except Exception:
                pass

    def update(self, t, y, p, r, ch5, ch6, ch7, invert_pitch=False, invert_roll=False):
        # Yaw -> A / D
        self._sync_key('a', y < 1350)
        self._sync_key('d', y > 1650)

        # Throttle -> W (Accelerate)
        # Never press S when throttle is at bottom resting position (T <= 1200)
        self._sync_key('w', t > 1650)
        self._sync_key('s', 1250 < t < 1400)

        # Pitch -> Up / Down
        self._sync_key('up', p > 1650 if not invert_pitch else p < 1350)
        self._sync_key('down', p < 1350 if not invert_pitch else p > 1650)

        # Roll -> Left / Right
        self._sync_key('left', r < 1350 if not invert_roll else r > 1650)
        self._sync_key('right', r > 1650 if not invert_roll else r < 1350)

        # Action keys
        self._sync_key('space', bool(ch5))
        self._sync_key('shift', bool(ch6))
        self._sync_key('e', bool(ch7))

        lx = (y - 1500) / 500.0
        ly = (t - 1500) / 500.0
        rx = (r - 1500) / 500.0
        ry = (p - 1500) / 500.0
        return lx, ly, rx, ry

    def release_all(self):
        for key in list(self.pressed_keys):
            try:
                pydirectinput.keyUp(key)
            except Exception:
                pass
        self.pressed_keys.clear()


def main():
    parser = argparse.ArgumentParser(description="RC Receiver to Windows Gamepad Bridge")
    parser.add_argument("--port", type=str, default=None, help="COM Port (e.g. COM5)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--mode", type=str, choices=["xbox", "keyboard", "auto"], default="auto",
                        help="Mode: xbox (recommended), keyboard, or auto")
    parser.add_argument("--invert-pitch", action="store_true", help="Invert pitch axis")
    parser.add_argument("--invert-roll", action="store_true", help="Invert roll axis")
    args = parser.parse_args()

    # Enable ANSI escape processing
    os.system("")

    print("=" * 65)
    print("      UNIVERSAL RC RECEIVER -> WINDOWS GAMEPAD BRIDGE")
    print("                                                       \033[90mby ARKADIP\033[0m")
    print("=" * 65)

    # 1. Interactive Port Selection
    port = prompt_select_port(args.port)
    baud = args.baud

    # 2. Controller Mode Setup
    controller = None
    selected_mode = args.mode

    if selected_mode in ("auto", "xbox"):
        try:
            controller = GamepadController()
            selected_mode = "xbox"
        except Exception as e:
            print(f"\n[!] Xbox Gamepad mode not active:\n    {e}\n")
            if args.mode == "xbox":
                sys.exit(1)
            print("[*] Switching to Keyboard Emulation Mode...\n")
            controller = KeyboardController()
            selected_mode = "keyboard"
    else:
        controller = KeyboardController()
        selected_mode = "keyboard"

    # 3. Serial Port Connection
    print(f"\n[*] Connecting to {port} @ {baud} baud...")
    try:
        ser = serial.Serial(port, baud, timeout=0.1)
        ser.reset_input_buffer()
        print(f"[✓] Serial port connected successfully!")
    except Exception as e:
        print(f"[X] Failed to open serial port {port}: {e}")
        print("    Tip: Close Arduino IDE Serial Monitor if it is currently open.")
        sys.exit(1)

    print("\n[*] Telemetry stream active.")
    print("    [Tip] Press Ctrl + C to exit safely.\n")

    packet_count = 0
    fps_start_time = time.time()
    fps = 0.0
    last_ui_time = 0.0

    try:
        while True:
            raw_line = ser.readline()
            if not raw_line:
                continue

            try:
                line_str = raw_line.decode('utf-8', errors='ignore').strip()
            except Exception:
                continue

            match = TELEMETRY_REGEX.search(line_str)
            if not match:
                if any(k in line_str for k in ("TELEMETRY", "Failsafe", "Initializing", "Ready")):
                    print(f"\n[Log] {line_str}")
                continue

            t = int(match.group('t'))
            y = int(match.group('y'))
            p = int(match.group('p'))
            r = int(match.group('r'))
            ch5 = int(match.group('ch5'))
            ch6 = int(match.group('ch6'))
            ch7 = int(match.group('ch7'))

            # Update Virtual Gamepad / Keyboard
            controller.update(
                t, y, p, r, ch5, ch6, ch7,
                invert_pitch=args.invert_pitch,
                invert_roll=args.invert_roll
            )

            packet_count += 1
            now = time.time()
            if now - fps_start_time >= 1.0:
                fps = packet_count / (now - fps_start_time)
                packet_count = 0
                fps_start_time = now

            # Compact single-line display to prevent line wrapping / scrolling
            if now - last_ui_time >= 0.08:
                last_ui_time = now
                sw1_tag = "ON " if ch5 else "OFF"
                sw2_tag = "ON " if ch6 else "OFF"
                sw7_tag = "ON " if ch7 else "OFF"

                status_line = (
                    f"\r[{selected_mode.upper():4s} {fps:4.1f}Hz] "
                    f"T:{t:4d} Y:{y:4d} P:{p:4d} R:{r:4d} | "
                    f"SW1:{sw1_tag} SW2:{sw2_tag} DUAL:{sw7_tag}   "
                )
                sys.stdout.write(status_line)
                sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n\n[*] Stopped by user.")
    finally:
        if isinstance(controller, KeyboardController):
            controller.release_all()
        try:
            ser.close()
        except Exception:
            pass
        print("[✓] Clean exit: inputs released and port closed.")


if __name__ == "__main__":
    main()
