"""Data models, 7-channel Arduino Receiver definitions, presets, and JSON persistence."""

from __future__ import annotations

import json
import re
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

RC_MIN = 1000
RC_CENTER = 1500
RC_MAX = 2000

TriggerMode = Literal["hold", "tap"]
ChannelKind = Literal["stick_center", "analog_full", "switch_2pos"]

# Copper / Sunset / Violet / Teal palette distinct from green-navy themes
PALETTE_COLORS = [
    "#FF6B2C",  # Copper Orange
    "#8B5CF6",  # Electric Violet
    "#06B6D4",  # Cyber Cyan
    "#F59E0B",  # Warm Amber
    "#EC4899",  # Magenta Rose
    "#22C55E",  # Neon Lime
    "#38BDF8",  # Ice Blue
    "#EF4444",  # Crimson Red
]


@dataclass(frozen=True)
class ChannelMeta:
    """Static descriptor for one of the 7 Arduino RC Receiver channels."""

    channel_id: int
    code: str
    name: str
    short_desc: str
    kind: ChannelKind
    serial_key: str


CHANNEL_SPECS: tuple[ChannelMeta, ...] = (
    ChannelMeta(1, "CH-1", "Throttle (Left Y)", "Left Stick Up / Down (T)", "stick_center", "t"),
    ChannelMeta(2, "CH-2", "Yaw (Left X)", "Left Stick Left / Right (Y)", "stick_center", "y"),
    ChannelMeta(3, "CH-3", "Pitch (Right Y)", "Right Stick Up / Down (P)", "stick_center", "p"),
    ChannelMeta(4, "CH-4", "Roll (Right X)", "Right Stick Left / Right (R)", "stick_center", "r"),
    ChannelMeta(5, "CH-5", "Aux SW1 (D2)", "Auxiliary Switch 1 (CH5)", "switch_2pos", "ch5"),
    ChannelMeta(6, "CH-6", "Aux SW2 (D4)", "Auxiliary Switch 2 (CH6)", "switch_2pos", "ch6"),
    ChannelMeta(7, "CH-7", "Dual SW1+SW2 (D7)", "Both Switches Active (CH7)", "switch_2pos", "ch7"),
)


@dataclass
class RangeBinding:
    """A single key, combo, mouse click, or mouse move bound to [min_val, max_val]."""

    key: str = "W"
    min_val: int = 1600
    max_val: int = 2000
    mode: TriggerMode = "hold"
    tap_ms: int = 45
    mouse_speed: int = 12
    mouse_proportional: bool = True
    mouse_expo: float = 2.2
    color: str = "#FF6B2C"
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def normalized(self) -> RangeBinding:
        """Clamp and order range endpoints and mouse parameters."""
        lo = max(RC_MIN, min(RC_MAX - 10, int(self.min_val)))
        hi = max(lo + 10, min(RC_MAX, int(self.max_val)))
        self.min_val = lo
        self.max_val = hi
        self.tap_ms = max(15, min(500, int(self.tap_ms)))
        self.mouse_speed = max(1, min(60, int(self.mouse_speed)))
        self.mouse_expo = round(max(1.0, min(3.5, float(self.mouse_expo))), 2)
        return self

    def contains(self, value: int) -> bool:
        """Return True if this enabled binding covers the given RC channel value."""
        return self.enabled and (self.min_val <= value <= self.max_val)

    @classmethod
    def from_dict(cls, data: dict) -> RangeBinding:
        """Construct a RangeBinding safely from parsed JSON."""
        mode = data.get("mode", "hold")
        if mode not in ("hold", "tap"):
            mode = "hold"
        key_str = str(data.get("key") or "W")
        legacy_map = {
            "Mouse Left": "Mouse Left Click",
            "Mouse Right": "Mouse Right Click",
            "Mouse Middle": "Mouse Middle Click",
        }
        key_str = legacy_map.get(key_str, key_str)
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:8]),
            key=key_str,
            min_val=int(data.get("min_val", 1600)),
            max_val=int(data.get("max_val", 2000)),
            mode=mode,
            tap_ms=int(data.get("tap_ms", 45)),
            mouse_speed=int(data.get("mouse_speed", 12)),
            mouse_proportional=bool(data.get("mouse_proportional", True)),
            mouse_expo=float(data.get("mouse_expo", 2.2)),
            color=str(data.get("color") or "#FF6B2C"),
            enabled=bool(data.get("enabled", True)),
        ).normalized()


