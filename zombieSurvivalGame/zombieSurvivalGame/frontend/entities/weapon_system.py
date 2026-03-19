"""
weapon_system.py — Bolt-action weapon state machine and hitscan logic.

WeaponSystem manages:
  • State machine  READY → FIRING → CYCLING → READY
  • Hitscan ray-segment intersection for wall occlusion (tracer endpoint)
  • Hitscan ray-circle intersection for zombie hit detection
  • Ammo tracking (internal magazine + AMMO item consumption from inventory)
  • Muzzle-flash state queried by item_behavior.py each frame
  • Stability / heat mechanic: continuous fire degrades aim stability,
    adding spread penalty; recovers automatically when trigger is released.

Combat mechanic (hardcore):
  Only vital-spot hits (crits) deal damage.  Each weapon has a crit_chance
  probability and crit_damage value.  Body shots deal zero damage — the
  bullet visually stops at the zombie but causes no harm.

Usage (main.py):
    weapon_system = WeaponSystem()
    # on MOUSEBUTTONDOWN:
    result = weapon_system.try_fire(player, zombies, world, gun_effects)
    # result = {"hit_pos", "shot_result": 'crit'|'miss'|None,
    #           "hit_world_pos": (x,y)|None}
    # every frame:
    weapon_system.update(dt)
    # query stability for HUD (0.0 = stable, 1.0 = max heat):
    heat = weapon_system.get_stability(held.item_type)
    # in apply_held_item / item_behavior:
    if weapon_system.is_muzzle_flashing:
        lighting_system.register(muzzle_flash_source)
"""

from __future__ import annotations

import math
import random
from enum import Enum, auto
from typing import TYPE_CHECKING

from shared.item import ItemType
from shared.weapon import get_weapon_stats, get_weapon_pattern, is_weapon

if TYPE_CHECKING:
    from frontend.entities.zombie import Zombie
    from frontend.render.gun_effects import GunEffects


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------

class _State(Enum):
    READY     = auto()
    FIRING    = auto()   # muzzle flash window
    CYCLING   = auto()   # bolt cycling delay
    RELOADING = auto()   # reload animation / wait


# ---------------------------------------------------------------------------
# Hitscan helpers
# ---------------------------------------------------------------------------

_EPS = 1e-9


def _ray_segment_t(
    ox: float, oy: float, dx: float, dy: float,
    ax: float, ay: float, bx: float, by: float,
) -> float | None:
    """
    Ray–segment intersection along the positive direction (dx, dy).
    Returns the ray parameter t ≥ 0 where the hit occurs, or None.
    """
    bax = bx - ax
    bay = by - ay
    denom = dx * bay - dy * bax
    if abs(denom) < _EPS:
        return None   # parallel

    difx = ax - ox
    dify = ay - oy
    t = (difx * bay - dify * bax) / denom
    u = (difx * dy  - dify * dx)  / denom

    if t < 0.5 or u < -_EPS or u > 1.0 + _EPS:
        return None
    return t


def _ray_circle_t(
    ox: float, oy: float, dx: float, dy: float,
    cx: float, cy: float, r: float,
) -> float | None:
    """
    Ray–circle intersection.  Returns the smallest positive t where the ray
    (ox+t*dx, oy+t*dy) first touches the circle of radius r centred at (cx, cy),
    or None if the ray misses or the circle is behind the origin.
    """
    ocx = ox - cx
    ocy = oy - cy
    # Quadratic coefficients (|d|=1 so A=1)
    b = 2.0 * (dx * ocx + dy * ocy)
    c = ocx * ocx + ocy * ocy - r * r
    disc = b * b - 4.0 * c
    if disc < 0:
        return None
    sq = disc ** 0.5
    t = (-b - sq) * 0.5
    if t > _EPS:
        return t
    t2 = (-b + sq) * 0.5
    if t2 > _EPS:
        return t2
    return None


# ---------------------------------------------------------------------------
# WeaponSystem
# ---------------------------------------------------------------------------

