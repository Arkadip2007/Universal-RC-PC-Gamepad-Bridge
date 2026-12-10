"""Serial receiver reader, packet parser, and live calibration session for Arduino RC."""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import serial
import serial.tools.list_ports

from app.models import (
    CHANNEL_SPECS,
    RC_CENTER,
    RC_MAX,
    RC_MIN,
    AppSettings,
    ChannelCalibration,
)

TELEMETRY_REGEX = re.compile(
    r"T:(?P<t>\d+)\s*\|\s*"
    r"Y:(?P<y>\d+)\s*\|\s*"
    r"P:(?P<p>\d+)\s*\|\s*"
    r"R:(?P<r>\d+)\s*\|\s*"
    r"CH5:(?P<ch5>\d+)\s*\|\s*"
    r"CH6:(?P<ch6>\d+)\s*\|\s*"
    r"CH7:(?P<ch7>\d+)"
)


@dataclass
class PortInfo:
    """Detected Windows serial COM port descriptor."""

    device: str
    description: str


@dataclass
class ReceiverSnapshot:
    """Latest calibrated 7-channel state + raw values + serial link diagnostics."""

    port_open: bool = False
    receiving_packets: bool = False
    port_name: str = ""
    baud_rate: int = 115200
    packet_hz: float = 0.0
    in_failsafe: bool = False
    telemetry_muted: bool = False
    raw_axes: list[int] = field(default_factory=lambda: [RC_CENTER, RC_CENTER, RC_CENTER, RC_CENTER])
    channels: dict[int, int] = field(
        default_factory=lambda: {spec.channel_id: RC_CENTER if spec.kind == "stick_center" else RC_MIN for spec in CHANNEL_SPECS}
    )
    last_error: str = ""


class CalibrationSession:
    """Records observed min, center, and max raw values (1000..2000) across CH-1..CH-4."""

    def __init__(self) -> None:
        self.active: bool = False
        self.mins: list[int] = [RC_CENTER] * 4
        self.maxs: list[int] = [RC_CENTER] * 4
        self.center_sums: list[int] = [0] * 4
        self.center_samples: int = 0

    def start(self, initial_axes: list[int]) -> None:
        """Start capturing axis extremes and initial center samples."""
        self.active = True
        self.mins = [int(v) for v in initial_axes[:4]]
        self.maxs = [int(v) for v in initial_axes[:4]]
        self.center_sums = [0] * 4
        self.center_samples = 0

    def update(self, raw_axes: list[int]) -> None:
        """Accumulate live raw microsecond values during calibration sweep."""
        if not self.active:
            return
        if self.center_samples < 30:
            for i in range(4):
                self.center_sums[i] += int(raw_axes[i])
            self.center_samples += 1
        for i in range(4):
            v = int(raw_axes[i])
            if v < self.mins[i]:
                self.mins[i] = v
            if v > self.maxs[i]:
                self.maxs[i] = v

    def finish(self, current: dict[int, ChannelCalibration]) -> dict[int, ChannelCalibration]:
        """Finalize captured bounds into ChannelCalibration entries for CH-1..CH-4."""
        self.active = False
        result: dict[int, ChannelCalibration] = {}
        for spec in CHANNEL_SPECS[:4]:
            cid = spec.channel_id
            idx = cid - 1
            prev = current.get(cid, ChannelCalibration())
            lo = self.mins[idx]
            hi = self.maxs[idx]
            if hi - lo < 80:
                lo, hi = prev.raw_min, prev.raw_max
            center = (
                int(round(self.center_sums[idx] / float(self.center_samples)))
                if self.center_samples > 0
                else prev.raw_center
            )
            result[cid] = ChannelCalibration(
                raw_min=lo,
                raw_center=center,
                raw_max=hi,
                deadzone=prev.deadzone,
                invert=prev.invert,
            )
        return result


def parse_telemetry_line(line: str) -> tuple[int, int, int, int, int, int, int] | None:
    """Parse one serial line matching [RCV] T:.. | Y:.. | P:.. | R:.. | CH5:.. | CH6:.. | CH7:.."""
    match = TELEMETRY_REGEX.search(line)
    if not match:
        return None
    return (
        int(match.group("t")),
        int(match.group("y")),
        int(match.group("p")),
        int(match.group("r")),
        int(match.group("ch5")),
        int(match.group("ch6")),
        int(match.group("ch7")),
    )


def list_serial_ports() -> list[PortInfo]:
    """Return sorted list of available Windows COM ports."""
    ports = [PortInfo(p.device, p.description or p.device) for p in serial.tools.list_ports.comports()]
    ports.sort(key=lambda p: (len(p.device), p.device))
    return ports