@dataclass
class ChannelCalibration:
    """Calibration and conditioning for one analog serial axis (raw 1000..2000)."""

    raw_min: int = RC_MIN
    raw_center: int = RC_CENTER
    raw_max: int = RC_MAX
    deadzone: int = 30
    invert: bool = False

    def map_to_rc(self, raw_val: int, kind: ChannelKind) -> int:
        """Map raw receiver microseconds (with optional pot bounds) to calibrated [1000..2000]."""
        r_min = max(800, min(1450, int(self.raw_min)))
        r_max = max(1550, min(2200, int(self.raw_max)))
        if r_max <= r_min + 40:
            r_min, r_max = RC_MIN, RC_MAX

        clamped = max(r_min, min(r_max, int(raw_val)))

        if kind == "stick_center":
            center = int(self.raw_center)
            if not (r_min + 40 < center < r_max - 40):
                center = (r_min + r_max) // 2
            if clamped >= center:
                frac = (clamped - center) / float(max(1, r_max - center))
                rc = RC_CENTER + frac * (RC_MAX - RC_CENTER)
            else:
                frac = (center - clamped) / float(max(1, center - r_min))
                rc = RC_CENTER - frac * (RC_CENTER - RC_MIN)

            if self.invert:
                rc = RC_MAX - (rc - RC_MIN)

            if self.deadzone > 0 and abs(rc - RC_CENTER) <= self.deadzone:
                return RC_CENTER
        else:
            frac = (clamped - r_min) / float(max(1, r_max - r_min))
            if self.invert:
                frac = 1.0 - frac
            rc = RC_MIN + frac * (RC_MAX - RC_MIN)

        return int(round(max(RC_MIN, min(RC_MAX, rc))))

    @classmethod
    def from_dict(cls, data: dict) -> ChannelCalibration:
        """Construct ChannelCalibration safely from parsed JSON."""
        return cls(
            raw_min=int(data.get("raw_min", RC_MIN)),
            raw_center=int(data.get("raw_center", RC_CENTER)),
            raw_max=int(data.get("raw_max", RC_MAX)),
            deadzone=max(0, min(200, int(data.get("deadzone", 30)))),
            invert=bool(data.get("invert", False)),
        )


@dataclass
class ChannelConfig:
    """Mapping and enabled state for a single channel (CH-1..CH-7)."""

    channel_id: int
    enabled: bool = True
    bindings: list[RangeBinding] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict, fallback_id: int) -> ChannelConfig:
        """Construct ChannelConfig from JSON dictionary."""
        bindings = [RangeBinding.from_dict(b) for b in data.get("bindings", [])]
        return cls(
            channel_id=int(data.get("channel_id", fallback_id)),
            enabled=bool(data.get("enabled", True)),
            bindings=bindings,
        )


