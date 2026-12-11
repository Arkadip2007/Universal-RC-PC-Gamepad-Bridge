"""Data models, 6 physical RC channels, unlimited programmable Mix-Up channels, and JSON persistence."""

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
ChannelKind = Literal["stick_center", "analog_full", "switch_2pos", "mixup"]
ChannelSourceKind = Literal["hardware", "mixup"]
MixTriggerKind = Literal["range", "multi_tap", "latch_tap"]
MixLogic = Literal["AND", "OR"]
ConflictMode = Literal["exclusive", "coexist"]

# Ocean Blue / Sky Blue / Ice Cyan / Indigo palette
PALETTE_COLORS = [
    "#38BDF8",  # Sky Blue
    "#3B82F6",  # Royal Blue
    "#22D3EE",  # Ice Cyan
    "#6366F1",  # Electric Indigo
    "#0EA5E9",  # Cerulean Blue
    "#818CF8",  # Periwinkle
    "#2DD4BF",  # Aqua Teal
    "#60A5FA",  # Soft Azure
]

DEFAULT_MOUSE_CURVE: list[list[float]] = [
    [0.0, 0.0],
    [0.25, 0.08],
    [0.5, 0.28],
    [0.75, 0.62],
    [1.0, 1.0],
]


def normalize_curve_points(raw_pts: list | None) -> list[list[float]]:
    """Sanitize and sort curve control points into strictly increasing X in [0.0..1.0]."""
    if not raw_pts or not isinstance(raw_pts, list):
        return [list(p) for p in DEFAULT_MOUSE_CURVE]

    cleaned: list[list[float]] = []
    for pt in raw_pts:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            x = max(0.0, min(1.0, float(pt[0])))
            y = max(0.0, min(1.0, float(pt[1])))
            cleaned.append([round(x, 4), round(y, 4)])

    if len(cleaned) < 2:
        return [list(p) for p in DEFAULT_MOUSE_CURVE]

    cleaned.sort(key=lambda p: p[0])
    cleaned[0][0] = 0.0
    cleaned[-1][0] = 1.0

    for i in range(1, len(cleaned) - 1):
        min_x = cleaned[i - 1][0] + 0.02
        max_x = 1.0 - (len(cleaned) - 1 - i) * 0.02
        cleaned[i][0] = round(max(min_x, min(max_x, cleaned[i][0])), 4)

    return cleaned


@dataclass(frozen=True)
class ChannelMeta:
    """Static descriptor for a physical Arduino RC transmitter input or monitor channel."""

    channel_id: int
    code: str
    name: str
    short_desc: str
    kind: ChannelKind
    serial_key: str
    hw_group: Literal["analog", "aux"] = "analog"


# The 6 genuine physical transmitter inputs: 4 Analog sticks + 2 Aux switches
HARDWARE_SPECS: tuple[ChannelMeta, ...] = (
    ChannelMeta(1, "CH-1", "Throttle (Left Y)", "Left Stick Up / Down (T)", "stick_center", "t", "analog"),
    ChannelMeta(2, "CH-2", "Yaw (Left X)", "Left Stick Left / Right (Y)", "stick_center", "y", "analog"),
    ChannelMeta(3, "CH-3", "Pitch (Right Y)", "Right Stick Up / Down (P)", "stick_center", "p", "analog"),
    ChannelMeta(4, "CH-4", "Roll (Right X)", "Right Stick Left / Right (R)", "stick_center", "r", "analog"),
    ChannelMeta(5, "CH-5", "Aux SW1 (D2)", "Auxiliary Switch 1 (CH5)", "switch_2pos", "ch5", "aux"),
    ChannelMeta(6, "CH-6", "Aux SW2 (D4)", "Auxiliary Switch 2 (CH6)", "switch_2pos", "ch6", "aux"),
)

HARDWARE_BY_ID: dict[int, ChannelMeta] = {m.channel_id: m for m in HARDWARE_SPECS}