class WeaponSystem:
    """
    One instance lives in main.py and drives all firearm state.
    """

    def __init__(self):
        self._state: _State = _State.READY
        self._state_timer: float = 0.0

        # Per-weapon magazine state  (item_type → rounds_remaining)
        self._magazines: dict[ItemType, int] = {}

        # Per-weapon shot index for spray pattern (item_type → shot_count_in_burst)
        # Increments each fired shot; resets to 0 when a magazine is reloaded.
        self._shot_indices: dict[ItemType, int] = {}

        # Muzzle-flash countdown (separate from state so it can overlap)
        self._flash_timer: float = 0.0
        self._flash_max:   float = 1.0   # duration of the current flash burst

        # Debug flag — skips all ammo checks when True
        self.infinite_ammo: bool = False

        # ---- Stability / heat mechanic ----
        # Per-weapon heat value in [0.0, 1.0].  0 = cool/stable, 1 = max heat.
        self._heat: dict[ItemType, float] = {}
        # Time since the last shot was fired per weapon (drives decay delay).
        self._idle_timer: dict[ItemType, float] = {}

        # ---- Reload context (valid during RELOADING state) ----
        self._reload_item_type: ItemType | None = None
        self._reload_stats:     dict | None     = None
        self._reload_inventory                  = None   # live inventory ref

        # Set to the item_type each time a new reload sound should play;
        # main.py polls this, plays the sound, then sets it back to None.
        self.reload_sound_event: ItemType | None = None

    # ------------------------------------------------------------------
    # Public queries (used by item_behavior.py each frame)
    # ------------------------------------------------------------------

    @property
    def is_muzzle_flashing(self) -> bool:
        return self._flash_timer > 0.0

    @property
    def flash_intensity(self) -> float:
        """
        Normalised flash brightness in [0, 1] with exponential decay.

        Returns 1.0 the frame the gun fires, then falls off as:
            t_norm = timer / max_dur   (1 → 0 over the flash window)
            intensity = t_norm ** 0.4  (power < 1 → fast start, slow tail)
        This keeps the first frame very bright and makes the fade visually
        smooth rather than a hard cut.
        """
        if self._flash_timer <= 0.0 or self._flash_max <= 0.0:
            return 0.0
        t_norm = self._flash_timer / self._flash_max   # 1 → 0
        return t_norm ** 0.4  # concave decay: bright then smooth fade

    @property
    def is_ready(self) -> bool:
        return self._state is _State.READY

    @property
    def is_reloading(self) -> bool:
        return self._state is _State.RELOADING

    def get_rounds(self, item_type: ItemType, stats: dict) -> int:
        """Current rounds in the magazine for *item_type*."""
        return self._magazines.get(item_type, stats["mag_size"])

    def is_full_auto(self, player) -> bool:
        """Return True if the held weapon is full-auto (hold-to-fire)."""
        held = player.inventory.held_item
        if held is None:
            return False
        stats = get_weapon_stats(held.item_type)
        return bool(stats and stats.get("full_auto", False))

    # ------------------------------------------------------------------
    # Stability / heat queries
    # ------------------------------------------------------------------

    def get_stability(self, item_type: ItemType) -> float:
        """
        Return current heat for *item_type* in [0, 1].
        0.0 = perfectly stable (brand new or fully recovered).
        1.0 = maximum heat / worst possible spread penalty.
        """
        return self._heat.get(item_type, 0.0)

    # ------------------------------------------------------------------
    # Per-frame update
    # ------------------------------------------------------------------

    def update(self, dt: float) -> None:
        self._flash_timer = max(0.0, self._flash_timer - dt)

        if self._state is not _State.READY:
            self._state_timer -= dt
            if self._state_timer <= 0.0:
                if self._state is _State.FIRING:
                    self._state       = _State.CYCLING
                    stats = self._current_stats
                    self._state_timer = stats["cycle_delay"] if stats else 0.9
                elif self._state is _State.CYCLING:
                    self._state = _State.READY
                elif self._state is _State.RELOADING:
                    self._finish_reload_cycle()

        # ---- Stability decay: tick idle timer for every tracked weapon ----
        for key in list(self._idle_timer):
            self._idle_timer[key] = self._idle_timer.get(key, 0.0) + dt

        for key in list(self._heat):
            if self._heat[key] <= 0.0:
                continue
            # Look up decay params from weapon stats
            from shared.weapon import get_weapon_stats
            stats = get_weapon_stats(key)
            if stats is None:
                continue
            decay_delay = stats.get("stability_decay_delay", 0.0)
            decay_rate  = stats.get("stability_decay", 0.0)
            idle        = self._idle_timer.get(key, 9999.0)
            if idle >= decay_delay and decay_rate > 0.0:
                self._heat[key] = max(0.0, self._heat[key] - decay_rate * dt)

    # ------------------------------------------------------------------
    # Fire trigger (called on MOUSEBUTTONDOWN)
    # ------------------------------------------------------------------

    def try_fire(
        self,
        player,
        zombies,
        world,
        gun_effects: GunEffects,
        is_scoped:  bool = False,
    ) -> dict | None:
        """
        Attempt to fire the weapon currently held by *player*.

        Returns {"hit_pos": (x, y)} on a successful shot, or None.
        """
        held = player.inventory.held_item
        if held is None or not is_weapon(held.item_type):
            return None

        stats = get_weapon_stats(held.item_type)
        if stats is None:
            return None

        if self._state is not _State.READY:
            return None  # still cycling / firing

        # ------- Ammo check -------
        if not self.infinite_ammo:
            mag_key     = held.item_type
            rounds_left = self._magazines.get(mag_key, stats["mag_size"])

            if rounds_left <= 0:
                return None   # empty — player must press R to reload

            # Consume one round
            self._magazines[mag_key] = rounds_left - 1

        # ------- Muzzle position (barrel tip, not sprite centre) -------
        hx, hy   = player.right_hand_pos
        aim_angle = player.angle

        # ------- Spread: fixed pattern + random jitter -------
        mag_key     = held.item_type
        shot_idx    = self._shot_indices.get(mag_key, 0)
        pattern     = get_weapon_pattern(held.item_type)
        pat_offset  = pattern[shot_idx % len(pattern)] if pattern else 0.0
        rand_spread = stats.get("random_spread", 0.0)
        rng_offset  = random.uniform(-rand_spread * 0.5, rand_spread * 0.5)

        # ------- Scope accuracy bonus -------
        if is_scoped:
            scope_mult = stats.get("scope_spread_multiplier", 1.0)
            pat_offset *= scope_mult
            rng_offset *= scope_mult

        # ------- Attachment spread bonuses (stock etc.) -------
        from shared.mod_config import get_spread_multiplier_for_attachments
        attach_mult = get_spread_multiplier_for_attachments(held.attachments)
        if attach_mult != 1.0:
            pat_offset *= attach_mult
            rng_offset *= attach_mult

        # ------- Stability / heat spread penalty -------
        current_heat    = self._heat.get(mag_key, 0.0)
        max_heat_spread = stats.get("stability_max_spread", 0.0)
        # Apply heat penalty as additional random jitter (bidirectional)
        heat_jitter = random.uniform(-1.0, 1.0) * current_heat * max_heat_spread

        # AK scoped full-auto penalty: spread ×4 when zoomed in and spraying
        if is_scoped and self.is_full_auto(player):
            heat_jitter *= 4.0

        spread_angle = pat_offset + rng_offset + heat_jitter
        # Effective fire angle (may differ from aim_angle by spread)
        angle = aim_angle + spread_angle
        self._shot_indices[mag_key] = shot_idx + 1  # advance pattern

        # ------- Update stability heat for this shot -------
        buildup = stats.get("stability_buildup", 0.0)
        if buildup > 0.0:
            self._heat[mag_key]      = min(1.0, current_heat + buildup)
            self._idle_timer[mag_key] = 0.0   # reset decay countdown

        dx       = math.cos(angle)
        dy       = math.sin(angle)
        offset   = stats.get("muzzle_offset", 0)
        muzzle_x = hx + dx * offset
        muzzle_y = hy + dy * offset
        max_r    = stats["max_range"]

        # ------- Wall occlusion (hitscan from muzzle tip) -------
        min_wall_t = max_r
        segs = world.get_light_segments(muzzle_x, muzzle_y, max_r + 60)
        for seg in segs:
            x1, y1, x2, y2 = seg
            t = _ray_segment_t(muzzle_x, muzzle_y, dx, dy, x1, y1, x2, y2)
            if t is not None and t < min_wall_t:
                min_wall_t = t

        # ------- Zombie hitscan (ray-circle per alive zombie) -------
        from shared.constants import PLAYER_RADIUS
        hit_zombie      = None
        min_zombie_t    = min_wall_t   # only hit if closer than the wall
        for zombie in zombies:
            if zombie.dead:
                continue
            t = _ray_circle_t(muzzle_x, muzzle_y, dx, dy,
                               zombie.x, zombie.y, PLAYER_RADIUS)
            if t is not None and t < min_zombie_t:
                min_zombie_t = t
                hit_zombie   = zombie

        # If a zombie is hit, apply shot and shorten bullet travel
        shot_result:    str | None           = None
        hit_world_pos:  tuple | None         = None
        bullet_max_dist = min_wall_t

        if hit_zombie is not None:
            crit_chance = stats.get("crit_chance", 0.0)
            crit_damage = stats.get("crit_damage", 0)
            shot_result   = hit_zombie.take_shot(crit_chance, crit_damage)
            hit_world_pos = (muzzle_x + dx * min_zombie_t,
                             muzzle_y + dy * min_zombie_t)
            bullet_max_dist = min_zombie_t   # bullet stops at zombie

        hit_pos = (muzzle_x + dx * bullet_max_dist, muzzle_y + dy * bullet_max_dist)

        # ------- Visual effects -------
        gun_effects.add_bullet(
            (muzzle_x, muzzle_y), angle,
            speed    = stats["bullet_speed"],
            max_dist = bullet_max_dist,
        )
        gun_effects.add_muzzle_flash(
            (muzzle_x, muzzle_y), angle,
            duration=stats["muzzle_flash_dur"],
        )
        # Restore flash timer so item_behavior can scale the LightSource
        self._flash_max   = stats["muzzle_flash_dur"]
        self._flash_timer = stats["muzzle_flash_dur"]

        # ------- Advance state machine -------
        self._state       = _State.FIRING
        self._state_timer = stats["fire_delay"]
        self._current_stats = stats

        return {
            "hit_pos":      hit_pos,
            "shot_result":  shot_result,     # 'crit' | 'miss' | None
            "hit_world_pos": hit_world_pos,  # world-space zombie hit pos (or None)
            "fire_angle":   angle,           # spread-corrected fire angle (radians)
        }

    # ------------------------------------------------------------------
    # Reload
    # ------------------------------------------------------------------

    def try_reload(self, player) -> bool:
        """
        Begin a reload if possible.  Call this on R-key press.
        Returns True if a reload was successfully started.
        """
        if self._state is _State.RELOADING:
            return False   # already reloading
        if self._state not in (_State.READY, _State.CYCLING):
            return False   # mid-fire

        held = player.inventory.held_item
        if held is None or not is_weapon(held.item_type):
            return False

        stats = get_weapon_stats(held.item_type)
        if stats is None:
            return False

        mag_key   = held.item_type
        mag_size  = stats["mag_size"]
        rounds    = self._magazines.get(mag_key, mag_size)

        if rounds >= mag_size:
            return False   # already full

        # Check ammo exists in inventory
        if not self.infinite_ammo and not self._has_ammo(player.inventory):
            return False

        # Start the reload timer
        reload_time = stats.get("reload_time", 2.0)
        self._state             = _State.RELOADING
        self._state_timer       = reload_time
        self._reload_item_type  = mag_key
        self._reload_stats      = stats
        self._reload_inventory  = player.inventory
        self.reload_sound_event = mag_key   # signal main.py to play reload sound
        return True

    def _finish_reload_cycle(self) -> None:
        """
        Called when the reload timer expires.  Loads one round (single) or a
        full magazine (mag), then either loops back into RELOADING (single,
        not yet full) or returns to READY.
        """
        mag_key   = self._reload_item_type
        stats     = self._reload_stats
        inventory = self._reload_inventory

        if mag_key is None or stats is None:
            self._state = _State.READY
            return

        mode     = stats.get("reload_mode", "mag")
        mag_size = stats["mag_size"]
        rounds   = self._magazines.get(mag_key, mag_size)

        if mode == "single":
            # Load one round from ammo pool
            if self.infinite_ammo or self._consume_one_ammo(inventory):
                self._magazines[mag_key] = rounds + 1
            # Loop back into RELOADING if still not full and ammo available
            full = self._magazines.get(mag_key, 0) >= mag_size
            has  = self.infinite_ammo or self._has_ammo(inventory)
            if not full and has:
                self._state             = _State.RELOADING
                self._state_timer       = stats.get("reload_time", 1.0)
                self.reload_sound_event = mag_key   # play again for next round
                return
        else:  # 'mag'
            # Consume one ammo pack and fill the whole magazine
            if self.infinite_ammo or self._consume_one_ammo(inventory):
                self._magazines[mag_key] = mag_size
                # Reset spray pattern (fresh magazine)
                self._shot_indices[mag_key] = 0

        # Done — return to READY and clear reload context
        self._state            = _State.READY
        self._reload_item_type = None
        self._reload_stats     = None
        self._reload_inventory = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _has_ammo(self, inventory) -> bool:
        """Return True if inventory contains at least one AMMO item."""
        for slot in inventory.get_slots():
            if slot is not None and slot.item_type is ItemType.AMMO and slot.quantity > 0:
                return True
        return False

    def _consume_one_ammo(self, inventory) -> bool:
        """
        Remove one AMMO item from *inventory*.  Returns True on success.
        For single-round weapons this is one bullet; for mag weapons it
        represents one magazine (the ammo item is treated as a pack).
        """
        slots = inventory.get_slots()
        for i, slot in enumerate(slots):
            if slot is not None and slot.item_type is ItemType.AMMO and slot.quantity > 0:
                slot.quantity -= 1
                if slot.quantity <= 0:
                    slots[i] = None
                return True
        return False
