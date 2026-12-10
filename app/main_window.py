"""Main desktop window, serial connection host, per-profile manager, and system tray."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__
from app.app_icon import build_app_icon
from app.input_win32 import (
    HOTKEY_CHOICES,
    is_mouse_move_action,
    is_running_as_admin,
    is_vk_down,
    launch_elevated_copy,
)
from app.mapper import MappingEngine
from app.models import (
    CHANNEL_SPECS,
    PALETTE_COLORS,
    RC_CENTER,
    RC_MAX,
    RC_MIN,
    AppSettings,
    Profile,
    RangeBinding,
    delete_profile_file,
    load_settings,
    profiles_dir,
    save_global_settings,
    save_profile_file,
    save_settings,
)
from app.serial_reader import (
    CalibrationSession,
    ReceiverSnapshot,
    SerialReceiverReader,
    list_serial_ports,
)
from app.widgets.gimbal_view import MonitorCalibrationTab
from app.widgets.key_capture import KeyCaptureDialog
from app.widgets.range_bar import ChannelCard

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0B1120;
    color: #E2E8F0;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QTabWidget::pane {
    border: 1px solid #1E293B;
    border-radius: 10px;
    background-color: #0B1120;
    top: -1px;
}
QTabBar::tab {
    background-color: #11192B;
    color: #94A3B8;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1A253D;
    color: #00F5BC;
    border-bottom: 2px solid #00D2A0;
}
QPushButton {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 5px 12px;
    font-weight: 600;
}
QPushButton:hover {
    border-color: #38BDF8;
    color: #FFFFFF;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #090F1D;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px 8px;
}
QSpinBox, QDoubleSpinBox {
    padding-right: 18px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background-color: #1E293B;
    border-left: 1px solid #334155;
    width: 16px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #334155;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #00D2A0;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QScrollBar:vertical {
    background: #0B1120;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #1E293B;
    border-radius: 5px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #334155;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""


class MainWindow(QMainWindow):
    """Commercial-grade GUI mapper for custom Arduino NRF24 RC Receiver (Serial)."""

    def __init__(self, release_lock_cb: Callable[[], None] | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1240, 840)
        self.setMinimumSize(1020, 680)

        self._release_lock_cb = release_lock_cb
        self._is_admin = is_running_as_admin()
        self._icon = build_app_icon()
        self.setWindowIcon(self._icon)
        QApplication.instance().setStyleSheet(DARK_STYLESHEET)

        self.settings: AppSettings = load_settings()
        self.reader = SerialReceiverReader()
        self.engine = MappingEngine()
        self.cal_session = CalibrationSession()
        self.last_snapshot = ReceiverSnapshot()

        self.output_enabled: bool = True
        self._prev_hotkey_down: bool = False
        self._selected_channel_id: int | None = None
        self._selected_binding_id: str | None = None
        self._current_filter: str = "all"
        self._quitting: bool = False
        self._shutdown_done: bool = False
        self._dirty: bool = False
        self._last_status_key: tuple[bool, bool, bool, str] | None = None

        self._cards: dict[int, ChannelCard] = {}

        self._build_ui()
        self._build_tray()
        self._sync_profile_dropdown()
        self._refresh_serial_ports(select_saved=True)
        self._refresh_all_cards()
        self._update_save_button_state()

        QShortcut(QKeySequence.StandardKey.Save, self, activated=self.save_current_profile)

        self._saved_flash_timer = QTimer(self)
        self._saved_flash_timer.setSingleShot(True)
        self._saved_flash_timer.setInterval(1600)
        self._saved_flash_timer.timeout.connect(self._update_save_button_state)

        self._engine_lock = threading.RLock()
        self._worker_stop = threading.Event()
        self._latest_snap = ReceiverSnapshot()
        self._latest_active_ids: set[str] = set()
        self._last_ui_output_enabled: bool = self.output_enabled

        self._worker_thread = threading.Thread(
            target=self._engine_worker, name="MapperEngine", daemon=True
        )
        self._worker_thread.start()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(33)
        self._poll_timer.timeout.connect(self._on_tick)
        self._poll_timer.start()

        # Optional startup auto-connect to remembered COM port if plugged in
        if self.settings.auto_connect and self.settings.serial_port:
            idx = self.port_combo.findData(self.settings.serial_port)
            if idx >= 0:
                self.port_combo.setCurrentIndex(idx)
                self._connect_serial(silent_on_error=True)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 10, 14, 12)
        main_layout.setSpacing(8)

        # Top Header Bar
        header = QFrame()
        header.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 12px; }"
        )
        hdr_layout = QHBoxLayout(header)
        hdr_layout.setContentsMargins(16, 10, 16, 10)
        hdr_layout.setSpacing(10)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        title_lbl = QLabel(__app_name__)
        title_lbl.setStyleSheet("color: #F8FAFC; font-size: 16px; font-weight: 800; border: none;")
        sub_lbl = QLabel("Arduino NRF24 Receiver · 7-Channel Range Mapper (v5)")
        sub_lbl.setStyleSheet("color: #64748B; font-size: 11px; border: none;")
        credit_lbl = QLabel("by ARKADIP")
        credit_lbl.setStyleSheet(
            "color: rgba(148, 163, 184, 110); font-size: 9px; font-weight: 600; font-style: italic; border: none;"
        )
        brand_col.addWidget(title_lbl)
        brand_col.addWidget(sub_lbl)
        brand_col.addWidget(credit_lbl)
        hdr_layout.addLayout(brand_col)

        self.conn_badge = QLabel("○ Disconnected")
        self.conn_badge.setStyleSheet(
            """
            background-color: #1E293B;
            color: #94A3B8;
            border: 1px solid #334155;
            border-radius: 14px;
            padding: 5px 12px;
            font-weight: 700;
            font-size: 11px;
            """
        )
        hdr_layout.addWidget(self.conn_badge)
        hdr_layout.addStretch(1)

        prof_lbl = QLabel("Profile:")
        prof_lbl.setStyleSheet("color: #94A3B8; font-weight: 600; border: none;")
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(150)
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)

        self.save_btn = QPushButton("Save")
        self.save_btn.setFixedHeight(32)
        self.save_btn.setToolTip("Save current profile to profiles/<name>.json (Ctrl+S)")
        self.save_btn.clicked.connect(self.save_current_profile)

        prof_menu_btn = QPushButton("Manage ▾")
        prof_menu_btn.setFixedHeight(32)
        prof_menu = QMenu(prof_menu_btn)
        prof_menu.addAction("New Profile...", self._new_profile)
        prof_menu.addAction("Duplicate Current...", self._duplicate_profile)
        prof_menu.addAction("Rename Current...", self._rename_profile)
        prof_menu.addAction("Delete Current", self._delete_profile)
        prof_menu.addSeparator()
        prof_menu.addAction("Export Profile JSON...", self._export_profile)
        prof_menu.addAction("Import Profile JSON...", self._import_profile)
        prof_menu.addAction("Open Profiles Folder", self._open_profiles_folder)
        prof_menu_btn.setMenu(prof_menu)

        hdr_layout.addWidget(prof_lbl)
        hdr_layout.addWidget(self.profile_combo)
        hdr_layout.addWidget(self.save_btn)
        hdr_layout.addWidget(prof_menu_btn)

        self.master_btn = QPushButton("OUTPUT: ACTIVE (F12)")
        self.master_btn.setFixedHeight(32)
        self.master_btn.clicked.connect(self.toggle_output_enabled)
        self._style_master_button()
        hdr_layout.addWidget(self.master_btn)

        tray_btn = QPushButton("Tray")
        tray_btn.setToolTip(
            "Hide window temporarily into Windows System Tray near the clock while playing "
            "(closing with X always exits completely)."
        )
        tray_btn.setFixedHeight(32)
        tray_btn.clicked.connect(self._minimize_to_tray)
        hdr_layout.addWidget(tray_btn)

        self.admin_btn = QPushButton("Admin ✓" if self._is_admin else "Admin Mode")
        self.admin_btn.setFixedHeight(32)
        self.admin_btn.setEnabled(not self._is_admin)
        self.admin_btn.setToolTip(
            "Running with Administrator privileges (works in elevated games)."
            if self._is_admin
            else "Click to restart as Administrator if a game blocks simulated keys (UIPI)."
        )
        self.admin_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #064E3B;
                color: #34D399;
                border: 1px solid #059669;
                border-radius: 6px;
                padding: 5px 10px;
                font-weight: 700;
            }
            """
            if self._is_admin
            else """
            QPushButton {
                background-color: #1E293B;
                color: #FBBF24;
                border: 1px solid #D97706;
                border-radius: 6px;
                padding: 5px 10px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #78350F; color: #FFFFFF; }
            """
        )
        self.admin_btn.clicked.connect(self._restart_as_admin)
        hdr_layout.addWidget(self.admin_btn)

        main_layout.addWidget(header)

        # Compact Serial Receiver Toolbar
        serial_bar = QFrame()
        serial_bar.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 10px; }"
        )
        sb_layout = QHBoxLayout(serial_bar)
        sb_layout.setContentsMargins(14, 7, 14, 7)
        sb_layout.setSpacing(10)

        lbl_port = QLabel("COM Port:")
        lbl_port.setStyleSheet("color: #94A3B8; font-weight: 700; border: none;")
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(230)

        self.refresh_ports_btn = QPushButton("↻ Refresh")
        self.refresh_ports_btn.setFixedHeight(28)
        self.refresh_ports_btn.clicked.connect(lambda: self._refresh_serial_ports(select_saved=False))

        lbl_baud = QLabel("Baud:")
        lbl_baud.setStyleSheet("color: #94A3B8; font-weight: 700; border: none;")
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(["115200", "57600", "38400", "9600"])
        self.baud_combo.setCurrentText(str(self.settings.baud_rate))
        self.baud_combo.setMinimumWidth(88)

        self.connect_btn = QPushButton("CONNECT")
        self.connect_btn.setFixedHeight(30)
        self.connect_btn.setMinimumWidth(112)
        self._style_connect_button(False)
        self.connect_btn.clicked.connect(self._toggle_serial_connection)

        self.auto_conn_chk = QCheckBox("Auto-connect")
        self.auto_conn_chk.setChecked(self.settings.auto_connect)
        self.auto_conn_chk.setStyleSheet("border: none; color: #CBD5E1;")
        self.auto_conn_chk.toggled.connect(self._on_auto_connect_toggled)

        self.rate_badge = QLabel("Stream: 0.0 Hz")
        self.rate_badge.setStyleSheet(
            "color: #94A3B8; font-family: Consolas; font-weight: 700; border: none;"
        )

        sb_layout.addWidget(lbl_port)
        sb_layout.addWidget(self.port_combo)
        sb_layout.addWidget(self.refresh_ports_btn)
        sb_layout.addWidget(lbl_baud)
        sb_layout.addWidget(self.baud_combo)
        sb_layout.addWidget(self.connect_btn)
        sb_layout.addWidget(self.auto_conn_chk)
        sb_layout.addStretch(1)
        sb_layout.addWidget(self.rate_badge)

        main_layout.addWidget(serial_bar)

        # Tabs
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_mapper_tab(), "Channel Mapper (CH-1 – CH-7)")
        self.monitor_tab = MonitorCalibrationTab(self.settings)
        self.monitor_tab.calibrationUpdated.connect(self._save_global_only)
        self.monitor_tab.startCalibrationRequested.connect(self._start_calibration)
        self.monitor_tab.finishCalibrationRequested.connect(self._finish_calibration)
        self.monitor_tab.resetCalibrationRequested.connect(self._reset_calibration)
        self.tabs.addTab(self.monitor_tab, "Monitor && Calibration")
        self.tabs.addTab(self._build_settings_tab(), "Settings && Key Test")

    def _build_mapper_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._filter_btns: dict[str, QPushButton] = {}
        for key, text in (
            ("all", "All (7)"),
            ("sticks", "Sticks (1–4)"),
            ("switches", "Switches (5–7)"),
            ("mapped", "Mapped Only"),
        ):
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self._filter_btns[key] = btn
            bar.addWidget(btn)
        self._update_filter_styles()

        bar.addStretch(1)
        tip = QLabel("Drag edges to resize • Drag pill to slide • Double-click pill to register key/mouse • Ctrl+S to Save")
        tip.setStyleSheet("color: #64748B; font-size: 11px;")
        bar.addWidget(tip)

        collapse_all_btn = QPushButton("Collapse Empty")
        collapse_all_btn.clicked.connect(self._collapse_unmapped)
        expand_all_btn = QPushButton("Expand All")
        expand_all_btn.clicked.connect(self._expand_all)
        bar.addWidget(collapse_all_btn)
        bar.addWidget(expand_all_btn)
        layout.addLayout(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        cards_layout = QVBoxLayout(container)
        cards_layout.setContentsMargins(2, 2, 6, 2)
        cards_layout.setSpacing(8)

        for spec in CHANNEL_SPECS:
            card = ChannelCard(spec)
            card.addRequested.connect(self._on_add_binding)
            card.removeRequested.connect(self._on_remove_selected_from_channel)
            card.enabledToggled.connect(self._on_channel_enabled_toggled)
            card.canvas.bindingSelected.connect(self._on_binding_selected)
            card.canvas.bindingChanged.connect(self._on_binding_changed)
            card.canvas.bindingDoubleClicked.connect(self._on_binding_rebind)
            card.canvas.bindingDeleteRequested.connect(self._on_delete_binding)
            card.canvas.bindingDuplicateRequested.connect(self._on_duplicate_binding)
            self._cards[spec.channel_id] = card
            cards_layout.addWidget(card)

        cards_layout.addStretch(1)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)

        # Bottom Selected-Binding Inspector Bar
        self.inspector = QFrame()
        self.inspector.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 10px; }"
        )
        insp = QHBoxLayout(self.inspector)
        insp.setContentsMargins(14, 8, 14, 8)
        insp.setSpacing(8)

        self.insp_title = QLabel("Select any pill above to edit")
        self.insp_title.setStyleSheet("color: #94A3B8; font-weight: 700; border: none;")
        insp.addWidget(self.insp_title)

        self.insp_key_btn = QPushButton("Key: W")
        self.insp_key_btn.setMinimumWidth(116)
        self.insp_key_btn.setStyleSheet("background-color: #1E293B; color: #00F5BC; font-weight: 700;")
        self.insp_key_btn.clicked.connect(self._rebind_current_selected)

        self.insp_mode_combo = QComboBox()
        self.insp_mode_combo.addItem("Hold", "hold")
        self.insp_mode_combo.addItem("Tap (Pulse)", "tap")
        self.insp_mode_combo.setMinimumWidth(98)
        self.insp_mode_combo.currentIndexChanged.connect(self._on_insp_edited)

        self.insp_tap_spin = QSpinBox()
        self.insp_tap_spin.setRange(15, 500)
        self.insp_tap_spin.setSuffix(" ms")
        self.insp_tap_spin.setMinimumWidth(78)
        self.insp_tap_spin.valueChanged.connect(self._on_insp_edited)

        self.insp_speed_spin = QSpinBox()
        self.insp_speed_spin.setRange(1, 60)
        self.insp_speed_spin.setPrefix("Speed ")
        self.insp_speed_spin.setMinimumWidth(92)
        self.insp_speed_spin.setVisible(False)
        self.insp_speed_spin.valueChanged.connect(self._on_insp_edited)

        self.insp_expo_spin = QDoubleSpinBox()
        self.insp_expo_spin.setRange(1.0, 3.5)
        self.insp_expo_spin.setSingleStep(0.1)
        self.insp_expo_spin.setDecimals(1)
        self.insp_expo_spin.setPrefix("Expo ")
        self.insp_expo_spin.setMinimumWidth(86)
        self.insp_expo_spin.setToolTip("Curve taper (1.0 = linear, 2.2+ = gentle center for cheap joysticks)")
        self.insp_expo_spin.setVisible(False)
        self.insp_expo_spin.valueChanged.connect(self._on_insp_edited)

        self.insp_prop_chk = QCheckBox("Proportional")
        self.insp_prop_chk.setStyleSheet("border: none;")
        self.insp_prop_chk.setToolTip("Scale mouse speed smoothly based on stick deflection")
        self.insp_prop_chk.setVisible(False)
        self.insp_prop_chk.toggled.connect(self._on_insp_edited)

        self.insp_min_spin = QSpinBox()
        self.insp_min_spin.setRange(RC_MIN, RC_MAX - 10)
        self.insp_min_spin.setSingleStep(10)
        self.insp_min_spin.setPrefix("Min ")
        self.insp_min_spin.setMinimumWidth(90)
        self.insp_min_spin.valueChanged.connect(self._on_insp_edited)

        self.insp_max_spin = QSpinBox()
        self.insp_max_spin.setRange(RC_MIN + 10, RC_MAX)
        self.insp_max_spin.setSingleStep(10)
        self.insp_max_spin.setPrefix("Max ")
        self.insp_max_spin.setMinimumWidth(90)
        self.insp_max_spin.valueChanged.connect(self._on_insp_edited)

        self.insp_color_btn = QPushButton("Color")
        self.insp_color_btn.clicked.connect(self._cycle_selected_color)

        self.insp_enabled_chk = QCheckBox("Enabled")
        self.insp_enabled_chk.setStyleSheet("border: none;")
        self.insp_enabled_chk.toggled.connect(self._on_insp_edited)

        self.insp_dup_btn = QPushButton("Duplicate")
        self.insp_dup_btn.clicked.connect(self._duplicate_current_selected)

        self.insp_del_btn = QPushButton("Delete")
        self.insp_del_btn.setStyleSheet("background-color: #2A1620; color: #FB7185; border-color: #881337;")
        self.insp_del_btn.clicked.connect(self._delete_current_selected)

        self._insp_controls = [
            self.insp_key_btn,
            self.insp_mode_combo,
            self.insp_tap_spin,
            self.insp_speed_spin,
            self.insp_expo_spin,
            self.insp_prop_chk,
            self.insp_min_spin,
            self.insp_max_spin,
            self.insp_color_btn,
            self.insp_enabled_chk,
            self.insp_dup_btn,
            self.insp_del_btn,
        ]
        insp.addStretch(1)
        for w in self._insp_controls:
            insp.addWidget(w)

        layout.addWidget(self.inspector)
        self._sync_inspector()
        return page

    def _build_settings_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 12px; }"
        )
        form = QVBoxLayout(card)
        form.setContentsMargins(18, 16, 18, 16)
        form.setSpacing(12)

        hdr = QLabel("Engine & Safety Settings")
        hdr.setStyleSheet("color: #F8FAFC; font-size: 14px; font-weight: 700; border: none;")
        form.addWidget(hdr)

        row1 = QHBoxLayout()
        lbl1 = QLabel("Global Pause / Resume Hotkey (works inside games):")
        lbl1.setStyleSheet("border: none; color: #CBD5E1;")
        self.hotkey_combo = QComboBox()
        self.hotkey_combo.addItems(HOTKEY_CHOICES)
        self.hotkey_combo.setCurrentText(self.settings.toggle_hotkey)
        self.hotkey_combo.currentTextChanged.connect(self._on_hotkey_changed)
        row1.addWidget(lbl1)
        row1.addStretch(1)
        row1.addWidget(self.hotkey_combo)
        form.addLayout(row1)

        row2 = QHBoxLayout()
        lbl2 = QLabel("Engine Polling Rate (Hz):")
        lbl2.setStyleSheet("border: none; color: #CBD5E1;")
        self.poll_combo = QComboBox()
        for hz in (60, 100, 144):
            self.poll_combo.addItem(f"{hz} Hz", hz)
        idx = self.poll_combo.findData(self.settings.poll_hz)
        if idx >= 0:
            self.poll_combo.setCurrentIndex(idx)
        self.poll_combo.currentIndexChanged.connect(self._on_poll_changed)
        row2.addWidget(lbl2)
        row2.addStretch(1)
        row2.addWidget(self.poll_combo)
        form.addLayout(row2)

        self.disconnect_release_chk = QCheckBox(
            "Safety: Immediately release all held keys if Receiver disconnects or enters Failsafe"
        )
        self.disconnect_release_chk.setChecked(self.settings.release_on_disconnect)
        self.disconnect_release_chk.setStyleSheet("border: none;")
        self.disconnect_release_chk.toggled.connect(self._on_safety_changed)
        form.addWidget(self.disconnect_release_chk)

        self.repeat_held_chk = QCheckBox(
            "Typematic repeat while holding keys (turn ON to test repeated typing in Notepad; keep OFF for games)"
        )
        self.repeat_held_chk.setChecked(self.settings.repeat_held_keys)
        self.repeat_held_chk.setStyleSheet("border: none;")
        self.repeat_held_chk.toggled.connect(self._on_safety_changed)
        form.addWidget(self.repeat_held_chk)

        note_lbl = QLabel(
            "• Remember: Receiver serial telemetry is muted on boot by default unless enabled in firmware or via TX D5 6-clicks."
        )
        note_lbl.setWordWrap(True)
        note_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        form.addWidget(note_lbl)

        layout.addWidget(card)

        test_card = QFrame()
        test_card.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 12px; }"
        )
        tlayout = QVBoxLayout(test_card)
        tlayout.setContentsMargins(18, 16, 18, 16)
        tlayout.setSpacing(8)

        thdr = QLabel("Quick Input Test Pad (Click box below and move transmitter sticks/switches)")
        thdr.setStyleSheet("color: #F8FAFC; font-size: 13px; font-weight: 700; border: none;")
        tlayout.addWidget(thdr)

        self.test_input = QLineEdit()
        self.test_input.setPlaceholderText("Click here while OUTPUT is ACTIVE and move sticks/switches to test live output...")
        self.test_input.setMinimumHeight(38)
        tlayout.addWidget(self.test_input)

        clear_btn = QPushButton("Clear Test Box")
        clear_btn.setFixedWidth(130)
        clear_btn.clicked.connect(self.test_input.clear)
        tlayout.addWidget(clear_btn)

        layout.addWidget(test_card)

        compat_card = QFrame()
        compat_card.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 12px; }"
        )
        clayout = QVBoxLayout(compat_card)
        clayout.setContentsMargins(18, 16, 18, 16)
        clayout.setSpacing(10)

        chdr = QLabel("Game Compatibility & Administrator Mode")
        chdr.setStyleSheet("color: #F8FAFC; font-size: 13px; font-weight: 700; border: none;")
        clayout.addWidget(chdr)

        cinfo = QLabel(
            "• Most DirectX / full-screen PC games require Administrator privileges (UIPI) so synthetic keyboard & mouse inputs are accepted.\n"
            "• Closing this window (X) immediately stops background threads, releases all held keys, and closes the COM port cleanly."
        )
        cinfo.setWordWrap(True)
        cinfo.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        clayout.addWidget(cinfo)

        elev_btn = QPushButton("Running as Administrator ✓" if self._is_admin else "Restart as Administrator")
        elev_btn.setEnabled(not self._is_admin)
        elev_btn.setFixedWidth(220)
        elev_btn.clicked.connect(self._restart_as_admin)
        clayout.addWidget(elev_btn)

        layout.addWidget(compat_card)

        credits_card = QFrame()
        credits_card.setStyleSheet(
            "QFrame { background-color: #11192B; border: 1px solid #1E293B; border-radius: 12px; }"
        )
        crl = QVBoxLayout(credits_card)
        crl.setContentsMargins(18, 14, 18, 14)
        crl.setSpacing(6)
        cr_hdr = QLabel("Credits & Attribution")
        cr_hdr.setStyleSheet("color: #F8FAFC; font-size: 13px; font-weight: 700; border: none;")
        crl.addWidget(cr_hdr)
        cr_txt = QLabel("• Author & Creator: ARKADIP\n• Co-developed with: Antigravity")
        cr_txt.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        crl.addWidget(cr_txt)
        layout.addWidget(credits_card)

        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._icon, self)
        self.tray.setToolTip(__app_name__)
        menu = QMenu()
        self.tray_toggle_act = QAction("Pause Output", self)
        self.tray_toggle_act.triggered.connect(self.toggle_output_enabled)
        show_act = QAction("Show Window", self)
        show_act.triggered.connect(self.restore_from_tray)
        quit_act = QAction("Quit Completely", self)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(show_act)
        menu.addAction(self.tray_toggle_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.hide()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore_from_tray()

    def _minimize_to_tray(self) -> None:
        self.tray.show()
        self.hide()
        self.tray.showMessage(
            __app_name__,
            f"Hidden in system tray near clock. Double-click icon to open or press {self.settings.toggle_hotkey} to pause.",
            QSystemTrayIcon.MessageIcon.Information,
            2200,
        )

    def restore_from_tray(self) -> None:
        """Bring the existing application window back to front."""
        self.tray.hide()
        self.showNormal()
        self.activateWindow()
        self.raise_()

    # --- Serial Connection Management ---
    def _refresh_serial_ports(self, select_saved: bool = False) -> None:
        current_data = self.port_combo.currentData()
        ports = list_serial_ports()
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        if not ports:
            self.port_combo.addItem("No COM Ports Found", "")
        else:
            for p in ports:
                self.port_combo.addItem(f"{p.device} — {p.description}", p.device)
            target = self.settings.serial_port if select_saved and self.settings.serial_port else current_data
            if target:
                idx = self.port_combo.findData(target)
                if idx >= 0:
                    self.port_combo.setCurrentIndex(idx)
        self.port_combo.blockSignals(False)

    def _style_connect_button(self, connected: bool) -> None:
        if connected:
            self.connect_btn.setText("DISCONNECT")
            self.connect_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #7F1D1D;
                    color: #FECACA;
                    border: 1px solid #DC2626;
                    border-radius: 6px;
                    font-weight: 800;
                }
                QPushButton:hover { background-color: #991B1B; color: #FFFFFF; }
                """
            )
        else:
            self.connect_btn.setText("CONNECT")
            self.connect_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #00D2A0;
                    color: #042018;
                    border: 1px solid #059669;
                    border-radius: 6px;
                    font-weight: 800;
                }
                QPushButton:hover { background-color: #1FF0BE; }
                """
            )

    def _toggle_serial_connection(self) -> None:
        if self.last_snapshot.port_open:
            self._disconnect_serial()
        else:
            self._connect_serial(silent_on_error=False)

    def _connect_serial(self, silent_on_error: bool = False) -> None:
        port = self.port_combo.currentData()
        if not port:
            if not silent_on_error:
                QMessageBox.warning(self, "No Port Selected", "Plug in your Arduino Receiver via USB and click Refresh.")
            return
        baud = int(self.baud_combo.currentText())
        ok, msg = self.reader.connect(port, baud)
        if not ok:
            if not silent_on_error:
                QMessageBox.critical(self, "Serial Connection Error", msg)
            return
        self.settings.serial_port = port
        self.settings.baud_rate = baud
        save_global_settings(self.settings)
        self._style_connect_button(True)
        self.port_combo.setEnabled(False)
        self.baud_combo.setEnabled(False)
        self.refresh_ports_btn.setEnabled(False)

    def _disconnect_serial(self) -> None:
        with self._engine_lock:
            self.engine.release_all()
            self.reader.disconnect()
        self._style_connect_button(False)
        self.port_combo.setEnabled(True)
        self.baud_combo.setEnabled(True)
        self.refresh_ports_btn.setEnabled(True)

    def _on_auto_connect_toggled(self, checked: bool) -> None:
        self.settings.auto_connect = checked
        save_global_settings(self.settings)

    # --- Lifecycle & Shutdown ---
    def _confirm_save_if_dirty(self) -> bool:
        """Ask user whether to save unsaved profile changes before switching or exiting."""
        if not self._dirty:
            return True
        name = self.settings.active_profile
        box = QMessageBox(self)
        box.setWindowTitle("Unsaved Profile Changes")
        box.setText(f"Save changes to profile '{name}'?")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        res = box.exec()
        if res == QMessageBox.StandardButton.Save:
            self.save_current_profile()
            return True
        if res == QMessageBox.StandardButton.Discard:
            fresh = load_settings()
            if name in fresh.profiles:
                self.settings.profiles[name] = fresh.profiles[name]
            self._dirty = False
            self._update_save_button_state()
            return True
        return False

    def _shutdown_engine(self) -> None:
        self._poll_timer.stop()
        self._worker_stop.set()
        if self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        with self._engine_lock:
            self.engine.release_all()
            self.reader.disconnect()

    def _perform_full_shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._quitting = True
        self._saved_flash_timer.stop()
        self._shutdown_engine()
        save_global_settings(self.settings)
        self.tray.hide()
        if self._release_lock_cb is not None:
            self._release_lock_cb()

    def _quit_app(self) -> None:
        if not self._confirm_save_if_dirty():
            return
        self._perform_full_shutdown()
        self.close()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if not self._quitting and not self._confirm_save_if_dirty():
            event.ignore()
            return
        self._perform_full_shutdown()
        event.accept()
        QApplication.quit()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Delete and self._selected_channel_id and self._selected_binding_id:
            focus = QApplication.focusWidget()
            if not isinstance(focus, (QLineEdit, QSpinBox, QDoubleSpinBox)):
                self._on_delete_binding(self._selected_channel_id, self._selected_binding_id)
                event.accept()
                return
        super().keyPressEvent(event)

    def _mark_dirty(self) -> None:
        self._dirty = True
        self._saved_flash_timer.stop()
        self._update_save_button_state()

    def _update_save_button_state(self) -> None:
        if self._dirty:
            self.save_btn.setText("Save *")
            self.save_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #B45309;
                    color: #FEF3C7;
                    border: 1px solid #F59E0B;
                    border-radius: 6px;
                    padding: 5px 14px;
                    font-weight: 800;
                }
                QPushButton:hover { background-color: #D97706; color: #FFFFFF; }
                """
            )
        else:
            self.save_btn.setText("Save")
            self.save_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #1E293B;
                    color: #94A3B8;
                    border: 1px solid #334155;
                    border-radius: 6px;
                    padding: 5px 14px;
                    font-weight: 600;
                }
                QPushButton:hover { border-color: #00D2A0; color: #FFFFFF; }
                """
            )

    def save_current_profile(self) -> None:
        save_settings(self.settings)
        self._dirty = False
        self.save_btn.setText("✓ Saved")
        self.save_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #065F46;
                color: #ECFDF5;
                border: 1px solid #10B981;
                border-radius: 6px;
                padding: 5px 14px;
                font-weight: 800;
            }
            """
        )
        self._saved_flash_timer.start()

    def _save_global_only(self) -> None:
        save_global_settings(self.settings)

    def _style_master_button(self) -> None:
        hk = self.settings.toggle_hotkey
        if self.output_enabled:
            self.master_btn.setText(f"OUTPUT: ACTIVE ({hk})")
            self.master_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #065F46;
                    color: #ECFDF5;
                    border: 1px solid #10B981;
                    border-radius: 8px;
                    padding: 0 14px;
                    font-weight: 800;
                }
                """
            )
            if hasattr(self, "tray_toggle_act"):
                self.tray_toggle_act.setText("Pause Output")
        else:
            self.master_btn.setText(f"OUTPUT: PAUSED ({hk})")
            self.master_btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #7C2D12;
                    color: #FFEDD5;
                    border: 1px solid #F97316;
                    border-radius: 8px;
                    padding: 0 14px;
                    font-weight: 800;
                }
                """
            )
            if hasattr(self, "tray_toggle_act"):
                self.tray_toggle_act.setText("Resume Output")

    def toggle_output_enabled(self) -> None:
        with self._engine_lock:
            self.output_enabled = not self.output_enabled
            if not self.output_enabled:
                self.engine.release_all()
            self._last_ui_output_enabled = self.output_enabled
        self._style_master_button()

    # --- Background Engine Worker & UI Sync ---
    def _engine_worker(self) -> None:
        while not self._worker_stop.is_set():
            t0 = time.monotonic()
            hz = 100
            try:
                with self._engine_lock:
                    hk_down = is_vk_down(self.settings.toggle_hotkey)
                    if hk_down and not self._prev_hotkey_down:
                        self.output_enabled = not self.output_enabled
                        if not self.output_enabled:
                            self.engine.release_all()
                    self._prev_hotkey_down = hk_down

                    snap = self.reader.read_snapshot(self.settings)
                    if self.cal_session.active and snap.receiving_packets:
                        self.cal_session.update(snap.raw_axes)

                    active_ids = set(
                        self.engine.process_frame(
                            snap.channels,
                            self.settings,
                            output_enabled=self.output_enabled,
                            connected=snap.receiving_packets,
                        )
                    )
                    self._latest_snap = snap
                    self._latest_active_ids = active_ids
                    hz = max(30, self.settings.poll_hz)
            except Exception:
                pass

            elapsed = time.monotonic() - t0
            self._worker_stop.wait(max(0.002, (1.0 / hz) - elapsed))

    def _on_tick(self) -> None:
        with self._engine_lock:
            snap = self._latest_snap
            active_ids = set(self._latest_active_ids)
            out_enabled = self.output_enabled

        self.last_snapshot = snap
        if out_enabled != self._last_ui_output_enabled:
            self._last_ui_output_enabled = out_enabled
            self._style_master_button()

        # Sync disconnect button if serial link dropped unexpectedly
        if not snap.port_open and not self.port_combo.isEnabled():
            self._style_connect_button(False)
            self.port_combo.setEnabled(True)
            self.baud_combo.setEnabled(True)
            self.refresh_ports_btn.setEnabled(True)

        status_key = (snap.port_open, snap.receiving_packets, snap.telemetry_muted, snap.port_name)
        if status_key != self._last_status_key:
            self._last_status_key = status_key
            if snap.port_open and snap.receiving_packets:
                self.conn_badge.setText(f"● Connected ({snap.port_name})")
                self.conn_badge.setStyleSheet(
                    """
                    background-color: #064E3B;
                    color: #34D399;
                    border: 1px solid #059669;
                    border-radius: 14px;
                    padding: 5px 12px;
                    font-weight: 700;
                    font-size: 11px;
                    """
                )
            elif snap.port_open:
                hint = "Muted (Click D5 x6 on TX)" if snap.telemetry_muted else "Waiting for [RCV] (D5 x6 on TX)..."
                self.conn_badge.setText(f"◐ {snap.port_name}: {hint}")
                self.conn_badge.setStyleSheet(
                    """
                    background-color: #451A03;
                    color: #FBBF24;
                    border: 1px solid #D97706;
                    border-radius: 14px;
                    padding: 5px 12px;
                    font-weight: 700;
                    font-size: 11px;
                    """
                )
            else:
                self.conn_badge.setText("○ Disconnected")
                self.conn_badge.setStyleSheet(
                    """
                    background-color: #1E293B;
                    color: #94A3B8;
                    border: 1px solid #334155;
                    border-radius: 14px;
                    padding: 5px 12px;
                    font-weight: 700;
                    font-size: 11px;
                    """
                )

        self.rate_badge.setText(f"Stream: {snap.packet_hz:4.1f} Hz")

        logs = self.reader.pop_logs()
        if logs:
            self.monitor_tab.append_log_lines(logs)

        profile = self.settings.get_active_profile()
        for spec in CHANNEL_SPECS:
            cid = spec.channel_id
            card = self._cards[cid]
            if card.isVisible():
                card.sync_live(
                    profile.channels[cid],
                    snap.channels.get(cid, RC_CENTER if spec.kind == "stick_center" else RC_MIN),
                    active_ids,
                    self._selected_binding_id,
                )

        if self.tabs.currentIndex() == 1:
            self.monitor_tab.update_snapshot(snap)

    # --- Profile Management ---
    def _sync_profile_dropdown(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for name in self.settings.profiles.keys():
            self.profile_combo.addItem(name)
        self.profile_combo.setCurrentText(self.settings.active_profile)
        self.profile_combo.blockSignals(False)

    def _on_profile_changed(self, name: str) -> None:
        if not name or name == self.settings.active_profile or name not in self.settings.profiles:
            return
        if not self._confirm_save_if_dirty():
            self._sync_profile_dropdown()
            return
        with self._engine_lock:
            self.engine.release_all()
            self.settings.active_profile = name
        self._selected_channel_id = None
        self._selected_binding_id = None
        self._refresh_all_cards()
        self._sync_inspector()
        save_global_settings(self.settings)

    def _new_profile(self) -> None:
        if not self._confirm_save_if_dirty():
            return
        name, ok = QInputDialog.getText(self, "New Profile", "Game / Profile name:")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.settings.profiles:
            QMessageBox.warning(self, "Duplicate Name", "A profile with this name already exists.")
            return
        prof = Profile(name=name).ensure_all_channels()
        self.settings.profiles[name] = prof
        self.settings.active_profile = name
        save_profile_file(prof)
        save_global_settings(self.settings)
        self._dirty = False
        self._sync_profile_dropdown()
        self._selected_channel_id = None
        self._selected_binding_id = None
        self._refresh_all_cards()
        self._sync_inspector()
        self._update_save_button_state()

    def _duplicate_profile(self) -> None:
        if not self._confirm_save_if_dirty():
            return
        cur = self.settings.get_active_profile()
        name, ok = QInputDialog.getText(self, "Duplicate Profile", "New profile name:", text=f"{cur.name} Copy")
        name = name.strip()
        if not ok or not name or name in self.settings.profiles:
            return
        cloned = Profile.from_dict(cur.to_dict())
        cloned.name = name
        self.settings.profiles[name] = cloned
        self.settings.active_profile = name
        save_profile_file(cloned)
        save_global_settings(self.settings)
        self._dirty = False
        self._sync_profile_dropdown()
        self._selected_channel_id = None
        self._selected_binding_id = None
        self._refresh_all_cards()
        self._sync_inspector()
        self._update_save_button_state()

    def _rename_profile(self) -> None:
        cur = self.settings.get_active_profile()
        old_name = cur.name
        name, ok = QInputDialog.getText(self, "Rename Profile", "New name:", text=old_name)
        name = name.strip()
        if not ok or not name or name == old_name:
            return
        if name in self.settings.profiles:
            QMessageBox.warning(self, "Duplicate Name", "A profile with this name already exists.")
            return
        delete_profile_file(old_name)
        del self.settings.profiles[old_name]
        cur.name = name
        self.settings.profiles[name] = cur
        self.settings.active_profile = name
        save_profile_file(cur)
        save_global_settings(self.settings)
        self._dirty = False
        self._sync_profile_dropdown()
        self._update_save_button_state()

    def _delete_profile(self) -> None:
        if len(self.settings.profiles) <= 1:
            QMessageBox.information(self, "Cannot Delete", "At least one profile must remain.")
            return
        cur_name = self.settings.active_profile
        if QMessageBox.question(self, "Delete Profile", f"Delete profile '{cur_name}' and its file?") != QMessageBox.StandardButton.Yes:
            return
        delete_profile_file(cur_name)
        del self.settings.profiles[cur_name]
        self.settings.active_profile = next(iter(self.settings.profiles))
        self._dirty = False
        self._sync_profile_dropdown()
        self._selected_channel_id = None
        self._selected_binding_id = None
        self._refresh_all_cards()
        self._sync_inspector()
        self._update_save_button_state()
        save_global_settings(self.settings)

    def _export_profile(self) -> None:
        cur = self.settings.get_active_profile()
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Profile", f"{cur.name}.json", "JSON Files (*.json)"
        )
        if not path_str:
            return
        Path(path_str).write_text(json.dumps(cur.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    def _import_profile(self) -> None:
        if not self._confirm_save_if_dirty():
            return
        path_str, _ = QFileDialog.getOpenFileName(self, "Import Profile", "", "JSON Files (*.json)")
        if not path_str:
            return
        try:
            data = json.loads(Path(path_str).read_text(encoding="utf-8"))
            prof = Profile.from_dict(data)
            base = prof.name
            suffix = 2
            while prof.name in self.settings.profiles:
                prof.name = f"{base} ({suffix})"
                suffix += 1
            self.settings.profiles[prof.name] = prof
            self.settings.active_profile = prof.name
            save_profile_file(prof)
            save_global_settings(self.settings)
            self._dirty = False
            self._sync_profile_dropdown()
            self._refresh_all_cards()
            self._sync_inspector()
            self._update_save_button_state()
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", f"Could not load profile JSON:\n{exc}")

    def _open_profiles_folder(self) -> None:
        pdir = profiles_dir()
        pdir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdir)))

    # --- Filtering & Collapse ---
    def _set_filter(self, filter_key: str) -> None:
        self._current_filter = filter_key
        self._update_filter_styles()
        self._apply_channel_filter()

    def _update_filter_styles(self) -> None:
        for k, btn in self._filter_btns.items():
            active = k == self._current_filter
            btn.blockSignals(True)
            btn.setChecked(active)
            btn.blockSignals(False)
            btn.setStyleSheet(
                """
                QPushButton {
                    background-color: #064E3B;
                    color: #34D399;
                    border: 1px solid #059669;
                    border-radius: 6px;
                    padding: 5px 12px;
                }
                """
                if active
                else ""
            )

    def _apply_channel_filter(self) -> None:
        profile = self.settings.get_active_profile()
        for spec in CHANNEL_SPECS:
            cid = spec.channel_id
            card = self._cards[cid]
            if self._current_filter == "all":
                vis = True
            elif self._current_filter == "sticks":
                vis = cid <= 4
            elif self._current_filter == "switches":
                vis = cid >= 5
            else:
                vis = len(profile.channels[cid].bindings) > 0
            card.setVisible(vis)

    def _collapse_unmapped(self) -> None:
        profile = self.settings.get_active_profile()
        for cid, card in self._cards.items():
            card.set_collapsed(len(profile.channels[cid].bindings) == 0)

    def _expand_all(self) -> None:
        for card in self._cards.values():
            card.set_collapsed(False)

    # --- Channel & Binding Edits ---
    def _refresh_all_cards(self) -> None:
        profile = self.settings.get_active_profile()
        for spec in CHANNEL_SPECS:
            cid = spec.channel_id
            default_val = RC_CENTER if spec.kind == "stick_center" else RC_MIN
            self._cards[cid].sync_data(
                profile.channels[cid],
                self.last_snapshot.channels.get(cid, default_val),
                self._selected_binding_id,
                self.engine.active_binding_ids,
            )
        self._apply_channel_filter()

    def _refresh_card(self, cid: int) -> None:
        profile = self.settings.get_active_profile()
        spec = CHANNEL_SPECS[cid - 1]
        default_val = RC_CENTER if spec.kind == "stick_center" else RC_MIN
        self._cards[cid].sync_data(
            profile.channels[cid],
            self.last_snapshot.channels.get(cid, default_val),
            self._selected_binding_id,
            self.engine.active_binding_ids,
        )
        if self._current_filter == "mapped":
            self._apply_channel_filter()

    def _find_binding(self, cid: int | None, bid: str | None) -> RangeBinding | None:
        if cid is None or bid is None:
            return None
        profile = self.settings.get_active_profile()
        return next((b for b in profile.channels[cid].bindings if b.id == bid), None)

    def _on_add_binding(self, cid: int) -> None:
        spec = CHANNEL_SPECS[cid - 1]
        profile = self.settings.get_active_profile()
        ch_cfg = profile.channels[cid]

        default_val = RC_CENTER if spec.kind == "stick_center" else RC_MIN
        live_val = self.last_snapshot.channels.get(cid, default_val)
        if spec.kind == "switch_2pos":
            lo, hi = (1800, 2000) if live_val >= 1500 else (1000, 1200)
            mode = "tap"
        else:
            if live_val <= 1350:
                lo, hi = 1000, 1420
            else:
                lo, hi = 1580, 2000
            mode = "hold"

        dlg = KeyCaptureDialog("W", self)
        if dlg.exec() != KeyCaptureDialog.DialogCode.Accepted:
            return

        color = PALETTE_COLORS[len(ch_cfg.bindings) % len(PALETTE_COLORS)]
        new_b = RangeBinding(
            key=dlg.selected_key,
            min_val=lo,
            max_val=hi,
            mode=mode,
            color=color,
        ).normalized()
        with self._engine_lock:
            ch_cfg.bindings.append(new_b)

        self._selected_channel_id = cid
        self._selected_binding_id = new_b.id
        self._cards[cid].set_collapsed(False)
        self._refresh_card(cid)
        self._sync_inspector()
        self._mark_dirty()

    def _on_remove_selected_from_channel(self, cid: int) -> None:
        if self._selected_channel_id == cid and self._selected_binding_id:
            self._on_delete_binding(cid, self._selected_binding_id)

    def _on_channel_enabled_toggled(self, cid: int, enabled: bool) -> None:
        with self._engine_lock:
            self.settings.get_active_profile().channels[cid].enabled = enabled
        self._refresh_card(cid)
        self._mark_dirty()

    def _on_binding_selected(self, cid: int, bid: str) -> None:
        old_cid = self._selected_channel_id
        self._selected_channel_id = cid
        self._selected_binding_id = bid
        if old_cid is not None and old_cid != cid:
            self._refresh_card(old_cid)
        self._refresh_card(cid)
        self._sync_inspector()

    def _on_binding_changed(self, cid: int, bid: str) -> None:
        self._selected_channel_id = cid
        self._selected_binding_id = bid
        self._sync_inspector()
        self._mark_dirty()

    def _on_binding_rebind(self, cid: int, bid: str) -> None:
        b = self._find_binding(cid, bid)
        if b is None:
            return
        dlg = KeyCaptureDialog(b.key, self)
        if dlg.exec() == KeyCaptureDialog.DialogCode.Accepted:
            b.key = dlg.selected_key
            self._refresh_card(cid)
            self._sync_inspector()
            self._mark_dirty()

    def _on_duplicate_binding(self, cid: int, bid: str) -> None:
        b = self._find_binding(cid, bid)
        if b is None:
            return
        ch_cfg = self.settings.get_active_profile().channels[cid]
        color = PALETTE_COLORS[len(ch_cfg.bindings) % len(PALETTE_COLORS)]
        clone = RangeBinding(
            key=b.key,
            min_val=b.min_val,
            max_val=b.max_val,
            mode=b.mode,
            tap_ms=b.tap_ms,
            mouse_speed=b.mouse_speed,
            mouse_proportional=b.mouse_proportional,
            mouse_expo=b.mouse_expo,
            color=color,
            enabled=b.enabled,
        )
        with self._engine_lock:
            ch_cfg.bindings.append(clone)
        self._selected_channel_id = cid
        self._selected_binding_id = clone.id
        self._refresh_card(cid)
        self._sync_inspector()
        self._mark_dirty()

    def _on_delete_binding(self, cid: int, bid: str) -> None:
        with self._engine_lock:
            ch_cfg = self.settings.get_active_profile().channels[cid]
            ch_cfg.bindings = [b for b in ch_cfg.bindings if b.id != bid]
            self.engine.release_all()
        if self._selected_binding_id == bid:
            self._selected_binding_id = None
            self._selected_channel_id = None
        self._refresh_card(cid)
        self._sync_inspector()
        self._mark_dirty()

    # --- Inspector Bar ---
    def _sync_inspector(self) -> None:
        b = self._find_binding(self._selected_channel_id, self._selected_binding_id)
        has_sel = b is not None
        for w in self._insp_controls:
            w.setEnabled(has_sel)
        if b is None:
            self.insp_title.setText("Select any pill above to edit")
            self.insp_mode_combo.setVisible(True)
            self.insp_tap_spin.setVisible(True)
            self.insp_speed_spin.setVisible(False)
            self.insp_expo_spin.setVisible(False)
            self.insp_prop_chk.setVisible(False)
            return

        spec = CHANNEL_SPECS[self._selected_channel_id - 1]
        is_mouse_move = is_mouse_move_action(b.key)
        self.insp_title.setText(f"{spec.code} ({spec.name.split()[0]})")
        self.insp_key_btn.setText(f"Key: {b.key}")
        self.insp_color_btn.setStyleSheet(
            f"background-color: {b.color}; color: #090F1D; font-weight: 800; border: none;"
        )

        self.insp_mode_combo.setVisible(not is_mouse_move)
        self.insp_tap_spin.setVisible(not is_mouse_move)
        self.insp_speed_spin.setVisible(is_mouse_move)
        self.insp_expo_spin.setVisible(is_mouse_move)
        self.insp_prop_chk.setVisible(is_mouse_move)

        widgets = (
            self.insp_mode_combo,
            self.insp_tap_spin,
            self.insp_speed_spin,
            self.insp_expo_spin,
            self.insp_prop_chk,
            self.insp_min_spin,
            self.insp_max_spin,
            self.insp_enabled_chk,
        )
        for w in widgets:
            w.blockSignals(True)

        self.insp_mode_combo.setCurrentIndex(0 if b.mode == "hold" else 1)
        self.insp_tap_spin.setEnabled(b.mode == "tap")
        self.insp_tap_spin.setValue(b.tap_ms)
        self.insp_speed_spin.setValue(b.mouse_speed)
        self.insp_expo_spin.setValue(b.mouse_expo)
        self.insp_prop_chk.setChecked(b.mouse_proportional)
        self.insp_min_spin.setValue(b.min_val)
        self.insp_max_spin.setValue(b.max_val)
        self.insp_enabled_chk.setChecked(b.enabled)

        for w in widgets:
            w.blockSignals(False)

    def _on_insp_edited(self) -> None:
        with self._engine_lock:
            b = self._find_binding(self._selected_channel_id, self._selected_binding_id)
            if b is None:
                return
            b.mode = self.insp_mode_combo.currentData()
            b.tap_ms = self.insp_tap_spin.value()
            b.mouse_speed = self.insp_speed_spin.value()
            b.mouse_expo = self.insp_expo_spin.value()
            b.mouse_proportional = self.insp_prop_chk.isChecked()
            lo = self.insp_min_spin.value()
            hi = max(lo + 10, self.insp_max_spin.value())
            b.min_val = lo
            b.max_val = hi
            b.enabled = self.insp_enabled_chk.isChecked()
            b.normalized()
        self.insp_tap_spin.setEnabled(b.mode == "tap")
        self._refresh_card(self._selected_channel_id)
        self._mark_dirty()

    def _rebind_current_selected(self) -> None:
        if self._selected_channel_id and self._selected_binding_id:
            self._on_binding_rebind(self._selected_channel_id, self._selected_binding_id)

    def _cycle_selected_color(self) -> None:
        b = self._find_binding(self._selected_channel_id, self._selected_binding_id)
        if b is None:
            return
        try:
            idx = (PALETTE_COLORS.index(b.color) + 1) % len(PALETTE_COLORS)
        except ValueError:
            idx = 0
        b.color = PALETTE_COLORS[idx]
        self._refresh_card(self._selected_channel_id)
        self._sync_inspector()
        self._mark_dirty()

    def _duplicate_current_selected(self) -> None:
        if self._selected_channel_id and self._selected_binding_id:
            self._on_duplicate_binding(self._selected_channel_id, self._selected_binding_id)

    def _delete_current_selected(self) -> None:
        if self._selected_channel_id and self._selected_binding_id:
            self._on_delete_binding(self._selected_channel_id, self._selected_binding_id)

    # --- Calibration ---
    def _start_calibration(self) -> None:
        if not self.last_snapshot.receiving_packets:
            QMessageBox.warning(
                self,
                "Telemetry Not Active",
                "Please connect to your Receiver COM port and enable serial telemetry (D5 6-clicks on TX) before calibrating.",
            )
            return
        self.cal_session.start(self.last_snapshot.raw_axes)
        self.monitor_tab.set_calibrating(True)

    def _finish_calibration(self) -> None:
        with self._engine_lock:
            self.settings.calibrations = self.cal_session.finish(self.settings.calibrations)
        self.monitor_tab.set_calibrating(False)
        self.monitor_tab.refresh_calibration_fields()
        self._save_global_only()

    def _reset_calibration(self) -> None:
        with self._engine_lock:
            self.cal_session.active = False
            self.settings.calibrations.clear()
            self.settings.ensure_defaults()
        self.monitor_tab.set_calibrating(False)
        self.monitor_tab.refresh_calibration_fields()
        self._save_global_only()

    # --- Settings Tab Handlers ---
    def _on_hotkey_changed(self, key: str) -> None:
        self.settings.toggle_hotkey = key
        self._style_master_button()
        self._save_global_only()

    def _on_poll_changed(self) -> None:
        self.settings.poll_hz = int(self.poll_combo.currentData())
        self._save_global_only()

    def _on_safety_changed(self) -> None:
        self.settings.release_on_disconnect = self.disconnect_release_chk.isChecked()
        self.settings.repeat_held_keys = self.repeat_held_chk.isChecked()
        self._save_global_only()

    def _restart_as_admin(self) -> None:
        if self._is_admin:
            return
        if not self._confirm_save_if_dirty():
            return
        self._shutdown_engine()
        save_global_settings(self.settings)
        if self._release_lock_cb is not None:
            self._release_lock_cb()
        if launch_elevated_copy():
            self._quitting = True
            self.tray.hide()
            QApplication.quit()
        else:
            self._worker_stop.clear()
            self._worker_thread = threading.Thread(
                target=self._engine_worker, name="MapperEngine", daemon=True
            )
            self._worker_thread.start()
            self._poll_timer.start()
            QMessageBox.warning(self, "Elevation Cancelled", "Administrator launch was cancelled.")