# Compatibility tuple used by SerialReceiverReader / MonitorCalibrationTab (includes hardware CH7 telemetry badge)
CHANNEL_SPECS: tuple[ChannelMeta, ...] = HARDWARE_SPECS + (
    ChannelMeta(7, "CH-7", "Dual SW1+SW2 (D7)", "Software Mix-Up (SW1 + SW2)", "mixup", "ch7", "aux"),
)


@dataclass
class MixCondition:
    """Single hardware input rule inside a Programmable / Mix-Up channel."""

    source_hw: int = 5
    trigger: MixTriggerKind = "range"
    min_val: int = 1800
    max_val: int = 2000
    start_taps: int = 2
    stop_taps: int = 2
    tap_gap_ms: int = 550
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def normalized(self) -> MixCondition:
        """Clamp physical source ID, range values, and tap gesture thresholds."""
        if self.source_hw not in HARDWARE_BY_ID:
            self.source_hw = 5
        if self.trigger not in ("range", "multi_tap", "latch_tap"):
            self.trigger = "range"
        lo = max(RC_MIN, min(RC_MAX, int(self.min_val)))
        hi = max(lo, min(RC_MAX, int(self.max_val)))
        self.min_val = lo
        self.max_val = hi
        self.start_taps = max(1, min(100, int(self.start_taps)))
        self.stop_taps = max(1, min(100, int(self.stop_taps)))
        self.tap_gap_ms = max(150, min(3000, int(self.tap_gap_ms)))
        return self

    def summary_text(self) -> str:
        """Return compact human-readable description of this condition."""
        hw = HARDWARE_BY_ID.get(self.source_hw)
        label = hw.code if hw else f"HW-{self.source_hw}"
        if self.trigger == "multi_tap":
            return f"{label} {self.start_taps}x-Tap ({self.min_val}–{self.max_val})"
        if self.trigger == "latch_tap":
            return f"{label} Latch ({self.start_taps}x ON / {self.stop_taps}x OFF)"
        if hw and hw.hw_group == "aux" and self.min_val >= 1500:
            return f"{label} ON"
        if hw and hw.hw_group == "aux" and self.max_val < 1500:
            return f"{label} OFF"
        return f"{label} [{self.min_val}–{self.max_val}]"

    @classmethod
    def from_dict(cls, data: dict) -> MixCondition:
        return cls(
            source_hw=int(data.get("source_hw", 5)),
            trigger=str(data.get("trigger", "range")),
            min_val=int(data.get("min_val", 1800)),
            max_val=int(data.get("max_val", 2000)),
            start_taps=int(data.get("start_taps", 2)),
            stop_taps=int(data.get("stop_taps", 2)),
            tap_gap_ms=int(data.get("tap_gap_ms", 550)),
            id=str(data.get("id") or uuid.uuid4().hex[:8]),
        ).normalized()


