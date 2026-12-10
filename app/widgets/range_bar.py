"""Capsule-style multi-lane 1000-2000 range slider canvas and Obsidian channel card."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from app.mapper import pack_binding_lanes
from app.models import (
    PALETTE_COLORS,
    RC_CENTER,
    RC_MAX,
    RC_MIN,
    ChannelConfig,
    ChannelMeta,
    RangeBinding,
)

DragMode = Literal["none", "left", "right", "move"]


@dataclass
class _PlacedPill:
    binding: RangeBinding
    lane: int
    rect: QRectF


class ChannelRangeCanvas(QWidget):
    """Carbon-Obsidian custom QPainter canvas with capsule range pills & triangular pointer."""

    bindingSelected = Signal(int, str)
    bindingChanged = Signal(int, str)
    bindingDoubleClicked = Signal(int, str)
    bindingDeleteRequested = Signal(int, str)
    bindingDuplicateRequested = Signal(int, str)

    LEFT_PAD = 18.0
    RIGHT_PAD = 18.0
    TRACK_TOP = 18.0
    TRACK_HEIGHT = 12.0
    LANES_TOP = 38.0
    LANE_HEIGHT = 30.0
    LANE_GAP = 7.0
    BOTTOM_PAD = 8.0
    HANDLE_HIT_PX = 9.0

    def __init__(self, spec: ChannelMeta, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self._config: ChannelConfig | None = None
        self._live_value: int = RC_CENTER
        self._selected_id: str | None = None
        self._active_ids: set[str] = set()
        self._placed: list[_PlacedPill] = []
        self._num_lanes: int = 1

        self._drag_mode: DragMode = "none"
        self._drag_binding_id: str | None = None
        self._drag_start_x: float = 0.0
        self._drag_orig_min: int = RC_MIN
        self._drag_orig_max: int = RC_MAX

        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._update_height()

    def _channel_active_set(self, active_ids: set[str] | frozenset[str]) -> frozenset[str]:
        if not self._config or not active_ids:
            return frozenset()
        return frozenset(b.id for b in self._config.bindings if b.id in active_ids)

    def set_data(
        self,
        config: ChannelConfig,
        live_value: int,
        selected_id: str | None,
        active_ids: set[str],
    ) -> None:
        """Refresh widget state and repack lanes."""
        self._config = config
        self._live_value = live_value
        self._selected_id = selected_id
        self._active_ids = self._channel_active_set(active_ids)
        self._recompute_layout()
        self.update()

    def set_live_state(self, live_value: int, active_ids: set[str], selected_id: str | None) -> None:
        """Fast-path update for live needle & glow without redundant repaints."""
        local_active = self._channel_active_set(active_ids)
        changed = (
            self._live_value != live_value
            or self._active_ids != local_active
            or self._selected_id != selected_id
        )
        if not changed:
            return
        self._live_value = live_value
        self._active_ids = local_active
        self._selected_id = selected_id
        self.update()

    def _track_left(self) -> float:
        return self.LEFT_PAD

    def _track_width(self) -> float:
        return max(80.0, self.width() - self.LEFT_PAD - self.RIGHT_PAD)

    def _val_to_x(self, val: int) -> float:
        frac = (val - RC_MIN) / float(RC_MAX - RC_MIN)
        return self._track_left() + frac * self._track_width()

    def _update_height(self) -> None:
        h = int(
            self.LANES_TOP
            + self._num_lanes * self.LANE_HEIGHT
            + max(0, self._num_lanes - 1) * self.LANE_GAP
            + self.BOTTOM_PAD
        )
        if self.height() != h:
            self.setFixedHeight(h)

    def _recompute_layout(self) -> None:
        if self._config is None:
            self._placed = []
            self._num_lanes = 1
            self._update_height()
            return

        packed, lanes = pack_binding_lanes(self._config.bindings, min_gap=8)
        self._num_lanes = max(1, lanes)
        self._update_height()

        placed: list[_PlacedPill] = []
        for lane, binding in packed:
            x1 = self._val_to_x(binding.min_val)
            x2 = self._val_to_x(binding.max_val)
            w = max(16.0, x2 - x1)
            y = self.LANES_TOP + lane * (self.LANE_HEIGHT + self.LANE_GAP)
            placed.append(_PlacedPill(binding=binding, lane=lane, rect=QRectF(x1, y, w, self.LANE_HEIGHT)))
        self._placed = placed

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._recompute_layout()

    def _hit_test(self, pos: QPointF) -> tuple[_PlacedPill | None, DragMode]:
        ordered = sorted(
            self._placed,
            key=lambda p: 0 if p.binding.id == self._selected_id else 1,
        )
        for pill in ordered:
            r = pill.rect
            if r.contains(pos):
                if pos.x() - r.left() <= self.HANDLE_HIT_PX:
                    return pill, "left"
                if r.right() - pos.x() <= self.HANDLE_HIT_PX:
                    return pill, "right"
                return pill, "move"
        return None, "none"

    def _find_binding(self, binding_id: str | None) -> RangeBinding | None:
        if not self._config or not binding_id:
            return None
        return next((b for b in self._config.bindings if b.id == binding_id), None)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pill, mode = self._hit_test(event.position())
            if pill is not None:
                self._selected_id = pill.binding.id
                self._drag_mode = mode
                self._drag_binding_id = pill.binding.id
                self._drag_start_x = event.position().x()
                self._drag_orig_min = pill.binding.min_val
                self._drag_orig_max = pill.binding.max_val
                self.bindingSelected.emit(self.spec.channel_id, pill.binding.id)
                self.update()
                event.accept()
                return
        elif event.button() == Qt.MouseButton.RightButton:
            pill, _ = self._hit_test(event.position())
            if pill is not None:
                self._selected_id = pill.binding.id
                self.bindingSelected.emit(self.spec.channel_id, pill.binding.id)
                self.update()
                self._show_context_menu(event.globalPosition().toPoint(), pill.binding)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pill, _ = self._hit_test(event.position())
            if pill is not None:
                self._selected_id = pill.binding.id
                self.bindingSelected.emit(self.spec.channel_id, pill.binding.id)
                self.bindingDoubleClicked.emit(self.spec.channel_id, pill.binding.id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        if self._drag_mode != "none" and self._drag_binding_id:
            binding = self._find_binding(self._drag_binding_id)
            if binding is not None:
                snap = 1 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 5
                dx = pos.x() - self._drag_start_x
                dval = round((dx / self._track_width()) * (RC_MAX - RC_MIN) / snap) * snap
                if self._drag_mode == "left":
                    new_min = max(RC_MIN, min(self._drag_orig_max - 20, self._drag_orig_min + dval))
                    binding.min_val = int(new_min)
                elif self._drag_mode == "right":
                    new_max = min(RC_MAX, max(self._drag_orig_min + 20, self._drag_orig_max + dval))
                    binding.max_val = int(new_max)
                elif self._drag_mode == "move":
                    span = self._drag_orig_max - self._drag_orig_min
                    new_min = max(RC_MIN, min(RC_MAX - span, self._drag_orig_min + dval))
                    binding.min_val = int(new_min)
                    binding.max_val = int(new_min + span)

                self._recompute_layout()
                self.bindingChanged.emit(self.spec.channel_id, binding.id)
                self.update()
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"{binding.key}: {binding.min_val} – {binding.max_val}",
                    self,
                )
            event.accept()
            return

        pill, mode = self._hit_test(pos)
        if pill is not None:
            self.setCursor(
                Qt.CursorShape.SizeHorCursor if mode in ("left", "right") else Qt.CursorShape.OpenHandCursor
            )
            b = pill.binding
            status = "ACTIVE" if b.id in self._active_ids else ("OFF" if not b.enabled else "Idle")
            self.setToolTip(
                f"Action: {b.key}  |  Range: {b.min_val}–{b.max_val}  |  Mode: {b.mode.upper()}  |  {status}\n"
                "Drag capsule edges to resize • Drag body to slide • Double-click to rebind"
            )
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setToolTip("")
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_mode != "none":
            self._drag_mode = "none"
            self._drag_binding_id = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _show_context_menu(self, global_pos, binding: RangeBinding) -> None:
        menu = QMenu(self)
        act_key = menu.addAction(f"Change Binding ({binding.key})...")
        act_mode = menu.addAction(
            "Switch to Tap (Pulse)" if binding.mode == "hold" else "Switch to Hold"
        )
        act_toggle = menu.addAction("Disable" if binding.enabled else "Enable")
        act_dup = menu.addAction("Duplicate Range")
        menu.addSeparator()
        act_del = menu.addAction("Delete")

        chosen = menu.exec(global_pos)
        if chosen == act_key:
            self.bindingDoubleClicked.emit(self.spec.channel_id, binding.id)
        elif chosen == act_mode:
            binding.mode = "tap" if binding.mode == "hold" else "hold"
            self.bindingChanged.emit(self.spec.channel_id, binding.id)
            self.update()
        elif chosen == act_toggle:
            binding.enabled = not binding.enabled
            self.bindingChanged.emit(self.spec.channel_id, binding.id)
            self.update()
        elif chosen == act_dup:
            self.bindingDuplicateRequested.emit(self.spec.channel_id, binding.id)
        elif chosen == act_del:
            self.bindingDeleteRequested.emit(self.spec.channel_id, binding.id)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        left = self._track_left()
        width = self._track_width()
        ch_enabled = self._config.enabled if self._config else True

        # 1. Precision ruler scale (1000..2000)
        tick_font = QFont("Consolas", 8)
        p.setFont(tick_font)
        for val in (1000, 1250, 1500, 1750, 2000):
            x = self._val_to_x(val)
            is_center = val == 1500
            is_major = val in (1000, 1500, 2000)
            pen_col = "#FF8F40" if is_center else ("#475569" if is_major else "#2A2E3D")
            p.setPen(QPen(QColor(pen_col), 1.4 if is_center else 1.0))
            p.drawLine(QPointF(x, self.TRACK_TOP - 3), QPointF(x, self.TRACK_TOP + self.TRACK_HEIGHT + 3))
            p.setPen(QColor("#FFA66B" if is_center else ("#94A3B8" if is_major else "#52586B")))
            label = str(val)
            fm = QFontMetrics(tick_font)
            tw = fm.horizontalAdvance(label)
            tx = max(2.0, min(self.width() - tw - 2.0, x - tw * 0.5))
            p.drawText(QPointF(tx, 11.0), label)

        # 2. Recessed Graphite Track
        groove = QRectF(left, self.TRACK_TOP, width, self.TRACK_HEIGHT)
        p.setPen(QPen(QColor("#2A2E3D"), 1.0))
        p.setBrush(QColor("#0B0C10"))
        p.drawRoundedRect(groove, 6.0, 6.0)

        if self.spec.kind == "switch_2pos":
            p.setBrush(QColor("#33384A"))
            p.setPen(Qt.PenStyle.NoPen)
            for dv in (1000, 2000):
                p.drawEllipse(QPointF(self._val_to_x(dv), self.TRACK_TOP + self.TRACK_HEIGHT * 0.5), 3.0, 3.0)

        # Active Copper/Violet signal bar
        live_x = self._val_to_x(self._live_value)
        if ch_enabled:
            if self.spec.kind == "stick_center":
                cx = self._val_to_x(RC_CENTER)
                fill_x = min(cx, live_x)
                fill_w = max(2.0, abs(live_x - cx))
                fill_color = QColor("#FF6B2C" if abs(self._live_value - RC_CENTER) > 8 else "#8B5CF6")
            else:
                fill_x = left
                fill_w = max(2.0, live_x - left)
                fill_color = QColor("#06B6D4" if self._live_value >= 1500 else "#33384A")
            fill_color.setAlpha(175)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill_color)
            p.drawRoundedRect(QRectF(fill_x, self.TRACK_TOP + 2.5, fill_w, self.TRACK_HEIGHT - 5), 3.5, 3.5)

        # 3. Empty hint
        if not self._placed:
            p.setPen(QColor("#52586B"))
            p.setFont(QFont("Segoe UI", 9))
            empty_rect = QRectF(left, self.LANES_TOP, width, self.LANE_HEIGHT)
            p.drawText(
                empty_rect,
                Qt.AlignmentFlag.AlignCenter,
                "No ranges mapped — click '+ Bind' on the right to map a key or mouse action",
            )

        # 4. Capsule Range Pills
        pill_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        sub_font = QFont("Consolas", 8)
        for placed in self._placed:
            b = placed.binding
            r = placed.rect
            is_sel = b.id == self._selected_id
            is_live = ch_enabled and (b.id in self._active_ids)

            accent = QColor(b.color if QColor.isValidColorName(b.color) else PALETTE_COLORS[0])
            fill = QColor(accent)
            if not b.enabled or not ch_enabled:
                fill.setAlpha(24)
                border = QColor("#3A3F52")
            elif is_live:
                fill.setAlpha(185)
                border = QColor("#FFFFFF") if is_sel else accent.lighter(140)
            else:
                fill.setAlpha(55)
                border = QColor("#FFF7ED") if is_sel else accent

            pen = QPen(border, 2.3 if is_sel else 1.4)
            if not b.enabled:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawRoundedRect(r, 12.0, 12.0)

            # Circular grip dots on capsule ends (distinct from vertical bars)
            if r.width() >= 26.0:
                dot_col = QColor("#FFFFFF" if is_live else "#CBD5E1")
                dot_col.setAlpha(180 if is_sel else 110)
                p.setBrush(dot_col)
                p.setPen(Qt.PenStyle.NoPen)
                for gx in (r.left() + 6.5, r.right() - 6.5):
                    for gy in (r.center().y() - 3.5, r.center().y() + 3.5):
                        p.drawEllipse(QPointF(gx, gy), 1.6, 1.6)

            text_color = QColor("#FFFFFF" if (is_live or is_sel) else "#E2E8F0")
            if not b.enabled or not ch_enabled:
                text_color = QColor("#64748B")
            p.setPen(text_color)

            badge = f"{b.key}" if b.mode == "hold" else f"{b.key} · TAP"
            p.setFont(pill_font)
            fm_key = QFontMetrics(pill_font)
            key_w = fm_key.horizontalAdvance(badge)
            range_txt = f"{b.min_val}–{b.max_val}"
            p.setFont(sub_font)
            fm_sub = QFontMetrics(sub_font)
            sub_w = fm_sub.horizontalAdvance(range_txt)

            inner = r.adjusted(13, 0, -13, 0)
            if inner.width() >= key_w + sub_w + 14:
                p.setFont(pill_font)
                p.drawText(inner, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, badge)
                p.setFont(sub_font)
                p.setPen(QColor("#F8FAFC" if is_live else "#94A3B8"))
                p.drawText(inner, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, range_txt)
            elif inner.width() >= 14:
                p.setFont(pill_font)
                elided = fm_key.elidedText(badge, Qt.TextElideMode.ElideRight, int(inner.width()))
                p.drawText(inner, Qt.AlignmentFlag.AlignCenter, elided)

        # 5. Live Copper-Amber Needle + Triangular Pointer
        needle_bottom = self.LANES_TOP + self._num_lanes * self.LANE_HEIGHT + max(0, self._num_lanes - 1) * self.LANE_GAP
        needle_col = QColor("#FF8F40" if ch_enabled else "#52586B")
        p.setPen(QPen(needle_col, 2.0))
        p.drawLine(QPointF(live_x, self.TRACK_TOP + 2), QPointF(live_x, needle_bottom))

        p.setBrush(needle_col)
        p.setPen(Qt.PenStyle.NoPen)
        tri = QPolygonF([
            QPointF(live_x - 5.5, self.TRACK_TOP - 4),
            QPointF(live_x + 5.5, self.TRACK_TOP - 4),
            QPointF(live_x, self.TRACK_TOP + 4),
        ])
        p.drawPolygon(tri)
        p.end()


class ChannelCard(QFrame):
    """Carbon-Obsidian channel row with color accent stripe, capsule canvas, and Bind controls."""

    addRequested = Signal(int)
    removeRequested = Signal(int)
    enabledToggled = Signal(int, bool)

    def __init__(self, spec: ChannelMeta, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self._collapsed = False

        # Distinct per-group accent colors: Left Stick = Copper, Right Stick = Violet, Aux = Cyan
        if spec.channel_id in (1, 2):
            accent_hex = "#FF6B2C"
        elif spec.channel_id in (3, 4):
            accent_hex = "#8B5CF6"
        else:
            accent_hex = "#06B6D4"

        self.setObjectName("ChannelCard")
        self.setStyleSheet(
            f"""
            QFrame#ChannelCard {{
                background-color: #15171E;
                border: 1px solid #262A38;
                border-left: 4px solid {accent_hex};
                border-radius: 10px;
            }}
            """
        )

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 9, 12, 9)
        root.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(4)
        left_widget = QWidget()
        left_widget.setFixedWidth(190)
        left_widget.setStyleSheet("background: transparent;")
        left_widget.setLayout(left_col)

        top_meta = QHBoxLayout()
        top_meta.setSpacing(6)
        self.code_lbl = QLabel(spec.code)
        self.code_lbl.setStyleSheet(
            f"""
            background-color: #1F222E;
            color: {accent_hex};
            font-weight: 800;
            font-size: 11px;
            padding: 2px 8px;
            border-radius: 5px;
            """
        )
        self.val_lbl = QLabel("1500" if spec.kind == "stick_center" else "1000")
        self.val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.val_lbl.setFixedWidth(50)
        self.val_lbl.setStyleSheet(
            """
            background-color: #0B0C10;
            color: #F8FAFC;
            font-family: Consolas;
            font-weight: 700;
            font-size: 12px;
            border: 1px solid #2A2E3D;
            border-radius: 5px;
            padding: 2px 4px;
            """
        )
        self.count_lbl = QLabel("0 binds")
        self.count_lbl.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 600;")
        top_meta.addWidget(self.code_lbl)
        top_meta.addWidget(self.val_lbl)
        top_meta.addWidget(self.count_lbl)
        top_meta.addStretch(1)
        left_col.addLayout(top_meta)

        self.name_lbl = QLabel(spec.name)
        self.name_lbl.setStyleSheet("color: #F1F5F9; font-size: 12px; font-weight: 700;")
        left_col.addWidget(self.name_lbl)

        self.desc_lbl = QLabel(spec.short_desc)
        self.desc_lbl.setStyleSheet("color: #6B7280; font-size: 10px;")
        left_col.addWidget(self.desc_lbl)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(6)
        self.enable_btn = QPushButton("ACTIVE")
        self.enable_btn.setCheckable(True)
        self.enable_btn.setChecked(True)
        self.enable_btn.setFixedHeight(22)
        self.enable_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #2D1B12;
                color: #FFA66B;
                border: 1px solid #C2410C;
                border-radius: 5px;
                font-size: 10px;
                font-weight: 800;
                padding: 0 8px;
            }
            QPushButton:!checked {
                background-color: #1B1E28;
                color: #64748B;
                border-color: #2A2E3D;
            }
            """
        )
        self.enable_btn.toggled.connect(self._on_enable_toggled)

        self.collapse_btn = QPushButton("Fold")
        self.collapse_btn.setFixedHeight(22)
        self.collapse_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #1B1E28;
                color: #94A3B8;
                border: 1px solid #2A2E3D;
                border-radius: 5px;
                font-size: 10px;
                padding: 0 8px;
            }
            QPushButton:hover { color: #FFFFFF; border-color: #475569; }
            """
        )
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        ctrl_row.addWidget(self.enable_btn)
        ctrl_row.addWidget(self.collapse_btn)
        ctrl_row.addStretch(1)
        left_col.addLayout(ctrl_row)

        root.addWidget(left_widget)

        self.canvas = ChannelRangeCanvas(spec)
        root.addWidget(self.canvas, 1)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setVisible(False)
        self.summary_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        root.addWidget(self.summary_lbl, 1)

        # Right Action Column (+ Bind / Delete)
        btn_col = QVBoxLayout()
        btn_col.setSpacing(6)
        btn_wrap = QWidget()
        btn_wrap.setFixedWidth(84)
        btn_wrap.setStyleSheet("background: transparent;")
        btn_wrap.setLayout(btn_col)

        self.add_btn = QPushButton("+ Bind")
        self.add_btn.setFixedHeight(30)
        self.add_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #FF6B2C;
                color: #FFFFFF;
                border: none;
                font-weight: 800;
                font-size: 11px;
                border-radius: 8px;
            }
            QPushButton:hover { background-color: #FF824D; }
            """
        )
        self.add_btn.clicked.connect(lambda: self.addRequested.emit(self.spec.channel_id))

        self.remove_btn = QPushButton("Delete")
        self.remove_btn.setFixedHeight(27)
        self.remove_btn.setEnabled(False)
        self.remove_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #2A161D;
                color: #FB7185;
                border: 1px solid #881337;
                font-weight: 700;
                font-size: 10px;
                border-radius: 7px;
            }
            QPushButton:hover { background-color: #4C0519; color: #FFFFFF; }
            QPushButton:disabled {
                background-color: #111319;
                color: #374151;
                border-color: #1F2330;
            }
            """
        )
        self.remove_btn.clicked.connect(lambda: self.removeRequested.emit(self.spec.channel_id))

        btn_col.addWidget(self.add_btn)
        btn_col.addWidget(self.remove_btn)
        btn_col.addStretch(1)
        root.addWidget(btn_wrap)

    def _on_enable_toggled(self, checked: bool) -> None:
        self.enable_btn.setText("ACTIVE" if checked else "MUTED")
        self.enabledToggled.emit(self.spec.channel_id, checked)

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.canvas.setVisible(not collapsed)
        self.add_btn.setVisible(not collapsed)
        self.remove_btn.setVisible(not collapsed)
        self.summary_lbl.setVisible(collapsed)
        self.collapse_btn.setText("Open" if collapsed else "Fold")

    def sync_data(
        self,
        config: ChannelConfig,
        live_value: int,
        selected_id: str | None,
        active_ids: set[str],
    ) -> None:
        self.enable_btn.blockSignals(True)
        self.enable_btn.setChecked(config.enabled)
        self.enable_btn.setText("ACTIVE" if config.enabled else "MUTED")
        self.enable_btn.blockSignals(False)

        self.val_lbl.setText(str(live_value))
        n = len(config.bindings)
        self.count_lbl.setText(f"{n} {'bind' if n == 1 else 'binds'}")
        has_sel_here = any(b.id == selected_id for b in config.bindings)
        self.remove_btn.setEnabled(has_sel_here)

        if config.bindings:
            summary = "  •  ".join(f"{b.key} ({b.min_val}–{b.max_val})" for b in config.bindings[:5])
            if len(config.bindings) > 5:
                summary += f"  +{len(config.bindings) - 5} more"
        else:
            summary = "No bindings mapped"
        self.summary_lbl.setText(summary)
        self.canvas.set_data(config, live_value, selected_id, active_ids)

    def sync_live(self, config: ChannelConfig, live_value: int, active_ids: set[str], selected_id: str | None) -> None:
        val_txt = str(live_value)
        if self.val_lbl.text() != val_txt:
            self.val_lbl.setText(val_txt)
        has_sel_here = any(b.id == selected_id for b in config.bindings)
        if self.remove_btn.isEnabled() != has_sel_here:
            self.remove_btn.setEnabled(has_sel_here)
        if not self._collapsed:
            self.canvas.set_live_state(live_value, active_ids, selected_id)
