"""Programmatic copper-obsidian & violet icon builder for window, tray, and .exe."""

from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF


def render_app_pixmap(size: int = 256) -> QPixmap:
    """Render an original Carbon-Obsidian + Copper-Orange + Electric-Violet RC Bridge emblem."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = float(size)
    margin = s * 0.06
    rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)

    # Carbon-Obsidian base badge with warm copper gradient border
    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#181A22"))
    grad.setColorAt(1.0, QColor("#0B0C10"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#FF6B2C"), s * 0.04))
    p.drawRoundedRect(rect, s * 0.24, s * 0.24)

    # Outer signal arc (2.4GHz telemetry waves) in Electric Violet
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#8B5CF6"), s * 0.032, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(s * 0.30, s * 0.14, s * 0.40, s * 0.24), 35 * 16, 110 * 16)
    p.setPen(QPen(QColor("#FF8F40"), s * 0.03, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(s * 0.38, s * 0.20, s * 0.24, s * 0.15), 35 * 16, 110 * 16)

    # Hexagonal / chamfered controller core
    body = QRectF(s * 0.18, s * 0.36, s * 0.64, s * 0.44)
    p.setBrush(QColor("#1F222E"))
    p.setPen(QPen(QColor("#2E3346"), s * 0.025))
    p.drawRoundedRect(body, s * 0.16, s * 0.16)

    # Left stick (Copper Orange) & Right stick (Electric Violet)
    for cx, col in ((s * 0.34, "#FF6B2C"), (s * 0.66, "#8B5CF6")):
        cy = s * 0.58
        p.setBrush(QColor("#101218"))
        p.setPen(QPen(QColor(col), s * 0.026))
        p.drawEllipse(QPointF(cx, cy), s * 0.105, s * 0.105)
        p.setBrush(QColor(col))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), s * 0.045, s * 0.045)

    # Center "6" chevron bridge accent
    p.setBrush(QColor("#FF8F40"))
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