@dataclass
class MixRule:
    """Boolean combinator, gesture rules, parent conflict priority, and observation delay."""

    logic: MixLogic = "AND"
    conditions: list[MixCondition] = field(default_factory=list)
    conflict_mode: ConflictMode = "exclusive"
    suppress_hw_ids: list[int] = field(default_factory=list)
    observation_ms: int = 55
    analog_source_hw: int | None = None

    def normalized(self) -> MixRule:
        if self.logic not in ("AND", "OR"):
            self.logic = "AND"
        if self.conflict_mode not in ("exclusive", "coexist"):
            self.conflict_mode = "exclusive"
        self.observation_ms = max(0, min(300, int(self.observation_ms)))
        self.conditions = [c.normalized() for c in self.conditions]
        if not self.conditions:
            self.conditions = [
                MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
                MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000),
            ]
        valid_sources = {c.source_hw for c in self.conditions}
        if self.analog_source_hw is not None and self.analog_source_hw in HARDWARE_BY_ID:
            valid_sources.add(self.analog_source_hw)
        self.suppress_hw_ids = [
            int(hid) for hid in self.suppress_hw_ids if int(hid) in HARDWARE_BY_ID and int(hid) in valid_sources
        ]
        if self.analog_source_hw is not None and self.analog_source_hw not in HARDWARE_BY_ID:
            self.analog_source_hw = None
        return self

    def effective_suppressed_hw_ids(self) -> set[int]:
        """Return hardware channel IDs suppressed when this exclusive Mix-Up triggers."""
        if self.conflict_mode != "exclusive":
            return set()
        if self.suppress_hw_ids:
            return set(self.suppress_hw_ids)
        ids = {c.source_hw for c in self.conditions}
        if self.analog_source_hw is not None and self.analog_source_hw in HARDWARE_BY_ID:
            ids.add(self.analog_source_hw)
        return ids

    def summary_text(self) -> str:
        """Return compact inline rule summary string for card header & tooltips."""
        joiner = " ∧ " if self.logic == "AND" else " ∨ "
        cond_part = joiner.join(c.summary_text() for c in self.conditions)
        out_tag = (
            f" → Analog {HARDWARE_BY_ID[self.analog_source_hw].code}"
            if self.analog_source_hw in HARDWARE_BY_ID
            else ""
        )
        if self.conflict_mode == "exclusive":
            all_src = {c.source_hw for c in self.conditions}
            if self.analog_source_hw in HARDWARE_BY_ID:
                all_src.add(self.analog_source_hw)
            supp = sorted(self.effective_suppressed_hw_ids())
            if supp and len(supp) < len(all_src):
                names = ",".join(f"CH-{h}" for h in supp)
                prio = f"Exclusive[{names}] ({self.observation_ms}ms)"
            else:
                prio = f"Exclusive ({self.observation_ms}ms)"
        else:
            prio = "Co-Exist"
        return f"{cond_part}{out_tag}  •  {prio}"

    @classmethod
    def from_dict(cls, data: dict) -> MixRule:
        conds = [MixCondition.from_dict(c) for c in data.get("conditions", []) if isinstance(c, dict)]
        analog_src = data.get("analog_source_hw")
        return cls(
            logic=str(data.get("logic", "AND")),
            conditions=conds,
            conflict_mode=str(data.get("conflict_mode", "exclusive")),
            suppress_hw_ids=[int(x) for x in data.get("suppress_hw_ids", [])],
            observation_ms=int(data.get("observation_ms", 55)),
            analog_source_hw=int(analog_src) if analog_src is not None else None,
        ).normalized()


@dataclass
class RangeBinding:
    """A single key, combo, mouse click, or mouse move with custom speed curve."""

    key: str = "W"
    min_val: int = 1600
    max_val: int = 2000
    mode: TriggerMode = "hold"
    tap_ms: int = 45
    tap_delay_ms: int = 1000
    tap_count: int = 0
    mouse_speed: int = 14
    mouse_proportional: bool = True
    mouse_curve: list[list[float]] = field(default_factory=lambda: [list(p) for p in DEFAULT_MOUSE_CURVE])
    mouse_curve_smooth: bool = True
    color: str = "#38BDF8"
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def normalized(self) -> RangeBinding:
        """Clamp and order range endpoints and mouse curve parameters."""
        lo = max(RC_MIN, min(RC_MAX - 10, int(self.min_val)))
        hi = max(lo + 10, min(RC_MAX, int(self.max_val)))
        self.min_val = lo
        self.max_val = hi
        self.tap_ms = max(10, min(500, int(self.tap_ms)))
        self.tap_delay_ms = max(15, min(600000, int(self.tap_delay_ms)))
        self.tap_count = max(0, min(9999, int(self.tap_count)))
        self.mouse_speed = max(1, min(60, int(self.mouse_speed)))
        self.mouse_curve = normalize_curve_points(self.mouse_curve)
        self.mouse_curve_smooth = bool(self.mouse_curve_smooth)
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
        raw_curve = data.get("mouse_curve")
        if raw_curve is None and "mouse_expo" in data:
            expo = max(1.0, min(3.5, float(data.get("mouse_expo", 2.2))))
            raw_curve = [[round(x, 2), round(x ** expo, 4)] for x in (0.0, 0.25, 0.5, 0.75, 1.0)]
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:8]),
            key=key_str,
            min_val=int(data.get("min_val", 1600)),
            max_val=int(data.get("max_val", 2000)),
            mode=mode,
            tap_ms=int(data.get("tap_ms", 45)),
            tap_delay_ms=int(data.get("tap_delay_ms", 1000)),
            tap_count=int(data.get("tap_count", 0)),
            mouse_speed=int(data.get("mouse_speed", 14)),
            mouse_proportional=bool(data.get("mouse_proportional", True)),
            mouse_curve=normalize_curve_points(raw_curve),
            mouse_curve_smooth=bool(data.get("mouse_curve_smooth", True)),
            color=str(data.get("color") or "#38BDF8"),
            enabled=bool(data.get("enabled", True)),
        ).normalized()


