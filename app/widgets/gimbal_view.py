"""Live Mode-2 dual gimbal visualizer (Copper & Violet), aux badges, serial log, and calibration."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.models import CHANNEL_SPECS, RC_CENTER, RC_MAX, RC_MIN, AppSettings, ChannelCalibration
from app.serial_reader import ReceiverSnapshot


class GimbalWidget(QWidget):
    """Square RC stick visualizer with custom per-stick accent theme."""

    def __init__(
        self,
        title: str,
        x_label: str,
        y_label: str,
        accent_hex: str = "#FF6B2C",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.x_label = x_label
        self.y_label = y_label
        self.accent_hex = accent_hex
        self._x_val = RC_CENTER
        self._y_val = RC_CENTER
        self.setFixedSize(214, 228)

    def set_values(self, x_val: int, y_val: int) -> None:
        if x_val != self._x_val or y_val != self._y_val:
            self._x_val = x_val
            self._y_val = y_val
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        p.setPen(QColor("#F1F5F9"))
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        p.drawText(QRectF(0, 0, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.title)

        pad = 22.0
        box = QRectF(pad, 26.0, self.width() - 2 * pad, self.width() - 2 * pad)
        p.setBrush(QColor("#0B0C10"))
        p.setPen(QPen(QColor("#2A2E3D"), 1.6))
        p.drawRoundedRect(box, 16.0, 16.0)

        cx, cy = box.center().x(), box.center().y()
        p.setPen(QPen(QColor("#262A38"), 1.0, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(box.left() + 8, cy), QPointF(box.right() - 8, cy))
        p.drawLine(QPointF(cx, box.top() + 8), QPointF(cx, box.bottom() - 8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 15.0, 15.0)

        fx = (self._x_val - RC_MIN) / float(RC_MAX - RC_MIN)
        fy = 1.0 - (self._y_val - RC_MIN) / float(RC_MAX - RC_MIN)
        inset = 12.0
        px = box.left() + inset + fx * (box.width() - 2 * inset)
        py = box.top() + inset + fy * (box.height() - 2 * inset)

        accent = QColor(self.accent_hex)
        p.setPen(QPen(accent, 2.2))
        p.drawLine(QPointF(cx, cy), QPointF(px, py))

        glow = QColor(accent)
        glow.setAlpha(75)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(px, py), 14.5, 14.5)

        p.setBrush(accent.lighter(120))
        p.setPen(QPen(QColor("#FFFFFF"), 1.6))
        p.drawEllipse(QPointF(px, py), 7.5, 7.5)

        p.setPen(QColor("#94A3B8"))
        p.setFont(QFont("Consolas", 8))
        p.drawText(
            QRectF(0, box.bottom() + 4, self.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            f"{self.x_label}: {self._x_val}   {self.y_label}: {self._y_val}",
        )
        p.end()


class MonitorCalibrationTab(QWidget):
    """Live Mode-2 gimbal monitor, Arduino serial log, and axis calibration."""

    calibrationUpdated = Signal()
    startCalibrationRequested = Signal()
    finishCalibrationRequested = Signal()
    resetCalibrationRequested = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._calibrating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(12)

        telem_card = QFrame()
        telem_card.setStyleSheet(
            "QFrame { background-color: #15171E; border: 1px solid #262A38; border-radius: 12px; }"
        )
        telem_layout = QHBoxLayout(telem_card)
        telem_layout.setContentsMargins(18, 14, 18, 14)
        telem_layout.setSpacing(18)

        self.left_gimbal = GimbalWidget("Left Stick (Mode 2)", "Yaw", "Thr", accent_hex="#FF6B2C")
        self.right_gimbal = GimbalWidget("Right Stick (Mode 2)", "Roll", "Pitch", accent_hex="#8B5CF6")

        mid_col = QVBoxLayout()
        mid_col.setSpacing(10)
        mid_title = QLabel("Aux Switches & Serial Console")
        mid_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mid_title.setStyleSheet("color: #F1F5F9; font-size: 12px; font-weight: 700; border: none;")
        mid_col.addWidget(mid_title)

        self._aux_labels: dict[int, QLabel] = {}
        aux_grid = QGridLayout()
        aux_grid.setSpacing(8)
        for row_idx, cid in enumerate((5, 6, 7)):
            spec = CHANNEL_SPECS[cid - 1]
            name_lbl = QLabel(f"{spec.code} · {spec.name.split()[0]}")
            name_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
            val_lbl = QLabel("OFF (1000)")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl.setFixedWidth(104)
            val_lbl.setStyleSheet(
                """
                background-color: #0B0C10;
                color: #94A3B8;
                border: 1px solid #2A2E3D;
                border-radius: 6px;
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
        self.serial_log.setMaximumBlockCount(120)
        self.serial_log.setFixedHeight(104)
        self.serial_log.setPlaceholderText("Live Arduino serial messages (TELEMETRY, Failsafe, D5 x6)...")
        self.serial_log.setStyleSheet(
            """
            QPlainTextEdit {
                background-color: #0B0C10;
                color: #94A3B8;
                border: 1px solid #2A2E3D;
                border-radius: 8px;
                font-family: Consolas;
                font-size: 10px;
                padding: 5px;
            }
            """
        )
        mid_col.addWidget(self.serial_log)

        telem_layout.addWidget(self.left_gimbal)
        telem_layout.addLayout(mid_col, 1)
        telem_layout.addWidget(self.right_gimbal)
        root.addWidget(telem_card)

        cal_card = QFrame()
        cal_card.setStyleSheet(
            "QFrame { background-color: #15171E; border: 1px solid #262A38; border-radius: 12px; }"
        )
        cal_layout = QVBoxLayout(cal_card)
        cal_layout.setContentsMargins(18, 14, 18, 14)
        cal_layout.setSpacing(12)

        cal_hdr = QHBoxLayout()
        hdr_text = QVBoxLayout()
        t_lbl = QLabel("Analog Joystick Calibration & Deadzone (CH-1 to CH-4)")
        t_lbl.setStyleSheet("color: #F8FAFC; font-size: 13px; font-weight: 700; border: none;")
        s_lbl = QLabel(
            "Capture exact min, center, and max endpoints of cheap potentiometers and map them cleanly to 1000..1500..2000."
        )
        s_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        s_lbl.setWordWrap(True)
        hdr_text.addWidget(t_lbl)
        hdr_text.addWidget(s_lbl)
        cal_hdr.addLayout(hdr_text, 1)

        self.cal_btn = QPushButton("Start Calibration")
        self.cal_btn.setFixedHeight(34)
        self.cal_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #FF6B2C;
                color: #FFFFFF;
                border: none;
                font-weight: 800;
                border-radius: 8px;
                padding: 0 16px;
            }
            QPushButton:hover { background-color: #FF824D; }
            """
        )
        self.cal_btn.clicked.connect(self._on_cal_clicked)

        self.reset_cal_btn = QPushButton("Reset Defaults")
        self.reset_cal_btn.setFixedHeight(34)
        self.reset_cal_btn.clicked.connect(self.resetCalibrationRequested.emit)

        cal_hdr.addWidget(self.cal_btn)
        cal_hdr.addWidget(self.reset_cal_btn)
        cal_layout.addLayout(cal_hdr)

        self.cal_banner = QLabel(
            "Calibration Active: Keep both sticks centered for 1 second, then sweep BOTH sticks fully to every corner, then click 'Save Calibration'."
        )
        self.cal_banner.setVisible(False)
        self.cal_banner.setWordWrap(True)
        self.cal_banner.setStyleSheet(
            """
            background-color: #2D1B12;
            color: #FDBA74;
            border: 1px solid #FF6B2C;
            border-radius: 8px;
            padding: 8px 12px;
            font-size: 12px;
            font-weight: 600;
            """
        )
        cal_layout.addWidget(self.cal_banner)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        headers = ("Channel", "Raw Serial", "Calibrated (1000–2000)", "Captured Bounds", "Deadzone", "Invert")
        for col, h in enumerate(headers):
            hl = QLabel(h)
            hl.setStyleSheet("color: #6B7280; font-size: 11px; font-weight: 700; border: none;")
            grid.addWidget(hl, 0, col)

        self._raw_lbls: dict[int, QLabel] = {}
        self._rc_lbls: dict[int, QLabel] = {}
        self._bounds_lbls: dict[int, QLabel] = {}
        self._dz_spins: dict[int, QSpinBox] = {}
        self._inv_checks: dict[int, QCheckBox] = {}

        for row_idx, spec in enumerate(CHANNEL_SPECS[:4], start=1):
            cid = spec.channel_id
            cal = settings.calibrations[cid]

            ch_lbl = QLabel(f"{spec.code} · {spec.name}")
            ch_lbl.setStyleSheet("color: #F1F5F9; font-size: 12px; font-weight: 600; border: none;")
            raw_lbl = QLabel("1500")
            raw_lbl.setStyleSheet("color: #94A3B8; font-family: Consolas; border: none;")
            rc_lbl = QLabel("1500")
            rc_lbl.setStyleSheet("color: #FFA66B; font-family: Consolas; font-weight: 700; border: none;")
            bnd_lbl = QLabel(self._format_bounds(cal))
            bnd_lbl.setStyleSheet("color: #94A3B8; font-family: Consolas; font-size: 11px; border: none;")

            dz_spin = QSpinBox()
            dz_spin.setRange(0, 150)
            dz_spin.setSingleStep(5)
            dz_spin.setValue(cal.deadzone)
            dz_spin.valueChanged.connect(lambda v, c=cid: self._on_dz_changed(c, v))

            inv_chk = QCheckBox("Invert")
            inv_chk.setChecked(cal.invert)
            inv_chk.setStyleSheet("border: none;")
            inv_chk.toggled.connect(lambda checked, c=cid: self._on_inv_changed(c, checked))

            grid.addWidget(ch_lbl, row_idx, 0)
            grid.addWidget(raw_lbl, row_idx, 1)
            grid.addWidget(rc_lbl, row_idx, 2)
            grid.addWidget(bnd_lbl, row_idx, 3)
            grid.addWidget(dz_spin, row_idx, 4)
            grid.addWidget(inv_chk, row_idx, 5)

            self._raw_lbls[cid] = raw_lbl
            self._rc_lbls[cid] = rc_lbl
            self._bounds_lbls[cid] = bnd_lbl
            self._dz_spins[cid] = dz_spin
            self._inv_checks[cid] = inv_chk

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
        if active:
            self.cal_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #8B5CF6;
                    color: #FFFFFF;
                    border: none;
                    font-weight: 800;
                    border-radius: 8px;
                    padding: 0 16px;
                }
                """
            )
        else:
            self.cal_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #FF6B2C;
                    color: #FFFFFF;
                    border: none;
                    font-weight: 800;
                    border-radius: 8px;
                    padding: 0 16px;
                }
                QPushButton:hover { background-color: #FF824D; }
                """
            )

    def _on_dz_changed(self, cid: int, value: int) -> None:
        self._settings.calibrations[cid].deadzone = value
        self.calibrationUpdated.emit()

    def _on_inv_changed(self, cid: int, checked: bool) -> None:
        self._settings.calibrations[cid].invert = checked
        self.calibrationUpdated.emit()

    def refresh_calibration_fields(self) -> None:
        for cid in range(1, 5):
            cal = self._settings.calibrations[cid]
            self._bounds_lbls[cid].setText(self._format_bounds(cal))
            self._dz_spins[cid].blockSignals(True)
            self._dz_spins[cid].setValue(cal.deadzone)
            self._dz_spins[cid].blockSignals(False)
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
                background-color: {'#2D1B12' if is_on else '#0B0C10'};
                color: {'#FFA66B' if is_on else '#94A3B8'};
                border: 1px solid {'#FF6B2C' if is_on else '#2A2E3D'};
                border-radius: 6px;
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
            self._rc_lbls[cid].setText(str(rc))
