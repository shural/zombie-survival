"""
bow_system.py — Compound bow: charge-to-fire mechanic with physics arrows.

Hold LMB to draw the bow.  Release LMB to fire.
The longer the draw, the faster the arrow and the more damage it deals.

Public API (called from main.py)
─────────────────────────────────
bow_system.start_charge(player)           # call on LMB-down when bow is held
bow_system.release(player, zombies, world)# call on LMB-up
bow_system.update(dt)                     # call every frame
bow_system.draw(surface, camera)          # call every frame (draws arrows + charge HUD)
bow_system.is_bow_held(player) -> bool    # True when player holds COMPOUND_BOW
bow_system.is_charging -> bool            # True while drawing
bow_system.charge_ratio -> float          # 0-1 charge progress
"""

from __future__ import annotations

import math
import random

import pygame
import pygame.gfxdraw

from shared.item import ItemType
from shared.weapon import get_weapon_stats

# ─── Load tuning constants from shared/config/weapons.json ───────────────────
_bow_cfg      = get_weapon_stats(ItemType.COMPOUND_BOW) or {}
_CHARGE_TIME  = _bow_cfg.get("charge_time",  0.9)
_MIN_SPEED    = _bow_cfg.get("min_speed",  250.0)
_MAX_SPEED    = _bow_cfg.get("max_speed",  750.0)
_MIN_DAMAGE   = _bow_cfg.get("min_damage",  15.0)
_MAX_DAMAGE   = _bow_cfg.get("max_damage",  85.0)
_CRIT_CHANCE  = _bow_cfg.get("crit_chance",  0.30)
_CRIT_MULT    = _bow_cfg.get("crit_mult",    2.0)
_HIT_RADIUS   = _bow_cfg.get("hit_radius",  22.0)
_ARROW_LEN    = _bow_cfg.get("arrow_len",    22)
_GRAVITY      = _bow_cfg.get("gravity",     60.0)
_MAX_RANGE    = _bow_cfg.get("max_range",   1400)
# ─────────────────────────────────────────────────────────────────────────────