@dataclass
class Profile:
    """Named collection of channel mappings saved in its own JSON file."""

    name: str
    description: str = ""
    channels: dict[int, ChannelConfig] = field(default_factory=dict)

    def ensure_all_channels(self) -> Profile:
        """Ensure CH-1 through CH-7 entries exist in the profile."""
        for spec in CHANNEL_SPECS:
            if spec.channel_id not in self.channels:
                self.channels[spec.channel_id] = ChannelConfig(channel_id=spec.channel_id)
        return self

    def to_dict(self) -> dict:
        """Serialize profile to a JSON-friendly dict."""
        self.ensure_all_channels()
        return {
            "name": self.name,
            "description": self.description,
            "channels": {
                str(cid): {
                    "channel_id": cfg.channel_id,
                    "enabled": cfg.enabled,
                    "bindings": [asdict(b) for b in cfg.bindings],
                }
                for cid, cfg in sorted(self.channels.items())
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        """Load a Profile from parsed JSON."""
        raw_channels = data.get("channels", {})
        channels: dict[int, ChannelConfig] = {}
        for k, v in raw_channels.items():
            cid = int(k)
            if 1 <= cid <= len(CHANNEL_SPECS):
                channels[cid] = ChannelConfig.from_dict(v, cid)
        return cls(
            name=str(data.get("name") or "Default"),
            description=str(data.get("description") or ""),
            channels=channels,
        ).ensure_all_channels()


def build_default_profile(name: str = "Default") -> Profile:
    """Create a starter 7-channel WASD + Smooth Mouse + Switch profile."""
    return Profile(
        name=name,
        description="Starter 7-channel profile (Left Stick WASD, Right Stick Smooth Mouse, SW1/SW2 Clicks)",
        channels={
            1: ChannelConfig(
                1,
                True,
                [
                    RangeBinding("W", 1580, 2000, "hold", color="#FF6B2C"),
                    RangeBinding("S", 1000, 1420, "hold", color="#F59E0B"),
                ],
            ),
            2: ChannelConfig(
                2,
                True,
                [
                    RangeBinding("D", 1580, 2000, "hold", color="#FF6B2C"),
                    RangeBinding("A", 1000, 1420, "hold", color="#F59E0B"),
                ],
            ),
            3: ChannelConfig(
                3,
                True,
                [
                    RangeBinding("Mouse Move Up", 1560, 2000, "hold", mouse_speed=12, mouse_proportional=True, mouse_expo=2.2, color="#8B5CF6"),
                    RangeBinding("Mouse Move Down", 1000, 1440, "hold", mouse_speed=12, mouse_proportional=True, mouse_expo=2.2, color="#EC4899"),
                ],
            ),
            4: ChannelConfig(
                4,
                True,
                [
                    RangeBinding("Mouse Move Right", 1560, 2000, "hold", mouse_speed=12, mouse_proportional=True, mouse_expo=2.2, color="#8B5CF6"),
                    RangeBinding("Mouse Move Left", 1000, 1440, "hold", mouse_speed=12, mouse_proportional=True, mouse_expo=2.2, color="#EC4899"),
                ],
            ),
            5: ChannelConfig(
                5,
                True,
                [
                    RangeBinding("Mouse Left Click", 1800, 2000, "hold", color="#06B6D4"),
                ],
            ),
            6: ChannelConfig(
                6,
                True,
                [
                    RangeBinding("Mouse Right Click", 1800, 2000, "hold", color="#22C55E"),
                ],
            ),
            7: ChannelConfig(
                7,
                True,
                [
                    RangeBinding("Space", 1800, 2000, "tap", tap_ms=45, color="#38BDF8"),
                ],
            ),
        },
    ).ensure_all_channels()


def build_racing_preset(name: str = "Racing (Arrows)") -> Profile:
    """Create a starter racing preset (Throttle Up/Down, Steer Left/Right, Nitro, Handbrake)."""
    return Profile(
        name=name,
        description="Racing preset: Left Y Accelerate/Brake, Right X Steer, SW1 Nitro, SW2 Handbrake",
        channels={
            1: ChannelConfig(
                1,
                True,
                [
                    RangeBinding("Up", 1575, 2000, "hold", color="#FF6B2C"),
                    RangeBinding("Down", 1000, 1425, "hold", color="#EF4444"),
                ],
            ),
            2: ChannelConfig(2, True, []),
            3: ChannelConfig(
                3,
                True,
                [
                    RangeBinding("Q", 1680, 2000, "hold", color="#8B5CF6"),
                    RangeBinding("X", 1000, 1320, "hold", color="#EC4899"),
                ],
            ),
            4: ChannelConfig(
                4,
                True,
                [
                    RangeBinding("Right", 1575, 2000, "hold", color="#06B6D4"),
                    RangeBinding("Left", 1000, 1425, "hold", color="#F59E0B"),
                ],
            ),
            5: ChannelConfig(5, True, [RangeBinding("Shift", 1800, 2000, "hold", color="#22C55E")]),
            6: ChannelConfig(6, True, [RangeBinding("Space", 1800, 2000, "hold", color="#38BDF8")]),
            7: ChannelConfig(7, True, [RangeBinding("Enter", 1800, 2000, "tap", tap_ms=45, color="#FF6B2C")]),
        },
    ).ensure_all_channels()


@dataclass
class AppSettings:
    """Application-wide serial settings, calibrations, and loaded profiles."""

    active_profile: str = "Default"
    serial_port: str = ""
    baud_rate: int = 115200
    auto_connect: bool = True
    toggle_hotkey: str = "F12"
    poll_hz: int = 100
    release_on_disconnect: bool = True
    repeat_held_keys: bool = False
    calibrations: dict[int, ChannelCalibration] = field(default_factory=dict)
    profiles: dict[str, Profile] = field(default_factory=dict)

    def ensure_defaults(self) -> AppSettings:
        """Ensure calibrations for CH-1..CH-4 and starter profiles exist."""
        for spec in CHANNEL_SPECS[:4]:
            if spec.channel_id not in self.calibrations:
                self.calibrations[spec.channel_id] = ChannelCalibration(deadzone=30)

        if not self.profiles:
            prof = build_default_profile()
            self.profiles[prof.name] = prof

        if self.active_profile not in self.profiles:
            self.active_profile = next(iter(self.profiles))

        return self

    def get_active_profile(self) -> Profile:
        """Return the currently active Profile."""
        self.ensure_defaults()
        return self.profiles[self.active_profile]

    def settings_only_dict(self) -> dict:
        """Serialize app settings & calibrations (profiles are stored separately)."""
        self.ensure_defaults()
        return {
            "active_profile": self.active_profile,
            "serial_port": self.serial_port,
            "baud_rate": self.baud_rate,
            "auto_connect": self.auto_connect,
            "toggle_hotkey": self.toggle_hotkey,
            "poll_hz": self.poll_hz,
            "release_on_disconnect": self.release_on_disconnect,
            "repeat_held_keys": self.repeat_held_keys,
            "calibrations": {
                str(cid): asdict(cal) for cid, cal in sorted(self.calibrations.items())
            },
        }


def app_base_dir() -> Path:
    """Return the writable base directory beside the executable or script."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "dist" and (exe_dir.parent / "profiles").exists():
            return exe_dir.parent
        return exe_dir
    return Path(__file__).resolve().parent.parent


def default_settings_path(base_dir: Path | None = None) -> Path:
    """Return path to global app settings JSON."""
    return (base_dir or app_base_dir()) / "settings.json"


def profiles_dir(base_dir: Path | None = None) -> Path:
    """Return folder storing one standalone .json file per profile."""
    return (base_dir or app_base_dir()) / "profiles"


def sanitize_profile_filename(name: str) -> str:
    """Convert a profile name into a safe Windows filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    return cleaned or "Profile"


def profile_file_path(name: str, base_dir: Path | None = None) -> Path:
    """Return the dedicated JSON file path for a named profile."""
    return profiles_dir(base_dir) / f"{sanitize_profile_filename(name)}.json"


def save_profile_file(profile: Profile, base_dir: Path | None = None) -> Path:
    """Persist a single profile to its own JSON file under profiles/."""
    pdir = profiles_dir(base_dir)
    pdir.mkdir(parents=True, exist_ok=True)
    target = profile_file_path(profile.name, base_dir)
    target.write_text(
        json.dumps(profile.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def delete_profile_file(name: str, base_dir: Path | None = None) -> None:
    """Remove a profile's standalone JSON file if it exists."""
    target = profile_file_path(name, base_dir)
    if target.exists():
        target.unlink()


def load_settings(base_dir: Path | None = None) -> AppSettings:
    """Load global settings and all separate profile files from profiles/."""
    root = base_dir or app_base_dir()
    s_path = default_settings_path(root)
    p_dir = profiles_dir(root)

    raw_settings: dict = {}
    if s_path.exists():
        try:
            raw_settings = json.loads(s_path.read_text(encoding="utf-8"))
        except Exception:
            raw_settings = {}

    cals = {
        int(k): ChannelCalibration.from_dict(v)
        for k, v in raw_settings.get("calibrations", {}).items()
        if 1 <= int(k) <= 4
    }

    profiles: dict[str, Profile] = {}
    if p_dir.exists():
        for file_path in sorted(p_dir.glob("*.json")):
            try:
                pdata = json.loads(file_path.read_text(encoding="utf-8"))
                prof = Profile.from_dict(pdata)
                if not prof.name:
                    prof.name = file_path.stem
                profiles[prof.name] = prof
            except Exception:
                continue

    settings = AppSettings(
        active_profile=str(raw_settings.get("active_profile") or "Default"),
        serial_port=str(raw_settings.get("serial_port") or ""),
        baud_rate=int(raw_settings.get("baud_rate", 115200)),
        auto_connect=bool(raw_settings.get("auto_connect", True)),
        toggle_hotkey=str(raw_settings.get("toggle_hotkey") or "F12"),
        poll_hz=max(30, min(250, int(raw_settings.get("poll_hz", 100)))),
        release_on_disconnect=bool(raw_settings.get("release_on_disconnect", True)),
        repeat_held_keys=bool(raw_settings.get("repeat_held_keys", False)),
        calibrations=cals,
        profiles=profiles,
    ).ensure_defaults()

    if not p_dir.exists() or not any(p_dir.glob("*.json")):
        for prof in settings.profiles.values():
            save_profile_file(prof, root)
        save_global_settings(settings, root)

    return settings


def save_global_settings(settings: AppSettings, base_dir: Path | None = None) -> Path:
    """Persist app settings and calibrations to settings.json."""
    root = base_dir or app_base_dir()
    target = default_settings_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(settings.settings_only_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def save_settings(settings: AppSettings, base_dir: Path | None = None) -> Path:
    """Persist global settings and the currently active profile to disk."""
    root = base_dir or app_base_dir()
    save_profile_file(settings.get_active_profile(), root)
    return save_global_settings(settings, root)
