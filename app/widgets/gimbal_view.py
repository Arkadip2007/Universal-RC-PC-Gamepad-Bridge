"""Polished Mode-2 Dual Gimbal Visualizer (with motion trail) & Deadzone-Free Calibration."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from app.models import CHANNEL_SPECS, RC_CENTER, RC_MAX, RC_MIN, AppSettings, ChannelCalibration
from app.serial_reader import ReceiverSnapshot
from app.widgets.animated_button import AnimatedPillButton


class GimbalWidget(QWidget):
    """High-precision Mode-2 oscilloscope-style RC stick visualizer with fading trail."""

    def __init__(
        self,
        title: str,
        x_label: str,
        y_label: str,
        accent_hex: str = "#38BDF8",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.x_label = x_label
        self.y_label = y_label
        self.accent_hex = accent_hex
        self._x_val = RC_CENTER
        self._y_val = RC_CENTER
        self._trail: deque[tuple[int, int]] = deque(maxlen=14)
        self.setFixedSize(236, 256)

    def set_values(self, x_val: int, y_val: int) -> None:
        if x_val != self._x_val or y_val != self._y_val:
            self._x_val = x_val
            self._y_val = y_val
            self._trail.append((x_val, y_val))
            self.update()

    def _to_point(self, box: QRectF, vx: int, vy: int) -> QPointF:
        fx = (vx - RC_MIN) / float(RC_MAX - RC_MIN)
        fy = 1.0 - (vy - RC_MIN) / float(RC_MAX - RC_MIN)
        inset = 14.0
        px = box.left() + inset + fx * (box.width() - 2 * inset)
        py = box.top() + inset + fy * (box.height() - 2 * inset)
        return QPointF(px, py)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        p.setPen(QColor("#E0F2FE"))
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        p.drawText(QRectF(0, 0, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.title)

        pad = 18.0
        size = self.width() - 2 * pad
        box = QRectF(pad, 26.0, size, size)
        p.setBrush(QColor("#050914"))
        p.setPen(QPen(QColor("#1E3A5F"), 1.6))
        p.drawRoundedRect(box, 18.0, 18.0)

        cx, cy = box.center().x(), box.center().y()
        # Concentric rings (33%, 66%, 100%)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for frac in (0.30, 0.60, 0.90):
            rad = (size - 28.0) * 0.5 * frac
            p.setPen(QPen(QColor("#0F2342"), 1.0, Qt.PenStyle.DotLine if frac < 0.9 else Qt.PenStyle.SolidLine))
            p.drawEllipse(QPointF(cx, cy), rad, rad)

        # Crosshair lines
        p.setPen(QPen(QColor("#162E52"), 1.0, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(box.left() + 10, cy), QPointF(box.right() - 10, cy))
        p.drawLine(QPointF(cx, box.top() + 10), QPointF(cx, box.bottom() - 10))

        # Motion comet trail
        accent = QColor(self.accent_hex)
        n_trail = len(self._trail)
        for i, (tx, ty) in enumerate(self._trail):
            alpha = int(110 * ((i + 1) / float(max(1, n_trail))))
            t_col = QColor(accent)
            t_col.setAlpha(alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t_col)
            pt = self._to_point(box, tx, ty)
            r = 2.0 + 3.0 * ((i + 1) / float(max(1, n_trail)))
            p.drawEllipse(pt, r, r)

        cur_pt = self._to_point(box, self._x_val, self._y_val)
        p.setPen(QPen(accent, 2.2))
        p.drawLine(QPointF(cx, cy), cur_pt)

        glow = QColor(accent)
        glow.setAlpha(80)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(cur_pt, 15.0, 15.0)

        p.setBrush(accent.lighter(125))
        p.setPen(QPen(QColor("#FFFFFF"), 1.6))
        p.drawEllipse(cur_pt, 7.5, 7.5)

        pct_x = int(round(((self._x_val - RC_CENTER) / 500.0) * 100))
        pct_y = int(round(((self._y_val - RC_CENTER) / 500.0) * 100))

        p.setPen(QColor("#7DD3FC"))
        p.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        p.drawText(
            QRectF(0, box.bottom() + 4, self.width(), 16),
            Qt.AlignmentFlag.AlignCenter,
            f"{self.x_label}:{self._x_val} ({pct_x:+d}%)  {self.y_label}:{self._y_val} ({pct_y:+d}%)",
        )
        p.end()


class MonitorCalibrationTab(QWidget):
    """Polished Dual Gimbal Monitor, Aux Badges, Serial Log, and Deadzone-Free Calibration."""

    calibrationUpdated = Signal()
    startCalibrationRequested = Signal()
    finishCalibrationRequested = Signal()
    resetCalibrationRequested = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._calibrating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 4)
        root.setSpacing(12)

        telem_card = QFrame()
        telem_card.setStyleSheet(
            "QFrame { background-color: #0E182E; border: 1px solid #1B2D4F; border-radius: 14px; }"
        )
        telem_layout = QHBoxLayout(telem_card)
        telem_layout.setContentsMargins(18, 14, 18, 14)
        telem_layout.setSpacing(18)

        self.left_gimbal = GimbalWidget("Left Stick (Mode 2)", "Y", "T", accent_hex="#38BDF8")
        self.right_gimbal = GimbalWidget("Right Stick (Mode 2)", "R", "P", accent_hex="#22D3EE")

        mid_col = QVBoxLayout()
        mid_col.setSpacing(10)
        mid_title = QLabel("Aux Switches & Live Serial Console")
        mid_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mid_title.setStyleSheet("color: #E0F2FE; font-size: 12px; font-weight: 700; border: none;")
        mid_col.addWidget(mid_title)

        self._aux_labels: dict[int, QLabel] = {}
        aux_grid = QGridLayout()
        aux_grid.setSpacing(8)
        for row_idx, cid in enumerate((5, 6, 7)):
            spec = CHANNEL_SPECS[cid - 1]
            label_txt = "CH-7 · TX Sw (Diag)" if cid == 7 else f"{spec.code} · {spec.name.split()[0]}"
            name_lbl = QLabel(label_txt)
            name_lbl.setStyleSheet("color: #93C5FD; font-size: 11px; font-weight: 600; border: none;")
            if cid == 7:
                name_lbl.setToolTip(
                    "Raw serial CH7 flag from firmware (diagnostic display only; ignored by Range Mapper)"
                )
            val_lbl = QLabel("OFF (1000)")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl.setFixedWidth(108)
            val_lbl.setStyleSheet(
                """
                background-color: #050914;
                color: #64748B;
                border: 1px solid #1B2D4F;
                border-radius: 7px;
                padding: 5px 8px;
                font-family: Consolas;
                font-weight: 700;
                font-size: 11px;
                """
            )
            aux_grid.addWidget(name_lbl, row_idx, 0)
            aux_grid.addWidget(val_lbl, row_idx, 1)
            self._aux_labels[cid] = val_lbl
        mid_col.addLayout(aux_grid)

        self.serial_log = QPlainTextEdit()
        self.serial_log.setReadOnly(True)
        self.serial_log.setMaximumBlockCount(140)
        self.serial_log.setFixedHeight(124)
        self.serial_log.setPlaceholderText("Live Arduino serial messages (TELEMETRY, Failsafe, D5 x6)...")
        self.serial_log.setStyleSheet(
            """
            QPlainTextEdit {
                background-color: #050914;
                color: #93C5FD;
                border: 1px solid #1B2D4F;
                border-radius: 8px;
                font-family: Consolas;
                font-size: 10px;
                padding: 6px;
            }
            """
        )
        mid_col.addWidget(self.serial_log)

        telem_layout.addWidget(self.left_gimbal)
        telem_layout.addLayout(mid_col, 1)
        telem_layout.addWidget(self.right_gimbal)
        root.addWidget(telem_card)

        # Calibration Card (NO Deadzone - slider handles range gaps directly!)
        cal_card = QFrame()
        cal_card.setStyleSheet(
            "QFrame { background-color: #0E182E; border: 1px solid #1B2D4F; border-radius: 14px; }"
        )
        cal_layout = QVBoxLayout(cal_card)
        cal_layout.setContentsMargins(18, 14, 18, 14)
        cal_layout.setSpacing(12)

        cal_hdr = QHBoxLayout()
        hdr_text = QVBoxLayout()
        t_lbl = QLabel("Analog Joystick Range Calibration (CH-1 to CH-4)")
        t_lbl.setStyleSheet("color: #F0F9FF; font-size: 13px; font-weight: 800; border: none;")
        s_lbl = QLabel(
            "Maps cheap/asymmetric joystick endpoints cleanly to 1000..1500..2000. "
            "No hidden deadzone clipping — your range slider gaps define deadzones directly!"
        )
        s_lbl.setStyleSheet("color: #7DD3FC; font-size: 11px; border: none;")
        s_lbl.setWordWrap(True)
        hdr_text.addWidget(t_lbl)
        hdr_text.addWidget(s_lbl)
        cal_hdr.addLayout(hdr_text, 1)

        self.cal_btn = AnimatedPillButton("Start Calibration", variant="primary", radius=8.0)
        self.cal_btn.setFixedSize(144, 34)
        self.cal_btn.clicked.connect(self._on_cal_clicked)

        self.reset_cal_btn = AnimatedPillButton("Reset Defaults", variant="secondary", radius=8.0)
        self.reset_cal_btn.setFixedSize(124, 34)
        self.reset_cal_btn.clicked.connect(self.resetCalibrationRequested.emit)

        cal_hdr.addWidget(self.cal_btn)
        cal_hdr.addWidget(self.reset_cal_btn)
        cal_layout.addLayout(cal_hdr)

        self.cal_banner = QLabel(
            "Calibration Active: Keep both sticks centered briefly, then sweep BOTH sticks fully to every edge, then click 'Save Calibration'."
        )
        self.cal_banner.setVisible(False)
        self.cal_banner.setWordWrap(True)
        self.cal_banner.setStyleSheet(
            """
            background-color: #0C4A6E;
            color: #E0F2FE;
            border: 1px solid #38BDF8;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 12px;
            font-weight: 600;
            """
        )
        cal_layout.addWidget(self.cal_banner)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)
        headers = ("Channel", "Raw Serial", "Calibrated Bar", "Output", "Captured Bounds", "Invert")
        for col, h in enumerate(headers):
            hl = QLabel(h)
            hl.setStyleSheet("color: #64748B; font-size: 11px; font-weight: 700; border: none;")
            grid.addWidget(hl, 0, col)

        self._raw_lbls: dict[int, QLabel] = {}
        self._bars: dict[int, QProgressBar] = {}
        self._rc_lbls: dict[int, QLabel] = {}
        self._bounds_lbls: dict[int, QLabel] = {}
        self._inv_checks: dict[int, QCheckBox] = {}

        for row_idx, spec in enumerate(CHANNEL_SPECS[:4], start=1):
            cid = spec.channel_id
            cal = settings.calibrations[cid]

            ch_lbl = QLabel(f"{spec.code} · {spec.name}")
            ch_lbl.setStyleSheet("color: #F0F9FF; font-size: 12px; font-weight: 600; border: none;")
            raw_lbl = QLabel("1500")
            raw_lbl.setStyleSheet("color: #93C5FD; font-family: Consolas; border: none;")

            bar = QProgressBar()
            bar.setRange(1000, 2000)
            bar.setValue(1500)
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            bar.setStyleSheet(
                """
                QProgressBar { background-color: #050914; border: 1px solid #1B2D4F; border-radius: 5px; }
                QProgressBar::chunk { background-color: #38BDF8; border-radius: 4px; }
                """
            )

            rc_lbl = QLabel("1500")
            rc_lbl.setStyleSheet("color: #22D3EE; font-family: Consolas; font-weight: 700; border: none;")
            bnd_lbl = QLabel(self._format_bounds(cal))
            bnd_lbl.setStyleSheet("color: #94A3B8; font-family: Consolas; font-size: 11px; border: none;")

            inv_chk = QCheckBox("Invert")
            inv_chk.setChecked(cal.invert)
            inv_chk.setStyleSheet("border: none;")
            inv_chk.toggled.connect(lambda checked, c=cid: self._on_inv_changed(c, checked))

            grid.addWidget(ch_lbl, row_idx, 0)
            grid.addWidget(raw_lbl, row_idx, 1)
            grid.addWidget(bar, row_idx, 2)
            grid.addWidget(rc_lbl, row_idx, 3)
            grid.addWidget(bnd_lbl, row_idx, 4)
            grid.addWidget(inv_chk, row_idx, 5)

            self._raw_lbls[cid] = raw_lbl
            self._bars[cid] = bar
            self._rc_lbls[cid] = rc_lbl
            self._bounds_lbls[cid] = bnd_lbl
            self._inv_checks[cid] = inv_chk

        grid.setColumnStretch(2, 1)
        cal_layout.addLayout(grid)
        root.addWidget(cal_card)
        root.addStretch(1)

    @staticmethod
    def _format_bounds(cal: ChannelCalibration) -> str:
        return f"[{cal.raw_min} .. {cal.raw_center} .. {cal.raw_max}]"

    def append_log_lines(self, lines: list[str]) -> None:
        for line in lines:
            self.serial_log.appendPlainText(line)

    def _on_cal_clicked(self) -> None:
        if not self._calibrating:
            self.startCalibrationRequested.emit()
        else:
            self.finishCalibrationRequested.emit()

    def set_calibrating(self, active: bool) -> None:
        self._calibrating = active
        self.cal_banner.setVisible(active)
        self.cal_btn.setText("Save Calibration" if active else "Start Calibration")
        self.cal_btn.set_variant("cyan" if active else "primary")

    def _on_inv_changed(self, cid: int, checked: bool) -> None:
        self._settings.calibrations[cid].invert = checked
        self.calibrationUpdated.emit()

    def refresh_calibration_fields(self) -> None:
        for cid in range(1, 5):
            cal = self._settings.calibrations[cid]
            self._bounds_lbls[cid].setText(self._format_bounds(cal))
            self._inv_checks[cid].blockSignals(True)
            self._inv_checks[cid].setChecked(cal.invert)
            self._inv_checks[cid].blockSignals(False)

    def update_snapshot(self, snap: ReceiverSnapshot) -> None:
        self.left_gimbal.set_values(snap.channels.get(2, RC_CENTER), snap.channels.get(1, RC_CENTER))
        self.right_gimbal.set_values(snap.channels.get(4, RC_CENTER), snap.channels.get(3, RC_CENTER))

        for cid, lbl in self._aux_labels.items():
            val = snap.channels.get(cid, RC_MIN)
            is_on = val >= 1500
            lbl.setText(f"{'ON' if is_on else 'OFF'} ({val})")
            lbl.setStyleSheet(
                f"""
                background-color: {'#0C4A6E' if is_on else '#050914'};
                color: {'#7DD3FC' if is_on else '#64748B'};
                border: 1px solid {'#38BDF8' if is_on else '#1B2D4F'};
                border-radius: 7px;
                padding: 5px 8px;
                font-family: Consolas;
                font-weight: 700;
                font-size: 11px;
                """
            )

        for cid in range(1, 5):
            raw = snap.raw_axes[cid - 1]
            rc = snap.channels.get(cid, RC_CENTER)
            self._raw_lbls[cid].setText(str(raw))
            self._bars[cid].setValue(rc)
            self._rc_lbls[cid].setText(str(rc))