class SerialReceiverReader:
    """Dedicated serial reader thread with non-blocking packet snapshots and log queue."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._ser: serial.Serial | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._port_name: str = ""
        self._baud_rate: int = 115200
        self._port_open: bool = False
        self._raw_axes: list[int] = [RC_CENTER, RC_CENTER, RC_CENTER, RC_CENTER]
        self._switches: tuple[int, int, int] = (0, 0, 0)
        self._last_packet_time: float = 0.0
        self._packet_times: deque[float] = deque(maxlen=60)
        self._in_failsafe: bool = False
        self._telemetry_muted: bool = False
        self._last_error: str = ""
        self._log_lines: deque[str] = deque(maxlen=120)

    def connect(self, port: str, baud: int = 115200) -> tuple[bool, str]:
        """Open serial port and start background reader thread."""
        self.disconnect()
        try:
            ser = serial.Serial(port, baud, timeout=0.05)
            ser.reset_input_buffer()
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            return False, f"Could not open {port}: {exc}"

        with self._lock:
            self._ser = ser
            self._port_name = port
            self._baud_rate = baud
            self._port_open = True
            self._last_packet_time = 0.0
            self._packet_times.clear()
            self._in_failsafe = False
            self._telemetry_muted = False
            self._last_error = ""
            self._log_lines.append(f"[PC] Connected to {port} @ {baud} baud")

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._read_loop, name="SerialReader", daemon=True)
        self._thread.start()
        return True, f"Connected to {port}"

    def disconnect(self) -> None:
        """Close serial port and stop background reader thread cleanly."""
        self._stop_event.set()
        ser_to_close: serial.Serial | None = None
        with self._lock:
            ser_to_close = self._ser
            self._ser = None
            self._port_open = False

        if ser_to_close is not None:
            try:
                ser_to_close.close()
            except Exception:
                pass

        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

        with self._lock:
            self._packet_times.clear()
            self._log_lines.append("[PC] Disconnected")

    def pop_logs(self) -> list[str]:
        """Return and clear pending Arduino serial log lines."""
        with self._lock:
            if not self._log_lines:
                return []
            items = list(self._log_lines)
            self._log_lines.clear()
            return items

    def _read_loop(self) -> None:
        while not self._stop_event.is_set():
            ser = self._ser
            if ser is None or not ser.is_open:
                break
            try:
                raw_line = ser.readline()
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)
                    self._port_open = False
                    self._log_lines.append(f"[PC] Serial error: {exc}")
                break

            if not raw_line:
                continue

            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line:
                continue

            parsed = parse_telemetry_line(line)
            now = time.monotonic()
            if parsed is not None:
                t, y, p, r, ch5, ch6, ch7 = parsed
                with self._lock:
                    self._raw_axes = [t, y, p, r]
                    self._switches = (ch5, ch6, ch7)
                    self._last_packet_time = now
                    self._packet_times.append(now)
                    self._in_failsafe = False
                    self._telemetry_muted = False
            else:
                with self._lock:
                    if "MUTED" in line or "Click D5 6-times" in line:
                        self._telemetry_muted = True
                    elif "ENABLED" in line or "Restored" in line:
                        self._telemetry_muted = False
                    if "Failsafe" in line:
                        self._in_failsafe = True
                    self._log_lines.append(line)

    def read_snapshot(self, settings: AppSettings) -> ReceiverSnapshot:
        """Return current calibrated 7-channel snapshot without blocking."""
        now = time.monotonic()
        with self._lock:
            port_open = self._port_open
            port_name = self._port_name
            baud_rate = self._baud_rate
            raw_axes = list(self._raw_axes)
            sw1, sw2, sw7 = self._switches
            last_pkt = self._last_packet_time
            muted = self._telemetry_muted
            in_fs = self._in_failsafe
            last_err = self._last_error

            while self._packet_times and (now - self._packet_times[0]) > 1.2:
                self._packet_times.popleft()
            pkt_hz = float(len(self._packet_times)) / 1.2 if self._packet_times else 0.0
            if len(self._packet_times) >= 2:
                span = self._packet_times[-1] - self._packet_times[0]
                if span > 0.05:
                    pkt_hz = (len(self._packet_times) - 1) / span

        receiving = port_open and last_pkt > 0.0 and (now - last_pkt) <= 1.2

        channels: dict[int, int] = {}
        for spec in CHANNEL_SPECS[:4]:
            cid = spec.channel_id
            cal = settings.calibrations.get(cid, ChannelCalibration())
            channels[cid] = cal.map_to_rc(raw_axes[cid - 1], spec.kind)

        channels[5] = RC_MAX if sw1 else RC_MIN
        channels[6] = RC_MAX if sw2 else RC_MIN
        channels[7] = RC_MAX if sw7 else RC_MIN

        return ReceiverSnapshot(
            port_open=port_open,
            receiving_packets=receiving,
            port_name=port_name,
            baud_rate=baud_rate,
            packet_hz=pkt_hz,
            in_failsafe=in_fs,
            telemetry_muted=muted,
            raw_axes=raw_axes,
            channels=channels,
            last_error=last_err,
        )
