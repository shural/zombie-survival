"""
motorcycle.py – Rideable motorcycle vehicle.

Physics model:
  - Mouse-tracking steering: the bike always faces the mouse cursor,
    identical to on-foot movement.  No A/D key steering.
  - W = throttle (forward), S = brake / slow reverse.
  - Exponential drag decelerates the bike when throttle is released.
  - Collider is a CircleCollider compatible with the existing CollisionSystem.
  - While mounted the player position is synced to the bike centre.
"""

import math
import pygame
import pygame.gfxdraw

from shared.constants import (
    MOTORCYCLE_RADIUS,
    MOTORCYCLE_MAX_SPEED,
    MOTORCYCLE_REV_SPEED,
    MOTORCYCLE_ACCEL,
    MOTORCYCLE_BRAKE,
    MOTORCYCLE_DRAG,
)
from frontend.collision.collider import CircleCollider


# ── Colour palette ────────────────────────────────────────────────────────────
_COL_BODY   = (38,  38,  38)   # dark-grey frame
_COL_TANK   = (160,  30,  30)  # red fuel tank accent
_COL_WHEEL  = (20,  20,  20)   # tyre
_COL_RIM    = (180, 180, 180)  # wheel rim
_COL_HANDLE = (200, 200, 200)  # handlebar silver
_COL_EXHAUST= (100, 100, 100)  # exhaust pipe
_COL_SEAT   = (50,  30,  10)   # dark brown seat


class Motorcycle:
    """Top-down rideable motorcycle with realistic forward-axis physics."""

    def __init__(self, x: float, y: float, angle: float = 0.0):
        self.x = float(x)
        self.y = float(y)
        self.angle = float(angle)   # radians, 0 = pointing right
        self.speed = 0.0            # signed px/s along self.angle axis
        self.is_occupied = False

        # Pre-build the sprite surface (64×32 px, facing right at rest)
        self._sprite: pygame.Surface | None = None
        self._sprite_size = (64, 32)

    # ── Collision ─────────────────────────────────────────────────────────────

    def get_collider(self) -> CircleCollider:
        return CircleCollider(self.x, self.y, MOTORCYCLE_RADIUS)

    # ── Physics update ────────────────────────────────────────────────────────

    def update(self, keys, dt: float, face_angle: float) -> tuple[float, float]:
        """
        Process player input and advance physics.

        Args:
            keys:       pygame.key.get_pressed() result
            dt:         delta-time in seconds
            face_angle: the angle the bike should face this frame (radians).
                        Comes from player.angle which already tracks the mouse,
                        so the bike steers exactly like on-foot movement.

        Returns:
            (vx, vy) – raw world-space displacement this frame
            (before collision resolution).
        """
        # ── Steering: always face the mouse (same as on-foot) ─────────────────
        self.angle = face_angle

        throttle = keys[pygame.K_w] or keys[pygame.K_UP]
        braking  = keys[pygame.K_s] or keys[pygame.K_DOWN]

        # ── Acceleration / braking ────────────────────────────────────────────
        if throttle:
            self.speed += MOTORCYCLE_ACCEL * dt
        elif braking:
            if self.speed > 0:
                self.speed -= MOTORCYCLE_BRAKE * dt
            else:
                # Slow reverse
                self.speed -= MOTORCYCLE_ACCEL * 0.5 * dt

        # Clamp to max speeds
        self.speed = max(-MOTORCYCLE_REV_SPEED,
                         min(MOTORCYCLE_MAX_SPEED, self.speed))

        # ── Exponential drag ──────────────────────────────────────────────────
        drag_factor = MOTORCYCLE_DRAG ** dt
        if not throttle:
            drag_factor **= 1.8   # stronger drag when coasting
        self.speed *= drag_factor

        # Snap to zero at very low speed to avoid perpetual creep
        if abs(self.speed) < 2.0:
            self.speed = 0.0

        # ── World-space displacement ──────────────────────────────────────────
        vx = math.cos(self.angle) * self.speed * dt
        vy = math.sin(self.angle) * self.speed * dt
        return vx, vy

    def apply_displacement(self, vx: float, vy: float) -> None:
        self.x += vx
        self.y += vy

    # ── Sprite helpers ────────────────────────────────────────────────────────

    def _build_sprite(self) -> pygame.Surface:
        """Draw the motorbike top-down at full size (facing right, angle=0)."""
        W, H = self._sprite_size          # 64 × 32
        cx, cy = W // 2, H // 2          # 32, 16  – body centre

        surf = pygame.Surface((W, H), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))

        # ── Helper: draw a filled rounded rectangle ───────────────────────────
        def rrect(rct, col, corner=3):
            pygame.draw.rect(surf, col, rct, border_radius=corner)

        # ── Wheels (drawn first so body overlaps them slightly) ───────────────
        wheel_w, wheel_h = 14, 9
        rim_w,   rim_h   = 10, 5

        # Rear wheel
        rw_x = cx - 24
        rrect((rw_x, cy - wheel_h // 2, wheel_w, wheel_h), _COL_WHEEL, 3)
        rrect((rw_x + 2, cy - rim_h // 2, rim_w, rim_h), _COL_RIM, 2)

        # Front wheel
        fw_x = cx + 12
        rrect((fw_x, cy - wheel_h // 2, wheel_w, wheel_h), _COL_WHEEL, 3)
        rrect((fw_x + 2, cy - rim_h // 2, rim_w, rim_h), _COL_RIM, 2)

        # ── Exhaust pipe (left / bottom side) ─────────────────────────────────
        rrect((cx - 20, cy + 5, 28, 4), _COL_EXHAUST, 2)

        # ── Main frame / body ─────────────────────────────────────────────────
        # Long slim chassis
        rrect((cx - 22, cy - 5, 44, 10), _COL_BODY, 4)

        # Fuel tank (centre, slightly taller)
        rrect((cx - 8, cy - 7, 20, 14), _COL_TANK, 3)

        # Seat (rear, darker)
        rrect((cx - 22, cy - 4, 16, 8), _COL_SEAT, 2)

        # ── Handlebar (front) ─────────────────────────────────────────────────
        hbar_x = cx + 14
        pygame.draw.line(surf, _COL_HANDLE,
                         (hbar_x, cy - 9), (hbar_x, cy + 9), 2)

        return surf

    # ── Rendering ─────────────────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface, camera) -> None:
        if self._sprite is None:
            self._sprite = self._build_sprite()

        s = camera.scale
        W, H = self._sprite_size
        scaled_w = max(8, int(W * s))
        scaled_h = max(4, int(H * s))

        scaled = pygame.transform.smoothscale(self._sprite, (scaled_w, scaled_h))
        # Rotate: pygame rotates CCW; our angle is CW in screen-Y-down space
        deg = -math.degrees(self.angle)
        rotated = pygame.transform.rotate(scaled, deg)
        rw, rh = rotated.get_size()

        sx, sy = camera.apply(self.x, self.y)
        surface.blit(rotated, (int(sx) - rw // 2, int(sy) - rh // 2))

    def draw_indicator(self, surface: pygame.Surface, camera) -> None:
        """Draw a subtle 'F to mount' prompt when player is nearby."""
        sx, sy = camera.apply(self.x, self.y)
        font = pygame.font.SysFont("monospace", 13, bold=True)
        txt = font.render("[F] 上车", True, (255, 220, 50))
        tw, th = txt.get_size()
        surface.blit(txt, (int(sx) - tw // 2, int(sy) - 42))
