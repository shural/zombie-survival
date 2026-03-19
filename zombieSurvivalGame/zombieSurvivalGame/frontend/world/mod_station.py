"""
mod_station.py — Gun modification workbench world entity.

Placed near the player spawn.  When the player is within INTERACT_RADIUS
pixels, an [E] 改枪 prompt is drawn above the bench.

ModStation is NOT an Obstacle; it has no collision shape.
It is drawn on Layer 2.5 (same as walls) and checked each frame in main.py.
"""
from __future__ import annotations

import math
import pygame
import pygame.gfxdraw


INTERACT_RADIUS = 100   # pixels — how close player must be to trigger E


class ModStation:
    """A static workbench that opens the gun-mod UI when the player is near."""

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        # Pre-build a small cached surface for the bench top
        self._label_surf: pygame.Surface | None = None

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def is_player_near(self, px: float, py: float) -> bool:
        """Return True if the player is close enough to interact."""
        return math.hypot(px - self.x, py - self.y) <= INTERACT_RADIUS

    def get_bounding_rect(self) -> pygame.Rect:
        return pygame.Rect(self.x - 48, self.y - 32, 96, 64)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def draw(self, surface: pygame.Surface, camera) -> None:
        """Draw the workbench top-down sprite."""
        sx, sy = camera.apply(self.x, self.y)
        s = camera.scale
        sx, sy = int(sx), int(sy)

        # --- Workbench table body ---
        w = max(6, int(80 * s))
        h = max(4, int(44 * s))
        body = pygame.Rect(sx - w // 2, sy - h // 2, w, h)

        # Dark wood surface
        pygame.draw.rect(surface, (55, 38, 22), body, border_radius=max(2, int(6 * s)))
        # Wood grain highlight
        pygame.draw.rect(surface, (72, 50, 28), body.inflate(-max(2, int(6*s)), -max(2, int(8*s))),
                         border_radius=max(1, int(4 * s)))
        # Darker border
        pygame.draw.rect(surface, (35, 24, 12), body, max(1, int(2*s)),
                         border_radius=max(2, int(6 * s)))

        # --- Tool icon: crossed wrench + screwdriver (simplified) ---
        icon_size = max(3, int(12 * s))
        cx, cy = sx, sy
        # wrench bar (horizontal)
        pygame.draw.line(surface, (160, 160, 155),
                         (cx - icon_size, cy - icon_size // 3),
                         (cx + icon_size, cy - icon_size // 3), max(1, int(2 * s)))
        # screwdriver bar (diagonal)
        pygame.draw.line(surface, (160, 160, 155),
                         (cx - icon_size // 2, cy - icon_size),
                         (cx + icon_size // 2, cy + icon_size), max(1, int(2 * s)))

        # --- "改枪台" label below bench ---
        font_size = max(10, int(12 * s))
        try:
            font = pygame.font.SysFont("segoeui", font_size)
        except Exception:
            font = pygame.font.Font(None, font_size + 2)
        label = font.render("改枪台", True, (180, 160, 120))
        surface.blit(label, (sx - label.get_width() // 2, sy + h // 2 + max(2, int(4 * s))))

    def draw_prompt(self, surface: pygame.Surface, camera) -> None:
        """Draw [E] 改枪 prompt above the bench when player is near."""
        sx, sy = camera.apply(self.x, self.y)
        sx, sy = int(sx), int(sy)
        s = camera.scale

        font_size = max(11, int(14 * s))
        try:
            font = pygame.font.SysFont("segoeui", font_size, bold=True)
        except Exception:
            font = pygame.font.Font(None, font_size + 2)

        text  = font.render("[E] 改枪", True, (230, 220, 160))
        pad   = max(4, int(6 * s))
        bg_w  = text.get_width()  + pad * 2
        bg_h  = text.get_height() + pad

        h = max(4, int(44 * s))
        bx = sx - bg_w // 2
        by = sy - h // 2 - bg_h - max(2, int(6 * s))

        bg = pygame.Surface((bg_w, bg_h), pygame.SRCALPHA)
        bg.fill((20, 18, 14, 190))
        pygame.draw.rect(bg, (180, 160, 80, 200), bg.get_rect(), 1, border_radius=4)
        surface.blit(bg, (bx, by))
        surface.blit(text, (bx + pad, by + pad // 2))
