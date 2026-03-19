"""
HotbarUI — tiny 2-slot held-item indicator.

Always visible at the bottom-centre of the screen.
Shows the item name (or empty) for slots 0 and 1.
The active slot is subtly highlighted.
Press 1 / 2 in main.py to switch.
"""
from __future__ import annotations

import pygame
import pygame.gfxdraw
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from frontend.inventory.inventory import Inventory

# ── Layout ────────────────────────────────────────────────────────────────────
CELL_W       = 90
CELL_H       = 36
CELL_GAP     = 6
BOTTOM_PAD   = 24

# ── Colours (monochrome) ──────────────────────────────────────────────────────
COLOR_BG_IDLE   = (18, 18, 20, 160)
COLOR_BG_ACTIVE = (42, 42, 46, 220)
COLOR_BORDER    = (70, 70, 76, 255)
COLOR_TEXT      = (210, 210, 215, 255)
COLOR_DIM       = (90,  90,  95,  200)
COLOR_KEY_LABEL = (60,  60,  65,  200)

_fonts: dict = {}


def _font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    if key not in _fonts:
        try:
            _fonts[key] = pygame.font.SysFont("segoeui", size, bold=bold)
        except Exception:
            _fonts[key] = pygame.font.Font(None, size)
    return _fonts[key]


def _rounded(surface: pygame.Surface, color, rect: pygame.Rect, r: int):
    pygame.draw.rect(surface, color, rect.inflate(-r * 2, 0))
    pygame.draw.rect(surface, color, rect.inflate(0, -r * 2))
    for cx, cy in [
        (rect.left  + r, rect.top    + r),
        (rect.right - r, rect.top    + r),
        (rect.left  + r, rect.bottom - r),
        (rect.right - r, rect.bottom - r),
    ]:
        pygame.draw.circle(surface, color, (cx, cy), r)


class HotbarUI:
    NUM_SLOTS = 2

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        total_w = self.NUM_SLOTS * CELL_W + (self.NUM_SLOTS - 1) * CELL_GAP
        self.origin_x = (screen_w - total_w) // 2
        self.origin_y = screen_h - CELL_H - BOTTOM_PAD
        # Backing surface for transparency
        self._surf = pygame.Surface(
            (total_w, CELL_H), pygame.SRCALPHA
        )

    def draw(self, screen: pygame.Surface, inventory: "Inventory"):
        surf = self._surf
        surf.fill((0, 0, 0, 0))

        name_font = _font(13)
        key_font  = _font(11)

        for i in range(self.NUM_SLOTS):
            cx = i * (CELL_W + CELL_GAP)
            rect = pygame.Rect(cx, 0, CELL_W, CELL_H)
            active = (i == inventory.held_slot)

            # Background
            bg = COLOR_BG_ACTIVE if active else COLOR_BG_IDLE
            _rounded(surf, bg, rect, 6)

            # Border only on active
            if active:
                pygame.draw.rect(surf, COLOR_BORDER[:3], rect, 1, border_radius=6)

            # Key number label (top-left corner)
            key_s = key_font.render(str(i + 1), True, COLOR_KEY_LABEL[:3])
            surf.blit(key_s, (cx + 5, 4))

            # Item name (centred)
            item = inventory.get_slots()[i]
            if item is not None:
                label = item.name if item.quantity <= 1 else f"{item.name}  ×{item.quantity}"
                color = COLOR_TEXT if active else COLOR_DIM
                ns = name_font.render(label, True, color[:3])
                # Clip to cell width with small padding
                surf.blit(ns, (cx + (CELL_W - ns.get_width()) // 2,
                               (CELL_H - ns.get_height()) // 2))
            else:
                empty_s = name_font.render("—", True, COLOR_KEY_LABEL[:3])
                surf.blit(empty_s, (cx + (CELL_W - empty_s.get_width()) // 2,
                                    (CELL_H - empty_s.get_height()) // 2))

        screen.blit(surf, (self.origin_x, self.origin_y))
