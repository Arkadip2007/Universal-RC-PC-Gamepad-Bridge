"""Animated bottom contextual drawer sliding smoothly between Pill Editor and Channel Settings."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.models import RC_MAX, RC_MIN
from app.widgets.animated_button import AnimatedPillButton


class SlidingEditorDrawer(QFrame):
    """Animated contextual bottom drawer supporting Pill Edit Mode and Channel Settings Mode."""

    closedRequested = Signal()

    PILL_HEIGHT = 58
    CHANNEL_HEIGHT = 86

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SlidingDrawer")
        self.setStyleSheet(
            "QFrame#SlidingDrawer { background-color: #0A1224; border: 1.5px solid #22D3EE; border-radius: 12px; }"
        )
        self._target_h = 0
        self._mode: str = "closed"  # "closed" | "pill" | "channel"

        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(195)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_finished)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        outer.addWidget(self.stack)

        self._build_pill_page()
        self._build_channel_page()

        self.setMaximumHeight(0)
        self.setVisible(False)

    def _build_pill_page(self) -> None:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        insp = QHBoxLayout(page)
        insp.setContentsMargins(12, 8, 12, 8)
        insp.setSpacing(6)

        self.insp_title = QLabel("CH-1")
        self.insp_title.setStyleSheet("color: #7DD3FC; font-weight: 800; border: none;")
        insp.addWidget(self.insp_title)

        self.insp_key_btn = AnimatedPillButton("Key", variant="active", radius=7.0)
        self.insp_key_btn.setFixedHeight(28)
        self.insp_key_btn.setMinimumWidth(100)

        self.insp_mode_combo = QComboBox()
        self.insp_mode_combo.addItem("Hold", "hold")
        self.insp_mode_combo.addItem("Tap", "tap")
        self.insp_mode_combo.setMinimumWidth(68)

        self.insp_tap_delay_spin = QSpinBox()
        self.insp_tap_delay_spin.setRange(15, 600000)
        self.insp_tap_delay_spin.setSingleStep(50)
        self.insp_tap_delay_spin.setPrefix("Delay ")
        self.insp_tap_delay_spin.setSuffix(" ms")
        self.insp_tap_delay_spin.setValue(1000)
        self.insp_tap_delay_spin.setMinimumWidth(112)
        self.insp_tap_delay_spin.setToolTip("Interval between repeated taps in ms (1000 ms = 1 sec)")
        self.insp_tap_delay_spin.setVisible(False)

        self.insp_tap_count_spin = QSpinBox()
        self.insp_tap_count_spin.setRange(0, 9999)
        self.insp_tap_count_spin.setSpecialValueText("∞ Loop")
        self.insp_tap_count_spin.setSuffix("x Taps")
        self.insp_tap_count_spin.setValue(0)
        self.insp_tap_count_spin.setMinimumWidth(90)
        self.insp_tap_count_spin.setToolTip(
            "Tap count per entry: ∞ Loop (continuous repeat while active) or exact 1..9999 taps"
        )
        self.insp_tap_count_spin.setVisible(False)

        self.insp_speed_spin = QSpinBox()
        self.insp_speed_spin.setRange(1, 60)
        self.insp_speed_spin.setPrefix("Max ")
        self.insp_speed_spin.setMinimumWidth(78)
        self.insp_speed_spin.setVisible(False)

        self.insp_curve_btn = AnimatedPillButton("∿ Curve Graph", variant="cyan", radius=8.0)
        self.insp_curve_btn.setFixedSize(112, 29)
        self.insp_curve_btn.setToolTip("Open interactive Mouse Speed Curve Graph popup")
        self.insp_curve_btn.setVisible(False)

        self.insp_prop_chk = QCheckBox("Curve")
        self.insp_prop_chk.setStyleSheet("border: none;")
        self.insp_prop_chk.setToolTip("Use curve-scaled mouse speed (uncheck for constant speed)")
        self.insp_prop_chk.setVisible(False)

        self.insp_min_spin = QSpinBox()
        self.insp_min_spin.setRange(RC_MIN, RC_MAX - 10)
        self.insp_min_spin.setSingleStep(10)
        self.insp_min_spin.setPrefix("Min ")
        self.insp_min_spin.setMinimumWidth(76)

        self.insp_max_spin = QSpinBox()
        self.insp_max_spin.setRange(RC_MIN + 10, RC_MAX)
        self.insp_max_spin.setSingleStep(10)
        self.insp_max_spin.setPrefix("Max ")
        self.insp_max_spin.setMinimumWidth(76)

        self.insp_color_btn = AnimatedPillButton("Color", variant="secondary", radius=7.0, shimmer_on_hover=False)
        self.insp_color_btn.setFixedSize(82, 28)
        self.insp_color_btn.set_swatch_color("#38BDF8")
        self.insp_color_btn.setToolTip("Choose any custom color from RGB/HSV Color Picker")

        self.insp_enabled_chk = QCheckBox("On")
        self.insp_enabled_chk.setStyleSheet("border: none;")

        self.insp_del_btn = AnimatedPillButton("Del", variant="danger", radius=7.0, shimmer_on_hover=False)
        self.insp_del_btn.setFixedSize(46, 28)

        pill_close_btn = AnimatedPillButton("✕", variant="secondary", radius=7.0, shimmer_on_hover=False)
        pill_close_btn.setFixedSize(28, 28)
        pill_close_btn.setToolTip("Hide drawer (or click empty workspace)")
        pill_close_btn.clicked.connect(self.closedRequested.emit)

        self.pill_controls = [
            self.insp_key_btn,
            self.insp_mode_combo,
            self.insp_tap_delay_spin,
            self.insp_tap_count_spin,
            self.insp_speed_spin,
            self.insp_curve_btn,
            self.insp_prop_chk,
            self.insp_min_spin,
            self.insp_max_spin,
            self.insp_color_btn,
            self.insp_enabled_chk,
            self.insp_del_btn,
        ]
        insp.addStretch(1)
        for w in self.pill_controls:
            insp.addWidget(w)
        insp.addWidget(pill_close_btn)
        self.stack.addWidget(page)

    def _build_channel_page(self) -> None:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(12, 8, 12, 8)
        vbox.setSpacing(5)

        row1 = QHBoxLayout()
        row1.setSpacing(8)

        self.ch_code_lbl = QLabel("CH-1")
        self.ch_code_lbl.setStyleSheet(
            "background-color: #112244; color: #38BDF8; font-weight: 800; padding: 3px 8px; border-radius: 6px;"
        )
        self.ch_type_lbl = QLabel("HARDWARE ANALOG")
        self.ch_type_lbl.setStyleSheet("color: #7DD3FC; font-size: 10px; font-weight: 800;")

        name_lbl = QLabel("Name:")
        name_lbl.setStyleSheet("color: #93C5FD; font-weight: 600;")
        self.ch_name_edit = QLineEdit()
        self.ch_name_edit.setFixedSize(165, 28)
        self.ch_name_edit.setPlaceholderText("Channel name...")

        self.ch_enabled_chk = QCheckBox("On")
        self.ch_enabled_chk.setStyleSheet("border: none;")

        self.ch_up_btn = AnimatedPillButton("▲ Up", variant="secondary", radius=7.0, shimmer_on_hover=False)
        self.ch_up_btn.setFixedSize(62, 28)
        self.ch_down_btn = AnimatedPillButton("▼ Down", variant="secondary", radius=7.0, shimmer_on_hover=False)
        self.ch_down_btn.setFixedSize(70, 28)

        self.ch_edit_mix_btn = AnimatedPillButton("⚙ Mix-Up Rules...", variant="cyan", radius=8.0)
        self.ch_edit_mix_btn.setFixedSize(136, 29)
        self.ch_edit_mix_btn.setVisible(False)

        self.ch_del_btn = AnimatedPillButton("Delete Channel", variant="danger", radius=7.0, shimmer_on_hover=False)
        self.ch_del_btn.setFixedSize(118, 28)

        ch_close_btn = AnimatedPillButton("✕", variant="secondary", radius=7.0, shimmer_on_hover=False)
        ch_close_btn.setFixedSize(28, 28)
        ch_close_btn.setToolTip("Hide drawer (or click empty workspace)")
        ch_close_btn.clicked.connect(self.closedRequested.emit)

        row1.addWidget(self.ch_code_lbl)
        row1.addWidget(self.ch_type_lbl)
        row1.addWidget(name_lbl)
        row1.addWidget(self.ch_name_edit)
        row1.addWidget(self.ch_enabled_chk)
        row1.addStretch(1)
        row1.addWidget(self.ch_up_btn)
        row1.addWidget(self.ch_down_btn)
        row1.addWidget(self.ch_edit_mix_btn)
        row1.addWidget(self.ch_del_btn)
        row1.addWidget(ch_close_btn)
        vbox.addLayout(row1)

        self.ch_summary_lbl = QLabel("")
        self.ch_summary_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        vbox.addWidget(self.ch_summary_lbl)

        self.stack.addWidget(page)

    @property
    def mode(self) -> str:
        return self._mode

    def open_pill_mode(self, animate: bool = True) -> None:
        self._mode = "pill"
        self.stack.setCurrentIndex(0)
        self._animate_to(self.PILL_HEIGHT, animate=animate)

    def open_channel_mode(self, animate: bool = True) -> None:
        self._mode = "channel"
        self.stack.setCurrentIndex(1)
        self._animate_to(self.CHANNEL_HEIGHT, animate=animate)

    def dismiss(self, animate: bool = True) -> None:
        if self._mode == "closed" and not self.isVisible():
            return
        self._mode = "closed"
        self._animate_to(0, animate=animate)

    def _animate_to(self, target_h: int, animate: bool) -> None:
        self._target_h = target_h
        self._anim.stop()
        if target_h > 0:
            self.setVisible(True)
        if not animate:
            self.setMaximumHeight(target_h)
            if target_h == 0:
                self.setVisible(False)
            return
        self._anim.setStartValue(self.maximumHeight())
        self._anim.setEndValue(target_h)
        self._anim.start()

    def _on_anim_finished(self) -> None:
        if self._target_h == 0:
            self.setVisible(False)
