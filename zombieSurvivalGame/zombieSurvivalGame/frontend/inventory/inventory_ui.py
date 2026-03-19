"""
InventoryUI — minimal backpack panel.

Only rendered when `is_open` is True (toggled by Tab in main.py).
Design: dark semi-transparent centred panel, 3×3 grid of 80×80 cells.
"""
from __future__ import annotations

import pygame
import pygame.gfxdraw
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from frontend.inventory.inventory import Inventory

# ── Layout constants ──────────────────────────────────────────────────────────
PANEL_W      = 460
PANEL_H      = 380
CELL_SIZE    = 80        # inner cell square
CELL_PADDING = 10        # gap between cells
COLS         = 3
ROWS         = 3

# ── Colours — monochrome only ──────────────────────────────────────────────────
COLOR_PANEL_BG    = (14, 14, 16, 215)
COLOR_CELL_EMPTY  = (26, 26, 30, 180)
COLOR_CELL_HOVER  = (44, 44, 50, 220)
COLOR_CELL_SEL    = (60, 60, 68, 230)
COLOR_CELL_BORDER = (55, 55, 62, 255)
COLOR_TITLE       = (160, 160, 165, 255)
COLOR_HINT        = (70,  70,  76, 200)
COLOR_TEXT        = (200, 200, 205, 255)
COLOR_DIM         = (90,  90,  95,  255)
COLOR_DIVIDER     = (40,  40,  45,  255)

# Fonts are loaded lazily once pygame is initialised
_fonts: dict = {}


def _get_font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    if key not in _fonts:
        try:
            _fonts[key] = pygame.font.SysFont("segoeui", size, bold=bold)
        except Exception:
            _fonts[key] = pygame.font.Font(None, size)
    return _fonts[key]


def _draw_rounded_rect(surface: pygame.Surface, color, rect: pygame.Rect, radius: int):
    """Fill a rounded rectangle onto *surface* using SRCALPHA-compatible drawing."""
    inner = rect.inflate(-radius * 2, -radius * 2)
    pygame.draw.rect(surface, color, rect.inflate(-radius * 2, 0))
    pygame.draw.rect(surface, color, rect.inflate(0, -radius * 2))
    for cx, cy in [
        (rect.left  + radius, rect.top    + radius),
        (rect.right - radius, rect.top    + radius),
        (rect.left  + radius, rect.bottom - radius),
        (rect.right - radius, rect.bottom - radius),
    ]:
        pygame.draw.circle(surface, color, (cx, cy), radius)