class Arrow:
    """Physics-based arrow projectile."""

    def __init__(self, wx: float, wy: float, vx: float, vy: float,
                 damage: float, origin: tuple[float, float]):
        self.wx = wx
        self.wy = wy
        self.vx = vx
        self.vy = vy
        self.damage   = damage
        self.origin   = origin
        self.alive    = True
        self.stuck    = False      # True when embedded in a wall or ground
        self.stuck_timer = 0.0    # fade out after sticking

    # ── update ───────────────────────────────────────────────────────────────
    def update(self, dt: float, zombies: list, world) -> dict | None:
        """
        Move the arrow, check collisions.
        Returns a hit-result dict (like WeaponSystem) or None.
        """
        if not self.alive:
            return None

        if self.stuck:
            self.stuck_timer += dt
            if self.stuck_timer > 4.0:
                self.alive = False
            return None

        # Apply mild gravity drift on world-y
        self.vy += _GRAVITY * dt

        # Move
        self.wx += self.vx * dt
        self.wy += self.vy * dt

        # ── range cull ───────────────────────────────────────────────────────
        dist = math.hypot(self.wx - self.origin[0], self.wy - self.origin[1])
        if dist > _MAX_RANGE:
            self.alive = False
            return None

        # ── wall collision ───────────────────────────────────────────────────
        # Use point-in-capsule test against nearby SegmentColliders so the
        # arrow sticks at the actual wall surface, not the bounding box edge.
        from frontend.collision.collider import SegmentCollider, RectCollider
        import math as _math
        nearby = world.get_nearby_colliders(self.wx, self.wy, query_radius=80)
        for col in nearby:
            if isinstance(col, SegmentCollider):
                # Find closest point on segment; test distance vs half-thickness
                dx = col.x2 - col.x1
                dy = col.y2 - col.y1
                len_sq = dx * dx + dy * dy
                if len_sq > 0:
                    t = max(0.0, min(1.0,
                        ((self.wx - col.x1) * dx + (self.wy - col.y1) * dy) / len_sq))
                else:
                    t = 0.0
                cpx = col.x1 + t * dx
                cpy = col.y1 + t * dy
                dist = _math.hypot(self.wx - cpx, self.wy - cpy)
                if dist <= col.thickness / 2:
                    self.stuck = True
                    self.vx = self.vy = 0.0
                    return None
            elif isinstance(col, RectCollider):
                # Fallback for Rock (RectCollider still used there)
                if col.rect.collidepoint(int(self.wx), int(self.wy)):
                    self.stuck = True
                    self.vx = self.vy = 0.0
                    return None

        # ── zombie collision ─────────────────────────────────────────────────
        for z in zombies:
            if z.dead:
                continue
            if math.hypot(z.x - self.wx, z.y - self.wy) < _HIT_RADIUS:
                # Use zombie.take_shot(crit_chance, crit_damage) API
                crit = random.random() < _CRIT_CHANCE
                crit_chance_val = 1.0 if crit else 0.0
                dmg  = int(self.damage)
                result_kind = z.take_shot(crit_chance_val, dmg)
                self.alive = False
                fire_angle = math.atan2(self.vy, self.vx)
                return {
                    "hit_world_pos": (self.wx, self.wy),
                    "shot_result": result_kind,   # "hit" or "crit"
                    "fire_angle": fire_angle,
                }
        return None

    # ── draw ─────────────────────────────────────────────────────────────────
    def draw(self, surface: pygame.Surface, camera) -> None:
        """Draw the arrow shaft as a thin line in flight direction."""
        sx, sy = camera.apply(self.wx, self.wy)
        s = camera.scale

        angle = math.atan2(self.vy, self.vx)
        shaft = max(4, int(_ARROW_LEN * s))

        # Tail → tip
        tx = int(sx - math.cos(angle) * shaft)
        ty = int(sy - math.sin(angle) * shaft)

        # Alpha for stuck arrows (fade out)
        alpha = 255
        if self.stuck:
            alpha = max(0, int(255 * (1.0 - self.stuck_timer / 4.0)))

        shaft_color = (160, 110, 40, alpha)   # cedar wood
        tip_color   = (200, 200, 200, alpha)  # steel tip

        # Draw shaft
        pygame.draw.line(surface, shaft_color[:3],
                         (tx, ty), (int(sx), int(sy)),
                         max(1, int(2 * s)))

        # Draw tip (small circle at the front)
        tip_r = max(1, int(2.5 * s))
        pygame.gfxdraw.aacircle(surface, int(sx), int(sy), tip_r, tip_color)
        pygame.gfxdraw.filled_circle(surface, int(sx), int(sy), tip_r, tip_color)

        # Draw fletching (lines at tail for visual)
        for fletch_off in (-0.35, 0.35):
            fx = tx + int(math.cos(angle + fletch_off + math.pi * 0.5) * shaft * 0.25)
            fy = ty + int(math.sin(angle + fletch_off + math.pi * 0.5) * shaft * 0.25)
            pygame.draw.line(surface, (200, 80, 80),
                             (tx, ty), (fx, fy), max(1, int(1.5 * s)))


# ─── BowSystem ───────────────────────────────────────────────────────────────

