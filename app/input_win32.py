"""Windows game-compatible input injector using PyDirectInput and user32.mouse_event."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys
from pathlib import Path
from typing import Iterable

import pydirectinput

pydirectinput.FAILSAFE = False
pydirectinput.PAUSE = 0.0


def begin_high_res_timer() -> bool:
    """Request 1 ms Windows timer resolution to eliminate 15.6 ms wait jitter."""
    try:
        return int(ctypes.windll.winmm.timeBeginPeriod(1)) == 0
    except Exception:
        return False


def end_high_res_timer() -> None:
    """Release the 1 ms Windows timer resolution request."""
    try:
        ctypes.windll.winmm.timeEndPeriod(1)
    except Exception:
        pass

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

KEY_NAME_TO_PDI: dict[str, str] = {
    **{chr(c): chr(c).lower() for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): str(d) for d in range(10)},
    **{f"F{n}": f"f{n}" for n in range(1, 13)},
    "Space": "space",
    "Enter": "enter",
    "Tab": "tab",
    "Esc": "esc",
    "Backspace": "backspace",
    "Shift": "shift",
    "LShift": "shiftleft",
    "RShift": "shiftright",
    "Ctrl": "ctrl",
    "LCtrl": "ctrlleft",
    "RCtrl": "ctrlright",
    "Alt": "alt",
    "LAlt": "altleft",
    "RAlt": "altright",
    "CapsLock": "capslock",
    "ScrollLock": "scrolllock",
    "Pause": "pause",
    "Up": "up",
    "Down": "down",
    "Left": "left",
    "Right": "right",
    "Insert": "insert",
    "Delete": "delete",
    "Home": "home",
    "End": "end",
    "PageUp": "pageup",
    "PageDown": "pagedown",
    "Num*": "multiply",
    "Num+": "add",
    "Num-": "subtract",
    "Num.": "decimal",
    "Num/": "divide",
    ";": ";",
    "=": "=",
    ",": ",",
    "-": "-",
    ".": ".",
    "/": "/",
    "`": "`",
    "[": "[",
    "\\": "\\",
    "]": "]",
    "'": "'",
}

KEY_NAME_TO_VK: dict[str, int] = {
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): ord(str(d)) for d in range(10)},
    **{f"F{n}": 0x6F + n for n in range(1, 13)},
    "ScrollLock": 0x91,
    "Pause": 0x13,
}

MOUSE_BUTTON_FLAGS: dict[str, tuple[int, int]] = {
    "Mouse Left Click": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "Mouse Right Click": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "Mouse Middle Click": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

MOUSE_MOVE_DIRS: dict[str, tuple[int, int]] = {
    "Mouse Move Up": (0, -1),
    "Mouse Move Down": (0, 1),
    "Mouse Move Left": (-1, 0),
    "Mouse Move Right": (1, 0),
}

MOUSE_SCROLL_DIRS: dict[str, int] = {
    "Mouse Scroll Up": WHEEL_DELTA,
    "Mouse Scroll Down": -WHEEL_DELTA,
}

COMMON_KEY_CHOICES: list[str] = [
    "W", "A", "S", "D",
    "Q", "E", "R", "F", "C", "V", "G", "H", "X", "Z", "T", "B",
    "Space", "Shift", "Ctrl", "Alt", "Tab", "Enter", "Esc",
    "Up", "Down", "Left", "Right",
    "Insert", "Delete", "Home", "End", "PageUp", "PageDown",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
    "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
    "Mouse Move Up", "Mouse Move Down", "Mouse Move Left", "Mouse Move Right",
    "Mouse Left Click", "Mouse Right Click", "Mouse Middle Click",
    "Mouse Scroll Up", "Mouse Scroll Down",
]

HOTKEY_CHOICES: list[str] = ["F12", "F11", "F10", "F9", "ScrollLock", "Pause"]

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_user32.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_size_t]

_KEY_LOOKUP: dict[str, str] = {
    k.lower(): k
    for k in [
        *KEY_NAME_TO_PDI.keys(),
        *MOUSE_BUTTON_FLAGS.keys(),
        *MOUSE_MOVE_DIRS.keys(),
        *MOUSE_SCROLL_DIRS.keys(),
    ]
}
_KEY_LOOKUP.update({
    "mouse left": "Mouse Left Click",
    "mouse right": "Mouse Right Click",
    "mouse middle": "Mouse Middle Click",
})


def normalize_key_spec(spec: str) -> str:
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    if not parts:
        return "W"
    normalized = [_KEY_LOOKUP.get(p.lower(), p) for p in parts]
    return "+".join(normalized)


def split_combo(spec: str) -> list[str]:
    return [p.strip() for p in normalize_key_spec(spec).split("+") if p.strip()]


def is_mouse_move_action(spec: str) -> bool:
    return normalize_key_spec(spec) in MOUSE_MOVE_DIRS


def is_mouse_scroll_action(spec: str) -> bool:
    return normalize_key_spec(spec) in MOUSE_SCROLL_DIRS


def is_mouse_curve_action(spec: str) -> bool:
    """Return True if action supports Speed + Curve Graph (Mouse Move or Mouse Scroll)."""
    canon = normalize_key_spec(spec)
    return canon in MOUSE_MOVE_DIRS or canon in MOUSE_SCROLL_DIRS


def is_vk_down(key_name: str) -> bool:
    vk = KEY_NAME_TO_VK.get(_KEY_LOOKUP.get(key_name.lower(), key_name))
    if vk is None:
        return False
    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def resolve_pydirectinput_key(token: str) -> str | None:
    canon = _KEY_LOOKUP.get(token.lower(), token)
    return KEY_NAME_TO_PDI.get(canon)


def send_mouse_move(dx: int, dy: int) -> None:
    if dx == 0 and dy == 0:
        return
    _user32.mouse_event(
        MOUSEEVENTF_MOVE,
        ctypes.c_uint32(int(dx)).value,
        ctypes.c_uint32(int(dy)).value,
        0,
        0,
    )


def send_mouse_scroll(notches: int) -> None:
    """Emit discrete mouse wheel notches (+Up / -Down) compatible with Windows apps and games."""
    if notches == 0:
        return
    delta = ctypes.c_uint32(int(notches) * WHEEL_DELTA).value
    _user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)


def send_tokens(tokens: Iterable[str], press: bool) -> None:
    token_list = list(tokens)
    if not press:
        token_list = list(reversed(token_list))

    for tok in token_list:
        canon = _KEY_LOOKUP.get(tok.lower(), tok)
        if canon in MOUSE_BUTTON_FLAGS:
            down_flag, up_flag = MOUSE_BUTTON_FLAGS[canon]
            _user32.mouse_event(down_flag if press else up_flag, 0, 0, 0, 0)
        elif canon in MOUSE_SCROLL_DIRS:
            if press:
                delta = ctypes.c_uint32(MOUSE_SCROLL_DIRS[canon]).value
                _user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        else:
            pdi_key = resolve_pydirectinput_key(canon)
            if pdi_key:
                try:
                    if press:
                        pydirectinput.keyDown(pdi_key, _pause=False)
                    else:
                        pydirectinput.keyUp(pdi_key, _pause=False)
                except Exception:
                    pass


def is_running_as_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def launch_elevated_copy() -> bool:
    if getattr(sys, "frozen", False):
        exe = sys.executable
        params = ""
        cwd = str(Path(exe).resolve().parent)
    else:
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            pythonw = Path(exe).with_name("pythonw.exe")
            if pythonw.exists():
                exe = str(pythonw)
        main_script = str(Path(__file__).resolve().parent.parent / "main.py")
        params = f'"{main_script}"'
        cwd = str(Path(main_script).parent)

    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
    return int(rc) > 32
