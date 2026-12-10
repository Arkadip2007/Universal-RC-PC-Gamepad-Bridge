"""Entry point for RC Serial GamePad Studio (v5) with Admin-safe single-instance lock.

Author: ARKADIP | Co-developed with Antigravity
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from app import __app_name__
from app.main_window import MainWindow

SINGLE_INSTANCE_KEY = "RC_Serial_GamePad_Studio_SingleInstance_v5"
MUTEX_NAME = "Local\\RC_Serial_GamePad_Studio_Mutex_v5"
ERROR_ACCESS_DENIED = 5
ERROR_ALREADY_EXISTS = 183


def _acquire_mutex() -> tuple[bool, int | None]:
    """Acquire a Windows kernel mutex preventing duplicate instances."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CreateMutexW.restype = wt.HANDLE
    handle = k32.CreateMutexW(None, True, MUTEX_NAME)
    err = ctypes.get_last_error()
    if not handle or err in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED):
        if handle:
            k32.CloseHandle(handle)
        return False, None
    return True, handle


def _release_mutex(handle: int | None) -> None:
    if handle:
        k32 = ctypes.windll.kernel32
        k32.ReleaseMutex(handle)
        k32.CloseHandle(handle)


def main() -> int:
    """Launch the GUI desktop application cleanly without duplicate background instances."""
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setQuitOnLastWindowClosed(True)

    acquired, mutex_handle = _acquire_mutex()
    if not acquired:
        probe = QLocalSocket()
        probe.connectToServer(SINGLE_INSTANCE_KEY)
        if probe.waitForConnected(250):
            probe.write(b"SHOW")
            probe.waitForBytesWritten(200)
            probe.disconnectFromServer()
        else:
            QMessageBox.information(
                None,
                __app_name__,
                f"{__app_name__} is already running (check your taskbar or system tray).",
            )
        return 0

    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server = QLocalServer()
    server.listen(SINGLE_INSTANCE_KEY)

    def _release_locks() -> None:
        if server.isListening():
            server.close()
        _release_mutex(mutex_handle)

    window = MainWindow(release_lock_cb=_release_locks)

    def _on_new_instance() -> None:
        sock = server.nextPendingConnection()
        if sock is not None:
            sock.waitForReadyRead(100)
            sock.close()
        window.restore_from_tray()

    server.newConnection.connect(_on_new_instance)
    window.show()
    try:
        exit_code = app.exec()
    finally:
        _release_locks()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
