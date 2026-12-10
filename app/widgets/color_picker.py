"""Ocean-Blue MS-Paint-inspired custom color picker dialog with 2D HSV spectrum & pill preview."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.widgets.animated_button import AnimatedPillButton

STUDIO_SWATCHES: tuple[str, ...] = (
    "#38BDF8",  # Sky Blue
    "#3B82F6",  # Royal Blue
    "#22D3EE",  # Ice Cyan
    "#6366F1",  # Electric Indigo
    "#0EA5E9",  # Cerulean Blue
    "#818CF8",  # Periwinkle
    "#2DD4BF",  # Aqua Teal
    "#10B981",  # Emerald Green
    "#84CC16",  # Lime Pulse
    "#FACC15",  # Solar Gold
    "#FB923C",  # Amber Orange
    "#F97316",  # Neon Orange
    "#EF4444",  # Crimson Red
    "#F43F5E",  # Rose Neon
    "#EC4899",  # Hot Pink
    "#A855F7",  # Vivid Violet
)


class _SpectrumSquare(QWidget):
    """2D Saturation (X) x Brightness/Value (Y) color picker canvas for the active Hue."""

    svChanged = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(256, 224)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._hue: float = 0.55
        self._sat: float = 0.77
        self._val: float = 0.97
        self._dragging: bool = False
        self._cache_hue: float = -1.0
        self._cache_img: QImage | None = None

    def set_hsv(self, h: float, s: float, v: float) -> None:
        self._hue = max(0.0, min(1.0, h))
        self._sat = max(0.0, min(1.0, s))
        self._val = max(0.0, min(1.0, v))
        self.update()

    def _ensure_image(self) -> QImage:
        w, h = max(1, self.width()), max(1, self.height())
        if self._cache_img is not None and abs(self._cache_hue - self._hue) < 1e-4:
            return self._cache_img

        img = QImage(w, h, QImage.Format.Format_RGB32)
        p = QPainter(img)
        pure = QColor.fromHsvF(self._hue, 1.0, 1.0)
        h_grad = QLinearGradient(0, 0, w, 0)
        h_grad.setColorAt(0.0, QColor(255, 255, 255))
        h_grad.setColorAt(1.0, pure)
        p.fillRect(0, 0, w, h, h_grad)

        v_grad = QLinearGradient(0, 0, 0, h)
        v_grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        v_grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.fillRect(0, 0, w, h, v_grad)
        p.end()

        self._cache_img = img
        self._cache_hue = self._hue
        return img

    def _pick_at(self, pos: QPointF) -> None:
        w = max(1.0, float(self.width() - 1))
        h = max(1.0, float(self.height() - 1))
        s = max(0.0, min(1.0, pos.x() / w))
        v = max(0.0, min(1.0, 1.0 - (pos.y() / h)))
        self._sat = s
        self._val = v
        self.svChanged.emit(s, v)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._pick_at(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            self._pick_at(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        img = self._ensure_image()
        p.drawImage(0, 0, img)

        p.setPen(QPen(QColor("#1E3A5F"), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)

        cx = self._sat * (self.width() - 1)
        cy = (1.0 - self._val) * (self.height() - 1)
        p.setPen(QPen(QColor("#000000"), 2.4))
        p.drawEllipse(QPointF(cx, cy), 6.5, 6.5)
        p.setPen(QPen(QColor("#FFFFFF"), 1.8))
        p.drawEllipse(QPointF(cx, cy), 6.5, 6.5)
        p.end()


class _HueSliderBar(QWidget):
    """Vertical 0-359 degree Rainbow Hue selector bar."""

    hueChanged = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 224)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self._hue: float = 0.55
        self._dragging: bool = False

    def set_hue(self, h: float) -> None:
        self._hue = max(0.0, min(0.9999, h))
        self.update()

    def _pick_at(self, y: float) -> None:
        h_px = max(1.0, float(self.height() - 1))
        hue = max(0.0, min(0.9999, y / h_px))
        self._hue = hue
        self.hueChanged.emit(hue)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._pick_at(event.position().y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            self._pick_at(event.position().y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bar = QRectF(4.0, 1.0, self.width() - 8.0, self.height() - 2.0)
        grad = QLinearGradient(bar.topLeft(), bar.bottomLeft())
        for i in range(7):
            frac = i / 6.0
            grad.setColorAt(frac, QColor.fromHsvF(min(0.9999, frac), 1.0, 1.0))

        p.setBrush(grad)
        p.setPen(QPen(QColor("#1E3A5F"), 1.2))
        p.drawRoundedRect(bar, 5.0, 5.0)

        cy = self._hue * (self.height() - 1)
        indicator = QRectF(1.0, max(1.0, min(self.height() - 7.0, cy - 3.0)), self.width() - 2.0, 6.0)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#050914"), 1.4))
        p.drawRoundedRect(indicator, 2.5, 2.5)
        p.end()


class _PillPreviewBanner(QWidget):
    """Live miniature capsule pill preview showing how the chosen color looks on the slider."""

    def __init__(self, label_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label_text = label_text
        self._color = QColor("#38BDF8")
        self.setFixedHeight(42)

    def set_preview_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: ARG002, N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setBrush(QColor("#050914"))
        p.setPen(QPen(QColor("#1B2D4F"), 1.2))
        p.drawRoundedRect(bg, 9.0, 9.0)

        pill = QRectF(12, 7, self.width() - 24, self.height() - 14)
        glow = QColor(self._color)
        glow.setAlpha(68)
        p.setPen(QPen(glow, 4.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(pill, 12.0, 12.0)

        fill = QColor(self._color)
        fill.setAlpha(155)
        p.setBrush(fill)
        p.setPen(QPen(self._color.lighter(135), 2.0))
        p.drawRoundedRect(pill, 12.0, 12.0)

        font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor("#FFFFFF"))
        text = QFontMetrics(font).elidedText(
            f"{self._label_text}  ·  Preview",
            Qt.TextElideMode.ElideRight,
            int(pill.width() - 20),
        )
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


class ColorPickerDialog(QDialog):
    """Unlimited HSV/RGB/Hex Color Picker Popup styled in Midnight Ocean Blue."""

    def __init__(
        self,
        initial_hex: str = "#38BDF8",
        pill_label: str = "Binding",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pill Color Picker")
        self.setFixedSize(620, 420)
        self.setModal(True)

        orig = QColor(initial_hex if QColor.isValidColorName(initial_hex) else "#38BDF8")
        self._orig_color = orig
        self._current = QColor(orig)
        h, s, v, _ = orig.getHsvF()
        self._h = 0.55 if h < 0 else float(h)
        self._s = float(s)
        self._v = float(v)
        self._syncing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        hdr = QLabel(f"Choose Custom Color — {pill_label}")
        hdr.setStyleSheet("color: #F0F9FF; font-size: 14px; font-weight: 800;")
        root.addWidget(hdr)

        body = QHBoxLayout()
        body.setSpacing(14)

        # Left column: 2D Spectrum + Rainbow Hue slider
        picker_box = QFrame()
        picker_box.setFixedSize(314, 246)
        picker_box.setStyleSheet(
            "QFrame { background-color: #0A1224; border: 1px solid #1B2D4F; border-radius: 12px; }"
        )
        pb_layout = QHBoxLayout(picker_box)
        pb_layout.setContentsMargins(10, 10, 10, 10)
        pb_layout.setSpacing(10)

        self.spectrum = _SpectrumSquare()
        self.hue_bar = _HueSliderBar()
        self.spectrum.svChanged.connect(self._on_sv_picked)
        self.hue_bar.hueChanged.connect(self._on_hue_picked)
        pb_layout.addWidget(self.spectrum)
        pb_layout.addWidget(self.hue_bar)
        body.addWidget(picker_box)

        # Right column: Old/New comparison + RGB/Hex inputs + Preset grid
        side = QVBoxLayout()
        side.setSpacing(10)

        comp_row = QHBoxLayout()
        comp_row.setSpacing(8)
        self.old_swatch = QLabel("Current")
        self.old_swatch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.old_swatch.setFixedHeight(32)
        self.new_swatch = QLabel("Selected")
        self.new_swatch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.new_swatch.setFixedHeight(32)
        comp_row.addWidget(self.old_swatch, 1)
        comp_row.addWidget(self.new_swatch, 1)
        side.addLayout(comp_row)

        rgb_card = QFrame()
        rgb_card.setStyleSheet(
            "QFrame { background-color: #0E182E; border: 1px solid #1B2D4F; border-radius: 10px; }"
        )
        rg_layout = QGridLayout(rgb_card)
        rg_layout.setContentsMargins(10, 8, 10, 8)
        rg_layout.setSpacing(6)

        self.r_spin = QSpinBox()
        self.g_spin = QSpinBox()
        self.b_spin = QSpinBox()
        for row_idx, (lbl_txt, sp) in enumerate((("R:", self.r_spin), ("G:", self.g_spin), ("B:", self.b_spin))):
            lbl = QLabel(lbl_txt)
            lbl.setStyleSheet("color: #7DD3FC; font-weight: 700; border: none; background: transparent;")
            sp.setRange(0, 255)
            sp.valueChanged.connect(self._on_rgb_edited)
            rg_layout.addWidget(lbl, row_idx, 0)
            rg_layout.addWidget(sp, row_idx, 1)

        hex_lbl = QLabel("Hex:")
        hex_lbl.setStyleSheet("color: #7DD3FC; font-weight: 700; border: none; background: transparent;")
        self.hex_edit = QLineEdit()
        self.hex_edit.setMaxLength(7)
        self.hex_edit.setStyleSheet("font-family: Consolas; font-weight: 700;")
        self.hex_edit.textEdited.connect(self._on_hex_edited)
        rg_layout.addWidget(hex_lbl, 3, 0)
        rg_layout.addWidget(self.hex_edit, 3, 1)
        side.addWidget(rgb_card)

        pal_lbl = QLabel("Quick Swatches:")
        pal_lbl.setStyleSheet("color: #93C5FD; font-size: 11px; font-weight: 700;")
        side.addWidget(pal_lbl)

        grid = QGridLayout()
        grid.setSpacing(5)
        for i, hex_col in enumerate(STUDIO_SWATCHES):
            btn = QPushButton("")
            btn.setFixedSize(22, 22)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(hex_col.upper())
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_col}; border: 1px solid #1E3A5F; border-radius: 6px; padding: 0; }}"
                f"QPushButton:hover {{ border: 2px solid #FFFFFF; }}"
            )
            btn.clicked.connect(lambda _c=False, hc=hex_col: self._apply_qcolor(QColor(hc), sync_hsv=True))
            grid.addWidget(btn, i // 8, i % 8)
        side.addLayout(grid)
        side.addStretch(1)

        body.addLayout(side, 1)
        root.addLayout(body)

        self.pill_preview = _PillPreviewBanner(pill_label)
        root.addWidget(self.pill_preview)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel_btn = AnimatedPillButton("Cancel", variant="secondary", radius=8.0)
        cancel_btn.setFixedSize(98, 34)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = AnimatedPillButton("Apply Color", variant="primary", radius=8.0)
        ok_btn.setFixedSize(128, 34)
        ok_btn.clicked.connect(self.accept)
        foot.addWidget(cancel_btn)
        foot.addWidget(ok_btn)
        root.addLayout(foot)

        self._apply_qcolor(self._current, sync_hsv=True)

    @property
    def selected_hex(self) -> str:
        return self._current.name(QColor.NameFormat.HexRgb).upper()

    def _contrast_text(self, c: QColor) -> str:
        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        return "#050914" if lum > 145 else "#FFFFFF"

    def _on_sv_picked(self, s: float, v: float) -> None:
        self._s = s
        self._v = v
        c = QColor.fromHsvF(self._h, self._s, self._v)
        self._apply_qcolor(c, sync_hsv=False)

    def _on_hue_picked(self, h: float) -> None:
        self._h = h
        c = QColor.fromHsvF(self._h, self._s, self._v)
        self._apply_qcolor(c, sync_hsv=False)

    def _on_rgb_edited(self) -> None:
        if self._syncing:
            return
        c = QColor(self.r_spin.value(), self.g_spin.value(), self.b_spin.value())
        self._apply_qcolor(c, sync_hsv=True)

    def _on_hex_edited(self, text: str) -> None:
        if self._syncing:
            return
        clean = text.strip()
        if not clean.startswith("#"):
            clean = "#" + clean
        if len(clean) == 7 and QColor.isValidColorName(clean):
            self._apply_qcolor(QColor(clean), sync_hsv=True)

    def _apply_qcolor(self, c: QColor, sync_hsv: bool) -> None:
        self._syncing = True
        self._current = QColor(c)
        if sync_hsv:
            h, s, v, _ = c.getHsvF()
            if h >= 0.0:
                self._h = float(h)
            self._s = float(s)
            self._v = float(v)

        self.spectrum.set_hsv(self._h, self._s, self._v)
        self.hue_bar.set_hue(self._h)

        self.r_spin.setValue(c.red())
        self.g_spin.setValue(c.green())
        self.b_spin.setValue(c.blue())
        hex_str = self.selected_hex
        if self.hex_edit.text().upper() != hex_str:
            self.hex_edit.setText(hex_str)

        old_hex = self._orig_color.name(QColor.NameFormat.HexRgb).upper()
        self.old_swatch.setText(f"Old {old_hex}")
        self.old_swatch.setStyleSheet(
            f"background-color: {old_hex}; color: {self._contrast_text(self._orig_color)}; "
            "font-family: Consolas; font-size: 11px; font-weight: 700; border-radius: 7px; border: 1px solid #1E3A5F;"
        )
        self.new_swatch.setText(f"New {hex_str}")
        self.new_swatch.setStyleSheet(
            f"background-color: {hex_str}; color: {self._contrast_text(c)}; "
            "font-family: Consolas; font-size: 11px; font-weight: 700; border-radius: 7px; border: 1.5px solid #FFFFFF;"
        )
        self.pill_preview.set_preview_color(c)
        self._syncing = False
