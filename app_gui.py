"""
==============================================================================
Universal RC Gamepad Configurator - GUI Edition (v4)
==============================================================================
Author: ARKADIP | Co-developed with Antigravity
A graphical Windows application to map 6-channel RC Receiver telemetry
(split into 10 sub-channels for self-centering joysticks) to custom
Keyboard Keys and Mouse actions with interactive "Register" feature.
==============================================================================
"""

import sys
import os
import re
import json
import time
import queue
import threading
import ctypes
from ctypes import wintypes
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import serial
import serial.tools.list_ports
import pydirectinput

# Disable PyDirectInput failsafe to allow mouse movement to screen corners
pydirectinput.FAILSAFE = False
pydirectinput.PAUSE = 0.001

# Windows native mouse constants
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

# Enable High-DPI scaling on Windows
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

# Telemetry regex matching receiver output format
TELEMETRY_REGEX = re.compile(
    r'T:(?P<t>\d+)\s*\|\s*'
    r'Y:(?P<y>\d+)\s*\|\s*'
    r'P:(?P<p>\d+)\s*\|\s*'
    r'R:(?P<r>\d+)\s*\|\s*'
    r'CH5:(?P<ch5>\d+)\s*\|\s*'
    r'CH6:(?P<ch6>\d+)\s*\|\s*'
    r'CH7:(?P<ch7>\d+)'
)

# Standard Sub-Channel Definitions (10 channels)
CHANNEL_DEFS = [
    {
        "id": "throttle_up",
        "name": "Throttle Up",
        "source": "T > 1500",
        "group": "Left Joystick",
        "default": {"type": "key", "code": "w", "label": "Key: W"}
    },
    {
        "id": "throttle_down",
        "name": "Throttle Down",
        "source": "T < 1500",
        "group": "Left Joystick",
        "default": {"type": "key", "code": "s", "label": "Key: S"}
    },
    {
        "id": "yaw_left",
        "name": "Yaw Left",
        "source": "Y < 1500",
        "group": "Left Joystick",
        "default": {"type": "key", "code": "a", "label": "Key: A"}
    },
    {
        "id": "yaw_right",
        "name": "Yaw Right",
        "source": "Y > 1500",
        "group": "Left Joystick",
        "default": {"type": "key", "code": "d", "label": "Key: D"}
    },
    {
        "id": "pitch_up",
        "name": "Pitch Up",
        "source": "P > 1500",
        "group": "Right Joystick",
        "default": {"type": "mouse_move", "direction": "up", "label": "Mouse: Move Up"}
    },
    {
        "id": "pitch_down",
        "name": "Pitch Down",
        "source": "P < 1500",
        "group": "Right Joystick",
        "default": {"type": "mouse_move", "direction": "down", "label": "Mouse: Move Down"}
    },
    {
        "id": "roll_left",
        "name": "Roll Left",
        "source": "R < 1500",
        "group": "Right Joystick",
        "default": {"type": "mouse_move", "direction": "left", "label": "Mouse: Move Left"}
    },
    {
        "id": "roll_right",
        "name": "Roll Right",
        "source": "R > 1500",
        "group": "Right Joystick",
        "default": {"type": "mouse_move", "direction": "right", "label": "Mouse: Move Right"}
    },
    {
        "id": "aux_sw1",
        "name": "Aux SW1",
        "source": "CH5 == 1",
        "group": "Auxiliary Switches",
        "default": {"type": "mouse_click", "button": "left", "label": "Mouse: Left Click"}
    },
    {
        "id": "aux_sw2",
        "name": "Aux SW2",
        "source": "CH6 == 1",
        "group": "Auxiliary Switches",
        "default": {"type": "mouse_click", "button": "right", "label": "Mouse: Right Click"}
    }
]

# Tkinter keysym to PyDirectInput key name mapping
KEYSYM_MAP = {
    'Shift_L': 'shift', 'Shift_R': 'shift',
    'Control_L': 'ctrl', 'Control_R': 'ctrl',
    'Alt_L': 'alt', 'Alt_R': 'alt',
    'Return': 'enter', 'space': 'space', 'BackSpace': 'backspace',
    'Tab': 'tab', 'Escape': 'esc',
    'Up': 'up', 'Down': 'down', 'Left': 'left', 'Right': 'right',
    'Caps_Lock': 'capslock', 'Num_Lock': 'numlock',
    'Prior': 'pageup', 'Next': 'pagedown', 'Home': 'home', 'End': 'end',
    'Insert': 'insert', 'Delete': 'delete'
}


