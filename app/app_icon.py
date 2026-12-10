"""Programmatic Deep-Blue & Sky-Blue emblem builder for window, tray, and .exe."""

from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF


def render_app_pixmap(size: int = 256) -> QPixmap:
    """Render a Midnight-Blue & Glowing Sky-Blue RC Bridge Studio emblem."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = float(size)
    margin = s * 0.06
    rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)

    # Midnight Navy -> Cobalt gradient badge with Sky-Blue border
    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#0F1D3A"))
    grad.setColorAt(1.0, QColor("#050A17"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#38BDF8"), s * 0.038))
    p.drawRoundedRect(rect, s * 0.24, s * 0.24)

    # Telemetry arcs in Sky-Blue & Ice-Cyan
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#22D3EE"), s * 0.03, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(s * 0.28, s * 0.13, s * 0.44, s * 0.25), 35 * 16, 110 * 16)
    p.setPen(QPen(QColor("#3B82F6"), s * 0.03, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(s * 0.37, s * 0.19, s * 0.26, s * 0.16), 35 * 16, 110 * 16)

    # Controller chassis
    body = QRectF(s * 0.18, s * 0.36, s * 0.64, s * 0.44)
    p.setBrush(QColor("#112142"))
    p.setPen(QPen(QColor("#1E3A6E"), s * 0.025))
    p.drawRoundedRect(body, s * 0.16, s * 0.16)

    # Left stick (Sky Blue) & Right stick (Ice Cyan)
    for cx, col in ((s * 0.34, "#38BDF8"), (s * 0.66, "#22D3EE")):
        cy = s * 0.58
        p.setBrush(QColor("#060B18"))
        p.setPen(QPen(QColor(col), s * 0.026))
        p.drawEllipse(QPointF(cx, cy), s * 0.105, s * 0.105)
        p.setBrush(QColor(col))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), s * 0.045, s * 0.045)

    # Center glowing blue chevron diamond
    p.setBrush(QColor("#60A5FA"))
    p.setPen(Qt.PenStyle.NoPen)
    diamond = QPolygonF([
        QPointF(s * 0.50, s * 0.46),
        QPointF(s * 0.55, s * 0.58),
        QPointF(s * 0.50, s * 0.70),
        QPointF(s * 0.45, s * 0.58),
    ])
    p.drawPolygon(diamond)

    p.end()
    return pix


def build_app_icon() -> QIcon:
    """Build multi-resolution QIcon for window titlebar and Windows tray."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_pixmap(sz))
    return icon


def ensure_ico_file(path: Path) -> Path:
    """Save multi-size .ico file for PyInstaller executable icon."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pix = render_app_pixmap(256)
    pix.save(str(path), "ICO")
    return path