@dataclass
class ChannelCalibration:
    """Calibration for one analog axis (maps raw pot bounds to 1000..1500..2000; NO hidden deadzone)."""

    raw_min: int = RC_MIN
    raw_center: int = RC_CENTER
    raw_max: int = RC_MAX
    invert: bool = False

    def map_to_rc(self, raw_val: int, kind: ChannelKind) -> int:
        """Map raw receiver microseconds linearly to calibrated [1000..2000] without deadzone clipping."""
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
        else:
            frac = (clamped - r_min) / float(max(1, r_max - r_min))
            if self.invert:
                frac = 1.0 - frac
            rc = RC_MIN + frac * (RC_MAX - RC_MIN)

        return int(round(max(RC_MIN, min(RC_MAX, rc))))

    @classmethod
    def from_dict(cls, data: dict) -> ChannelCalibration:
        return cls(
            raw_min=int(data.get("raw_min", RC_MIN)),
            raw_center=int(data.get("raw_center", RC_CENTER)),
            raw_max=int(data.get("raw_max", RC_MAX)),
            invert=bool(data.get("invert", False)),
        )


def _default_accent_for_channel(cid: int, source_kind: ChannelSourceKind, hw_id: int | None) -> str:
    if source_kind == "mixup":
        return "#2DD4BF"  # Aqua Cyan for Programmable Mix-Up
    target = hw_id if hw_id is not None else cid
    if target in (1, 2):
        return "#38BDF8"
    if target in (3, 4):
        return "#22D3EE"
    return "#60A5FA"


