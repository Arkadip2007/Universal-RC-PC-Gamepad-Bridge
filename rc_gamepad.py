"""
==============================================================================
RC Receiver to Windows Keyboard & Mouse Bridge
==============================================================================
Author: ARKADIP | Co-developed with Antigravity
Hardware: Arduino Nano / Uno running RC Receiver Firmware
Input Serial Stream Format:
  [RCV] T:1000 | Y:1500 | P:1500 | R:1500 | CH5:0 | CH6:0 | CH7:0

Controls:
  - Left Stick Vertical   (Throttle) : W (Up) / S (Down) with Dynamic Repeat
  - Left Stick Horizontal (Yaw)      : A (Left) / D (Right) with Dynamic Repeat
  - Right Stick           (Pitch/Roll): Smooth Analog Mouse Movement
  - SW1 (CH5)                        : Left Mouse Click (Click & Drag)
  - SW2 (CH6)                        : Right Mouse Click
==============================================================================
"""

import sys
import os
import re
import time
import argparse
import ctypes
import serial
import serial.tools.list_ports
import pydirectinput

# Disable failsafe to allow mouse movement near screen edges
pydirectinput.FAILSAFE = False
pydirectinput.PAUSE = 0.001

# Windows native mouse event constants
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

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
    """Returns a list of available serial COM ports."""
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


class KeyRepeatManager:
    """
    Handles key typing with dynamic repeat rate based on stick deflection.
    - Tap: single keypress immediately
    - Hold: repeats continuously
    - Deeper stick deflection: faster typing speed (wwwwww...)
    """
    def __init__(self, key, min_interval=0.035, max_interval=0.35, expo=1.6):
        self.key = key
        self.min_interval = min_interval
        self.max_interval = max_interval
        self.expo = expo
        self.is_active = False
        self.last_press_time = 0.0

    def update(self, intensity, now):
        """
        intensity: float from 0.0 (inside deadzone) to 1.0 (full deflection)
        """
        if intensity <= 0.0:
            self.is_active = False
            return False

        # First trigger when exiting deadzone
        if not self.is_active:
            try:
                pydirectinput.press(self.key)
            except Exception:
                pass
            self.is_active = True
            self.last_press_time = now
            return True

        # Calculate repeat interval using exponential taper
        tapered = intensity ** self.expo
        interval = self.max_interval - (self.max_interval - self.min_interval) * tapered

        if now - self.last_press_time >= interval:
            try:
                pydirectinput.press(self.key)
            except Exception:
                pass
            self.last_press_time = now
            return True

        return False


class KeyboardWASDController:
    """
    Maps Left Stick (Throttle & Yaw) to W, S, A, D with dynamic repeat rate.
    """
    def __init__(self, center=1500, deadzone=60):
        self.center = center
        self.deadzone = deadzone
        self.key_w = KeyRepeatManager('w')
        self.key_s = KeyRepeatManager('s')
        self.key_a = KeyRepeatManager('a')
        self.key_d = KeyRepeatManager('d')

    def _calc_intensity(self, val, target_up):
        """
        target_up = True for value > center (W or D)
        target_up = False for value < center (S or A)
        """
        diff = (val - self.center) if target_up else (self.center - val)
        if diff <= self.deadzone:
            return 0.0
        ratio = (diff - self.deadzone) / (500.0 - self.deadzone)
        return max(0.0, min(1.0, ratio))

    def update(self, throttle, yaw, now):
        # Throttle -> W (Up) / S (Down)
        int_w = self._calc_intensity(throttle, target_up=True)
        int_s = self._calc_intensity(throttle, target_up=False)

        # Yaw -> D (Right) / A (Left)
        int_d = self._calc_intensity(yaw, target_up=True)
        int_a = self._calc_intensity(yaw, target_up=False)

        fired_w = self.key_w.update(int_w, now)
        fired_s = self.key_s.update(int_s, now)
        fired_a = self.key_a.update(int_a, now)
        fired_d = self.key_d.update(int_d, now)

        active = []
        if int_w > 0: active.append(f"W({int_w*100:.0f}%)")
        if int_s > 0: active.append(f"S({int_s*100:.0f}%)")
        if int_a > 0: active.append(f"A({int_a*100:.0f}%)")
        if int_d > 0: active.append(f"D({int_d*100:.0f}%)")
        return " ".join(active) if active else "None"


