"""Interactive Mouse Speed Curve Graph Editor Dialog & Live Canvas."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSpinBox,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from app.mapper import CURVE_PRESETS, compute_stick_penetration, evaluate_curve
from app.models import DEFAULT_MOUSE_CURVE, RangeBinding, normalize_curve_points
from app.widgets.animated_button import AnimatedPillButton


class CurveGraphCanvas(QWidget):
    """Interactive 2D response curve canvas with draggable control points and live stick indicator."""

    curveChanged = Signal()

    PAD_LEFT = 50.0
    PAD_RIGHT = 24.0
    PAD_TOP = 24.0
    PAD_BOTTOM = 42.0
    HIT_RADIUS = 13.0

    def __init__(self, binding: RangeBinding, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.binding = binding
        self._live_penetration: float | None = None
        self._drag_idx: int | None = None
        self._hover_idx: int | None = None

        self.setMinimumSize(460, 310)
        self.setMouseTracking(True)

    def set_live_penetration(self, frac: float | None) -> None:
        if frac != self._live_penetration:
            self._live_penetration = frac
            self.update()

    def _plot_rect(self) -> QRectF:
        return QRectF(
            self.PAD_LEFT,
            self.PAD_TOP,
            max(100.0, self.width() - self.PAD_LEFT - self.PAD_RIGHT),
            max(100.0, self.height() - self.PAD_TOP - self.PAD_BOTTOM),
        )

    def _pt_to_screen(self, x: float, y: float) -> QPointF:
        r = self._plot_rect()
        sx = r.left() + x * r.width()
        sy = r.bottom() - y * r.height()
        return QPointF(sx, sy)

    def _screen_to_pt(self, pos: QPointF) -> tuple[float, float]:
        r = self._plot_rect()
        x = (pos.x() - r.left()) / max(1.0, r.width())
        y = (r.bottom() - pos.y()) / max(1.0, r.height())
        return max(0.0, min(1.0, x)), max(0.0, min(1.0, y))

    def _hit_point(self, pos: QPointF) -> int | None:
        pts = self.binding.mouse_curve
        best_idx = None
        best_dist = self.HIT_RADIUS
        for i, (px, py) in enumerate(pts):
            sp = self._pt_to_screen(px, py)
            d = ((sp.x() - pos.x()) ** 2 + (sp.y() - pos.y()) ** 2) ** 0.5
            if d <= best_dist:
                best_dist = d
                best_idx = i
        return best_idx

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._hit_point(event.position())
            if idx is not None:
                self._drag_idx = idx
                event.accept()
                return
        elif event.button() == Qt.MouseButton.RightButton:
            idx = self._hit_point(event.position())
            if idx is not None and 0 < idx < len(self.binding.mouse_curve) - 1:
                menu = QMenu(self)
                act_del = menu.addAction("Remove Control Point")
                if menu.exec(event.globalPosition().toPoint()) == act_del:
                    pts = list(self.binding.mouse_curve)
                    pts.pop(idx)
                    self.binding.mouse_curve = normalize_curve_points(pts)
                    self.curveChanged.emit()
                    self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._plot_rect().contains(event.position()):
            if len(self.binding.mouse_curve) >= 9:
                return
            nx, ny = self._screen_to_pt(event.position())
            pts = list(self.binding.mouse_curve)
            # Avoid overlapping existing X too closely
            if all(abs(nx - p[0]) >= 0.035 for p in pts):
                pts.append([round(nx, 3), round(ny, 3)])
                self.binding.mouse_curve = normalize_curve_points(pts)
                self.curveChanged.emit()
                self.update()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        if self._drag_idx is not None:
            pts = [list(p) for p in self.binding.mouse_curve]
            nx, ny = self._screen_to_pt(pos)
            idx = self._drag_idx
            if idx == 0:
                pts[idx] = [0.0, round(ny, 3)]
            elif idx == len(pts) - 1:
                pts[idx] = [1.0, round(ny, 3)]
            else:
                min_x = pts[idx - 1][0] + 0.03
                max_x = pts[idx + 1][0] - 0.03
                pts[idx] = [round(max(min_x, min(max_x, nx)), 3), round(ny, 3)]
            self.binding.mouse_curve = normalize_curve_points(pts)
            self.curveChanged.emit()
            self.update()

            px, py = self.binding.mouse_curve[idx]
            spd = py * self.binding.mouse_speed
            QToolTip.showText(
                event.globalPosition().toPoint(),
                f"Stick: {px * 100:.0f}%  |  Speed: {py * 100:.0f}% ({spd:.1f} px/tick)",
                self,
            )
            event.accept()
            return

        h_idx = self._hit_point(pos)
        if h_idx != self._hover_idx:
            self._hover_idx = h_idx
            self.update()
        if h_idx is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            px, py = self.binding.mouse_curve[h_idx]
            spd = py * self.binding.mouse_speed
            self.setToolTip(
                f"Point {h_idx + 1}: Stick {px * 100:.0f}% → {py * 100:.0f}% ({spd:.1f} px/tick)\n"
                "Drag to adjust • Double-click graph to add point • Right-click inner point to remove"
            )
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.setToolTip("Double-click anywhere on graph to add a curve control point")
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_idx is not None:
            self._drag_idx = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = self._plot_rect()

        # Plot container background
        p.setBrush(QColor("#050914"))
        p.setPen(QPen(QColor("#1E3A5F"), 1.4))
        p.drawRoundedRect(r, 10.0, 10.0)

        # Grid lines + percentage & px labels
        grid_font = QFont("Consolas", 8)
        p.setFont(grid_font)
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            gx = r.left() + frac * r.width()
            gy = r.bottom() - frac * r.height()

            p.setPen(QPen(QColor("#11213D"), 1.0, Qt.PenStyle.DashLine))
            if 0.0 < frac < 1.0:
                p.drawLine(QPointF(gx, r.top()), QPointF(gx, r.bottom()))
                p.drawLine(QPointF(r.left(), gy), QPointF(r.right(), gy))

            # Y-axis labels (% speed)
            p.setPen(QColor("#7DD3FC" if frac == 1.0 else "#64748B"))
            p.drawText(
                QRectF(4, gy - 8, self.PAD_LEFT - 10, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{int(frac * 100)}%",
            )

            # X-axis labels (% stick travel + RC us)
            rc_start = self.binding.max_val if self.binding.max_val <= 1500 else self.binding.min_val
            rc_end = self.binding.min_val if self.binding.max_val <= 1500 else self.binding.max_val
            rc_here = int(round(rc_start + frac * (rc_end - rc_start)))
            p.setPen(QColor("#94A3B8"))
            p.drawText(
                QRectF(gx - 28, r.bottom() + 4, 56, 16),
                Qt.AlignmentFlag.AlignCenter,
                f"{int(frac * 100)}%",
            )
            p.setPen(QColor("#475569"))
            p.drawText(
                QRectF(gx - 28, r.bottom() + 18, 56, 14),
                Qt.AlignmentFlag.AlignCenter,
                f"({rc_here})",
            )

        # Diagonal reference line (linear)
        p.setPen(QPen(QColor("#1E3A5F"), 1.1, Qt.PenStyle.DotLine))
        p.drawLine(self._pt_to_screen(0.0, 0.0), self._pt_to_screen(1.0, 1.0))

        # Sample curve densely for smooth rendering + gradient fill
        pts_norm = self.binding.mouse_curve
        smooth = self.binding.mouse_curve_smooth
        steps = 120
        curve_path = QPainterPath()
        fill_path = QPainterPath()

        first_pt = self._pt_to_screen(0.0, evaluate_curve(pts_norm, 0.0, smooth=smooth))
        curve_path.moveTo(first_pt)
        fill_path.moveTo(self._pt_to_screen(0.0, 0.0))
        fill_path.lineTo(first_pt)

        for i in range(1, steps + 1):
            tx = i / float(steps)
            ty = evaluate_curve(pts_norm, tx, smooth=smooth)
            sp = self._pt_to_screen(tx, ty)
            curve_path.lineTo(sp)
            fill_path.lineTo(sp)

        fill_path.lineTo(self._pt_to_screen(1.0, 0.0))
        fill_path.closeSubpath()

        fill_grad = QLinearGradient(r.topLeft(), r.bottomLeft())
        fill_grad.setColorAt(0.0, QColor(56, 189, 248, 95))
        fill_grad.setColorAt(1.0, QColor(14, 165, 233, 10))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill_grad)
        p.drawPath(fill_path)

        # Glowing Sky-Blue spline line
        glow_pen = QPen(QColor(56, 189, 248, 65), 6.0)
        p.setPen(glow_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(curve_path)

        p.setPen(QPen(QColor("#38BDF8"), 2.4))
        p.drawPath(curve_path)

        # Live stick tracer dot along curve
        if self._live_penetration is not None:
            lt = self._live_penetration
            ly = evaluate_curve(pts_norm, lt, smooth=smooth)
            lsp = self._pt_to_screen(lt, ly)
            p.setPen(QPen(QColor(34, 211, 238, 120), 1.3, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(lsp.x(), r.top()), QPointF(lsp.x(), r.bottom()))
            p.drawLine(QPointF(r.left(), lsp.y()), QPointF(r.right(), lsp.y()))

            halo = QColor("#22D3EE")
            halo.setAlpha(85)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(lsp, 11.0, 11.0)
            p.setBrush(QColor("#22D3EE"))
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.drawEllipse(lsp, 5.5, 5.5)

        # Draggable control points
        for i, (px, py) in enumerate(pts_norm):
            sp = self._pt_to_screen(px, py)
            is_hot = i in (self._drag_idx, self._hover_idx)
            if is_hot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(56, 189, 248, 90))
                p.drawEllipse(sp, 12.0, 12.0)

            p.setBrush(QColor("#FFFFFF" if is_hot else "#0EA5E9"))
            p.setPen(QPen(QColor("#BAE6FD" if is_hot else "#E0F2FE"), 2.0))
            p.drawEllipse(sp, 6.2 if is_hot else 5.2, 6.2 if is_hot else 5.2)

        p.end()


class MouseCurveDialog(QDialog):
    """Floating Curve Graph Popup Window for interactive mouse speed shaping."""

    curveUpdated = Signal()

    def __init__(
        self,
        channel_title: str,
        binding: RangeBinding,
        live_rc_getter: Callable[[], int] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.binding = binding
        self._live_rc_getter = live_rc_getter

        self.setWindowTitle(f"Mouse Speed Curve — {channel_title} ({binding.key})")
        self.setMinimumSize(620, 480)
        self.setStyleSheet("QDialog { background-color: #060B18; color: #E0F2FE; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t_lbl = QLabel(f"Speed Response Curve · {binding.key}")
        t_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #F8FAFC;")
        s_lbl = QLabel(
            f"Active Range: {binding.min_val} – {binding.max_val}  •  "
            "Drag points to shape acceleration; double-click graph to add points."
        )
        s_lbl.setStyleSheet("font-size: 11px; color: #7DD3FC;")
        title_col.addWidget(t_lbl)
        title_col.addWidget(s_lbl)
        hdr.addLayout(title_col, 1)

        self.live_readout = QLabel("Live: -- px/tick")
        self.live_readout.setStyleSheet(
            "background-color: #0B1326; color: #22D3EE; border: 1px solid #1E3A5F; "
            "border-radius: 8px; padding: 6px 12px; font-family: Consolas; font-weight: 700;"
        )
        hdr.addWidget(self.live_readout)
        root.addLayout(hdr)

        # Graph Canvas
        self.canvas = CurveGraphCanvas(binding, self)
        self.canvas.curveChanged.connect(self.curveUpdated.emit)
        root.addWidget(self.canvas, 1)

        # Curve Presets Row
        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        p_lbl = QLabel("Presets:")
        p_lbl.setStyleSheet("color: #94A3B8; font-weight: 700;")
        preset_row.addWidget(p_lbl)
        for name, pts in CURVE_PRESETS.items():
            btn = AnimatedPillButton(name, variant="secondary", radius=7.0)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _c=False, p_data=pts: self._apply_preset(p_data))
            preset_row.addWidget(btn)
        preset_row.addStretch(1)
        root.addLayout(preset_row)

        # Bottom Controls Row
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)

        spd_lbl = QLabel("Max Speed:")
        spd_lbl.setStyleSheet("color: #CBD5E1; font-weight: 600;")
        self.speed_spin = QSpinBox()
        self.speed_spin.setRange(1, 60)
        self.speed_spin.setSuffix(" px")
        self.speed_spin.setValue(binding.mouse_speed)
        self.speed_spin.valueChanged.connect(self._on_params_changed)

        self.prop_chk = QCheckBox("Proportional Curve")
        self.prop_chk.setChecked(binding.mouse_proportional)
        self.prop_chk.toggled.connect(self._on_params_changed)

        self.smooth_chk = QCheckBox("Smooth Spline")
        self.smooth_chk.setChecked(binding.mouse_curve_smooth)
        self.smooth_chk.toggled.connect(self._on_params_changed)

        ctrl_row.addWidget(spd_lbl)
        ctrl_row.addWidget(self.speed_spin)
        ctrl_row.addWidget(self.prop_chk)
        ctrl_row.addWidget(self.smooth_chk)
        ctrl_row.addStretch(1)

        reset_btn = AnimatedPillButton("Reset Curve", variant="secondary", radius=8.0)
        reset_btn.setFixedSize(104, 32)
        reset_btn.clicked.connect(lambda: self._apply_preset(DEFAULT_MOUSE_CURVE))

        done_btn = AnimatedPillButton("Done", variant="primary", radius=8.0)
        done_btn.setFixedSize(94, 32)
        done_btn.clicked.connect(self.accept)

        ctrl_row.addWidget(reset_btn)
        ctrl_row.addWidget(done_btn)
        root.addLayout(ctrl_row)

        # Live stick tracer timer
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_live_tick)
        self._timer.start()

    def _apply_preset(self, pts: list[list[float]]) -> None:
        self.binding.mouse_curve = normalize_curve_points([list(p) for p in pts])
        self.canvas.update()
        self.curveUpdated.emit()

    def _on_params_changed(self) -> None:
        self.binding.mouse_speed = self.speed_spin.value()
        self.binding.mouse_proportional = self.prop_chk.isChecked()
        self.binding.mouse_curve_smooth = self.smooth_chk.isChecked()
        self.canvas.update()
        self.curveUpdated.emit()

    def _on_live_tick(self) -> None:
        if self._live_rc_getter is None:
            return
        val = self._live_rc_getter()
        if self.binding.contains(val):
            pen = compute_stick_penetration(val, self.binding)
            mult = evaluate_curve(self.binding.mouse_curve, pen, smooth=self.binding.mouse_curve_smooth)
            if not self.binding.mouse_proportional:
                mult = 1.0
            px = mult * self.binding.mouse_speed
            self.canvas.set_live_penetration(pen)
            self.live_readout.setText(f"Live ({val}): {px:.1f} px/tick")
        else:
            self.canvas.set_live_penetration(None)
            self.live_readout.setText(f"Outside ({val})")
