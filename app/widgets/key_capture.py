"""Interactive key, combo, mouse movement, and mouse click capture dialog."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.input_win32 import COMMON_KEY_CHOICES, normalize_key_spec

_QT_KEY_MAP: dict[int, str] = {
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Return: "Enter",
    Qt.Key.Key_Enter: "Enter",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Backtab: "Tab",
    Qt.Key.Key_Escape: "Esc",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Shift: "Shift",
    Qt.Key.Key_Control: "Ctrl",
    Qt.Key.Key_Alt: "Alt",
    Qt.Key.Key_CapsLock: "CapsLock",
    Qt.Key.Key_ScrollLock: "ScrollLock",
    Qt.Key.Key_Pause: "Pause",
    Qt.Key.Key_Up: "Up",
    Qt.Key.Key_Down: "Down",
    Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Right: "Right",
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Semicolon: ";",
    Qt.Key.Key_Equal: "=",
    Qt.Key.Key_Comma: ",",
    Qt.Key.Key_Minus: "-",
    Qt.Key.Key_Period: ".",
    Qt.Key.Key_Slash: "/",
    Qt.Key.Key_QuoteLeft: "`",
    Qt.Key.Key_BracketLeft: "[",
    Qt.Key.Key_Backslash: "\\",
    Qt.Key.Key_BracketRight: "]",
    Qt.Key.Key_Apostrophe: "'",
}

for _n in range(1, 13):
    _QT_KEY_MAP[getattr(Qt.Key, f"Key_F{_n}")] = f"F{_n}"
for _c in range(ord("A"), ord("Z") + 1):
    _QT_KEY_MAP[getattr(Qt.Key, f"Key_{chr(_c)}")] = chr(_c)
for _d in range(10):
    _QT_KEY_MAP[getattr(Qt.Key, f"Key_{_d}")] = str(_d)


def qt_event_to_key_spec(ev: QKeyEvent) -> str | None:
    """Convert a QKeyEvent (including optional modifiers) to a normalized key spec."""
    key = ev.key()
    if key == Qt.Key.Key_unknown:
        return None

    base = _QT_KEY_MAP.get(key)
    if base is None:
        return None

    mods = ev.modifiers()
    is_keypad = bool(mods & Qt.KeyboardModifier.KeypadModifier)
    if is_keypad and base in {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "+", "-", ".", "/"}:
        base = f"Num{base}"

    parts: list[str] = []
    if (mods & Qt.KeyboardModifier.ControlModifier) and base != "Ctrl":
        parts.append("Ctrl")
    if (mods & Qt.KeyboardModifier.ShiftModifier) and base != "Shift":
        parts.append("Shift")
    if (mods & Qt.KeyboardModifier.AltModifier) and base != "Alt":
        parts.append("Alt")
    parts.append(base)
    return normalize_key_spec("+".join(parts))


class KeyCaptureDialog(QDialog):
    """Carbon-Copper modal dialog capturing keyboard keys or mouse actions."""

    def __init__(self, current_key: str = "W", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Bind Keyboard Key or Mouse Action")
        self.setModal(True)
        self.setMinimumWidth(530)
        self.selected_key = normalize_key_spec(current_key)
        self.setStyleSheet("QDialog { background-color: #12141B; color: #F1F5F9; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        title = QLabel("Press ANY key/combo on your keyboard, or pick a Mouse action below:")
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 13px; font-weight: 700; color: #F8FAFC;")
        layout.addWidget(title)

        self.capture_box = QLabel(self.selected_key)
        self.capture_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.capture_box.setMinimumHeight(74)
        self.capture_box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.capture_box.setStyleSheet(
            """
            QLabel {
                background-color: #0B0C10;
                border: 2px solid #FF6B2C;
                border-radius: 14px;
                color: #FFA66B;
                font-size: 24px;
                font-weight: 800;
                letter-spacing: 0.6px;
            }
            """
        )
        layout.addWidget(self.capture_box)

        move_hdr = QLabel("MOUSE MOVEMENT (AIM / CAMERA / CURSOR)")
        move_hdr.setStyleSheet("font-size: 10px; font-weight: 800; color: #A78BFA; letter-spacing: 0.8px;")
        layout.addWidget(move_hdr)

        move_row = QHBoxLayout()
        move_row.setSpacing(8)
        for label, val in (
            ("↑ Move Up", "Mouse Move Up"),
            ("↓ Move Down", "Mouse Move Down"),
            ("← Move Left", "Mouse Move Left"),
            ("→ Move Right", "Mouse Move Right"),
        ):
            btn = QPushButton(label)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #211936;
                    border: 1px solid #7C3AED;
                    border-radius: 8px;
                    padding: 8px 10px;
                    color: #DDD6FE;
                    font-size: 11px;
                    font-weight: 700;
                }
                QPushButton:hover { background-color: #4C1D95; border-color: #A78BFA; color: #FFFFFF; }
                """
            )
            btn.clicked.connect(lambda _chk=False, k=val: self._set_key(k))
            move_row.addWidget(btn)
        layout.addLayout(move_row)

        click_hdr = QLabel("MOUSE CLICKS & WHEEL")
        click_hdr.setStyleSheet("font-size: 10px; font-weight: 800; color: #94A3B8; letter-spacing: 0.8px;")
        layout.addWidget(click_hdr)

        click_row = QHBoxLayout()
        click_row.setSpacing(6)
        for label, val in (
            ("Left Click", "Mouse Left Click"),
            ("Right Click", "Mouse Right Click"),
            ("Middle Click", "Mouse Middle Click"),
            ("Scroll Up", "Mouse Scroll Up"),
            ("Scroll Down", "Mouse Scroll Down"),
        ):
            btn = QPushButton(label)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #1B1E28;
                    border: 1px solid #2A2E3D;
                    border-radius: 8px;
                    padding: 7px 8px;
                    color: #CBD5E1;
                    font-size: 11px;
                }
                QPushButton:hover { border-color: #FF6B2C; color: #FFFFFF; }
                """
            )
            btn.clicked.connect(lambda _chk=False, k=val: self._set_key(k))
            click_row.addWidget(btn)
        layout.addLayout(click_row)

        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        for label in ("Space", "Shift", "Ctrl", "Alt", "Tab", "Enter"):
            btn = QPushButton(label)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #181A22;
                    border: 1px solid #2A2E3D;
                    border-radius: 8px;
                    padding: 6px 10px;
                    color: #E2E8F0;
                    font-weight: 700;
                }
                QPushButton:hover { border-color: #FF8F40; color: #FFFFFF; }
                """
            )
            btn.clicked.connect(lambda _chk=False, k=label: self._set_key(k))
            key_row.addWidget(btn)
        layout.addLayout(key_row)

        combo_row = QHBoxLayout()
        combo_lbl = QLabel("Quick List:")
        combo_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self.combo = QComboBox()
        self.combo.addItems(COMMON_KEY_CHOICES)
        self.combo.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        idx = self.combo.findText(self.selected_key)
        if idx >= 0:
            self.combo.setCurrentIndex(idx)
        self.combo.currentTextChanged.connect(self._set_key)
        combo_row.addWidget(combo_lbl)
        combo_row.addWidget(self.combo, 1)
        layout.addLayout(combo_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cancel_btn.setStyleSheet("padding: 8px 16px; border-radius: 8px;")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Apply Binding")
        ok_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ok_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #FF6B2C;
                color: #FFFFFF;
                border: none;
                font-weight: 800;
                border-radius: 8px;
                padding: 8px 20px;
            }
            QPushButton:hover { background-color: #FF824D; }
            """
        )
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        self.capture_box.setFocus()

    def _set_key(self, spec: str) -> None:
        self.selected_key = normalize_key_spec(spec)
        self.capture_box.setText(self.selected_key)

    def event(self, ev: QEvent) -> bool:
        """Intercept Tab and all key presses before Qt focus navigation consumes them."""
        if ev.type() == QEvent.Type.KeyPress and isinstance(ev, QKeyEvent):
            spec = qt_event_to_key_spec(ev)
            if spec:
                self._set_key(spec)
                return True
        return super().event(ev)