def normalize_keysym(keysym):
    """Normalizes Tkinter keysym string to PyDirectInput key identifier."""
    if keysym in KEYSYM_MAP:
        return KEYSYM_MAP[keysym]
    if len(keysym) == 1:
        return keysym.lower()
    return keysym.lower()


class RegisterDialog(tk.Toplevel):
    """
    Modal dialog to register a keyboard key or mouse action for a channel.
    """
    def __init__(self, parent, channel_name, current_mapping, on_registered_callback):
        super().__init__(parent)
        self.title(f"Register Action - {channel_name}")
        self.geometry("450x380")
        self.resizable(False, False)
        self.configure(bg="#1e1f29")
        self.transient(parent)
        self.grab_set()

        self.on_registered_callback = on_registered_callback
        self.selected_action = None

        # Center on parent window
        self.update_idletasks()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        x = px + (pw - 450) // 2
        y = py + (ph - 380) // 2
        self.geometry(f"+{x}+{y}")

        # Title Label
        title_lbl = tk.Label(
            self,
            text=f"REGISTER: {channel_name}",
            font=("Segoe UI", 12, "bold"),
            fg="#00adb5",
            bg="#1e1f29"
        )
        title_lbl.pack(pady=(15, 5))

        # Prompt Box
        self.prompt_box = tk.Label(
            self,
            text=">>> PRESS ANY KEY ON YOUR KEYBOARD <<<",
            font=("Segoe UI", 11, "bold"),
            fg="#eeeeee",
            bg="#2b2d42",
            padx=15,
            pady=18,
            relief="groove",
            bd=2
        )
        self.prompt_box.pack(fill="x", padx=25, pady=10)

        # Or Separator
        or_lbl = tk.Label(
            self,
            text="— OR CHOOSE A MOUSE ACTION —",
            font=("Segoe UI", 9, "bold"),
            fg="#8d99ae",
            bg="#1e1f29"
        )
        or_lbl.pack(pady=5)

        # Mouse Actions Frame
        mouse_frame = tk.Frame(self, bg="#1e1f29")
        mouse_frame.pack(padx=20, pady=5)

        # Row 1: Mouse Movement
        btn_m_up = tk.Button(mouse_frame, text="Mouse Up", width=11, bg="#393e46", fg="#ffffff",
                             command=lambda: self.select_mouse_move("up"))
        btn_m_up.grid(row=0, column=0, padx=4, pady=3)

        btn_m_down = tk.Button(mouse_frame, text="Mouse Down", width=11, bg="#393e46", fg="#ffffff",
                               command=lambda: self.select_mouse_move("down"))
        btn_m_down.grid(row=0, column=1, padx=4, pady=3)

        btn_m_left = tk.Button(mouse_frame, text="Mouse Left", width=11, bg="#393e46", fg="#ffffff",
                               command=lambda: self.select_mouse_move("left"))
        btn_m_left.grid(row=0, column=2, padx=4, pady=3)

        btn_m_right = tk.Button(mouse_frame, text="Mouse Right", width=11, bg="#393e46", fg="#ffffff",
                                command=lambda: self.select_mouse_move("right"))
        btn_m_right.grid(row=0, column=3, padx=4, pady=3)

        # Row 2: Mouse Clicks
        btn_m_lclk = tk.Button(mouse_frame, text="Left Click", width=11, bg="#393e46", fg="#ffffff",
                               command=lambda: self.select_mouse_click("left"))
        btn_m_lclk.grid(row=1, column=0, padx=4, pady=4)

        btn_m_rclk = tk.Button(mouse_frame, text="Right Click", width=11, bg="#393e46", fg="#ffffff",
                               command=lambda: self.select_mouse_click("right"))
        btn_m_rclk.grid(row=1, column=1, padx=4, pady=4)

        btn_m_mclk = tk.Button(mouse_frame, text="Middle Click", width=11, bg="#393e46", fg="#ffffff",
                               command=lambda: self.select_mouse_click("middle"))
        btn_m_mclk.grid(row=1, column=2, padx=4, pady=4)

        btn_clear = tk.Button(mouse_frame, text="Clear (None)", width=11, bg="#c70039", fg="#ffffff",
                              command=self.select_clear)
        btn_clear.grid(row=1, column=3, padx=4, pady=4)

        # Cancel Button
        cancel_btn = tk.Button(
            self,
            text="Cancel (Esc)",
            width=14,
            bg="#222831",
            fg="#eeeeee",
            command=self.destroy
        )
        cancel_btn.pack(pady=15)

        # Key press listener
        self.bind("<KeyPress>", self.on_key_press)
        self.focus_set()

    def on_key_press(self, event):
        keysym = event.keysym
        if keysym == "Escape":
            self.destroy()
            return

        code = normalize_keysym(keysym)
        label = f"Key: {code.upper()}"
        action = {"type": "key", "code": code, "label": label}
        self.finish(action)

    def select_mouse_move(self, direction):
        label = f"Mouse: Move {direction.capitalize()}"
        action = {"type": "mouse_move", "direction": direction, "label": label}
        self.finish(action)

    def select_mouse_click(self, button):
        label = f"Mouse: {button.capitalize()} Click"
        action = {"type": "mouse_click", "button": button, "label": label}
        self.finish(action)

    def select_clear(self):
        action = {"type": "none", "label": "Unassigned"}
        self.finish(action)

    def finish(self, action):
        self.selected_action = action
        if self.on_registered_callback:
            self.on_registered_callback(action)
        self.destroy()