class InventoryUI:
    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.is_open  = False

        # Compute top-left of panel
        self.panel_x = (screen_w - PANEL_W) // 2
        self.panel_y = (screen_h - PANEL_H) // 2

        # Backing surface for the whole panel (SRCALPHA for transparency)
        self._surface = pygame.Surface((PANEL_W, PANEL_H), pygame.SRCALPHA)

        # Hovered cell index (-1 = none)
        self._hovered_slot  = -1
        # Selected cell index (-1 = none; kept for tooltip only)
        self._selected_slot = -1

        # ── Drag state ────────────────────────────────────────────────────────
        self._drag_from  = -1            # slot being dragged (-1 = not dragging)
        self._drag_pos   = (0, 0)        # current screen position of the ghost
        self._drag_surf  = None          # pre-rendered ghost surface

    # ── Public interface ──────────────────────────────────────────────────────

    def toggle(self):
        self.is_open = not self.is_open
        if not self.is_open:
            self._hovered_slot  = -1
            self._selected_slot = -1
            self._drag_from     = -1
            self._drag_surf     = None

    def handle_event(self, event: pygame.event.Event, inventory: "Inventory" = None) -> bool:
        """
        Process mouse events.  Returns True if the event was consumed.
        Pass *inventory* so drag-and-drop can trigger swaps immediately on drop.
        """
        if not self.is_open:
            return False

        if event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self._hovered_slot = self._slot_at(mx, my)
            if self._drag_from >= 0:
                self._drag_pos = (mx, my)
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            slot = self._slot_at(mx, my)
            if slot >= 0 and inventory is not None:
                item = inventory.get_slots()[slot]
                if item is not None:
                    # Start drag
                    self._drag_from     = slot
                    self._drag_pos      = (mx, my)
                    self._selected_slot = slot
                    self._drag_surf     = self._make_ghost(item)
                    return True
            self._selected_slot = -1
            return True

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._drag_from >= 0 and inventory is not None:
                mx, my = event.pos
                target = self._slot_at(mx, my)
                if target >= 0 and target != self._drag_from:
                    inventory.swap_slots(self._drag_from, target)
                # End drag regardless
                self._drag_from = -1
                self._drag_surf = None
            return True

        return False

    def draw(self, screen: pygame.Surface, inventory: "Inventory"):
        if not self.is_open:
            return

        surf = self._surface
        surf.fill((0, 0, 0, 0))  # clear

        # ── Panel background ────────────────────────────────────────────────
        _draw_rounded_rect(surf, COLOR_PANEL_BG, pygame.Rect(0, 0, PANEL_W, PANEL_H), 14)

        # ── Title + hint on same line ────────────────────────────────────────
        title_font = _get_font(13, bold=True)
        hint_font  = _get_font(13)
        title_s = title_font.render("Backpack", True, COLOR_TITLE[:3])
        hint_s  = hint_font.render("Tab", True, COLOR_HINT[:3])
        surf.blit(title_s, (20, 16))
        surf.blit(hint_s,  (PANEL_W - hint_s.get_width() - 20, 16))

        # Divider
        pygame.draw.line(surf, COLOR_DIVIDER[:3], (20, 38), (PANEL_W - 20, 38), 1)

        # ── Grid ────────────────────────────────────────────────────────────
        slots = inventory.get_slots()
        grid_origin_x = (PANEL_W - (COLS * (CELL_SIZE + CELL_PADDING) - CELL_PADDING)) // 2
        grid_origin_y = 52

        name_font  = _get_font(12)
        qty_font   = _get_font(12, bold=True)

        for idx, item in enumerate(slots):
            row = idx // COLS
            col = idx % COLS
            cx = grid_origin_x + col * (CELL_SIZE + CELL_PADDING)
            cy = grid_origin_y + row * (CELL_SIZE + CELL_PADDING)
            cell_rect = pygame.Rect(cx, cy, CELL_SIZE, CELL_SIZE)

            is_drag_source = (idx == self._drag_from)

            # Background
            if is_drag_source:
                cell_bg = (16, 16, 20, 120)   # dimmed — item is being dragged out
            elif idx == self._selected_slot:
                cell_bg = COLOR_CELL_SEL
            elif idx == self._hovered_slot:
                cell_bg = COLOR_CELL_HOVER
            else:
                cell_bg = COLOR_CELL_EMPTY
            _draw_rounded_rect(surf, cell_bg, cell_rect, 8)

            # Border (hover / selected / drag-target highlight)
            is_drag_target = (self._drag_from >= 0 and idx == self._hovered_slot
                              and idx != self._drag_from)
            if is_drag_target:
                pygame.draw.rect(surf, (140, 140, 150, 255), cell_rect, 2, border_radius=8)
            elif idx in (self._hovered_slot, self._selected_slot):
                pygame.draw.rect(surf, COLOR_CELL_BORDER[:3], cell_rect, 1, border_radius=8)

            # Content — skip rendering the item in its source slot while dragging
            if item is not None and not is_drag_source:
                # Item name centred
                name_s = name_font.render(item.name, True, COLOR_TEXT[:3])
                surf.blit(name_s, (cx + (CELL_SIZE - name_s.get_width()) // 2,
                                   cy + (CELL_SIZE - name_s.get_height()) // 2 - 6))
                # Quantity below (only if > 1)
                if item.quantity > 1:
                    qty_s = qty_font.render(f"×{item.quantity}", True, COLOR_DIM[:3])
                    surf.blit(qty_s, (cx + (CELL_SIZE - qty_s.get_width()) // 2,
                                      cy + (CELL_SIZE - qty_s.get_height()) // 2 + 10))

        # ── Tooltip for non-drag selected slot ───────────────────────────────
        if self._drag_from < 0 and self._selected_slot >= 0:
            item = slots[self._selected_slot]
            if item is not None:
                self._draw_tooltip(surf, item, grid_origin_x, grid_origin_y)

        # ── Blit panel to screen ─────────────────────────────────────────────
        screen.blit(surf, (self.panel_x, self.panel_y))

        # ── Ghost: draw dragged item following cursor (outside panel surface) ─
        if self._drag_from >= 0 and self._drag_surf is not None:
            gw, gh = self._drag_surf.get_size()
            dx, dy = self._drag_pos
            screen.blit(self._drag_surf, (dx - gw // 2, dy - gh // 2))

    # ── Private helpers ───────────────────────────────────────────────────────

    def _slot_at(self, mx: int, my: int) -> int:
        """Return the inventory slot index under screen coords (mx, my), or -1."""
        lx = mx - self.panel_x
        ly = my - self.panel_y
        grid_origin_x = (PANEL_W - (COLS * (CELL_SIZE + CELL_PADDING) - CELL_PADDING)) // 2
        grid_origin_y = 52   # must match draw()
        for idx in range(ROWS * COLS):
            row = idx // COLS
            col = idx % COLS
            cx = grid_origin_x + col * (CELL_SIZE + CELL_PADDING)
            cy = grid_origin_y + row * (CELL_SIZE + CELL_PADDING)
            if cx <= lx <= cx + CELL_SIZE and cy <= ly <= cy + CELL_SIZE:
                return idx
        return -1

    def _make_ghost(self, item) -> pygame.Surface:
        """Create a semi-transparent ghost surface for the dragged item."""
        GHOST_SIZE = CELL_SIZE - 10
        ghost = pygame.Surface((GHOST_SIZE, GHOST_SIZE), pygame.SRCALPHA)
        # Faint cell background
        _draw_rounded_rect(ghost, (60, 60, 68, 160),
                           pygame.Rect(0, 0, GHOST_SIZE, GHOST_SIZE), 8)
        # Item name
        name_font = _get_font(12)
        name_s = name_font.render(item.name, True, (230, 230, 235))
        ghost.blit(name_s, ((GHOST_SIZE - name_s.get_width())  // 2,
                             (GHOST_SIZE - name_s.get_height()) // 2))
        return ghost

    def _draw_tooltip(self, surf: pygame.Surface, item, grid_ox: int, grid_oy: int):
        """Draw a plain description line below the grid."""
        desc_font = _get_font(12)
        desc_s = desc_font.render(item.description, True, COLOR_DIM[:3])
        tx = (PANEL_W - desc_s.get_width()) // 2
        ty = grid_oy + ROWS * (CELL_SIZE + CELL_PADDING) + 10
        surf.blit(desc_s, (tx, ty))