@dataclass
class ChannelConfig:
    """Flexible hardware or Programmable Mix-Up channel configuration."""

    channel_id: int
    enabled: bool = True
    bindings: list[RangeBinding] = field(default_factory=list)
    name: str = ""
    short_desc: str = ""
    kind: ChannelKind = "stick_center"
    source_kind: ChannelSourceKind = "hardware"
    hardware_channel: int | None = None
    accent_color: str = ""
    mix_rule: MixRule | None = None

    def normalized(self) -> ChannelConfig:
        """Populate missing metadata and migrate legacy channel definitions cleanly."""
        if self.mix_rule is not None:
            self.source_kind = "mixup"
        elif self.source_kind == "mixup":
            self.mix_rule = MixRule(
                logic="AND",
                conditions=[
                    MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
                    MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000),
                ],
                conflict_mode="exclusive",
                observation_ms=55,
            )

        # Legacy CH-7 upgrade: convert old implicit CH-7 into explicit software Mix-Up channel!
        if self.source_kind == "hardware" and self.hardware_channel is None and self.channel_id == 7:
            self.source_kind = "mixup"
            self.kind = "mixup"
            self.mix_rule = MixRule(
                logic="AND",
                conditions=[
                    MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
                    MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000),
                ],
                conflict_mode="exclusive",
                observation_ms=55,
            )
            if not self.name:
                self.name = "Dual SW1+SW2 (Mix)"

        if self.source_kind == "hardware":
            hw_id = self.hardware_channel if self.hardware_channel in HARDWARE_BY_ID else (
                self.channel_id if self.channel_id in HARDWARE_BY_ID else 1
            )
            self.hardware_channel = hw_id
            spec = HARDWARE_BY_ID[hw_id]
            self.kind = spec.kind
            if not self.name:
                self.name = spec.name
            if not self.short_desc:
                self.short_desc = spec.short_desc
            self.mix_rule = None
        else:
            self.hardware_channel = None
            assert self.mix_rule is not None
            self.mix_rule.normalized()
            self.kind = "stick_center" if self.mix_rule.analog_source_hw is not None else "mixup"
            if not self.name:
                self.name = f"Mix-Up #{self.channel_id}"
            self.short_desc = self.mix_rule.summary_text()

        if not self.accent_color:
            self.accent_color = _default_accent_for_channel(
                self.channel_id, self.source_kind, self.hardware_channel
            )
        return self

    def to_meta(self) -> ChannelMeta:
        """Build a lightweight ChannelMeta view compatible with range canvas widgets."""
        spec = HARDWARE_BY_ID.get(self.hardware_channel) if self.hardware_channel else None
        if self.source_kind == "mixup":
            code = f"MIX-{self.channel_id}" if self.channel_id >= 8 else "MIX-7"
            skey = "mix"
            group: Literal["analog", "aux"] = "aux"
            desc = self.mix_rule.summary_text() if self.mix_rule else self.short_desc
        else:
            code = spec.code if spec else f"CH-{self.channel_id}"
            skey = spec.serial_key if spec else f"ch{self.channel_id}"
            group = spec.hw_group if spec else "analog"
            desc = self.short_desc or (spec.short_desc if spec else "")
        return ChannelMeta(
            channel_id=self.channel_id,
            code=code,
            name=self.name or code,
            short_desc=desc,
            kind=self.kind,
            serial_key=skey,
            hw_group=group,
        )

    @classmethod
    def from_dict(cls, data: dict, fallback_id: int) -> ChannelConfig:
        """Construct ChannelConfig from JSON dictionary."""
        cid = int(data.get("channel_id", fallback_id))
        bindings = [RangeBinding.from_dict(b) for b in data.get("bindings", [])]
        raw_mix = data.get("mix_rule")
        mix_rule = MixRule.from_dict(raw_mix) if isinstance(raw_mix, dict) else None
        hw_raw = data.get("hardware_channel")
        hw_id = int(hw_raw) if hw_raw is not None else None
        return cls(
            channel_id=cid,
            enabled=bool(data.get("enabled", True)),
            bindings=bindings,
            name=str(data.get("name") or ""),
            short_desc=str(data.get("short_desc") or ""),
            kind=str(data.get("kind") or "stick_center"),
            source_kind=str(data.get("source_kind") or ("mixup" if mix_rule else "hardware")),
            hardware_channel=hw_id,
            accent_color=str(data.get("accent_color") or ""),
            mix_rule=mix_rule,
        ).normalized()


