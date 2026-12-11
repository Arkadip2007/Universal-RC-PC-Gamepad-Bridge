"""Web-inspired animated QPushButton with smooth hover glow, gradient sweep, and press micro-motion."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QPushButton, QWidget

_VARIANT_THEMES: dict[str, dict[str, str]] = {
    "primary": {
        "bg0": "#0284C7",
        "bg1": "#2563EB",
        "hover0": "#0EA5E9",
        "hover1": "#3B82F6",
        "border": "#38BDF8",
        "hover_border": "#BAE6FD",
        "text": "#FFFFFF",
        "glow": "#38BDF8",
    },
    "secondary": {
        "bg0": "#0F1B35",
        "bg1": "#0B1326",
        "hover0": "#162952",
        "hover1": "#112040",
        "border": "#1E3A5F",
        "hover_border": "#38BDF8",
        "text": "#E0F2FE",
        "glow": "#38BDF8",
    },
    "cyan": {
        "bg0": "#0E3A5C",
        "bg1": "#082844",
        "hover0": "#0284C7",
        "hover1": "#0369A1",
        "border": "#22D3EE",
        "hover_border": "#A5F3FC",
        "text": "#ECFEFF",
        "glow": "#22D3EE",
    },
    "active": {
        "bg0": "#0C4A6E",
        "bg1": "#075985",
        "hover0": "#0284C7",
        "hover1": "#0EA5E9",
        "border": "#38BDF8",
        "hover_border": "#7DD3FC",
        "text": "#E0F2FE",
        "glow": "#38BDF8",
    },
    "danger": {
        "bg0": "#581124",
        "bg1": "#3B0A18",
        "hover0": "#9F1239",
        "hover1": "#700D28",
        "border": "#E11D48",
        "hover_border": "#FB7185",
        "text": "#FFE4E6",
        "glow": "#FB7185",
    },
    "muted": {
        "bg0": "#0B1222",
        "bg1": "#080E1B",
        "hover0": "#13203C",
        "hover1": "#0E182E",
        "border": "#1E293B",
        "hover_border": "#38BDF8",
        "text": "#64748B",
        "glow": "#38BDF8",
    },
}


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


class AnimatedPillButton(QPushButton):
    """Smooth animated button featuring hover aura, gradient fill transition, and shimmer sweep."""

    def __init__(
        self,
        text: str = "",
        variant: str = "secondary",
        radius: float = 9.0,
        shimmer_on_hover: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._variant = variant
        self._radius = radius
        self._shimmer_on_hover = shimmer_on_hover
        self._swatch_color: str | None = None
        self._hover_t = 0.0
        self._press_t = 0.0
        self._shimmer_t = -0.35

        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(190)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_val)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(110)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._press_anim.valueChanged.connect(self._on_press_val)

        self._shimmer_anim = QVariantAnimation(self)
        self._shimmer_anim.setDuration(460)
        self._shimmer_anim.setStartValue(-0.35)
        self._shimmer_anim.setEndValue(1.35)
        self._shimmer_anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._shimmer_anim.valueChanged.connect(self._on_shimmer_val)

    def set_variant(self, variant: str) -> None:
        if self._variant != variant:
            self._variant = variant
            self.update()

    def set_swatch_color(self, hex_color: str | None) -> None:
        if self._swatch_color != hex_color:
            self._swatch_color = hex_color
            self.update()

    def _on_hover_val(self, val) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_val(self, val) -> None:
        self._press_t = float(val)
        self.update()

    def _on_shimmer_val(self, val) -> None:
        self._shimmer_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_t)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
            if self._shimmer_on_hover:
                self._shimmer_anim.stop()
                self._shimmer_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        theme = _VARIANT_THEMES.get(self._variant, _VARIANT_THEMES["secondary"])
        enabled = self.isEnabled()
        ht = self._hover_t if enabled else 0.0
        pt = self._press_t if enabled else 0.0

        rect = QRectF(1.5, 1.5 + pt * 1.0, self.width() - 3.0, self.height() - 3.0 - pt * 0.5)

        # Soft outer glow halo on hover
        if ht > 0.02 and enabled:
            glow = QColor(theme["glow"])
            glow.setAlpha(int(48 * ht))
            p.setPen(QPen(glow, 3.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, self._radius, self._radius)

        # Gradient fill
        c0 = _lerp_color(QColor(theme["bg0"]), QColor(theme["hover0"]), ht)
        c1 = _lerp_color(QColor(theme["bg1"]), QColor(theme["hover1"]), ht)
        if not enabled:
            c0 = QColor("#0B1120")
            c1 = QColor("#080D1A")

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)

        border_col = _lerp_color(QColor(theme["border"]), QColor(theme["hover_border"]), ht)
        if not enabled:
            border_col = QColor("#172033")

        p.setBrush(grad)
        p.setPen(QPen(border_col, 1.35 + 0.4 * ht))
        p.drawRoundedRect(rect, self._radius, self._radius)

        # Animated diagonal shimmer sweep across the button
        if enabled and -0.3 < self._shimmer_t < 1.3 and self._shimmer_anim.state() == QVariantAnimation.State.Running:
            p.save()
            sx = rect.left() + self._shimmer_t * rect.width()
            shimmer_grad = QLinearGradient(sx - 30.0, rect.top(), sx + 30.0, rect.bottom())
            shimmer_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            shimmer_grad.setColorAt(0.5, QColor(186, 230, 253, 55))
            shimmer_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(shimmer_grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rect, self._radius, self._radius)
            p.restore()

        # Crisp text (and optional circular color swatch on left)
        txt_col = QColor(theme["text"] if enabled else "#3B4963")
        p.setPen(txt_col)
        font = self.font()
        if font.weight() < QFont.Weight.DemiBold:
            font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        if self._swatch_color:
            sw = QColor(self._swatch_color) if QColor.isValidColorName(self._swatch_color) else QColor("#38BDF8")
            if not enabled:
                sw.setAlpha(70)
            cx = rect.left() + 13.0
            cy = rect.center().y()
            p.setBrush(sw)
            p.setPen(QPen(QColor("#FFFFFF" if enabled else "#3B4963"), 1.3))
            p.drawEllipse(QPointF(cx, cy), 5.5, 5.5)
            p.setPen(txt_col)
            txt_rect = rect.adjusted(22.0, 0.0, -4.0, 0.0)
            p.drawText(txt_rect, Qt.AlignmentFlag.AlignCenter, self.text())
        else:
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()