class BowSystem:
    """Manages bow charging, arrow spawning, and in-flight arrows."""

    def __init__(self) -> None:
        self._charge_time = 0.0   # seconds held
        self._charging    = False
        self._arrows: list[Arrow] = []

    # ── public queries ────────────────────────────────────────────────────────
    @property
    def is_charging(self) -> bool:
        return self._charging

    @property
    def charge_ratio(self) -> float:
        return min(1.0, self._charge_time / _CHARGE_TIME)

    @staticmethod
    def is_bow_held(player) -> bool:
        held = player.inventory.held_item
        return held is not None and held.item_type == ItemType.COMPOUND_BOW

    # ── charge actions ────────────────────────────────────────────────────────
    def start_charge(self, player) -> None:
        if not self.is_bow_held(player):
            return
        self._charging    = True
        self._charge_time = 0.0

    def release(self, player, zombies: list, world,
                gun_effects=None) -> dict | None:
        """Release the arrow.  Returns hit-result dict or None."""
        if not self._charging or not self.is_bow_held(player):
            self._charging = False
            return None

        self._charging = False
        ratio = self.charge_ratio

        # Only fire if at least a small charge (prevents accidental release)
        if ratio < 0.08:
            self._charge_time = 0.0
            return None

        speed  = _MIN_SPEED + (_MAX_SPEED  - _MIN_SPEED)  * ratio
        damage = _MIN_DAMAGE + (_MAX_DAMAGE - _MIN_DAMAGE) * ratio

        # Spread: very accurate at full draw, modest spread at low draw
        spread = (1.0 - ratio) * 0.25   # max ±0.25 rad at 0% charge
        angle  = player.angle + random.uniform(-spread, spread)

        # Spawn from the player's right-hand position
        hx, hy = player.right_hand_pos
        vx = math.cos(angle) * speed
        vy = math.sin(angle) * speed

        arrow = Arrow(hx, hy, vx, vy, damage, (hx, hy))
        self._arrows.append(arrow)
        self._charge_time = 0.0
        return None   # hit-result returned from arrow.update() per-frame

    # ── per-frame ─────────────────────────────────────────────────────────────
    def update(self, dt: float, zombies: list, world, gun_effects=None) -> list[dict]:
        """Update all arrows.  Returns list of hit-result dicts (may be empty)."""
        if self._charging:
            self._charge_time = min(_CHARGE_TIME,
                                    self._charge_time + dt)

        results = []
        for arrow in self._arrows:
            res = arrow.update(dt, zombies, world)
            if res is not None:
                results.append(res)

        # Cull dead arrows
        self._arrows = [a for a in self._arrows if a.alive]
        return results

    def draw(self, surface: pygame.Surface, camera) -> None:
        """Draw all in-flight arrows."""
        for arrow in self._arrows:
            arrow.draw(surface, camera)

    def draw_charge_hud(self, surface: pygame.Surface, player, camera) -> None:
        """
        Draw a small arc-style charge indicator above the player while drawing.
        Shows a yellow/green bar that fills as the bow is drawn.
        """
        if not self._charging:
            return

        ratio = self.charge_ratio
        sx, sy = camera.apply(player.x, player.y)
        s = camera.scale

        # Background bar
        bar_w = max(20, int(40 * s))
        bar_h = max(3,  int(5 * s))
        bx = int(sx) - bar_w // 2
        by = int(sy) - max(30, int(40 * s))

        pygame.draw.rect(surface, (60, 60, 60), (bx, by, bar_w, bar_h))

        # Fill (green → yellow → red as charge increases)
        fill_w = int(bar_w * ratio)
        if ratio < 0.5:
            r = int(255 * ratio * 2)
            g = 220
        else:
            r = 255
            g = int(220 * (1.0 - (ratio - 0.5) * 2))
        pygame.draw.rect(surface, (r, g, 20), (bx, by, fill_w, bar_h))

        # Border
        pygame.draw.rect(surface, (180, 180, 180), (bx, by, bar_w, bar_h), 1)

    def draw_bowstring(self, surface: pygame.Surface, camera, player) -> None:
        """
        Draw an animated bowstring over the bow sprite.

        The string has two segments: top-tip → pull-point and
        bottom-tip → pull-point.  The pull-point retreats backward
        (opposite to aim) proportional to charge_ratio.
        """
        if not self.is_bow_held(player):
            return

        screen_x, screen_y = camera.apply(player.x, player.y)
        s = camera.scale

        # Bow centre (same formula as player.py)
        from shared.constants import PLAYER_RADIUS
        FORWARD = PLAYER_RADIUS * 1.8 * s - 10   # 10 px closer to player
        bow_cx = screen_x + math.cos(player.angle) * FORWARD
        bow_cy = screen_y + math.sin(player.angle) * FORWARD

        # Arrow's perpendicular direction (bow limb axis), +10° CW correction
        perp = player.angle + math.pi / 2 - math.radians(-5)

        # Approximate bow sprite size on screen
        from frontend.inventory.item_sprites import get_display_size, ItemType
        tip_half = max(6, int(get_display_size(ItemType.COMPOUND_BOW) * s * 0.38))

        # Bow tip positions (top and bottom of the bow)
        top_x = bow_cx + math.cos(perp) * tip_half
        top_y = bow_cy + math.sin(perp) * tip_half
        bot_x = bow_cx - math.cos(perp) * tip_half
        bot_y = bow_cy - math.sin(perp) * tip_half

        # Pull-point: 0% charge → at bow centre, 100% → pulled back
        ratio = self.charge_ratio
        max_pull = max(6, int(tip_half * 0.8))   # px at full draw
        pull_dist = ratio * max_pull
        # Retreats BACKWARD (opposite to aim direction)
        pull_x = bow_cx - math.cos(player.angle) * pull_dist
        pull_y = bow_cy - math.sin(player.angle) * pull_dist

        # String colour: black → dark red as charge builds
        color = (int(140 * ratio), 0, 0)
        thick = max(1, int(1.5 * s))

        pygame.draw.line(surface, color[:3],
                         (int(top_x), int(top_y)),
                         (int(pull_x), int(pull_y)), thick)
        pygame.draw.line(surface, color[:3],
                         (int(bot_x), int(bot_y)),
                         (int(pull_x), int(pull_y)), thick)
