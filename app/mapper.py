"""Channel mapping engine, PCHIP curves, Mix-Up logic, N-tap gestures, and Observation Hold-Off."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from app.input_win32 import (
    MOUSE_BUTTON_FLAGS,
    MOUSE_MOVE_DIRS,
    MOUSE_SCROLL_DIRS,
    is_mouse_move_action,
    is_mouse_scroll_action,
    normalize_key_spec,
    send_mouse_move,
    send_mouse_scroll,
    send_tokens,
    split_combo,
)
from app.models import (
    AppSettings,
    ChannelConfig,
    MixCondition,
    Profile,
    RC_CENTER,
    RC_MAX,
    RC_MIN,
    RangeBinding,
    normalize_curve_points,
)

_MODIFIER_TOKENS = {"Shift", "LShift", "RShift", "Ctrl", "LCtrl", "RCtrl", "Alt", "LAlt", "RAlt"}
_REPEAT_INITIAL_DELAY_S = 0.42
_REPEAT_INTERVAL_S = 0.04
_MULTITAP_MIN_PULSE_S = 0.18
SCROLL_RATE_SCALE = 1.5

CURVE_PRESETS: dict[str, list[list[float]]] = {
    "Linear": [[0.0, 0.0], [0.25, 0.25], [0.5, 0.5], [0.75, 0.75], [1.0, 1.0]],
    "Precision (Soft)": [[0.0, 0.0], [0.25, 0.06], [0.5, 0.22], [0.75, 0.55], [1.0, 1.0]],
    "Aggressive": [[0.0, 0.0], [0.2, 0.42], [0.5, 0.76], [0.8, 0.94], [1.0, 1.0]],
    "S-Curve": [[0.0, 0.0], [0.25, 0.12], [0.5, 0.5], [0.75, 0.88], [1.0, 1.0]],
    "Step Boost": [[0.0, 0.0], [0.4, 0.12], [0.7, 0.22], [0.85, 0.72], [1.0, 1.0]],
}


def evaluate_curve(points: list[list[float]], t: float, smooth: bool = True) -> float:
    """
    Evaluate a user-defined response curve at normalized stick penetration t in [0..1].
    When smooth=True, uses Fritsch-Carlson Monotone Cubic Hermite (PCHIP).
    """
    pts = normalize_curve_points(points)
    t = max(0.0, min(1.0, float(t)))
    n = len(pts)

    if t <= pts[0][0]:
        return pts[0][1]
    if t >= pts[-1][0]:
        return pts[-1][1]

    k = 0
    for i in range(n - 1):
        if pts[i][0] <= t <= pts[i + 1][0]:
            k = i
            break

    x0, y0 = pts[k]
    x1, y1 = pts[k + 1]
    h = max(1e-6, x1 - x0)
    s = (t - x0) / h

    if not smooth or n == 2:
        return max(0.0, min(1.0, y0 + s * (y1 - y0)))

    hs = [max(1e-6, pts[i + 1][0] - pts[i][0]) for i in range(n - 1)]
    ds = [(pts[i + 1][1] - pts[i][1]) / hs[i] for i in range(n - 1)]

    ms = [0.0] * n
    for i in range(1, n - 1):
        if ds[i - 1] * ds[i] <= 0.0:
            ms[i] = 0.0
        else:
            w1 = 2.0 * hs[i] + hs[i - 1]
            w2 = hs[i] + 2.0 * hs[i - 1]
            ms[i] = (w1 + w2) / (w1 / ds[i - 1] + w2 / ds[i])

    def _edge_tangent(h_a: float, h_b: float, d_a: float, d_b: float) -> float:
        m = ((2.0 * h_a + h_b) * d_a - h_a * d_b) / (h_a + h_b)
        if m * d_a <= 0.0:
            return 0.0
        if abs(m) > abs(3.0 * d_a):
            return 3.0 * d_a
        return m

    ms[0] = _edge_tangent(hs[0], hs[1], ds[0], ds[1])
    ms[n - 1] = _edge_tangent(hs[n - 2], hs[n - 3], ds[n - 2], ds[n - 3])

    s2 = s * s
    s3 = s2 * s
    h00 = 2.0 * s3 - 3.0 * s2 + 1.0
    h10 = s3 - 2.0 * s2 + s
    h01 = -2.0 * s3 + 3.0 * s2
    h11 = s3 - s2

    val = h00 * y0 + h10 * h * ms[k] + h01 * y1 + h11 * h * ms[k + 1]
    return max(0.0, min(1.0, val))


def compute_stick_penetration(val: int, binding: RangeBinding) -> float:
    """Return normalized [0.0..1.0] stick travel depth inside binding [min_val..max_val]."""
    span = max(1, binding.max_val - binding.min_val)
    if binding.max_val <= RC_CENTER:
        frac = (binding.max_val - val) / float(span)
    elif binding.min_val >= RC_CENTER:
        frac = (val - binding.min_val) / float(span)
    else:
        frac = abs(val - RC_CENTER) / max(1.0, span * 0.5)
    return max(0.0, min(1.0, frac))


def compute_mouse_intensity(val: int, binding: RangeBinding) -> float:
    """Return [0.0..1.0] movement multiplier evaluated along the user's custom curve."""
    if not binding.mouse_proportional:
        return 1.0
    t = compute_stick_penetration(val, binding)
    return evaluate_curve(binding.mouse_curve, t, smooth=binding.mouse_curve_smooth)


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


