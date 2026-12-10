"""Programmatic icon builder for window and system tray."""

from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap


def render_app_pixmap(size: int = 256) -> QPixmap:
    """Render a crisp dark-cyan RC-transmitter-meets-gamepad emblem."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = float(size)
    margin = s * 0.06
    rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)

    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#111827"))
    grad.setColorAt(1.0, QColor("#0B1324"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#00D2A0"), s * 0.035))
    p.drawRoundedRect(rect, s * 0.22, s * 0.22)

    p.setPen(QPen(QColor("#38BDF8"), s * 0.045, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(s * 0.5, s * 0.16), QPointF(s * 0.5, s * 0.30))

    body = QRectF(s * 0.18, s * 0.30, s * 0.64, s * 0.46)
    p.setBrush(QColor("#1E293B"))
    p.setPen(QPen(QColor("#334155"), s * 0.025))
    p.drawRoundedRect(body, s * 0.12, s * 0.12)

    for cx in (s * 0.34, s * 0.66):
        cy = s * 0.53
        r_outer = s * 0.11
        p.setBrush(QColor("#0F172A"))
        p.setPen(QPen(QColor("#00D2A0"), s * 0.024))
        p.drawEllipse(QPointF(cx, cy), r_outer, r_outer)
        p.setBrush(QColor("#00D2A0"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), s * 0.042, s * 0.042)

    p.setBrush(QColor("#38BDF8"))
    p.drawRoundedRect(QRectF(s * 0.46, s * 0.44, s * 0.08, s * 0.18), s * 0.02, s * 0.02)

    p.end()
    return pix


def build_app_icon() -> QIcon:
    """Build multi-resolution QIcon for window titlebar and Windows tray."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_pixmap(sz))
    return icon


def ensure_ico_file(path: Path) -> Path:
    """Save multi-size .ico file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pix = render_app_pixmap(256)
    pix.save(str(path), "ICO")
    return path