@dataclass
class Profile:
    """Named collection of flexible hardware + Mix-Up channels saved in its own JSON file."""

    name: str
    description: str = ""
    channels: dict[int, ChannelConfig] = field(default_factory=dict)
    channel_order: list[int] = field(default_factory=list)

    def ensure_normalized(self) -> Profile:
        """Normalize every channel and keep channel_order synchronized without invalid IDs."""
        for cid, cfg in list(self.channels.items()):
            cfg.channel_id = cid
            cfg.normalized()

        seen: set[int] = set()
        clean_order: list[int] = []
        for cid in self.channel_order:
            if cid in self.channels and cid not in seen:
                clean_order.append(cid)
                seen.add(cid)
        for cid in sorted(self.channels):
            if cid not in seen:
                clean_order.append(cid)
                seen.add(cid)
        self.channel_order = clean_order
        return self

    def ordered_channels(self) -> list[ChannelConfig]:
        """Return channels in display/evaluation order with zero-cost fast path."""
        channels = self.channels
        order = self.channel_order
        if len(order) == len(channels):
            try:
                return [channels[cid] for cid in order]
            except KeyError:
                pass
        self.ensure_normalized()
        return [self.channels[cid] for cid in self.channel_order]

    def used_hardware_ids(self) -> set[int]:
        """Return set of physical input IDs (1..6) currently assigned as hardware channels."""
        return {
            cfg.hardware_channel
            for cfg in self.channels.values()
            if cfg.source_kind == "hardware" and cfg.hardware_channel in HARDWARE_BY_ID
        }

    def available_hardware_specs(self) -> list[ChannelMeta]:
        """Return list of physical inputs (out of 6) currently NOT present in this profile."""
        used = self.used_hardware_ids()
        return [spec for spec in HARDWARE_SPECS if spec.channel_id not in used]

    def available_counts(self) -> tuple[int, int, int]:
        """Return (total_available, analog_available, aux_available) out of 6 hardware inputs."""
        avail = self.available_hardware_specs()
        analog_n = sum(1 for s in avail if s.hw_group == "analog")
        aux_n = sum(1 for s in avail if s.hw_group == "aux")
        return len(avail), analog_n, aux_n

    def next_mixup_id(self) -> int:
        """Return next unused channel ID (>= 7) for a newly created Mix-Up channel."""
        return max([6, *self.channels.keys()]) + 1

    def add_hardware_channel(self, hw_id: int, custom_name: str = "") -> ChannelConfig:
        """Attach an unused physical input (1..6) as an active channel."""
        if hw_id not in HARDWARE_BY_ID:
            raise ValueError(f"Unknown hardware channel ID: {hw_id}")
        if hw_id in self.used_hardware_ids():
            raise ValueError(f"Hardware channel {hw_id} is already in profile.")
        spec = HARDWARE_BY_ID[hw_id]
        # Prefer matching slot ID if not taken by an old mixup; else pick next free ID
        cid = hw_id if hw_id not in self.channels else self.next_mixup_id()
        cfg = ChannelConfig(
            channel_id=cid,
            enabled=True,
            name=custom_name.strip() or spec.name,
            short_desc=spec.short_desc,
            kind=spec.kind,
            source_kind="hardware",
            hardware_channel=hw_id,
        ).normalized()
        self.channels[cid] = cfg
        self.channel_order.append(cid)
        return cfg

    def add_mixup_channel(
        self,
        name: str,
        mix_rule: MixRule,
        initial_binding: RangeBinding | None = None,
        accent_color: str = "#2DD4BF",
    ) -> ChannelConfig:
        """Create and append a new Programmable / Mix-Up virtual channel."""
        cid = self.next_mixup_id()
        bindings = [initial_binding.normalized()] if initial_binding is not None else []
        cfg = ChannelConfig(
            channel_id=cid,
            enabled=True,
            bindings=bindings,
            name=name.strip() or f"Mix-Up #{cid}",
            kind="mixup",
            source_kind="mixup",
            hardware_channel=None,
            accent_color=accent_color,
            mix_rule=mix_rule.normalized(),
        ).normalized()
        self.channels[cid] = cfg
        self.channel_order.append(cid)
        return cfg

    def delete_channel(self, channel_id: int) -> None:
        """Remove a channel cleanly from both channels map and display order."""
        self.channels.pop(channel_id, None)
        self.channel_order = [cid for cid in self.channel_order if cid != channel_id]

    def move_channel(self, channel_id: int, delta: int) -> bool:
        """Shift a channel up (delta < 0) or down (delta > 0) in channel_order."""
        self.ensure_normalized()
        if channel_id not in self.channel_order:
            return False
        idx = self.channel_order.index(channel_id)
        new_idx = idx + (-1 if delta < 0 else 1)
        if not (0 <= new_idx < len(self.channel_order)):
            return False
        self.channel_order[idx], self.channel_order[new_idx] = (
            self.channel_order[new_idx],
            self.channel_order[idx],
        )
        return True

    def to_dict(self) -> dict:
        """Serialize profile to a JSON-friendly dict."""
        self.ensure_normalized()
        return {
            "name": self.name,
            "description": self.description,
            "channel_order": list(self.channel_order),
            "channels": {
                str(cid): {
                    "channel_id": cfg.channel_id,
                    "name": cfg.name,
                    "short_desc": cfg.short_desc,
                    "kind": cfg.kind,
                    "source_kind": cfg.source_kind,
                    "hardware_channel": cfg.hardware_channel,
                    "accent_color": cfg.accent_color,
                    "enabled": cfg.enabled,
                    "bindings": [asdict(b) for b in cfg.bindings],
                    "mix_rule": asdict(cfg.mix_rule) if cfg.mix_rule is not None else None,
                }
                for cid, cfg in sorted(self.channels.items())
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        """Load a Profile from parsed JSON (including legacy v7.0/v7.1 profiles)."""
        raw_channels = data.get("channels", {})
        channels: dict[int, ChannelConfig] = {}
        for k, v in raw_channels.items():
            try:
                cid = int(k)
            except Exception:
                continue
            if isinstance(v, dict):
                channels[cid] = ChannelConfig.from_dict(v, cid)
        raw_order = [int(x) for x in data.get("channel_order", []) if isinstance(x, (int, str))]
        return cls(
            name=str(data.get("name") or "Default"),
            description=str(data.get("description") or ""),
            channels=channels,
            channel_order=raw_order,
        ).ensure_normalized()


def _make_hw_channel(hw_id: int, bindings: list[RangeBinding]) -> ChannelConfig:
    spec = HARDWARE_BY_ID[hw_id]
    return ChannelConfig(
        channel_id=hw_id,
        enabled=True,
        bindings=bindings,
        name=spec.name,
        short_desc=spec.short_desc,
        kind=spec.kind,
        source_kind="hardware",
        hardware_channel=hw_id,
    ).normalized()


def _default_sw12_mixup(bindings: list[RangeBinding]) -> ChannelConfig:
    return ChannelConfig(
        channel_id=7,
        enabled=True,
        bindings=bindings,
        name="Dual SW1+SW2 (Mix)",
        kind="mixup",
        source_kind="mixup",
        accent_color="#2DD4BF",
        mix_rule=MixRule(
            logic="AND",
            conditions=[
                MixCondition(source_hw=5, trigger="range", min_val=1800, max_val=2000),
                MixCondition(source_hw=6, trigger="range", min_val=1800, max_val=2000),
            ],
            conflict_mode="exclusive",
            observation_ms=55,
        ),
    ).normalized()


def build_default_profile(name: str = "Default") -> Profile:
    """Create starter profile with 6 hardware channels + CH-7 Dual SW1+SW2 Mix-Up (Exclusive)."""
    channels = {
        1: _make_hw_channel(1, [
            RangeBinding("W", 1580, 2000, "hold", color="#38BDF8"),
            RangeBinding("S", 1000, 1420, "hold", color="#3B82F6"),
        ]),
        2: _make_hw_channel(2, [
            RangeBinding("D", 1580, 2000, "hold", color="#38BDF8"),
            RangeBinding("A", 1000, 1420, "hold", color="#3B82F6"),
        ]),
        3: _make_hw_channel(3, [
            RangeBinding("Mouse Move Up", 1560, 2000, "hold", mouse_speed=14, mouse_proportional=True, color="#22D3EE"),
            RangeBinding("Mouse Move Down", 1000, 1440, "hold", mouse_speed=14, mouse_proportional=True, color="#6366F1"),
        ]),
        4: _make_hw_channel(4, [
            RangeBinding("Mouse Move Right", 1560, 2000, "hold", mouse_speed=14, mouse_proportional=True, color="#22D3EE"),
            RangeBinding("Mouse Move Left", 1000, 1440, "hold", mouse_speed=14, mouse_proportional=True, color="#6366F1"),
        ]),
        5: _make_hw_channel(5, [RangeBinding("Mouse Left Click", 1800, 2000, "hold", color="#0EA5E9")]),
        6: _make_hw_channel(6, [RangeBinding("Mouse Right Click", 1800, 2000, "hold", color="#818CF8")]),
        7: _default_sw12_mixup([RangeBinding("Space", 1800, 2000, "tap", tap_delay_ms=1000, tap_count=0, color="#2DD4BF")]),
    }
    return Profile(
        name=name,
        description="Starter 6-HW + Dual SW Mix-Up profile (Left Stick WASD, Right Stick Curve Mouse)",
        channels=channels,
        channel_order=[1, 2, 3, 4, 5, 6, 7],
    ).ensure_normalized()


def build_racing_preset(name: str = "Racing (Arrows)") -> Profile:
    """Create starter racing preset (Throttle Up/Down, Steer Left/Right, Nitro, Handbrake, Mix-Up)."""
    channels = {
        1: _make_hw_channel(1, [
            RangeBinding("Up", 1575, 2000, "hold", color="#38BDF8"),
            RangeBinding("Down", 1000, 1425, "hold", color="#6366F1"),
        ]),
        2: _make_hw_channel(2, []),
        3: _make_hw_channel(3, [
            RangeBinding("Q", 1680, 2000, "hold", color="#22D3EE"),
            RangeBinding("X", 1000, 1320, "hold", color="#818CF8"),
        ]),
        4: _make_hw_channel(4, [
            RangeBinding("Right", 1575, 2000, "hold", color="#38BDF8"),
            RangeBinding("Left", 1000, 1425, "hold", color="#3B82F6"),
        ]),
        5: _make_hw_channel(5, [RangeBinding("Shift", 1800, 2000, "hold", color="#0EA5E9")]),
        6: _make_hw_channel(6, [RangeBinding("Space", 1800, 2000, "hold", color="#2DD4BF")]),
        7: _default_sw12_mixup([RangeBinding("Enter", 1800, 2000, "tap", tap_delay_ms=1000, tap_count=0, color="#60A5FA")]),
    }
    return Profile(
        name=name,
        description="Racing preset: Left Y Accelerate/Brake, Right X Steer, SW1 Nitro, SW2 Handbrake",
        channels=channels,
        channel_order=[1, 2, 3, 4, 5, 6, 7],
    ).ensure_normalized()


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
        for spec in HARDWARE_SPECS[:4]:
            if spec.channel_id not in self.calibrations:
                self.calibrations[spec.channel_id] = ChannelCalibration()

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
    return (base_dir or app_base_dir()) / "settings.json"


def profiles_dir(base_dir: Path | None = None) -> Path:
    return (base_dir or app_base_dir()) / "profiles"


def sanitize_profile_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    return cleaned or "Profile"


def profile_file_path(name: str, base_dir: Path | None = None) -> Path:
    return profiles_dir(base_dir) / f"{sanitize_profile_filename(name)}.json"


def save_profile_file(profile: Profile, base_dir: Path | None = None) -> Path:
    pdir = profiles_dir(base_dir)
    pdir.mkdir(parents=True, exist_ok=True)
    target = profile_file_path(profile.name, base_dir)
    target.write_text(
        json.dumps(profile.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def delete_profile_file(name: str, base_dir: Path | None = None) -> None:
    target = profile_file_path(name, base_dir)
    if target.exists():
        target.unlink()


def load_settings(base_dir: Path | None = None) -> AppSettings:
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
    root = base_dir or app_base_dir()
    target = default_settings_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(settings.settings_only_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def save_settings(settings: AppSettings, base_dir: Path | None = None) -> Path:
    root = base_dir or app_base_dir()
    save_profile_file(settings.get_active_profile(), root)
    return save_global_settings(settings, root)