@dataclass
class _PendingTap:
    binding_id: str
    tokens: list[str]
    release_at: float


@dataclass
class _TapSequenceState:
    taps_fired: int = 0
    next_fire_at: float = 0.0


@dataclass
class _ConditionGestureState:
    prev_in_range: bool = False
    tap_times: deque[float] = field(default_factory=deque)
    armed_hold: bool = False
    pulse_until: float = 0.0
    latched: bool = False


class MappingEngine:
    """Evaluates live RC values, Mix-Up programmable rules, observation delays, and injects keys."""

    def __init__(
        self,
        sender: Callable[[list[str], bool], None] = send_tokens,
        mouse_mover: Callable[[int, int], None] = send_mouse_move,
        clock: Callable[[], float] = time.monotonic,
        scroll_sender: Callable[[int], None] = send_mouse_scroll,
    ) -> None:
        self._sender = sender
        self._mouse_mover = mouse_mover
        self._scroll_sender = scroll_sender
        self._clock = clock
        self._token_owners: dict[str, set[str]] = {}
        self._tap_states: dict[str, _TapSequenceState] = {}
        self._pending_taps: list[_PendingTap] = []
        self._hold_repeat_next: dict[str, float] = {}
        self._cond_states: dict[tuple[int, str], _ConditionGestureState] = {}
        self._hw_obs_start: dict[int, float] = {}
        self._hw_release_guard_until: dict[int, float] = {}
        self._prev_suppressed_hw: set[int] = set()
        self._primed: bool = False
        self._mouse_frac_x: float = 0.0
        self._mouse_frac_y: float = 0.0
        self._scroll_accum: float = 0.0
        self._scroll_entered: set[str] = set()
        self._last_scroll_t: float | None = None
        self.active_binding_ids: set[str] = set()
        self.computed_channels: dict[int, int] = {}
        self.suppressed_hardware_ids: set[int] = set()

    def reset_tap_state(self, binding_id: str) -> None:
        """Reset tap sequence counters for a binding after user edits tap settings."""
        self._tap_states.pop(binding_id, None)

    def reset_mixup_state(self, channel_id: int | None = None) -> None:
        """Reset N-tap / latch gesture state for one or all Mix-Up channels."""
        if channel_id is None:
            self._cond_states.clear()
        else:
            for key in [k for k in self._cond_states if k[0] == channel_id]:
                del self._cond_states[key]

    def _acquire_tokens(self, owner_id: str, tokens: list[str]) -> bool:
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
        if self._token_owners:
            all_tokens = list(reversed(list(self._token_owners.keys())))
            self._token_owners.clear()
            self._sender(all_tokens, False)
        self._pending_taps.clear()
        self._tap_states.clear()
        self._hold_repeat_next.clear()
        self._cond_states.clear()
        self._hw_obs_start.clear()
        self._hw_release_guard_until.clear()
        self._prev_suppressed_hw.clear()
        self._primed = False
        self._mouse_frac_x = 0.0
        self._mouse_frac_y = 0.0
        self._scroll_accum = 0.0
        self._scroll_entered.clear()
        self._last_scroll_t = None
        self.active_binding_ids.clear()
        self.suppressed_hardware_ids.clear()

    def _eval_condition(
        self,
        channel_id: int,
        cond: MixCondition,
        raw_val: int,
        now: float,
    ) -> bool:
        in_range = cond.min_val <= raw_val <= cond.max_val
        if cond.trigger == "range":
            return in_range

        key = (channel_id, cond.id)
        st = self._cond_states.get(key)
        if st is None:
            st = _ConditionGestureState(prev_in_range=in_range)
            self._cond_states[key] = st
            return False

        gap_s = cond.tap_gap_ms / 1000.0
        rising = in_range and not st.prev_in_range
        if rising:
            if st.tap_times and (now - st.tap_times[-1]) > gap_s:
                st.tap_times.clear()
            st.tap_times.append(now)
            n_taps = len(st.tap_times)

            if cond.trigger == "multi_tap":
                if n_taps >= cond.start_taps:
                    st.armed_hold = True
                    st.pulse_until = now + _MULTITAP_MIN_PULSE_S
                    st.tap_times.clear()
            elif cond.trigger == "latch_tap":
                if not st.latched and n_taps >= cond.start_taps:
                    st.latched = True
                    st.tap_times.clear()
                elif st.latched and n_taps >= cond.stop_taps:
                    st.latched = False
                    st.tap_times.clear()

        if st.tap_times and (now - st.tap_times[-1]) > gap_s and not in_range:
            st.tap_times.clear()

        st.prev_in_range = in_range

        if cond.trigger == "latch_tap":
            return st.latched

        # multi_tap: stays True while held on final tap OR during minimum pulse window
        if st.armed_hold and in_range:
            return True
        if now < st.pulse_until:
            return True
        if not in_range:
            st.armed_hold = False
        return False

    def _compute_mixups_and_suppression(
        self,
        hw_vals: dict[int, int],
        profile: Profile,
        now: float,
    ) -> tuple[dict[int, int], set[int]]:
        """Evaluate Mix-Up rules, virtual values, parent suppression, and observation delays."""
        ordered = profile.ordered_channels()
        if not any(
            ch_cfg.source_kind == "mixup" and ch_cfg.mix_rule is not None and ch_cfg.enabled
            for ch_cfg in ordered
        ):
            # 0 ms pure fast-path when no Mix-Up rules are active: bypass all condition,
            # suppression, release-guard, and observation-window work.
            if self._cond_states:
                self._cond_states.clear()
            if self._hw_obs_start:
                self._hw_obs_start.clear()
            if self._hw_release_guard_until:
                self._hw_release_guard_until.clear()
            if self._prev_suppressed_hw:
                self._prev_suppressed_hw.clear()

            eval_channels = dict(hw_vals)
            for ch_cfg in ordered:
                if ch_cfg.source_kind == "mixup" and ch_cfg.mix_rule is not None:
                    eval_channels[ch_cfg.channel_id] = (
                        RC_CENTER if ch_cfg.mix_rule.analog_source_hw else RC_MIN
                    )
            return eval_channels, set()

        eval_channels: dict[int, int] = dict(hw_vals)
        valid_cond_keys: set[tuple[int, str]] = set()
        mix_info: list[tuple[ChannelConfig, bool, dict[int, bool]]] = []
        suppressed_hw_ids: set[int] = set()

        for ch_cfg in ordered:
            if ch_cfg.source_kind != "mixup" or ch_cfg.mix_rule is None:
                continue
            rule = ch_cfg.mix_rule
            if not ch_cfg.enabled:
                eval_channels[ch_cfg.channel_id] = RC_CENTER if rule.analog_source_hw else RC_MIN
                continue

            cond_results: list[bool] = []
            by_hw: dict[int, bool] = {}
            for cond in rule.conditions:
                valid_cond_keys.add((ch_cfg.channel_id, cond.id))
                raw_val = hw_vals.get(cond.source_hw, RC_CENTER if cond.source_hw <= 4 else RC_MIN)
                ok = self._eval_condition(ch_cfg.channel_id, cond, raw_val, now)
                cond_results.append(ok)
                by_hw[cond.source_hw] = by_hw.get(cond.source_hw, False) or ok

            mix_active = bool(cond_results) and (
                all(cond_results) if rule.logic == "AND" else any(cond_results)
            )
            if rule.analog_source_hw is not None:
                eval_channels[ch_cfg.channel_id] = (
                    hw_vals.get(rule.analog_source_hw, RC_CENTER) if mix_active else RC_CENTER
                )
            else:
                eval_channels[ch_cfg.channel_id] = RC_MAX if mix_active else RC_MIN

            mix_info.append((ch_cfg, mix_active, by_hw))
            if mix_active and rule.conflict_mode == "exclusive":
                suppressed_hw_ids.update(rule.effective_suppressed_hw_ids())

        # Remove stale condition trackers for deleted Mix-Up channels/rules
        for k in [key for key in self._cond_states if key not in valid_cond_keys]:
            del self._cond_states[k]

        if not any(
            cfg.mix_rule is not None and cfg.mix_rule.conflict_mode == "exclusive"
            for cfg, _, _ in mix_info
        ):
            if self._hw_obs_start:
                self._hw_obs_start.clear()
            if self._hw_release_guard_until:
                self._hw_release_guard_until.clear()
            if self._prev_suppressed_hw:
                self._prev_suppressed_hw.clear()
            return eval_channels, set()

        # Trailing release guard: prevent ghost parent clicks if two switches release slightly apart
        released_from_supp = self._prev_suppressed_hw - suppressed_hw_ids
        for hw_id in released_from_supp:
            guard_ms = max(
                (
                    cfg.mix_rule.observation_ms
                    for cfg, _, _ in mix_info
                    if cfg.mix_rule
                    and cfg.mix_rule.conflict_mode == "exclusive"
                    and hw_id in cfg.mix_rule.effective_suppressed_hw_ids()
                ),
                default=0,
            )
            if guard_ms > 0:
                self._hw_release_guard_until[hw_id] = now + (guard_ms / 1000.0)
        self._prev_suppressed_hw = set(suppressed_hw_ids)

        # Leading observation window: hold back standalone parent firing briefly while combo completes
        held_hw_ids: set[int] = set()
        for ch_cfg in profile.ordered_channels():
            if ch_cfg.source_kind != "hardware" or ch_cfg.hardware_channel is None or not ch_cfg.enabled:
                continue
            hw_id = ch_cfg.hardware_channel
            val = eval_channels.get(hw_id, RC_CENTER if hw_id <= 4 else RC_MIN)
            own_matched = any(b.contains(val) for b in ch_cfg.bindings)

            if not own_matched:
                self._hw_obs_start.pop(hw_id, None)
                self._hw_release_guard_until.pop(hw_id, None)
                continue

            if hw_id in suppressed_hw_ids:
                self._hw_obs_start.pop(hw_id, None)
                continue

            guard_until = self._hw_release_guard_until.get(hw_id, 0.0)
            if now < guard_until:
                held_hw_ids.add(hw_id)
                continue
            self._hw_release_guard_until.pop(hw_id, None)

            obs_ms = 0
            for mix_cfg, mix_active, by_hw in mix_info:
                rule = mix_cfg.mix_rule
                if mix_active or rule is None or rule.conflict_mode != "exclusive":
                    continue
                if hw_id in rule.effective_suppressed_hw_ids() and by_hw.get(hw_id, False):
                    obs_ms = max(obs_ms, rule.observation_ms)

            if obs_ms > 0:
                start_t = self._hw_obs_start.setdefault(hw_id, now)
                if (now - start_t) < (obs_ms / 1000.0):
                    held_hw_ids.add(hw_id)
            else:
                self._hw_obs_start.pop(hw_id, None)

        return eval_channels, suppressed_hw_ids | held_hw_ids

    def process_frame(
        self,
        channels: dict[int, int],
        settings: AppSettings,
        output_enabled: bool,
        connected: bool,
    ) -> set[str]:
        now = self._clock()
        profile = settings.get_active_profile()

        if not output_enabled or (not connected and settings.release_on_disconnect):
            self.release_all()
            if connected:
                eval_channels, blocked_hw = self._compute_mixups_and_suppression(channels, profile, now)
                self.computed_channels = eval_channels
                self.suppressed_hardware_ids = blocked_hw
                self.active_binding_ids = _matching_binding_ids(eval_channels, profile, blocked_hw)
            else:
                self.computed_channels = dict(channels)
                self.suppressed_hardware_ids = set()
            return self.active_binding_ids

        if not connected:
            self.active_binding_ids.clear()
            self.computed_channels = dict(channels)
            self.suppressed_hardware_ids = set()
            return self.active_binding_ids

        still_pending: list[_PendingTap] = []
        pending_ids: set[str] = set()
        for tap in self._pending_taps:
            if now >= tap.release_at:
                self._release_tokens(f"tap:{tap.binding_id}", tap.tokens)
            else:
                still_pending.append(tap)
                pending_ids.add(tap.binding_id)
        self._pending_taps = still_pending

        eval_channels, blocked_hw = self._compute_mixups_and_suppression(channels, profile, now)
        self.computed_channels = eval_channels
        self.suppressed_hardware_ids = blocked_hw

        desired_hold: dict[str, list[str]] = {}
        current_tap_inside: set[str] = set()
        current_scroll_inside: set[str] = set()
        triggered_ids: set[str] = set()
        mouse_dx = 0.0
        mouse_dy = 0.0
        scroll_rate = 0.0
        immediate_scroll = 0
        scroll_dt = 0.01 if self._last_scroll_t is None else max(0.0, min(0.1, now - self._last_scroll_t))
        self._last_scroll_t = now

        for ch_cfg in profile.ordered_channels():
            if not ch_cfg.enabled:
                continue
            if ch_cfg.source_kind == "hardware" and ch_cfg.hardware_channel in blocked_hw:
                continue

            if ch_cfg.source_kind == "hardware" and ch_cfg.hardware_channel is not None:
                val = eval_channels.get(ch_cfg.hardware_channel)
            else:
                val = eval_channels.get(ch_cfg.channel_id)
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

                if is_mouse_scroll_action(binding.key):
                    canon = normalize_key_spec(binding.key)
                    sign = 1.0 if MOUSE_SCROLL_DIRS[canon] > 0 else -1.0
                    intensity = compute_mouse_intensity(val, binding)
                    scroll_rate += sign * (binding.mouse_speed * intensity * SCROLL_RATE_SCALE)
                    current_scroll_inside.add(binding.id)
                    if binding.id not in self._scroll_entered:
                        self._scroll_entered.add(binding.id)
                        if self._primed and (intensity >= 0.05 or not binding.mouse_proportional):
                            if (sign > 0 and self._scroll_accum < 0.0) or (sign < 0 and self._scroll_accum > 0.0):
                                self._scroll_accum = 0.0
                            immediate_scroll += int(sign)
                    continue

                tokens = split_combo(binding.key)
                if not tokens:
                    continue
                if binding.mode == "hold":
                    desired_hold[f"hold:{binding.id}"] = tokens
                else:
                    current_tap_inside.add(binding.id)
                    delay_s = max(0.015, binding.tap_delay_ms / 1000.0)
                    if not self._primed:
                        self._tap_states[binding.id] = _TapSequenceState(
                            taps_fired=(binding.tap_count if binding.tap_count > 0 else 0),
                            next_fire_at=now + delay_s,
                        )
                    else:
                        st = self._tap_states.get(binding.id)
                        if st is None:
                            st = _TapSequenceState(taps_fired=0, next_fire_at=now)
                            self._tap_states[binding.id] = st
                        limit_ok = (binding.tap_count == 0) or (st.taps_fired < binding.tap_count)
                        if limit_ok and now >= st.next_fire_at and binding.id not in pending_ids:
                            pulse_s = min(max(0.006, binding.tap_ms / 1000.0), delay_s * 0.45)
                            owner_id = f"tap:{binding.id}"
                            self._acquire_tokens(owner_id, tokens)
                            self._pending_taps.append(
                                _PendingTap(
                                    binding_id=binding.id,
                                    tokens=tokens,
                                    release_at=now + pulse_s,
                                )
                            )
                            st.taps_fired += 1
                            st.next_fire_at = now + delay_s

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

        self._scroll_entered.intersection_update(current_scroll_inside)
        if immediate_scroll != 0:
            self._scroll_sender(immediate_scroll)
        elif current_scroll_inside and scroll_rate != 0.0:
            if (scroll_rate > 0 and self._scroll_accum < 0.0) or (scroll_rate < 0 and self._scroll_accum > 0.0):
                self._scroll_accum = 0.0
            self._scroll_accum += scroll_rate * scroll_dt
            whole_scroll = int(self._scroll_accum)
            if whole_scroll != 0:
                self._scroll_accum -= whole_scroll
                self._scroll_sender(whole_scroll)
        else:
            self._scroll_accum = 0.0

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

        for gone_id in [bid for bid in self._tap_states if bid not in current_tap_inside]:
            del self._tap_states[gone_id]
        self._primed = True
        self.active_binding_ids = triggered_ids
        return triggered_ids


def _matching_binding_ids(
    channels: dict[int, int],
    profile: Profile,
    blocked_hw: set[int] | None = None,
) -> set[str]:
    matched: set[str] = set()
    blocked = blocked_hw or set()
    for ch_cfg in profile.ordered_channels():
        if not ch_cfg.enabled:
            continue
        if ch_cfg.source_kind == "hardware" and ch_cfg.hardware_channel in blocked:
            continue
        val = (
            channels.get(ch_cfg.hardware_channel)
            if ch_cfg.source_kind == "hardware" and ch_cfg.hardware_channel is not None
            else channels.get(ch_cfg.channel_id)
        )
        if val is None:
            continue
        for binding in ch_cfg.bindings:
            if binding.contains(val):
                matched.add(binding.id)
    return matched