class MouseController:
    """
    Maps Right Stick (Pitch & Roll) to smooth analog mouse movement with
    exponential curve tapering to tame sensitive/cheap joysticks.
    """
    def __init__(self, center=1500, deadzone=50, max_speed=26.0, expo=2.4):
        self.center = center
        self.deadzone = deadzone
        self.max_speed = max_speed
        self.expo = expo
        self.accum_x = 0.0
        self.accum_y = 0.0
        self.prev_sw1 = False
        self.prev_sw2 = False

    def _calc_speed(self, val):
        diff = val - self.center
        if abs(diff) <= self.deadzone:
            return 0.0
        sign = 1.0 if diff > 0 else -1.0
        ratio = (abs(diff) - self.deadzone) / (500.0 - self.deadzone)
        ratio = max(0.0, min(1.0, ratio))
        # Exponential taper curve (soft around center, responsive at full deflection)
        tapered = ratio ** self.expo
        return sign * tapered * self.max_speed

    def update(self, roll, pitch, sw1, sw2, invert_y=False):
        # Roll (R): Horizontal movement (Right is +, Left is -)
        speed_x = self._calc_speed(roll)

        # Pitch (P): Vertical movement (Up is +, Down is -)
        # In Windows coordinates, Up is negative Y (-dy)
        speed_y = self._calc_speed(pitch)
        if not invert_y:
            speed_y = -speed_y

        # Sub-pixel accumulator for smooth motion
        self.accum_x += speed_x
        self.accum_y += speed_y

        dx = int(self.accum_x)
        dy = int(self.accum_y)

        self.accum_x -= dx
        self.accum_y -= dy

        if dx != 0 or dy != 0:
            ctypes.windll.user32.mouse_event(MOUSEEVENTF_MOVE, dx, dy, 0, 0)

        # Mouse Clicks via SW1 (Left Click) and SW2 (Right Click)
        if sw1 != self.prev_sw1:
            if sw1:
                ctypes.windll.user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            else:
                ctypes.windll.user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            self.prev_sw1 = sw1

        if sw2 != self.prev_sw2:
            if sw2:
                ctypes.windll.user32.mouse_event(MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
            else:
                ctypes.windll.user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
            self.prev_sw2 = sw2

        return dx, dy

    def release_buttons(self):
        if self.prev_sw1:
            ctypes.windll.user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
            self.prev_sw1 = False
        if self.prev_sw2:
            ctypes.windll.user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
            self.prev_sw2 = False


def main():
    parser = argparse.ArgumentParser(description="RC Receiver to Windows Keyboard & Mouse Bridge")
    parser.add_argument("--port", type=str, default=None, help="COM Port (e.g. COM5)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--mouse-speed", type=float, default=26.0, help="Max mouse speed (default: 26.0)")
    parser.add_argument("--expo", type=float, default=2.4, help="Exponential curve taper (default: 2.4)")
    parser.add_argument("--deadzone", type=int, default=50, help="Joystick center deadzone (default: 50)")
    parser.add_argument("--invert-mouse-y", action="store_true", help="Invert mouse Y axis")
    args = parser.parse_args()

    # Enable ANSI escape processing
    os.system("")

    print("=" * 65)
    print("      UNIVERSAL RC RECEIVER -> KEYBOARD & MOUSE BRIDGE")
    print("                                                       \033[90mby ARKADIP\033[0m")
    print("=" * 65)
    print(" Controls:")
    print("   * Left Stick  : W, S, A, D (Hold to repeat, dynamic speed)")
    print("   * Right Stick : Mouse Cursor Movement (Smooth Expo Curve)")
    print("   * SW1 (CH5)   : Mouse Left Click (Click / Drag)")
    print("   * SW2 (CH6)   : Mouse Right Click")
    print("=" * 65)

    # 1. Interactive Port Selection
    port = prompt_select_port(args.port)
    baud = args.baud

    # 2. Controllers
    keyboard_ctrl = KeyboardWASDController(center=1500, deadzone=args.deadzone)
    mouse_ctrl = MouseController(center=1500, deadzone=args.deadzone, max_speed=args.mouse_speed, expo=args.expo)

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
    print("    [Tip] Open Notepad or any app to test typing and mouse movement.")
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

            now = time.time()

            # Update Keyboard (WASD) with dynamic repeat
            active_keys = keyboard_ctrl.update(t, y, now)

            # Update Mouse Movement & Clicks
            dx, dy = mouse_ctrl.update(r, p, ch5, ch6, invert_y=args.invert_mouse_y)

            packet_count += 1
            if now - fps_start_time >= 1.0:
                fps = packet_count / (now - fps_start_time)
                packet_count = 0
                fps_start_time = now

            # Compact single-line status monitor
            if now - last_ui_time >= 0.08:
                last_ui_time = now
                sw1_tag = "CLK" if ch5 else "---"
                sw2_tag = "CLK" if ch6 else "---"

                status_line = (
                    f"\r[{fps:4.1f}Hz] "
                    f"Keys: [{active_keys:^12s}] | "
                    f"Mouse: [X:{dx:+2d} Y:{dy:+2d}] | "
                    f"L-Btn:{sw1_tag} R-Btn:{sw2_tag}   "
                )
                sys.stdout.write(status_line)
                sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n\n[*] Stopped by user.")
    finally:
        mouse_ctrl.release_buttons()
        try:
            ser.close()
        except Exception:
            pass
        print("[✓] Clean exit: Serial port closed.")


if __name__ == "__main__":
    main()