class RCBridgeApp(tk.Tk):
    """
    Main Application Window.
    """
    def __init__(self):
        super().__init__()
        self.title("Universal RC Gamepad Configurator - v4")
        self.geometry("900x720")
        self.minsize(850, 680)
        self.configure(bg="#12131c")

        # Config file path
        if getattr(sys, "frozen", False):
            self.config_dir = os.path.dirname(sys.executable)
        else:
            self.config_dir = os.path.dirname(os.path.abspath(__file__))
        self.config_file = os.path.join(self.config_dir, "profile_default.json")

        # Serial & Execution variables
        self.serial_port = None
        self.ser = None
        self.is_connected = False
        self.is_emulation_enabled = tk.BooleanVar(value=True)
        self.serial_thread = None
        self.stop_event = threading.Event()
        self.telemetry_queue = queue.Queue(maxsize=10)

        # Settings
        self.var_mouse_speed = tk.DoubleVar(value=10.0)
        self.var_expo = tk.DoubleVar(value=2.5)
        self.var_deadzone = tk.IntVar(value=50)

        # Channel Mappings
        self.mappings = {}
        self.load_profile()

        # Input State Tracking
        self.held_keys = set()
        self.mouse_buttons_held = set()
        self.mouse_accum_x = 0.0
        self.mouse_accum_y = 0.0

        # UI elements references
        self.channel_rows = {}
        self.gauge_bars = {}
        self.lbl_gauge_vals = {}
        self.fps_label = None
        self.conn_status_label = None

        self.setup_ui()
        self.refresh_ports()

        # Periodic UI update ticker (runs at ~25 Hz in Tkinter event loop)
        self.after(40, self.update_telemetry_ui)

    def load_profile(self):
        """Loads channel mappings from JSON or defaults."""
        defaults = {ch["id"]: ch["default"] for ch in CHANNEL_DEFS}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    defaults.update(data.get("mappings", {}))
                    self.var_mouse_speed.set(data.get("mouse_speed", 10.0))
                    self.var_expo.set(data.get("expo", 2.5))
                    self.var_deadzone.set(data.get("deadzone", 50))
            except Exception as e:
                print(f"[!] Could not load config: {e}")
        self.mappings = defaults

    def save_profile(self):
        """Saves current mappings and settings to JSON."""
        data = {
            "mappings": self.mappings,
            "mouse_speed": self.var_mouse_speed.get(),
            "expo": self.var_expo.get(),
            "deadzone": self.var_deadzone.get()
        }
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save profile: {e}")

    def setup_ui(self):
        # Configure custom styling
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure("TProgressbar", thickness=14, troughcolor="#1e1f29", background="#00adb5")

        # ---------------- BRAND HEADER ----------------
        brand_bar = tk.Frame(self, bg="#12131c", padx=12)
        brand_bar.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(
            brand_bar,
            text="Universal RC Gamepad Configurator · v4",
            font=("Segoe UI", 11, "bold"),
            fg="#edf2f4",
            bg="#12131c",
        ).pack(side="left")
        tk.Label(
            brand_bar,
            text="by ARKADIP",
            font=("Segoe UI", 9, "italic"),
            fg="#525c70",
            bg="#12131c",
        ).pack(side="right", padx=(8, 0))

        # ---------------- TOP CONNECTION BAR ----------------
        top_frame = tk.Frame(self, bg="#1a1c24", pady=8, padx=12, relief="ridge", bd=1)
        top_frame.pack(fill="x", padx=10, pady=(10, 5))

        tk.Label(top_frame, text="COM Port:", font=("Segoe UI", 10, "bold"), fg="#edf2f4", bg="#1a1c24").pack(side="left", padx=(0, 5))
        self.combo_ports = ttk.Combobox(top_frame, width=16, state="readonly")
        self.combo_ports.pack(side="left", padx=(0, 6))

        btn_refresh = tk.Button(top_frame, text="↻ Refresh", bg="#2b2d42", fg="#edf2f4", command=self.refresh_ports)
        btn_refresh.pack(side="left", padx=(0, 10))

        tk.Label(top_frame, text="Baud:", font=("Segoe UI", 10, "bold"), fg="#edf2f4", bg="#1a1c24").pack(side="left", padx=(5, 3))
        self.combo_baud = ttk.Combobox(top_frame, values=["115200", "57600", "9600"], width=8, state="readonly")
        self.combo_baud.set("115200")
        self.combo_baud.pack(side="left", padx=(0, 12))

        self.btn_connect = tk.Button(top_frame, text="CONNECT", font=("Segoe UI", 10, "bold"),
                                     bg="#2b9348", fg="#ffffff", padx=10, command=self.toggle_connection)
        self.btn_connect.pack(side="left", padx=(0, 12))

        self.conn_status_label = tk.Label(top_frame, text="● Disconnected", font=("Segoe UI", 10, "bold"),
                                          fg="#e63946", bg="#1a1c24")
        self.conn_status_label.pack(side="left", padx=(0, 15))

        self.fps_label = tk.Label(top_frame, text="Rate: 0.0 Hz", font=("Segoe UI", 10),
                                  fg="#8d99ae", bg="#1a1c24")
        self.fps_label.pack(side="right", padx=5)

        chk_emulation = tk.Checkbutton(top_frame, text="Enable Emulation", variable=self.is_emulation_enabled,
                                       font=("Segoe UI", 10, "bold"), fg="#4cc9f0", bg="#1a1c24",
                                       selectcolor="#1a1c24", activebackground="#1a1c24", activeforeground="#4cc9f0")
        chk_emulation.pack(side="right", padx=10)

        # ---------------- LIVE TELEMETRY GAUGES ----------------
        gauge_box = tk.LabelFrame(self, text=" Live Receiver Signals (1000 - 2000 us) ",
                                  font=("Segoe UI", 9, "bold"), fg="#8d99ae", bg="#161822", padx=10, pady=5)
        gauge_box.pack(fill="x", padx=10, pady=5)

        g_grid = tk.Frame(gauge_box, bg="#161822")
        g_grid.pack(fill="x")

        # 4 Sticks + 2 Switches
        gauges_info = [
            ("T (Throttle)", "t", 0, 0),
            ("Y (Yaw)",      "y", 0, 1),
            ("P (Pitch)",    "p", 1, 0),
            ("R (Roll)",     "r", 1, 1),
        ]

        for label_text, key, row, col in gauges_info:
            cell = tk.Frame(g_grid, bg="#161822")
            cell.grid(row=row, column=col, padx=15, pady=3, sticky="ew")
            g_grid.columnconfigure(col, weight=1)

            lbl = tk.Label(cell, text=f"{label_text}:", font=("Segoe UI", 9, "bold"), fg="#edf2f4", bg="#161822", width=12, anchor="w")
            lbl.pack(side="left")

            pb = ttk.Progressbar(cell, orient="horizontal", mode="determinate", length=140, maximum=1000)
            pb.pack(side="left", padx=5, fill="x", expand=True)
            self.gauge_bars[key] = pb

            v_lbl = tk.Label(cell, text="1500", font=("Consolas", 9), fg="#4cc9f0", bg="#161822", width=5)
            v_lbl.pack(side="right")
            self.lbl_gauge_vals[key] = v_lbl

        # Switch status row
        sw_cell = tk.Frame(gauge_box, bg="#161822")
        sw_cell.pack(fill="x", pady=(4, 2))

        self.lbl_sw1 = tk.Label(sw_cell, text="SW1 (CH5): OFF", font=("Segoe UI", 9, "bold"), fg="#8d99ae", bg="#161822")
        self.lbl_sw1.pack(side="left", padx=25)

        self.lbl_sw2 = tk.Label(sw_cell, text="SW2 (CH6): OFF", font=("Segoe UI", 9, "bold"), fg="#8d99ae", bg="#161822")
        self.lbl_sw2.pack(side="left", padx=25)

        self.lbl_dual = tk.Label(sw_cell, text="DUAL (CH7): OFF", font=("Segoe UI", 9, "bold"), fg="#8d99ae", bg="#161822")
        self.lbl_dual.pack(side="left", padx=25)

        # ---------------- CHANNEL MAPPING TABLE ----------------
        table_frame = tk.LabelFrame(self, text=" Channel Mapping Configuration (10 Sub-Channels) ",
                                    font=("Segoe UI", 10, "bold"), fg="#4cc9f0", bg="#161822", padx=10, pady=8)
        table_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Canvas with Scrollbar for mappings
        canvas = tk.Canvas(table_frame, bg="#161822", highlightthickness=0)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg="#161822")

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Populate Rows
        current_group = ""
        row_idx = 0

        for ch in CHANNEL_DEFS:
            ch_id = ch["id"]
            group = ch["group"]

            # Section Header
            if group != current_group:
                current_group = group
                sec_header = tk.Label(scrollable_frame, text=f"• {group}", font=("Segoe UI", 10, "bold"),
                                      fg="#f72585", bg="#161822", anchor="w")
                sec_header.grid(row=row_idx, column=0, columnspan=5, sticky="w", pady=(8, 3), padx=5)
                row_idx += 1

            # Row container
            row_frame = tk.Frame(scrollable_frame, bg="#1f222e", pady=4, padx=8, relief="solid", bd=1)
            row_frame.grid(row=row_idx, column=0, columnspan=5, sticky="ew", pady=2, padx=4)
            scrollable_frame.columnconfigure(0, weight=1)

            # Channel Active Indicator Dot
            dot = tk.Label(row_frame, text="●", font=("Segoe UI", 11), fg="#495057", bg="#1f222e")
            dot.pack(side="left", padx=(0, 6))

            # Channel Label & Condition
            ch_name_lbl = tk.Label(row_frame, text=ch["name"], font=("Segoe UI", 9, "bold"),
                                   fg="#edf2f4", bg="#1f222e", width=14, anchor="w")
            ch_name_lbl.pack(side="left")

            ch_src_lbl = tk.Label(row_frame, text=f"({ch['source']})", font=("Consolas", 8),
                                  fg="#8d99ae", bg="#1f222e", width=12, anchor="w")
            ch_src_lbl.pack(side="left")

            # Assigned Action Display Box
            current_action = self.mappings.get(ch_id, ch["default"])
            action_box = tk.Label(row_frame, text=current_action.get("label", "Unassigned"),
                                  font=("Segoe UI", 9, "bold"), fg="#ffffff", bg="#2b2d42",
                                  padx=10, pady=3, width=22, relief="sunken", bd=1)
            action_box.pack(side="left", padx=10)

            # Register Button
            btn_reg = tk.Button(
                row_frame,
                text="REGISTER",
                font=("Segoe UI", 8, "bold"),
                bg="#3a86ff",
                fg="#ffffff",
                padx=8,
                pady=1,
                cursor="hand2",
                command=lambda cid=ch_id, cname=ch["name"]: self.open_register_dialog(cid, cname)
            )
            btn_reg.pack(side="left", padx=5)

            # Clear Button
            btn_clr = tk.Button(
                row_frame,
                text="Clear",
                font=("Segoe UI", 8),
                bg="#343a40",
                fg="#ced4da",
                padx=6,
                pady=1,
                cursor="hand2",
                command=lambda cid=ch_id: self.clear_channel_mapping(cid)
            )
            btn_clr.pack(side="left", padx=2)

            self.channel_rows[ch_id] = {
                "dot": dot,
                "action_box": action_box,
                "row_frame": row_frame
            }

            row_idx += 1

        # ---------------- BOTTOM SETTINGS BAR ----------------
        bottom_frame = tk.Frame(self, bg="#1a1c24", pady=6, padx=12, relief="ridge", bd=1)
        bottom_frame.pack(fill="x", padx=10, pady=(5, 10))

        # Mouse Speed Slider
        tk.Label(bottom_frame, text="Mouse Speed:", font=("Segoe UI", 9, "bold"), fg="#edf2f4", bg="#1a1c24").pack(side="left", padx=(0, 4))
        scale_speed = tk.Scale(bottom_frame, from_=2.0, to=30.0, resolution=1.0, orient="horizontal",
                               variable=self.var_mouse_speed, bg="#1a1c24", fg="#4cc9f0", highlightthickness=0,
                               length=100, command=lambda e: self.save_profile())
        scale_speed.pack(side="left", padx=(0, 15))

        # Expo Curve Slider
        tk.Label(bottom_frame, text="Expo (Taper):", font=("Segoe UI", 9, "bold"), fg="#edf2f4", bg="#1a1c24").pack(side="left", padx=(0, 4))
        scale_expo = tk.Scale(bottom_frame, from_=1.0, to=3.5, resolution=0.1, orient="horizontal",
                              variable=self.var_expo, bg="#1a1c24", fg="#4cc9f0", highlightthickness=0,
                              length=90, command=lambda e: self.save_profile())
        scale_expo.pack(side="left", padx=(0, 15))

        # Deadzone Slider
        tk.Label(bottom_frame, text="Deadzone:", font=("Segoe UI", 9, "bold"), fg="#edf2f4", bg="#1a1c24").pack(side="left", padx=(0, 4))
        scale_dz = tk.Scale(bottom_frame, from_=20, to=120, resolution=5, orient="horizontal",
                            variable=self.var_deadzone, bg="#1a1c24", fg="#4cc9f0", highlightthickness=0,
                            length=80, command=lambda e: self.save_profile())
        scale_dz.pack(side="left", padx=(0, 15))

        # Profile Buttons
        btn_reset = tk.Button(bottom_frame, text="Reset Defaults", bg="#495057", fg="#ffffff", command=self.reset_defaults)
        btn_reset.pack(side="right", padx=5)

        # Subtle Attribution Strip
        tk.Label(
            self,
            text="Created by ARKADIP · Co-developed with Antigravity",
            font=("Segoe UI", 8),
            fg="#525c70",
            bg="#12131c",
        ).pack(side="bottom", pady=(0, 4))

    def refresh_ports(self):
        """Refreshes the COM ports list in the dropdown."""
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.combo_ports["values"] = ports
        if ports:
            self.combo_ports.set(ports[0])
        else:
            self.combo_ports.set("No Ports Found")

    def toggle_connection(self):
        if not self.is_connected:
            port = self.combo_ports.get()
            if not port or "No Ports" in port:
                messagebox.showwarning("Warning", "Please select a valid COM port!")
                return

            baud = int(self.combo_baud.get())
            try:
                self.ser = serial.Serial(port, baud, timeout=0.1)
                self.ser.reset_input_buffer()
                self.is_connected = True
                self.stop_event.clear()

                self.btn_connect.config(text="DISCONNECT", bg="#d90429")
                self.conn_status_label.config(text=f"● Connected ({port})", fg="#2ec4b6")

                # Start background serial worker
                self.serial_thread = threading.Thread(target=self.serial_worker, daemon=True)
                self.serial_thread.start()

            except Exception as e:
                messagebox.showerror("Connection Error", f"Could not open {port}:\n{e}")
        else:
            self.disconnect_serial()

    def disconnect_serial(self):
        self.stop_event.set()
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None

        self.is_connected = False
        self.release_all_inputs()
        self.btn_connect.config(text="CONNECT", bg="#2b9348")
        self.conn_status_label.config(text="● Disconnected", fg="#e63946")
        self.fps_label.config(text="Rate: 0.0 Hz")

    def open_register_dialog(self, channel_id, channel_name):
        current = self.mappings.get(channel_id, {})

        def on_registered(new_action):
            self.mappings[channel_id] = new_action
            if channel_id in self.channel_rows:
                self.channel_rows[channel_id]["action_box"].config(text=new_action.get("label", "Unassigned"))
            self.save_profile()

        RegisterDialog(self, channel_name, current, on_registered)

    def clear_channel_mapping(self, channel_id):
        self.mappings[channel_id] = {"type": "none", "label": "Unassigned"}
        if channel_id in self.channel_rows:
            self.channel_rows[channel_id]["action_box"].config(text="Unassigned")
        self.save_profile()

    def reset_defaults(self):
        if messagebox.askyesno("Reset", "Reset all channel mappings to standard defaults?"):
            self.mappings = {ch["id"]: ch["default"] for ch in CHANNEL_DEFS}
            for ch in CHANNEL_DEFS:
                cid = ch["id"]
                if cid in self.channel_rows:
                    self.channel_rows[cid]["action_box"].config(text=ch["default"]["label"])
            self.save_profile()

    def serial_worker(self):
        """Background thread reading receiver serial stream and executing inputs."""
        packet_count = 0
        fps_start = time.time()
        fps_val = 0.0

        while not self.stop_event.is_set():
            if not self.ser or not self.ser.is_open:
                break

            try:
                raw_line = self.ser.readline()
                if not raw_line:
                    continue

                line = raw_line.decode('utf-8', errors='ignore').strip()
                match = TELEMETRY_REGEX.search(line)
                if not match:
                    continue

                t = int(match.group('t'))
                y = int(match.group('y'))
                p = int(match.group('p'))
                r = int(match.group('r'))
                ch5 = int(match.group('ch5'))
                ch6 = int(match.group('ch6'))
                ch7 = int(match.group('ch7'))

                packet_count += 1
                now = time.time()
                if now - fps_start >= 1.0:
                    fps_val = packet_count / (now - fps_start)
                    packet_count = 0
                    fps_start = now

                # Execute Emulation if enabled
                active_channels = set()
                if self.is_emulation_enabled.get():
                    active_channels = self.execute_emulation(t, y, p, r, ch5, ch6, ch7)

                # Send telemetry data to UI thread queue
                if not self.telemetry_queue.full():
                    self.telemetry_queue.put_nowait({
                        "t": t, "y": y, "p": p, "r": r,
                        "ch5": ch5, "ch6": ch6, "ch7": ch7,
                        "fps": fps_val,
                        "active": active_channels
                    })

            except Exception:
                break

        self.release_all_inputs()

    def execute_emulation(self, t, y, p, r, ch5, ch6, ch7):
        """Processes channel conditions and triggers mapped Keys/Mouse actions."""
        deadzone = self.var_deadzone.get()
        expo = self.var_expo.get()
        mouse_speed = self.var_mouse_speed.get()

        # Compute states and deflection intensity for 10 sub-channels
        sub_states = {
            "throttle_up":   max(0.0, min(1.0, (t - (1500 + deadzone)) / (500.0 - deadzone))) if t > (1500 + deadzone) else 0.0,
            "throttle_down": max(0.0, min(1.0, ((1500 - deadzone) - t) / (500.0 - deadzone))) if t < (1500 - deadzone) else 0.0,
            "yaw_left":      max(0.0, min(1.0, ((1500 - deadzone) - y) / (500.0 - deadzone))) if y < (1500 - deadzone) else 0.0,
            "yaw_right":     max(0.0, min(1.0, (y - (1500 + deadzone)) / (500.0 - deadzone))) if y > (1500 + deadzone) else 0.0,
            "pitch_up":      max(0.0, min(1.0, (p - (1500 + deadzone)) / (500.0 - deadzone))) if p > (1500 + deadzone) else 0.0,
            "pitch_down":    max(0.0, min(1.0, ((1500 - deadzone) - p) / (500.0 - deadzone))) if p < (1500 - deadzone) else 0.0,
            "roll_left":     max(0.0, min(1.0, ((1500 - deadzone) - r) / (500.0 - deadzone))) if r < (1500 - deadzone) else 0.0,
            "roll_right":    max(0.0, min(1.0, (r - (1500 + deadzone)) / (500.0 - deadzone))) if r > (1500 + deadzone) else 0.0,
            "aux_sw1":       1.0 if ch5 else 0.0,
            "aux_sw2":       1.0 if ch6 else 0.0
        }

        active_sub_channels = {cid for cid, val in sub_states.items() if val > 0.0}

        # Track which keys and mouse buttons should be held
        keys_to_hold = set()
        mouse_buttons_to_hold = set()
        mouse_dx = 0.0
        mouse_dy = 0.0

        for ch_id, intensity in sub_states.items():
            if intensity <= 0.0:
                continue

            action = self.mappings.get(ch_id, {})
            atype = action.get("type", "none")

            if atype == "key":
                keys_to_hold.add(action["code"])

            elif atype == "mouse_move":
                direction = action.get("direction", "none")
                speed = (intensity ** expo) * mouse_speed
                if direction == "up":
                    mouse_dy -= speed
                elif direction == "down":
                    mouse_dy += speed
                elif direction == "left":
                    mouse_dx -= speed
                elif direction == "right":
                    mouse_dx += speed

            elif atype == "mouse_click":
                mouse_buttons_to_hold.add(action["button"])

        # 1. Update Keyboard keys (Hold down state)
        for key in keys_to_hold:
            if key not in self.held_keys:
                try:
                    pydirectinput.keyDown(key)
                except Exception:
                    pass
                self.held_keys.add(key)

        for key in list(self.held_keys):
            if key not in keys_to_hold:
                try:
                    pydirectinput.keyUp(key)
                except Exception:
                    pass
                self.held_keys.discard(key)

        # 2. Update Mouse movement
        self.mouse_accum_x += mouse_dx
        self.mouse_accum_y += mouse_dy
        step_x = int(self.mouse_accum_x)
        step_y = int(self.mouse_accum_y)
        self.mouse_accum_x -= step_x
        self.mouse_accum_y -= step_y

        if step_x != 0 or step_y != 0:
            ctypes.windll.user32.mouse_event(MOUSEEVENTF_MOVE, step_x, step_y, 0, 0)

        # 3. Update Mouse Clicks (Left, Right, Middle)
        button_flags = {
            "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
            "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
            "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)
        }

        for btn in mouse_buttons_to_hold:
            if btn not in self.mouse_buttons_held and btn in button_flags:
                down_flag, _ = button_flags[btn]
                ctypes.windll.user32.mouse_event(down_flag, 0, 0, 0, 0)
                self.mouse_buttons_held.add(btn)

        for btn in list(self.mouse_buttons_held):
            if btn not in mouse_buttons_to_hold and btn in button_flags:
                _, up_flag = button_flags[btn]
                ctypes.windll.user32.mouse_event(up_flag, 0, 0, 0, 0)
                self.mouse_buttons_held.discard(btn)

        return active_sub_channels

    def release_all_inputs(self):
        """Releases all keys and mouse buttons safely."""
        for key in list(self.held_keys):
            try:
                pydirectinput.keyUp(key)
            except Exception:
                pass
        self.held_keys.clear()

        button_flags = {
            "left": MOUSEEVENTF_LEFTUP,
            "right": MOUSEEVENTF_RIGHTUP,
            "middle": MOUSEEVENTF_MIDDLEUP
        }
        for btn in list(self.mouse_buttons_held):
            if btn in button_flags:
                ctypes.windll.user32.mouse_event(button_flags[btn], 0, 0, 0, 0)
        self.mouse_buttons_held.clear()

    def update_telemetry_ui(self):
        """Consumes latest telemetry queue data and updates GUI elements."""
        latest_data = None
        while not self.telemetry_queue.empty():
            try:
                latest_data = self.telemetry_queue.get_nowait()
            except queue.Empty:
                break

        if latest_data:
            # Update Gauges (clamp between 1000 and 2000, mapped to 0-1000)
            for k in ("t", "y", "p", "r"):
                val = latest_data[k]
                self.gauge_bars[k]["value"] = max(0, min(1000, val - 1000))
                self.lbl_gauge_vals[k].config(text=str(val))

            # Update Switches
            ch5 = latest_data["ch5"]
            ch6 = latest_data["ch6"]
            ch7 = latest_data["ch7"]

            self.lbl_sw1.config(text=f"SW1 (CH5): {'ON' if ch5 else 'OFF'}", fg="#2ec4b6" if ch5 else "#8d99ae")
            self.lbl_sw2.config(text=f"SW2 (CH6): {'ON' if ch6 else 'OFF'}", fg="#2ec4b6" if ch6 else "#8d99ae")
            self.lbl_dual.config(text=f"DUAL (CH7): {'ON' if ch7 else 'OFF'}", fg="#f72585" if ch7 else "#8d99ae")

            self.fps_label.config(text=f"Rate: {latest_data['fps']:4.1f} Hz")

            # Update channel activity dots
            active_set = latest_data.get("active", set())
            for ch_id, row in self.channel_rows.items():
                if ch_id in active_set:
                    row["dot"].config(fg="#00ff87")  # Bright Neon Green
                    row["row_frame"].config(bg="#272c3d")
                else:
                    row["dot"].config(fg="#495057")  # Inactive Grey
                    row["row_frame"].config(bg="#1f222e")

        # Schedule next tick
        self.after(40, self.update_telemetry_ui)


def main():
    app = RCBridgeApp()
    try:
        app.mainloop()
    finally:
        app.disconnect_serial()


if __name__ == "__main__":
    main()
