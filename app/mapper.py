"""Channel-to-keyboard/mouse mapping engine and interval lane packing utilities."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from app.input_win32 import (
    MOUSE_BUTTON_FLAGS,
    MOUSE_MOVE_DIRS,
    MOUSE_SCROLL_DIRS,
    is_mouse_move_action,
    normalize_key_spec,
    send_mouse_move,
    send_tokens,
    split_combo,
)
from app.models import AppSettings, Profile, RC_CENTER, RangeBinding

_MODIFIER_TOKENS = {"Shift", "LShift", "RShift", "Ctrl", "LCtrl", "RCtrl", "Alt", "LAlt", "RAlt"}
_REPEAT_INITIAL_DELAY_S = 0.42
_REPEAT_INTERVAL_S = 0.04


def pack_binding_lanes(
    bindings: list[RangeBinding],
    min_gap: int = 8,
) -> tuple[list[tuple[int, RangeBinding]], int]:
    """Pack range bindings into minimum non-overlapping horizontal lanes."""
    if not bindings:
        return [], 1

    indexed = sorted(
        enumerate(bindings),
        key=lambda item: (item[1].min_val, -(item[1].max_val - item[1].min_val), item[0]),
    )

    lane_intervals: list[list[tuple[int, int]]] = []
    placed: list[tuple[int, int, RangeBinding]] = []

    for orig_idx, binding in indexed:
        lo, hi = binding.min_val, binding.max_val
        chosen_lane = -1
        for lane_idx, intervals in enumerate(lane_intervals):
            if all(hi + min_gap <= ex_lo or lo - min_gap >= ex_hi for ex_lo, ex_hi in intervals):
                chosen_lane = lane_idx
                intervals.append((lo, hi))
                break
        if chosen_lane == -1:
            chosen_lane = len(lane_intervals)
            lane_intervals.append([(lo, hi)])
        placed.append((orig_idx, chosen_lane, binding))

    placed.sort(key=lambda item: item[0])
    return [(lane, binding) for _, lane, binding in placed], max(1, len(lane_intervals))


def compute_mouse_intensity(val: int, binding: RangeBinding) -> float:
    """Return [0.05..1.0] movement multiplier with optional exponential taper curve."""
    if not binding.mouse_proportional:
        return 1.0
    span = max(1, binding.max_val - binding.min_val)
    if binding.max_val <= RC_CENTER:
        frac = (binding.max_val - val) / float(span)
    elif binding.min_val >= RC_CENTER:
        frac = (val - binding.min_val) / float(span)
    else:
        frac = abs(val - RC_CENTER) / max(1.0, span * 0.5)
    frac = max(0.0, min(1.0, frac))
    tapered = frac ** max(1.0, float(binding.mouse_expo))
    return max(0.05, min(1.0, tapered))


@dataclass
class _PendingTap:
    binding_id: str
    tokens: list[str]
    release_at: float


class MappingEngine:
    """Evaluates live 1000..2000 RC values and injects keyboard and mouse actions."""

    def __init__(
        self,
        sender: Callable[[list[str], bool], None] = send_tokens,
        mouse_mover: Callable[[int, int], None] = send_mouse_move,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sender = sender
        self._mouse_mover = mouse_mover
        self._clock = clock
        self._token_owners: dict[str, set[str]] = {}
        self._tap_inside: set[str] = set()
        self._pending_taps: list[_PendingTap] = []
        self._hold_repeat_next: dict[str, float] = {}
        self._primed: bool = False
        self._mouse_frac_x: float = 0.0
        self._mouse_frac_y: float = 0.0
        self.active_binding_ids: set[str] = set()

    def _acquire_tokens(self, owner_id: str, tokens: list[str]) -> bool:
        """Acquire tokens for owner_id; return True if any token transitioned 0->1."""
        to_press: list[str] = []
        for tok in tokens:
            owners = self._token_owners.setdefault(tok, set())
            if owner_id not in owners:
                was_empty = len(owners) == 0
                owners.add(owner_id)
                if was_empty:
                    to_press.append(tok)
        if to_press:
            self._sender(to_press, True)
            return True
        return False

    def _release_tokens(self, owner_id: str, tokens: list[str]) -> None:
        to_release: list[str] = []
        for tok in reversed(tokens):
            owners = self._token_owners.get(tok)
            if owners and owner_id in owners:
                owners.remove(owner_id)
                if not owners:
                    del self._token_owners[tok]
                    to_release.append(tok)
        if to_release:
            self._sender(to_release, False)

    def release_all(self) -> None:
        """Immediately release every held key/mouse click and reset accumulators."""
        if self._token_owners:
            all_tokens = list(reversed(list(self._token_owners.keys())))
            self._token_owners.clear()
            self._sender(all_tokens, False)
        self._pending_taps.clear()
        self._tap_inside.clear()
        self._hold_repeat_next.clear()
        self._primed = False
        self._mouse_frac_x = 0.0
        self._mouse_frac_y = 0.0
        self.active_binding_ids.clear()

    def process_frame(
        self,
        channels: dict[int, int],
        settings: AppSettings,
        output_enabled: bool,
        connected: bool,
    ) -> set[str]:
        """Process one telemetry tick and return currently triggered binding IDs."""
        now = self._clock()
        profile = settings.get_active_profile()

        if not output_enabled or (not connected and settings.release_on_disconnect):
            self.release_all()
            if connected:
                self.active_binding_ids = _matching_binding_ids(channels, profile)
            return self.active_binding_ids

        if not connected:
            self.active_binding_ids.clear()
            return self.active_binding_ids

        still_pending: list[_PendingTap] = []
        for tap in self._pending_taps:
            if now >= tap.release_at:
                self._release_tokens(f"tap:{tap.binding_id}", tap.tokens)
            else:
                still_pending.append(tap)
        self._pending_taps = still_pending

        desired_hold: dict[str, list[str]] = {}
        current_tap_inside: set[str] = set()
        triggered_ids: set[str] = set()
        mouse_dx = 0.0
        mouse_dy = 0.0

        for cid, ch_cfg in profile.channels.items():
            if not ch_cfg.enabled:
                continue
            val = channels.get(cid)
            if val is None:
                continue
            for binding in ch_cfg.bindings:
                if not binding.contains(val):
                    continue
                triggered_ids.add(binding.id)

                if is_mouse_move_action(binding.key):
                    canon = normalize_key_spec(binding.key)
                    ux, uy = MOUSE_MOVE_DIRS[canon]
                    speed = binding.mouse_speed * compute_mouse_intensity(val, binding)
                    mouse_dx += ux * speed
                    mouse_dy += uy * speed
                    continue

                tokens = split_combo(binding.key)
                if not tokens:
                    continue
                if binding.mode == "hold":
                    desired_hold[f"hold:{binding.id}"] = tokens
                else:
                    current_tap_inside.add(binding.id)
                    if self._primed and binding.id not in self._tap_inside:
                        owner_id = f"tap:{binding.id}"
                        self._acquire_tokens(owner_id, tokens)
                        self._pending_taps.append(
                            _PendingTap(
                                binding_id=binding.id,
                                tokens=tokens,
                                release_at=now + (binding.tap_ms / 1000.0),
                            )
                        )

        if mouse_dx != 0.0 or mouse_dy != 0.0:
            self._mouse_frac_x += mouse_dx
            self._mouse_frac_y += mouse_dy
            ix = int(self._mouse_frac_x)
            iy = int(self._mouse_frac_y)
            self._mouse_frac_x -= ix
            self._mouse_frac_y -= iy
            if ix != 0 or iy != 0:
                self._mouse_mover(ix, iy)
        else:
            self._mouse_frac_x = 0.0
            self._mouse_frac_y = 0.0

        active_hold_owners: dict[str, list[str]] = {}
        for tok, owners in self._token_owners.items():
            for owner in owners:
                if owner.startswith("hold:"):
                    active_hold_owners.setdefault(owner, []).append(tok)

        for old_owner, old_tokens in active_hold_owners.items():
            desired_toks = desired_hold.get(old_owner)
            if desired_toks is None:
                self._release_tokens(old_owner, old_tokens)
                self._hold_repeat_next.pop(old_owner, None)
            else:
                removed = [t for t in old_tokens if t not in desired_toks]
                if removed:
                    self._release_tokens(old_owner, removed)

        for new_owner, new_tokens in desired_hold.items():
            newly_pressed = self._acquire_tokens(new_owner, new_tokens)
            if not settings.repeat_held_keys:
                self._hold_repeat_next.pop(new_owner, None)
                continue
            repeatable = [
                t
                for t in new_tokens
                if t not in MOUSE_BUTTON_FLAGS and t not in MOUSE_SCROLL_DIRS and t not in _MODIFIER_TOKENS
            ]
            if not repeatable:
                continue
            if newly_pressed or new_owner not in self._hold_repeat_next:
                self._hold_repeat_next[new_owner] = now + _REPEAT_INITIAL_DELAY_S
            elif now >= self._hold_repeat_next[new_owner]:
                self._sender([repeatable[-1]], True)
                self._hold_repeat_next[new_owner] = now + _REPEAT_INTERVAL_S

        self._tap_inside = current_tap_inside
        self._primed = True
        self.active_binding_ids = triggered_ids
        return triggered_ids


def _matching_binding_ids(channels: dict[int, int], profile: Profile) -> set[str]:
    """Return binding IDs whose channel value falls inside their range."""
    matched: set[str] = set()
    for cid, ch_cfg in profile.channels.items():
        if not ch_cfg.enabled:
            continue
        val = channels.get(cid)
        if val is None:
            continue
        for binding in ch_cfg.bindings:
            if binding.contains(val):
                matched.add(binding.id)
    return matched
