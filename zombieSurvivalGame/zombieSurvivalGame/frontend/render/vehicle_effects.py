"""
vehicle_effects.py – Visual effects for the motorcycle.

Layer 1.5  – skid marks (drawn on the ground layer, persistent)
Layer 4    – dust / exhaust particles (additive particle surface)
"""

import math
import random
import pygame

# ── Constants ──────────────────────────────────────────────────────────────────
_DUST_LIFE     = 0.55   # seconds a dust puff lives
_SKID_LIFE     = 12.0   # seconds a skid mark fades
_DUST_COLOR    = (210, 195, 170)   # sandy dust
_EXHAUST_COLOR = (140, 140, 140)   # grey exhaust
_SKID_COLOR    = (60,  55,  50)    # dark rubber mark

_DUST_SPEED_THRESHOLD  = 200   # px/s – min speed to emit dust
_SKID_SPEED_THRESHOLD  = 700   # px/s – min speed to leave skid marks


class _DustParticle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "radius", "color")

    def __init__(self, x, y, vx, vy, radius, color):
        self.x, self.y   = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = _DUST_LIFE
        self.radius = radius
        self.color  = color


class _SkidMark:
    __slots__ = ("x", "y", "angle", "life", "max_life")

    def __init__(self, x, y, angle):
        self.x, self.y = x, y
        self.angle = angle
        self.life = self.max_life = _SKID_LIFE


class VehicleEffects:
    def __init__(self):
        self._dust:  list[_DustParticle] = []
        self._skids: list[_SkidMark]     = []
        self._skid_timer = 0.0    # throttle skid mark density

    # ── Public API ────────────────────────────────────────────────────────────

    def update(self, dt: float, motorcycle) -> None:
        """Call once per frame with the current motorcycle state."""
        speed     = motorcycle.speed
        abs_speed = abs(speed)

        # ── Dust emission ──────────────────────────────────────────────────────
        if abs_speed > _DUST_SPEED_THRESHOLD:
            # Emit from rear wheel (behind the bike centre)
            rear_x = motorcycle.x - math.cos(motorcycle.angle) * 20
            rear_y = motorcycle.y - math.sin(motorcycle.angle) * 20
            intensity = (abs_speed - _DUST_SPEED_THRESHOLD) / (1500 - _DUST_SPEED_THRESHOLD)
            n_puffs = int(1 + intensity * 3)
            for _ in range(n_puffs):
                spread = random.uniform(-0.6, 0.6)
                base_ang = motorcycle.angle + math.pi + spread
                spd = random.uniform(30, 80)
                color = _DUST_COLOR if random.random() < 0.7 else _EXHAUST_COLOR
                self._dust.append(_DustParticle(
                    rear_x + random.uniform(-3, 3),
                    rear_y + random.uniform(-3, 3),
                    math.cos(base_ang) * spd,
                    math.sin(base_ang) * spd,
                    random.uniform(3, 7),
                    color,
                ))

        # ── Skid marks ────────────────────────────────────────────────────────
        self._skid_timer += dt
        if abs_speed > _SKID_SPEED_THRESHOLD and self._skid_timer > 0.04:
            self._skid_timer = 0.0
            self._skids.append(_SkidMark(motorcycle.x, motorcycle.y, motorcycle.angle))
            # Keep list bounded
            if len(self._skids) > 300:
                self._skids.pop(0)

        # ── Advance / expire particles ─────────────────────────────────────────
        for p in self._dust:
            p.x  += p.vx * dt
            p.y  += p.vy * dt
            p.life -= dt
            # Slow down over time
            p.vx *= 0.92
            p.vy *= 0.92
        self._dust = [p for p in self._dust if p.life > 0]

        # Expire old skids
        for sk in self._skids:
            sk.life -= dt
        self._skids = [sk for sk in self._skids if sk.life > 0]

    def draw_skid_marks(self, surface: pygame.Surface, camera) -> None:
        """Draw persistent skid marks on the ground layer (Layer 1.5)."""
        for sk in self._skids:
            alpha = int(255 * (sk.life / sk.max_life) * 0.55)
            if alpha < 5:
                continue
            sx, sy = camera.apply(sk.x, sk.y)
            s = camera.scale
            hw = max(1, int(5 * s))  # half-width of skid segment
            # Draw a short oriented rectangle
            cos_a = math.cos(sk.angle)
            sin_a = math.sin(sk.angle)
            length = max(2, int(12 * s))
            pts = [
                (sx + cos_a * length - sin_a * hw,
                 sy + sin_a * length + cos_a * hw),
                (sx + cos_a * length + sin_a * hw,
                 sy + sin_a * length - cos_a * hw),
                (sx - cos_a * length + sin_a * hw,
                 sy - sin_a * length - cos_a * hw),
                (sx - cos_a * length - sin_a * hw,
                 sy - sin_a * length + cos_a * hw),
            ]
            col = (*_SKID_COLOR, alpha)
            mark_surf = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            pygame.draw.polygon(mark_surf, col, pts)
            surface.blit(mark_surf, (0, 0))

    def draw_dust(self, particle_surface: pygame.Surface, camera) -> None:
        """Draw additive dust particles onto the emissive particle surface (Layer 4)."""
        for p in self._dust:
            alpha = int(200 * (p.life / p.max_life))
            if alpha < 10:
                continue
            radius = max(1, int(p.radius * camera.scale * (1.0 - p.life / p.max_life + 0.4)))
            sx, sy = camera.apply(p.x, p.y)
            col = (*p.color, alpha)
            if radius >= 1:
                psurf = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
                pygame.draw.circle(psurf, col, (radius + 1, radius + 1), radius)
                particle_surface.blit(psurf,
                                      (int(sx) - radius - 1, int(sy) - radius - 1))
