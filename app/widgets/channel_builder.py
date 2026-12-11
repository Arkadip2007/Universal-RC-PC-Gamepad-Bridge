"""Create Channel & Programmable Mix-Up Builder Dialogs (Hardware Available vs Unlimited Mix-Up)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from app.input_win32 import is_mouse_curve_action
from app.models import (
    HARDWARE_BY_ID,
    HARDWARE_SPECS,
    RC_MAX,
    RC_MIN,
    ChannelConfig,
    MixCondition,
    MixRule,
    Profile,
    RangeBinding,
)
from app.widgets.animated_button import AnimatedPillButton
from app.widgets.key_capture import KeyCaptureDialog


class ThresholdRangeSlider(QWidget):
    """Interactive dual-handle Ocean-Blue range slider (1000–2000) for Mix-Up condition thresholds."""

    rangeChanged = Signal(int, int)

    def __init__(
        self,
        min_val: int = 1800,
        max_val: int = 2000,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._min = max(RC_MIN, min(RC_MAX, int(min_val)))
        self._max = max(self._min, min(RC_MAX, int(max_val)))
        self._drag_mode: str | None = None  # "min" | "max" | "band"
        self._hover_mode: str | None = None
        self._band_grab_offset = 0.0
        self._band_span = self._max - self._min

        self.setMinimumWidth(180)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Drag handles to adjust Min / Max; drag middle bar to slide entire window (hold Shift for 1-unit precision)")

    def values(self) -> tuple[int, int]:
        return self._min, self._max

    def set_range(self, min_val: int, max_val: int) -> None:
        lo = max(RC_MIN, min(RC_MAX, int(min_val)))
        hi = max(lo, min(RC_MAX, int(max_val)))
        if lo != self._min or hi != self._max:
            self._min = lo
            self._max = hi
            self.update()

    def _track_bounds(self) -> tuple[float, float]:
        pad = 11.0
        usable = max(24.0, float(self.width()) - 2.0 * pad)
        return pad, usable

    def _x_for(self, val: int) -> float:
        pad, usable = self._track_bounds()
        return pad + ((val - RC_MIN) / float(RC_MAX - RC_MIN)) * usable

    def _val_for(self, x: float, snap_step: int = 5) -> int:
        pad, usable = self._track_bounds()
        t = max(0.0, min(1.0, (x - pad) / usable))
        raw = RC_MIN + t * (RC_MAX - RC_MIN)
        if snap_step > 1:
            raw = round(raw / snap_step) * snap_step
        return max(RC_MIN, min(RC_MAX, int(round(raw))))

    def _pick_target(self, px: float) -> str:
        x_lo = self._x_for(self._min)
        x_hi = self._x_for(self._max)
        hit_r = 10.0
        d_lo = abs(px - x_lo)
        d_hi = abs(px - x_hi)
        if d_lo <= hit_r or d_hi <= hit_r:
            if abs(x_lo - x_hi) < 2.0:
                if self._max >= RC_MAX or px < x_lo:
                    return "min"
                return "max"
            return "min" if d_lo <= d_hi else "max"
        if x_lo < px < x_hi and (x_hi - x_lo) >= 16.0:
            return "band"
        return "min" if px < x_lo else "max"

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        px = event.position().x()
        target = self._pick_target(px)
        self._drag_mode = target
        step = 1 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 5

        if target == "band":
            self._band_grab_offset = px - self._x_for(self._min)
            self._band_span = self._max - self._min
        elif target == "min":
            new_lo = min(self._max, self._val_for(px, step))
            if new_lo != self._min:
                self._min = new_lo
                self.update()
                self.rangeChanged.emit(self._min, self._max)
        elif target == "max":
            new_hi = max(self._min, self._val_for(px, step))
            if new_hi != self._max:
                self._max = new_hi
                self.update()
                self.rangeChanged.emit(self._min, self._max)

        QToolTip.showText(event.globalPosition().toPoint(), f"{self._min} – {self._max}", self)
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        px = event.position().x()
        if self._drag_mode is None:
            new_hover = self._pick_target(px)
            if new_hover != self._hover_mode:
                self._hover_mode = new_hover
                self.update()
            super().mouseMoveEvent(event)
            return

        step = 1 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 5
        changed = False
        if self._drag_mode == "min":
            new_lo = min(self._max, self._val_for(px, step))
            if new_lo != self._min:
                self._min = new_lo
                changed = True
        elif self._drag_mode == "max":
            new_hi = max(self._min, self._val_for(px, step))
            if new_hi != self._max:
                self._max = new_hi
                changed = True
        elif self._drag_mode == "band":
            new_lo = self._val_for(px - self._band_grab_offset, step)
            new_lo = max(RC_MIN, min(RC_MAX - self._band_span, new_lo))
            new_hi = new_lo + self._band_span
            if new_lo != self._min or new_hi != self._max:
                self._min = new_lo
                self._max = new_hi
                changed = True

        if changed:
            self.update()
            self.rangeChanged.emit(self._min, self._max)
        QToolTip.showText(event.globalPosition().toPoint(), f"{self._min} – {self._max}", self)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_mode is not None:
            self._drag_mode = None
            QToolTip.hideText()
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_mode is not None:
            self._hover_mode = None
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pad, usable = self._track_bounds()
        cy = 11.0
        track_h = 6.0

        # Base dark recessed track
        painter.setPen(QPen(QColor("#1E3A5F"), 1.0))
        painter.setBrush(QColor("#050914"))
        painter.drawRoundedRect(int(pad), int(cy - track_h / 2), int(usable), int(track_h), 3, 3)

        # Subtle reference ticks (1000, 1250, 1500, 1750, 2000)
        tick_font = QFont(self.font())
        tick_font.setPointSize(7)
        painter.setFont(tick_font)
        for v in (1000, 1250, 1500, 1750, 2000):
            vx = self._x_for(v)
            is_mid = v == 1500
            painter.setPen(QPen(QColor("#22D3EE" if is_mid else "#1E3A5F"), 1.3 if is_mid else 1.0))
            painter.drawLine(QPointF(vx, cy - 5), QPointF(vx, cy + 5))
            if v in (1000, 1500, 2000):
                painter.setPen(QColor("#38BDF8" if is_mid else "#64748B"))
                tw = 28
                tx = vx - tw / 2.0
                if v == 1000:
                    tx = pad - 4
                elif v == 2000:
                    tx = pad + usable - tw + 4
                painter.drawText(int(tx), int(cy + 8), tw, 12, Qt.AlignmentFlag.AlignCenter, str(v))

        # Active illuminated range fill
        x_lo = self._x_for(self._min)
        x_hi = self._x_for(self._max)
        bar_w = max(4.0, x_hi - x_lo)
        grad = QLinearGradient(x_lo, cy, x_lo + bar_w, cy)
        grad.setColorAt(0.0, QColor("#0284C7"))
        grad.setColorAt(1.0, QColor("#22D3EE"))
        painter.setPen(QPen(QColor("#7DD3FC" if (self._drag_mode == "band" or self._hover_mode == "band") else "#38BDF8"), 1.1))
        painter.setBrush(grad)
        painter.drawRoundedRect(int(round(x_lo)), int(cy - track_h / 2), int(round(bar_w)), int(track_h), 3, 3)

        # Circular glowing handles for Min and Max
        for mode, hx in (("min", x_lo), ("max", x_hi)):
            active = self._drag_mode == mode or self._hover_mode == mode
            if active:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(34, 211, 238, 70))
                painter.drawEllipse(QPointF(hx, cy), 9.5, 9.5)
            painter.setPen(QPen(QColor("#38BDF8" if mode == "min" else "#22D3EE"), 2.0))
            painter.setBrush(QColor("#F0F9FF" if active else "#BAE6FD"))
            painter.drawEllipse(QPointF(hx, cy), 6.0 if active else 5.2, 6.0 if active else 5.2)


class _ConditionRowWidget(QFrame):
    """Editable single hardware input rule inside MixRuleEditorWidget."""

    def __init__(
        self,
        cond: MixCondition,
        on_changed,
        on_remove,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_changed = on_changed
        self._on_remove = on_remove
        self._cond_id = cond.id

        self.setStyleSheet(
            "QFrame { background-color: #091225; border: 1px solid #1E3A5F; border-radius: 9px; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 7, 10, 7)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)

        self.src_combo = QComboBox()
        self.src_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.src_combo.setMinimumWidth(210)
        for spec in HARDWARE_SPECS:
            tag = "ANA" if spec.hw_group == "analog" else "AUX"
            self.src_combo.addItem(f"{spec.code} · {spec.name} [{tag}]", spec.channel_id)
        idx = self.src_combo.findData(cond.source_hw)
        if idx >= 0:
            self.src_combo.setCurrentIndex(idx)
        self.src_combo.currentIndexChanged.connect(self._on_source_changed)

        self.trig_combo = QComboBox()
        self.trig_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.trig_combo.setMinimumWidth(156)
        self.trig_combo.addItem("Range / Hold", "range")
        self.trig_combo.addItem("Multi-Tap (+Hold)", "multi_tap")
        self.trig_combo.addItem("N-Tap Start/Stop", "latch_tap")
        t_idx = self.trig_combo.findData(cond.trigger)
        if t_idx >= 0:
            self.trig_combo.setCurrentIndex(t_idx)
        self.trig_combo.currentIndexChanged.connect(self._on_trigger_changed)

        self.rem_btn = AnimatedPillButton("✕", variant="danger", radius=6.0, shimmer_on_hover=False)
        self.rem_btn.setFixedSize(26, 26)
        self.rem_btn.setToolTip("Remove condition")
        self.rem_btn.clicked.connect(lambda: self._on_remove(self))

        top.addWidget(self.src_combo, 1)
        top.addWidget(self.trig_combo)
        top.addWidget(self.rem_btn)
        root.addLayout(top)

        range_row = QHBoxLayout()
        range_row.setSpacing(8)
        r_lbl = QLabel("Active Threshold:")
        r_lbl.setStyleSheet("color: #93C5FD; font-size: 11px; border: none;")

        self.min_spin = QSpinBox()
        self.min_spin.setRange(RC_MIN, RC_MAX)
        self.min_spin.setSingleStep(25)
        self.min_spin.setPrefix("Min ")
        self.min_spin.setValue(cond.min_val)
        self.min_spin.setFixedWidth(92)
        self.min_spin.valueChanged.connect(self._on_spin_changed)

        self.max_spin = QSpinBox()
        self.max_spin.setRange(RC_MIN, RC_MAX)
        self.max_spin.setSingleStep(25)
        self.max_spin.setPrefix("Max ")
        self.max_spin.setValue(cond.max_val)
        self.max_spin.setFixedWidth(92)
        self.max_spin.valueChanged.connect(self._on_spin_changed)

        self.range_slider = ThresholdRangeSlider(cond.min_val, cond.max_val, self)
        self.range_slider.rangeChanged.connect(self._on_slider_changed)

        range_row.addWidget(r_lbl)
        range_row.addWidget(self.min_spin)
        range_row.addWidget(self.max_spin)
        range_row.addWidget(self.range_slider, 1)
        root.addLayout(range_row)

        self.tap_row_widget = QWidget()
        self.tap_row_widget.setStyleSheet("background: transparent;")
        tap_row = QHBoxLayout(self.tap_row_widget)
        tap_row.setContentsMargins(0, 0, 0, 0)
        tap_row.setSpacing(8)

        self.start_lbl = QLabel("Taps to Start:")
        self.start_lbl.setStyleSheet("color: #7DD3FC; font-size: 11px; border: none;")
        self.start_spin = QSpinBox()
        self.start_spin.setRange(1, 100)
        self.start_spin.setSuffix("x")
        self.start_spin.setValue(cond.start_taps)
        self.start_spin.setMinimumWidth(72)
        self.start_spin.setToolTip("Number of quick entries (2=Double, 3=Triple, up to 100)")
        self.start_spin.valueChanged.connect(lambda: self._on_changed())

        self.stop_lbl = QLabel("Taps to Stop:")
        self.stop_lbl.setStyleSheet("color: #7DD3FC; font-size: 11px; border: none;")
        self.stop_spin = QSpinBox()
        self.stop_spin.setRange(1, 100)
        self.stop_spin.setSuffix("x")
        self.stop_spin.setValue(cond.stop_taps)
        self.stop_spin.setMinimumWidth(72)
        self.stop_spin.setToolTip("Number of taps to turn OFF this latched condition")
        self.stop_spin.valueChanged.connect(lambda: self._on_changed())

        gap_lbl = QLabel("Tap Window:")
        gap_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        self.gap_spin = QSpinBox()
        self.gap_spin.setRange(150, 3000)
        self.gap_spin.setSingleStep(50)
        self.gap_spin.setSuffix(" ms")
        self.gap_spin.setValue(cond.tap_gap_ms)
        self.gap_spin.setMinimumWidth(88)
        self.gap_spin.valueChanged.connect(lambda: self._on_changed())

        tap_row.addWidget(self.start_lbl)
        tap_row.addWidget(self.start_spin)
        tap_row.addWidget(self.stop_lbl)
        tap_row.addWidget(self.stop_spin)
        tap_row.addWidget(gap_lbl)
        tap_row.addWidget(self.gap_spin)
        tap_row.addStretch(1)
        root.addWidget(self.tap_row_widget)

        self._sync_trigger_visibility()

    def _on_spin_changed(self) -> None:
        lo = self.min_spin.value()
        hi = self.max_spin.value()
        if hi < lo:
            if self.sender() is self.min_spin:
                hi = lo
                self.max_spin.blockSignals(True)
                self.max_spin.setValue(hi)
                self.max_spin.blockSignals(False)
            else:
                lo = hi
                self.min_spin.blockSignals(True)
                self.min_spin.setValue(lo)
                self.min_spin.blockSignals(False)
        self.range_slider.set_range(lo, hi)
        self._on_changed()

    def _on_slider_changed(self, lo: int, hi: int) -> None:
        self.min_spin.blockSignals(True)
        self.max_spin.blockSignals(True)
        self.min_spin.setValue(lo)
        self.max_spin.setValue(hi)
        self.min_spin.blockSignals(False)
        self.max_spin.blockSignals(False)
        self._on_changed()

    def _on_source_changed(self) -> None:
        hw_id = int(self.src_combo.currentData())
        spec = HARDWARE_BY_ID.get(hw_id)
        if spec and spec.hw_group == "aux":
            self.min_spin.blockSignals(True)
            self.max_spin.blockSignals(True)
            self.min_spin.setValue(1800)
            self.max_spin.setValue(2000)
            self.min_spin.blockSignals(False)
            self.max_spin.blockSignals(False)
            self.range_slider.set_range(1800, 2000)
        self._on_changed()

    def _on_trigger_changed(self) -> None:
        self._sync_trigger_visibility()
        self._on_changed()

    def _sync_trigger_visibility(self) -> None:
        trig = str(self.trig_combo.currentData())
        is_tap = trig in ("multi_tap", "latch_tap")
        is_latch = trig == "latch_tap"
        self.tap_row_widget.setVisible(is_tap)
        self.stop_lbl.setVisible(is_latch)
        self.stop_spin.setVisible(is_latch)
        self.start_lbl.setText("Start Taps:" if is_latch else "Tap Count:")

    def to_condition(self) -> MixCondition:
        lo = self.min_spin.value()
        hi = max(lo, self.max_spin.value())
        return MixCondition(
            source_hw=int(self.src_combo.currentData()),
            trigger=str(self.trig_combo.currentData()),
            min_val=lo,
            max_val=hi,
            start_taps=self.start_spin.value(),
            stop_taps=self.stop_spin.value(),
            tap_gap_ms=self.gap_spin.value(),
            id=self._cond_id,
        ).normalized()


class MixRuleEditorWidget(QWidget):
    """Shared reusable builder/editor for Programmable Mix-Up conditions & conflict priority."""

    def __init__(self, rule: MixRule, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[_ConditionRowWidget] = []
        self._prev_used_hw: set[int] = set()
        self._initializing = True

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Combinator & Add Condition header
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        lbl = QLabel("Condition Logic:")
        lbl.setStyleSheet("color: #7DD3FC; font-weight: 700;")
        self.logic_combo = QComboBox()
        self.logic_combo.addItem("ALL Conditions Active (AND)", "AND")
        self.logic_combo.addItem("ANY Condition Active (OR)", "OR")
        self.logic_combo.setCurrentIndex(0 if rule.logic == "AND" else 1)

        add_cond_btn = AnimatedPillButton("+ Add Input Condition", variant="cyan", radius=7.0)
        add_cond_btn.setFixedSize(164, 29)
        add_cond_btn.clicked.connect(lambda: self.add_condition(MixCondition(source_hw=5)))

        top_bar.addWidget(lbl)
        top_bar.addWidget(self.logic_combo)
        top_bar.addStretch(1)
        top_bar.addWidget(add_cond_btn)
        root.addLayout(top_bar)

        # Mix-Up Output Type (Digital Switch ON/OFF vs Analog Stick Pass-Through)
        out_card = QFrame()
        out_card.setStyleSheet(
            "QFrame { background-color: #091225; border: 1px solid #1E3A5F; border-radius: 9px; }"
        )
        out_row = QHBoxLayout(out_card)
        out_row.setContentsMargins(10, 7, 10, 7)
        out_row.setSpacing(8)
        out_lbl = QLabel("Mix-Up Mode:")
        out_lbl.setStyleSheet("color: #7DD3FC; font-weight: 700; border: none;")

        self.mix_type_combo = QComboBox()
        self.mix_type_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mix_type_combo.addItem("Digital (Switch 1000 / 2000)", "digital")
        self.mix_type_combo.addItem("Analog (Follow Stick 1000–2000)", "analog")
        self.mix_type_combo.setCurrentIndex(1 if rule.analog_source_hw is not None else 0)
        self.mix_type_combo.currentIndexChanged.connect(self._on_mix_type_changed)

        self.analog_src_lbl = QLabel("Follow Stick:")
        self.analog_src_lbl.setStyleSheet("color: #BAE6FD; font-weight: 600; border: none;")
        self.analog_src_combo = QComboBox()
        self.analog_src_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for spec in HARDWARE_SPECS:
            if spec.hw_group == "analog":
                self.analog_src_combo.addItem(f"{spec.code} · {spec.name}", spec.channel_id)
        a_target = rule.analog_source_hw if rule.analog_source_hw in (1, 2, 3, 4) else 3
        a_idx = self.analog_src_combo.findData(a_target)
        if a_idx >= 0:
            self.analog_src_combo.setCurrentIndex(a_idx)
        self.analog_src_combo.currentIndexChanged.connect(self._on_mix_type_changed)

        self.analog_hint_lbl = QLabel("1500 idle · follows Stick")
        self.analog_hint_lbl.setStyleSheet("color: #22D3EE; font-size: 11px; border: none;")

        out_row.addWidget(out_lbl)
        out_row.addWidget(self.mix_type_combo, 1)
        out_row.addWidget(self.analog_src_lbl)
        out_row.addWidget(self.analog_src_combo, 1)
        out_row.addWidget(self.analog_hint_lbl)
        root.addWidget(out_card)

        # Scrollable conditions container
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(180)
        scroll.setMaximumHeight(250)
        scroll.setStyleSheet("QScrollArea { background-color: #050914; border: 1px solid #1B2D4F; border-radius: 10px; }")
        self._cond_container = QWidget()
        self._cond_container.setStyleSheet("background: transparent;")
        self._cond_layout = QVBoxLayout(self._cond_container)
        self._cond_layout.setContentsMargins(8, 8, 8, 8)
        self._cond_layout.setSpacing(7)
        self._cond_layout.addStretch(1)
        scroll.setWidget(self._cond_container)
        root.addWidget(scroll)

        # Conflict & Observation Priority Panel
        conf_card = QFrame()
        conf_card.setStyleSheet(
            "QFrame { background-color: #0E182E; border: 1px solid #1E3A5F; border-radius: 10px; }"
        )
        cf_v = QVBoxLayout(conf_card)
        cf_v.setContentsMargins(12, 10, 12, 10)
        cf_v.setSpacing(8)

        row_c = QHBoxLayout()
        row_c.setSpacing(10)
        c_lbl = QLabel("Parent Conflict Mode:")
        c_lbl.setStyleSheet("color: #7DD3FC; font-weight: 700; border: none;")
        self.conflict_combo = QComboBox()
        self.conflict_combo.addItem("Exclusive (Suppress Parents)", "exclusive")
        self.conflict_combo.addItem("Co-Exist (Keep Parents Active)", "coexist")
        self.conflict_combo.setCurrentIndex(0 if rule.conflict_mode == "exclusive" else 1)
        self.conflict_combo.currentIndexChanged.connect(self._sync_conflict_controls)

        self.obs_lbl = QLabel("Observe:")
        self.obs_lbl.setStyleSheet("color: #BAE6FD; font-weight: 600; border: none;")
        self.obs_spin = QSpinBox()
        self.obs_spin.setRange(0, 300)
        self.obs_spin.setSingleStep(5)
        self.obs_spin.setSuffix(" ms")
        self.obs_spin.setValue(rule.observation_ms)
        self.obs_spin.setMinimumWidth(84)
        self.obs_spin.setToolTip(
            "Small lookahead window (0–300 ms) to hold off individual switches until Mix-Up completes"
        )

        row_c.addWidget(c_lbl)
        row_c.addWidget(self.conflict_combo, 1)
        row_c.addWidget(self.obs_lbl)
        row_c.addWidget(self.obs_spin)
        cf_v.addLayout(row_c)

        # Selective Parent Suppression checkboxes (Checked = Block parent, Unchecked = Keep parent active)
        self.supp_wrap = QWidget()
        self.supp_wrap.setStyleSheet("background: transparent;")
        supp_row = QHBoxLayout(self.supp_wrap)
        supp_row.setContentsMargins(0, 0, 0, 0)
        supp_row.setSpacing(10)
        s_lbl = QLabel("Block Selected Parents:")
        s_lbl.setStyleSheet("color: #93C5FD; font-size: 11px; font-weight: 600; border: none;")
        s_lbl.setToolTip(
            "Checked = block this parent's own key while Mix-Up triggers; Unchecked = keep this parent working normally"
        )
        supp_row.addWidget(s_lbl)
        self._supp_checks: dict[int, QCheckBox] = {}
        for spec in HARDWARE_SPECS:
            chk = QCheckBox(spec.code)
            chk.setStyleSheet("border: none; font-size: 11px;")
            chk.toggled.connect(self._update_supp_hint)
            self._supp_checks[spec.channel_id] = chk
            supp_row.addWidget(chk)
        supp_row.addStretch(1)
        self.supp_hint_lbl = QLabel("")
        self.supp_hint_lbl.setStyleSheet("color: #22D3EE; font-size: 11px; font-weight: 600; border: none;")
        supp_row.addWidget(self.supp_hint_lbl)
        cf_v.addWidget(self.supp_wrap)

        root.addWidget(conf_card)

        for cond in rule.conditions:
            self.add_condition(cond)
        if not self._rows:
            self.add_condition(MixCondition(source_hw=5))

        used_hw = self._active_hw_sources()
        self._prev_used_hw = set(used_hw)
        init_supp = rule.effective_suppressed_hw_ids() if rule.conflict_mode == "exclusive" else set()
        for hid, chk in self._supp_checks.items():
            chk.blockSignals(True)
            chk.setVisible(hid in used_hw)
            chk.setChecked(hid in used_hw and hid in init_supp)
            chk.blockSignals(False)

        self._initializing = False
        self._sync_mix_type_controls()
        self._sync_conflict_controls()

    def _active_hw_sources(self) -> set[int]:
        used = {int(r.src_combo.currentData()) for r in self._rows}
        if self.mix_type_combo.currentData() == "analog":
            used.add(int(self.analog_src_combo.currentData()))
        return used

    def _sync_mix_type_controls(self) -> None:
        is_analog = self.mix_type_combo.currentData() == "analog"
        self.analog_src_lbl.setVisible(is_analog)
        self.analog_src_combo.setVisible(is_analog)
        self.analog_hint_lbl.setVisible(is_analog)

    def _on_mix_type_changed(self) -> None:
        self._sync_mix_type_controls()
        self._refresh_source_checks()

    def add_condition(self, cond: MixCondition) -> None:
        if len(self._rows) >= 8:
            return
        row = _ConditionRowWidget(cond, self._refresh_source_checks, self._remove_condition, self)
        self._rows.append(row)
        self._cond_layout.insertWidget(self._cond_layout.count() - 1, row)
        self._refresh_remove_buttons()
        self._refresh_source_checks()

    def _remove_condition(self, row: _ConditionRowWidget) -> None:
        if len(self._rows) <= 1:
            return
        self._rows.remove(row)
        self._cond_layout.removeWidget(row)
        row.deleteLater()
        self._refresh_remove_buttons()
        self._refresh_source_checks()

    def _refresh_remove_buttons(self) -> None:
        can_rem = len(self._rows) > 1
        for r in self._rows:
            r.rem_btn.setEnabled(can_rem)

    def _refresh_source_checks(self) -> None:
        if self._initializing:
            return
        used_hw = self._active_hw_sources()
        added_hw = used_hw - self._prev_used_hw
        is_excl = self.conflict_combo.currentData() == "exclusive"
        for hid, chk in self._supp_checks.items():
            chk.blockSignals(True)
            chk.setVisible(hid in used_hw)
            if hid not in used_hw:
                chk.setChecked(False)
            elif is_excl and hid in added_hw:
                chk.setChecked(True)
            chk.blockSignals(False)
        self._prev_used_hw = set(used_hw)
        self._update_supp_hint()

    def _update_supp_hint(self) -> None:
        if self._initializing:
            return
        used_hw = sorted(self._active_hw_sources())
        blocked = [f"CH-{hid}" for hid in used_hw if self._supp_checks[hid].isChecked()]
        kept = [f"CH-{hid}" for hid in used_hw if not self._supp_checks[hid].isChecked()]
        if not blocked:
            self.supp_hint_lbl.setText("0 blocked -> switches to Co-Exist on Apply")
            self.supp_hint_lbl.setStyleSheet("color: #FB923C; font-size: 11px; font-weight: 600; border: none;")
        elif not kept:
            self.supp_hint_lbl.setText(f"Blocking: {', '.join(blocked)}")
            self.supp_hint_lbl.setStyleSheet("color: #22D3EE; font-size: 11px; font-weight: 600; border: none;")
        else:
            self.supp_hint_lbl.setText(f"Blocking: {', '.join(blocked)}  |  Active: {', '.join(kept)}")
            self.supp_hint_lbl.setStyleSheet("color: #38BDF8; font-size: 11px; font-weight: 600; border: none;")

    def _sync_conflict_controls(self) -> None:
        is_excl = self.conflict_combo.currentData() == "exclusive"
        self.obs_lbl.setVisible(is_excl)
        self.obs_spin.setVisible(is_excl)
        self.supp_wrap.setVisible(is_excl)
        if is_excl:
            used_hw = self._active_hw_sources()
            if not any(self._supp_checks[hid].isChecked() for hid in used_hw):
                for hid in used_hw:
                    self._supp_checks[hid].blockSignals(True)
                    self._supp_checks[hid].setChecked(True)
                    self._supp_checks[hid].blockSignals(False)
            self._update_supp_hint()

    def build_rule(self) -> MixRule:
        conds = [r.to_condition() for r in self._rows]
        analog_hw = int(self.analog_src_combo.currentData()) if self.mix_type_combo.currentData() == "analog" else None
        used_hw = {c.source_hw for c in conds}
        if analog_hw is not None:
            used_hw.add(analog_hw)
        chosen_supp = [hid for hid, chk in self._supp_checks.items() if hid in used_hw and chk.isChecked()]
        conflict_mode = str(self.conflict_combo.currentData())
        if conflict_mode == "exclusive" and not chosen_supp:
            conflict_mode = "coexist"
        return MixRule(
            logic=str(self.logic_combo.currentData()),
            conditions=conds,
            conflict_mode=conflict_mode,
            suppress_hw_ids=chosen_supp if conflict_mode == "exclusive" else [],
            observation_ms=self.obs_spin.value(),
            analog_source_hw=analog_hw,
        ).normalized()


class CreateChannelDialog(QDialog):
    """Create Channel popup displaying Available Hardware (X/6) and Unlimited Mix-Up Builder."""

    def __init__(self, profile: Profile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.result_mode: str = ""  # "hardware" | "mixup"
        self.created_channel: ChannelConfig | None = None
        self._initial_key: str = ""

        self.setWindowTitle("Create Channel — Hardware Available / Programmable Mix-Up")
        self.setMinimumSize(860, 620)
        self.setStyleSheet("QDialog { background-color: #060B18; color: #E0F2FE; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Availability Banner showing exact N/6 (Analog vs Aux) free count
        total, analog_n, aux_n = profile.available_counts()
        avail_frame = QFrame()
        avail_frame.setStyleSheet(
            "QFrame { background-color: #0E182E; border: 1px solid #1E3A5F; border-radius: 10px; }"
        )
        af = QHBoxLayout(avail_frame)
        af.setContentsMargins(14, 10, 14, 10)
        af.setSpacing(10)

        badge_col = "#22D3EE" if total > 0 else "#FB923C"
        avail_badge = QLabel(f"Available Hardware: {total} / 6")
        avail_badge.setStyleSheet(
            f"background-color: #050914; color: {badge_col}; border: 1px solid {badge_col}; "
            "border-radius: 7px; padding: 4px 10px; font-weight: 800; font-size: 12px;"
        )
        detail_txt = (
            f"{analog_n} Analog + {aux_n} Auxiliary physical input(s) free to add"
            if total > 0
            else "All 6 physical channels (4 Analog + 2 Aux) are in use · Create unlimited Mix-Ups below!"
        )
        detail_lbl = QLabel(detail_txt)
        detail_lbl.setStyleSheet("color: #BAE6FD; font-size: 12px; border: none;")
        af.addWidget(avail_badge)
        af.addWidget(detail_lbl, 1)
        root.addWidget(avail_frame)

        # Two-tab switcher
        tab_row = QHBoxLayout()
        tab_row.setSpacing(8)
        self.hw_tab_btn = AnimatedPillButton(f"Available Hardware ({total})", variant="secondary", radius=8.0)
        self.hw_tab_btn.setFixedHeight(34)
        self.mix_tab_btn = AnimatedPillButton("Mix-Up / Programmable (Unlimited)", variant="primary", radius=8.0)
        self.mix_tab_btn.setFixedHeight(34)
        self.hw_tab_btn.clicked.connect(lambda: self._switch_tab(0))
        self.mix_tab_btn.clicked.connect(lambda: self._switch_tab(1))
        tab_row.addWidget(self.hw_tab_btn, 1)
        tab_row.addWidget(self.mix_tab_btn, 1)
        root.addLayout(tab_row)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_hw_page())
        self.stack.addWidget(self._build_mix_page())
        root.addWidget(self.stack, 1)

        # Default to Mix-Up tab when Available Hardware == 0, else Available Hardware tab
        self._switch_tab(0 if total > 0 else 1)

    def _switch_tab(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self.hw_tab_btn.set_variant("primary" if idx == 0 else "secondary")
        self.mix_tab_btn.set_variant("primary" if idx == 1 else "secondary")

    def _build_hw_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(10)

        avail = self.profile.available_hardware_specs()
        self.hw_list = QListWidget()
        self.hw_list.setStyleSheet(
            """
            QListWidget { background-color: #050914; border: 1px solid #1B2D4F; border-radius: 10px; padding: 6px; }
            QListWidget::item { padding: 9px 10px; border-radius: 7px; color: #E0F2FE; }
            QListWidget::item:selected { background-color: #0C4A6E; border: 1px solid #38BDF8; }
            """
        )
        for spec in avail:
            kind_tag = "ANALOG STICK" if spec.hw_group == "analog" else "AUXILIARY SWITCH"
            it = QListWidgetItem(f"{spec.code}  —  {spec.name}   [{kind_tag}]   ({spec.short_desc})")
            it.setData(Qt.ItemDataRole.UserRole, spec.channel_id)
            self.hw_list.addItem(it)

        if avail:
            self.hw_list.setCurrentRow(0)
            layout.addWidget(self.hw_list, 1)
        else:
            self.hw_list.setVisible(False)
            empty_lbl = QLabel(
                "No unused physical channels left (0 / 6 Available).\n"
                "Delete a hardware channel first to add it back, or switch to the 'Mix-Up / Programmable' tab."
            )
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_lbl.setStyleSheet(
                "background-color: #050914; border: 1px solid #1B2D4F; border-radius: 10px; "
                "color: #64748B; font-size: 12px; padding: 24px;"
            )
            layout.addWidget(empty_lbl, 1)

        name_row = QHBoxLayout()
        n_lbl = QLabel("Custom Name (optional):")
        n_lbl.setStyleSheet("color: #93C5FD;")
        self.hw_name_edit = QLineEdit()
        self.hw_name_edit.setPlaceholderText("Leave empty to use default physical channel name...")
        name_row.addWidget(n_lbl)
        name_row.addWidget(self.hw_name_edit, 1)
        layout.addLayout(name_row)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel_btn = AnimatedPillButton("Cancel", variant="secondary", radius=8.0)
        cancel_btn.setFixedSize(96, 34)
        cancel_btn.clicked.connect(self.reject)
        self.add_hw_btn = AnimatedPillButton("Add Hardware Channel", variant="primary", radius=8.0)
        self.add_hw_btn.setFixedSize(184, 34)
        self.add_hw_btn.setEnabled(bool(avail))
        self.add_hw_btn.clicked.connect(self._accept_hardware)
        foot.addWidget(cancel_btn)
        foot.addWidget(self.add_hw_btn)
        layout.addLayout(foot)
        return page

    def _build_mix_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(10)

        name_row = QHBoxLayout()
        n_lbl = QLabel("Mix-Up Name:")
        n_lbl.setStyleSheet("color: #7DD3FC; font-weight: 700;")
        self.mix_name_edit = QLineEdit()
        self.mix_name_edit.setText(f"Mix-Up #{self.profile.next_mixup_id()}")
        name_row.addWidget(n_lbl)
        name_row.addWidget(self.mix_name_edit, 1)
        layout.addLayout(name_row)

        default_rule = MixRule(
            logic="AND",
            conditions=[
                MixCondition(source_hw=1, trigger="range", min_val=1800, max_val=2000),
                MixCondition(source_hw=5, trigger="multi_tap", min_val=1800, max_val=2000, start_taps=2),
            ],
            conflict_mode="coexist",
            observation_ms=0,
        )
        self.rule_editor = MixRuleEditorWidget(default_rule, self)
        layout.addWidget(self.rule_editor, 1)

        # Optional initial action binding when triggered
        bind_row = QHBoxLayout()
        bind_row.setSpacing(8)
        b_lbl = QLabel("Initial Key / Action (optional):")
        b_lbl.setStyleSheet("color: #93C5FD; font-weight: 600;")
        self.bind_key_btn = AnimatedPillButton("None (Bind Later)", variant="secondary", radius=7.0)
        self.bind_key_btn.setFixedHeight(28)
        self.bind_key_btn.setMinimumWidth(148)
        self.bind_key_btn.clicked.connect(self._pick_initial_key)

        self.bind_mode_combo = QComboBox()
        self.bind_mode_combo.addItem("Hold", "hold")
        self.bind_mode_combo.addItem("Tap (1000ms)", "tap")
        self.bind_mode_combo.setVisible(False)

        bind_row.addWidget(b_lbl)
        bind_row.addWidget(self.bind_key_btn)
        bind_row.addWidget(self.bind_mode_combo)
        bind_row.addStretch(1)
        layout.addLayout(bind_row)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel_btn = AnimatedPillButton("Cancel", variant="secondary", radius=8.0)
        cancel_btn.setFixedSize(96, 34)
        cancel_btn.clicked.connect(self.reject)
        create_btn = AnimatedPillButton("Create Mix-Up Channel", variant="cyan", radius=8.0)
        create_btn.setFixedSize(192, 34)
        create_btn.clicked.connect(self._accept_mixup)
        foot.addWidget(cancel_btn)
        foot.addWidget(create_btn)
        layout.addLayout(foot)
        return page

    def _pick_initial_key(self) -> None:
        dlg = KeyCaptureDialog(self._initial_key or "X", self)
        if dlg.exec() == KeyCaptureDialog.DialogCode.Accepted:
            self._initial_key = dlg.selected_key
            self.bind_key_btn.setText(f"Key: {self._initial_key}")
            self.bind_key_btn.set_variant("active")
            self.bind_mode_combo.setVisible(not is_mouse_curve_action(self._initial_key))

    def _accept_hardware(self) -> None:
        item = self.hw_list.currentItem()
        if item is None:
            QMessageBox.information(self, "No Channel Selected", "Select an available physical channel.")
            return
        hw_id = int(item.data(Qt.ItemDataRole.UserRole))
        self.created_channel = self.profile.add_hardware_channel(hw_id, self.hw_name_edit.text())
        self.result_mode = "hardware"
        self.accept()

    def _accept_mixup(self) -> None:
        rule = self.rule_editor.build_rule()
        name = self.mix_name_edit.text().strip() or f"Mix-Up #{self.profile.next_mixup_id()}"
        init_binding = None
        if self._initial_key:
            lo = 1580 if rule.analog_source_hw is not None else 1800
            init_binding = RangeBinding(
                key=self._initial_key,
                min_val=lo,
                max_val=2000,
                mode="hold" if (rule.analog_source_hw is not None or is_mouse_curve_action(self._initial_key)) else str(self.bind_mode_combo.currentData()),
                color="#2DD4BF",
            )
        self.created_channel = self.profile.add_mixup_channel(name=name, mix_rule=rule, initial_binding=init_binding)
        self.result_mode = "mixup"
        self.accept()


class EditMixRuleDialog(QDialog):
    """Edit Rules dialog for an existing Mix-Up / Programmable channel with inline rename."""

    def __init__(self, ch_cfg: ChannelConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ch_cfg = ch_cfg
        self._draft_name = ch_cfg.name or ch_cfg.to_meta().code
        self.setWindowTitle(f"Edit Mix-Up Rules — {self._draft_name}")
        self.setMinimumSize(860, 540)
        self.setStyleSheet("QDialog { background-color: #060B18; color: #E0F2FE; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        self._code_str = ch_cfg.to_meta().code
        self.hdr_lbl = QLabel(f"Programmable Rules & Priority — {self._code_str} ({self._draft_name})")
        self.hdr_lbl.setStyleSheet("color: #F0F9FF; font-size: 14px; font-weight: 800;")

        self.name_edit = QLineEdit(self._draft_name)
        self.name_edit.setPlaceholderText("Mix-Up channel name...")
        self.name_edit.setFixedHeight(28)
        self.name_edit.setMinimumWidth(210)
        self.name_edit.setMaximumWidth(320)
        self.name_edit.setStyleSheet(
            "QLineEdit { background-color: #050914; color: #F0F9FF; border: 1px solid #38BDF8; border-radius: 7px; padding: 2px 8px; font-weight: 700; }"
        )
        self.name_edit.setVisible(False)
        self.name_edit.returnPressed.connect(lambda: self._finish_inline_rename(commit=True))

        self.rename_btn = AnimatedPillButton("✎", variant="secondary", radius=7.0, shimmer_on_hover=False)
        self.rename_btn.setFixedSize(28, 28)
        self.rename_btn.setToolTip("Rename this Mix-Up channel")
        self.rename_btn.clicked.connect(self._on_rename_btn_clicked)

        hdr_row.addWidget(self.hdr_lbl)
        hdr_row.addWidget(self.name_edit)
        hdr_row.addWidget(self.rename_btn)
        hdr_row.addStretch(1)
        root.addLayout(hdr_row)

        rule = ch_cfg.mix_rule or MixRule()
        self.rule_editor = MixRuleEditorWidget(rule, self)
        root.addWidget(self.rule_editor, 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel_btn = AnimatedPillButton("Cancel", variant="secondary", radius=8.0)
        cancel_btn.setFixedSize(96, 34)
        cancel_btn.clicked.connect(self.reject)
        save_btn = AnimatedPillButton("Apply Mix-Up Rules", variant="primary", radius=8.0)
        save_btn.setFixedSize(164, 34)
        save_btn.clicked.connect(self._save)
        foot.addWidget(cancel_btn)
        foot.addWidget(save_btn)
        root.addLayout(foot)

    def _on_rename_btn_clicked(self) -> None:
        if self.name_edit.isVisible():
            self._finish_inline_rename(commit=True)
        else:
            self._start_inline_rename()

    def _start_inline_rename(self) -> None:
        self.name_edit.setText(self._draft_name)
        self.hdr_lbl.setText(f"Programmable Rules & Priority — {self._code_str}:")
        self.name_edit.setVisible(True)
        self.name_edit.setFocus()
        self.name_edit.selectAll()
        self.rename_btn.setText("✓")
        self.rename_btn.set_variant("cyan")
        self.rename_btn.setToolTip("Confirm Mix-Up name")

    def _finish_inline_rename(self, commit: bool = True) -> None:
        if commit:
            entered = self.name_edit.text().strip()
            if entered:
                self._draft_name = entered
        self.name_edit.setVisible(False)
        self.hdr_lbl.setText(f"Programmable Rules & Priority — {self._code_str} ({self._draft_name})")
        self.setWindowTitle(f"Edit Mix-Up Rules — {self._draft_name}")
        self.rename_btn.setText("✎")
        self.rename_btn.set_variant("secondary")
        self.rename_btn.setToolTip("Rename this Mix-Up channel")

    def _save(self) -> None:
        if self.name_edit.isVisible():
            self._finish_inline_rename(commit=True)
        self.ch_cfg.name = self._draft_name.strip() or self._code_str
        self.ch_cfg.mix_rule = self.rule_editor.build_rule()
        self.ch_cfg.normalized()
        self.accept()
