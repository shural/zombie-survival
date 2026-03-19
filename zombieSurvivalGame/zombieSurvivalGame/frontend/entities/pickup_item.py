"""
PickupItem — a world-space loot entity that the player can walk over to collect.

Drawn as a small pulsing coloured circle with the item's label centred inside.
Once `collected` is True, the item should be removed from the world list and
added to the player's inventory.
"""
from __future__ import annotations

import math
import pygame
import pygame.gfxdraw
from shared.item import Item


PICKUP_RADIUS = 14        # visual radius of the loot circle
COLLECT_RADIUS = 36       # how close the player needs to be to auto-collect


class PickupItem:
    def __init__(self, x: float, y: float, item: Item):
        self.x = x
        self.y = y
        self.item = item
        self.collected = False
        self._age = 0.0     # used for pulse animation

    # ------------------------------------------------------------------

    def update(self, dt: float):
        self._age += dt

    def is_near(self, px: float, py: float) -> bool:
        """Return True if the player at (px, py) is within collection range."""
        dx = self.x - px
        dy = self.y - py
        return math.hypot(dx, dy) <= COLLECT_RADIUS

    def draw(self, surface: pygame.Surface, camera):
        if self.collected:
            return

        sx, sy = camera.apply(self.x, self.y)
        sx, sy = int(sx), int(sy)
        s = camera.scale

        # Only draw if on-screen (broad cull)
        sw, sh = surface.get_size()
        if sx < -40 or sx > sw + 40 or sy < -40 or sy > sh + 40:
            return

        # Subtle pulse — scale base radius with zoom
        pulse = math.sin(self._age * 2.5) * 1.5 * s
        r = max(2, int(PICKUP_RADIUS * s + pulse))

        # Monochrome — white dot with dark border
        alpha = int(180 + 40 * math.sin(self._age * 2.5))
        pygame.gfxdraw.filled_circle(surface, sx, sy, r, (220, 220, 220, alpha))
        pygame.gfxdraw.aacircle(surface, sx, sy, r, (140, 140, 140, 180))

        # Tiny item name below the dot (font scales with zoom)
        font_size = max(8, int(11 * s))
        try:
            font = pygame.font.SysFont("segoeui", font_size)
        except Exception:
            font = pygame.font.Font(None, font_size + 2)
        lbl = font.render(self.item.name, True, (160, 160, 160))
        surface.blit(lbl, (sx - lbl.get_width() // 2, sy + r + max(1, int(3 * s))))
