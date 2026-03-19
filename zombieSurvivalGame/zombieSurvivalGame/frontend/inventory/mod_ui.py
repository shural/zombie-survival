"""
mod_ui.py — Gun modification UI.

Layout
------
    ┌──────────────────────────────────────────────────────┐
    │  [改枪台]                                  [Esc关闭] │
    ├──────────────┬───────────────────────────────────────┤
    │  枪支列表    │       改枪区域 (centre)                │
    │  ─ Mosin    │   [gun sprite + floating slot cells]   │
    │  ─ AK-47    │                                        │
    │              │                                        │
    ├──────────────┴───────────────────────────────────────┤
    │            配件栏 (drag source)                       │
    └──────────────────────────────────────────────────────┘

Interaction
-----------
* Click a gun in the left list → selected for modding.
* Drag an attachment from the bottom bar → drop on a slot → _try_attach.
* Click an occupied slot → _try_detach (returns part to inventory).
"""
from __future__ import annotations

import math
import pygame
import pygame.gfxdraw
from typing import TYPE_CHECKING

from shared.item import Item, ItemType
from shared.mod_config import get_mod_slots, slot_accepts, get_attachment_item_types
from shared.weapon import is_weapon

if TYPE_CHECKING:
    from frontend.inventory.inventory import Inventory


# ── Colour palette (matches existing UI dark style) ─────────────────────────
_BG          = (10,  10,  12,  235)
_PANEL_DARK  = (18,  18,  22,  240)
_LEFT_BG     = (20,  20,  25,  220)
_TITLE_C     = (180, 165, 110, 255)
_TEXT_C      = (200, 200, 205, 255)
_DIM_C       = (90,  90,  95,  255)
_SLOT_EMPTY  = (30,  30,  36,  210)
_SLOT_HOVER  = (50,  50,  60,  230)
_SLOT_FILLED = (38,  58,  38,  230)
_SLOT_BORDER = (80,  80,  90,  255)
_SLOT_FILLED_BORDER = (80, 140, 80, 255)
_SLOT_DROP   = (100, 160, 100, 255)
_GUN_HOVER   = (40,  40,  50,  240)
_GUN_SEL     = (50,  58,  42,  240)
_HINT_BG     = (20,  18,  14,  200)

_W = 860
_H = 600
_LEFT_W   = 180
_BOTTOM_H = 140               # parts bar height
_SLOT_SZ  = 64                # attachment slot cell side
_PART_SZ  = 70                # bottom bar cell side
_GUN_SZ   = 220               # gun sprite display size


def _font(size: int, bold: bool = False) -> pygame.font.Font:
    try:
        return pygame.font.SysFont("segoeui", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size)


def _rr(surf: pygame.Surface, color, rect: pygame.Rect, r: int) -> None:
    """Draw filled rounded rect onto an SRCALPHA surface."""
    if rect.width <= 0 or rect.height <= 0:
        return
    pygame.draw.rect(surf, color, rect.inflate(-r*2, 0))
    pygame.draw.rect(surf, color, rect.inflate(0, -r*2))
    for cx, cy in [
        (rect.left  + r, rect.top    + r),
        (rect.right - r, rect.top    + r),
        (rect.left  + r, rect.bottom - r),
        (rect.right - r, rect.bottom - r),
    ]:
        pygame.draw.circle(surf, color, (cx, cy), r)


# ── Weapons that show up in the gun list ────────────────────────────────────
# Derived automatically from mod_config — any weapon with defined mod slots
# will appear in the mod UI without requiring manual changes here.
from shared.mod_config import MOD_SLOTS as _MOD_SLOTS
_type_by_value = {e.value: e for e in ItemType}
_MODDABLE: set[ItemType] = {
    _type_by_value[key]
    for key in _MOD_SLOTS
    if key in _type_by_value
}


class ModUI:
    """Full-screen gun-modification interface."""

    def __init__(self, screen_w: int, screen_h: int) -> None:
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.is_open  = False

        # Panel top-left (centred on screen)
        self.px = (screen_w - _W) // 2
        self.py = (screen_h - _H) // 2

        self._surf = pygame.Surface((_W, _H), pygame.SRCALPHA)

        # State
        self._selected_gun_idx: int = -1   # index into visible gun list
        self._gun_items: list[tuple[int, Item]] = []  # (inv_slot, Item)

        # Drag state (from bottom parts bar)
        self._drag_part_slot: int = -1     # inventory slot index being dragged
        self._drag_pos       = (0, 0)
        self._drag_surf: pygame.Surface | None = None

        # Hover
        self._hover_attach_id: str | None = None   # slot id under cursor
        self._hover_gun_idx:   int        = -1

    # ── Public ────────────────────────────────────────────────────────────────

    def open(self, inventory: "Inventory") -> None:
        self.is_open = True
        self._refresh_gun_list(inventory)
        if self._gun_items and self._selected_gun_idx < 0:
            self._selected_gun_idx = 0

    def close(self) -> None:
        self.is_open = False
        self._selected_gun_idx = -1
        self._drag_part_slot   = -1
        self._drag_surf        = None
        self._hover_attach_id  = None
        self._hover_gun_idx    = -1

    def handle_event(self, event: pygame.event.Event, inventory: "Inventory") -> bool:
        if not self.is_open:
            return False

        lx = event.pos[0] - self.px if hasattr(event, "pos") else 0
        ly = event.pos[1] - self.py if hasattr(event, "pos") else 0

        # ── Close on Esc ────────────────────────────────────────────────────
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
            return True

        # ── Mouse motion ────────────────────────────────────────────────────
        if event.type == pygame.MOUSEMOTION:
            self._hover_gun_idx   = self._gun_at(lx, ly)
            self._hover_attach_id = self._slot_at(lx, ly, inventory)
            if self._drag_part_slot >= 0:
                self._drag_pos = event.pos
            return True

        # ── Click / drag start ──────────────────────────────────────────────
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Gun list selection
            gi = self._gun_at(lx, ly)
            if gi >= 0:
                self._selected_gun_idx = gi
                return True

            # Occupied attachment slot → detach
            if self._selected_gun_idx >= 0:
                sid = self._slot_at(lx, ly, inventory)
                if sid is not None:
                    _, gun_item = self._gun_items[self._selected_gun_idx]
                    if sid in gun_item.attachments:
                        self._try_detach(sid, gun_item, inventory)
                        return True

            # Bottom parts bar → start drag
            pi = self._part_at(lx, ly, inventory)
            if pi >= 0:
                item = inventory.get_slots()[pi]
                if item is not None:
                    self._drag_part_slot = pi
                    self._drag_pos       = event.pos
                    self._drag_surf      = self._make_ghost(item)
                return True

            return True  # consume all clicks inside the panel

        # ── Drop ────────────────────────────────────────────────────────────
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._drag_part_slot >= 0:
                sid = self._slot_at(lx, ly, inventory)
                if sid is not None and self._selected_gun_idx >= 0:
                    _, gun_item = self._gun_items[self._selected_gun_idx]
                    inv_slot, att_item = self._drag_part_slot, inventory.get_slots()[self._drag_part_slot]
                    if att_item is not None:
                        self._try_attach(sid, inv_slot, att_item, gun_item, inventory)
                self._drag_part_slot = -1
                self._drag_surf      = None
            return True

        return False  # don't consume events outside

    def draw(self, screen: pygame.Surface, inventory: "Inventory") -> None:
        if not self.is_open:
            return

        self._refresh_gun_list(inventory)

        surf = self._surf
        surf.fill((0, 0, 0, 0))

        # ── Outer panel bg ──────────────────────────────────────────────────
        _rr(surf, _BG, pygame.Rect(0, 0, _W, _H), 12)

        # ── Title bar ───────────────────────────────────────────────────────
        tf = _font(14, bold=True)
        ts = tf.render("改枪台", True, _TITLE_C[:3])
        surf.blit(ts, (20, 14))
        esc_s = _font(12).render("[Esc 关闭]", True, _DIM_C[:3])
        surf.blit(esc_s, (_W - esc_s.get_width() - 16, 14))
        pygame.draw.line(surf, (40, 38, 30, 255), (0, 38), (_W, 38), 1)

        # ── Left panel: gun list ─────────────────────────────────────────────
        LEFT_TOP = 42
        LEFT_BTM = _H - _BOTTOM_H - 4
        _rr(surf, _LEFT_BG, pygame.Rect(0, LEFT_TOP, _LEFT_W, LEFT_BTM - LEFT_TOP), 8)

        gf   = _font(12, bold=True)
        ghf  = _font(11)
        gy   = LEFT_TOP + 10
        for i, (_, item) in enumerate(self._gun_items):
            row_h = 40
            row_r = pygame.Rect(6, gy, _LEFT_W - 12, row_h)
            if i == self._selected_gun_idx:
                _rr(surf, _GUN_SEL, row_r, 6)
                pygame.draw.rect(surf, (100, 140, 60, 200), row_r, 1, border_radius=6)
            elif i == self._hover_gun_idx:
                _rr(surf, _GUN_HOVER, row_r, 6)
            ns = gf.render(item.name[:18], True, _TEXT_C[:3])
            surf.blit(ns, (row_r.x + 8, row_r.y + (row_h - ns.get_height()) // 2))
            gy += row_h + 4

        pygame.draw.line(surf, (40, 38, 30, 255), (_LEFT_W, LEFT_TOP), (_LEFT_W, LEFT_BTM), 1)

        # ── Centre: gun view + attachment slots ─────────────────────────────
        cx = _LEFT_W + (_W - _LEFT_W) // 2
        cy = LEFT_TOP + (LEFT_BTM - LEFT_TOP) // 2

        if self._selected_gun_idx >= 0 and self._gun_items:
            _, gun_item = self._gun_items[self._selected_gun_idx]
            self._draw_gun_centre(surf, gun_item, cx, cy, inventory)
        else:
            hint = _font(13).render("← 从左侧选择枪支", True, _DIM_C[:3])
            surf.blit(hint, (cx - hint.get_width() // 2, cy - hint.get_height() // 2))

        # ── Bottom divider and parts bar ─────────────────────────────────────
        bar_top = _H - _BOTTOM_H
        pygame.draw.line(surf, (40, 38, 30, 255), (0, bar_top), (_W, bar_top), 1)
        label_s = _font(11).render("配件栏（拖拽安装）", True, _DIM_C[:3])
        surf.blit(label_s, (16, bar_top + 6))
        self._draw_parts_bar(surf, inventory, bar_top + 24)

        # ── Blit panel to screen ─────────────────────────────────────────────
        screen.blit(surf, (self.px, self.py))

        # ── Ghost drag cursor ───────────────────────────────────────────────
        if self._drag_part_slot >= 0 and self._drag_surf is not None:
            gw, gh = self._drag_surf.get_size()
            dx, dy = self._drag_pos
            screen.blit(self._drag_surf, (dx - gw // 2, dy - gh // 2))

    # ── Private: drawing helpers ─────────────────────────────────────────────

    def _draw_gun_centre(
        self,
        surf: pygame.Surface,
        gun_item: Item,
        cx: int,
        cy: int,
        inventory: "Inventory",
    ) -> None:
        from frontend.inventory.item_sprites import get_sprite
        # Gun sprite
        sprite = get_sprite(gun_item.item_type, _GUN_SZ)
        gun_r  = sprite.get_rect(center=(cx, cy))
        surf.blit(sprite, gun_r)

        # Attachment slots
        slots = get_mod_slots(gun_item.item_type)
        for slot_def in slots:
            sid     = slot_def["id"]
            rx, ry  = slot_def["rel_pos"]
            sx      = cx + int(rx * _GUN_SZ)
            sy      = cy + int(ry * _GUN_SZ)
            slot_r  = pygame.Rect(sx - _SLOT_SZ // 2, sy - _SLOT_SZ // 2, _SLOT_SZ, _SLOT_SZ)

            filled = sid in gun_item.attachments
            is_drop_target = (
                self._drag_part_slot >= 0 and
                self._hover_attach_id == sid and
                not filled
            )
            is_swap_target = (
                self._drag_part_slot >= 0 and
                self._hover_attach_id == sid and
                filled
            )

            if is_drop_target:
                bg = _SLOT_DROP
                bd = _SLOT_DROP
            elif is_swap_target:
                bg = (80, 80, 38, 230)   # amber tint = swap
                bd = (160, 140, 60, 255)
            elif filled:
                bg = _SLOT_FILLED
                bd = _SLOT_FILLED_BORDER
            elif self._hover_attach_id == sid:
                bg = _SLOT_HOVER
                bd = _SLOT_BORDER
            else:
                bg = _SLOT_EMPTY
                bd = _SLOT_BORDER

            _rr(surf, bg, slot_r, 6)
            pygame.draw.rect(surf, bd, slot_r, 2, border_radius=6)

            # Content
            if filled:
                att_type = ItemType(gun_item.attachments[sid])
                att_sprite = get_sprite(att_type, _SLOT_SZ - 12)
                surf.blit(att_sprite, att_sprite.get_rect(center=slot_r.center))
                # ✕ hint
                x_s = _font(9).render("点击拆除", True, (180, 100, 100))
                surf.blit(x_s, (slot_r.x + (slot_r.width - x_s.get_width()) // 2,
                                 slot_r.bottom - x_s.get_height() - 2))
            else:
                lbl = _font(10).render(slot_def["label"], True, _DIM_C[:3])
                surf.blit(lbl, (slot_r.x + (slot_r.width - lbl.get_width()) // 2,
                                 slot_r.y + (slot_r.height - lbl.get_height()) // 2))
                # Accepted icon
                if slot_def["accepts"]:
                    accepts_s = _font(9).render(
                        "/".join(slot_def["accepts"]),
                        True, (60, 60, 68),
                    )
                    surf.blit(accepts_s, (slot_r.x + 3, slot_r.bottom - accepts_s.get_height() - 2))

    def _draw_parts_bar(self, surf: pygame.Surface, inventory: "Inventory", top: int) -> None:
        """Draw draggable attachment items from inventory at the bottom."""
        from frontend.inventory.item_sprites import get_sprite
        slots  = inventory.get_slots()
        x      = 16
        ATTACH_TYPES = get_attachment_item_types()

        for inv_idx, item in enumerate(slots):
            if item is None or item.item_type not in ATTACH_TYPES:
                continue
            cell_r = pygame.Rect(x, top, _PART_SZ, _PART_SZ - 8)
            is_dragging = (inv_idx == self._drag_part_slot)
            bg = (16, 16, 20, 100) if is_dragging else _SLOT_EMPTY
            _rr(surf, bg, cell_r, 6)
            pygame.draw.rect(surf, _SLOT_BORDER, cell_r, 1, border_radius=6)

            if not is_dragging:
                sp = get_sprite(item.item_type, _PART_SZ - 18)
                surf.blit(sp, sp.get_rect(center=cell_r.center))
                nm = _font(9).render(item.name[:14], True, _TEXT_C[:3])
                surf.blit(nm, (cell_r.x + (cell_r.width - nm.get_width()) // 2,
                                cell_r.bottom - nm.get_height()))
            x += _PART_SZ + 8

        if x == 16:
            no_s = _font(12).render("背包中没有可用配件", True, _DIM_C[:3])
            surf.blit(no_s, (16, top + (_PART_SZ - 8 - no_s.get_height()) // 2))

    # ── Private: hit testing ─────────────────────────────────────────────────

    def _gun_at(self, lx: int, ly: int) -> int:
        """Return gun list index under panel-local (lx, ly), or -1."""
        LEFT_TOP = 42
        gy = LEFT_TOP + 10
        for i in range(len(self._gun_items)):
            row_r = pygame.Rect(6, gy, _LEFT_W - 12, 40)
            if row_r.collidepoint(lx, ly):
                return i
            gy += 44
        return -1

    def _slot_at(self, lx: int, ly: int, inventory: "Inventory") -> str | None:
        """Return attachment slot id under panel-local (lx, ly), or None."""
        if self._selected_gun_idx < 0 or not self._gun_items:
            return None
        _, gun_item = self._gun_items[self._selected_gun_idx]

        LEFT_TOP = 42
        LEFT_BTM = _H - _BOTTOM_H - 4
        cx = _LEFT_W + (_W - _LEFT_W) // 2
        cy = LEFT_TOP + (LEFT_BTM - LEFT_TOP) // 2

        for slot_def in get_mod_slots(gun_item.item_type):
            rx, ry = slot_def["rel_pos"]
            sx     = cx + int(rx * _GUN_SZ)
            sy     = cy + int(ry * _GUN_SZ)
            slot_r = pygame.Rect(sx - _SLOT_SZ // 2, sy - _SLOT_SZ // 2, _SLOT_SZ, _SLOT_SZ)
            if slot_r.collidepoint(lx, ly):
                return slot_def["id"]
        return None

    def _part_at(self, lx: int, ly: int, inventory: "Inventory") -> int:
        """Return inventory slot index of clicked bottom-bar cell, or -1."""
        bar_top = _H - _BOTTOM_H
        x = 16
        ATTACH_TYPES = get_attachment_item_types()
        for inv_idx, item in enumerate(inventory.get_slots()):
            if item is None or item.item_type not in ATTACH_TYPES:
                continue
            cell_r = pygame.Rect(x, bar_top + 24, _PART_SZ, _PART_SZ - 8)
            if cell_r.collidepoint(lx, ly):
                return inv_idx
            x += _PART_SZ + 8
        return -1

    # ── Private: attachment logic ────────────────────────────────────────────

    def _try_attach(
        self,
        slot_id: str,
        inv_slot: int,
        att_item: Item,
        gun_item: Item,
        inventory: "Inventory",
    ) -> None:
        """Install att_item into slot_id on gun_item; consume from inventory.

        Operation order matters when inventory is full:
          1. Remove the NEW attachment from inventory first  → frees inv_slot
          2. Return OLD attachment to inventory (now guaranteed space exists)
          3. Install new attachment in the gun
        """
        slots = get_mod_slots(gun_item.item_type)
        slot_def = next((s for s in slots if s["id"] == slot_id), None)
        if slot_def is None:
            return
        if not slot_accepts(slot_def, att_item.item_type):
            return

        # Step 1: free up inv_slot by removing the dragged item first
        inventory.remove_item(inv_slot)

        # Step 2: return old attachment to now-available inventory (always succeeds)
        if slot_id in gun_item.attachments:
            old_type = ItemType(gun_item.attachments[slot_id])
            inventory.add_item(Item(old_type, 1))

        # Step 3: install new attachment
        gun_item.attachments[slot_id] = att_item.item_type.value
        self._refresh_gun_list(inventory)

    def _try_detach(
        self,
        slot_id: str,
        gun_item: Item,
        inventory: "Inventory",
    ) -> None:
        """Remove the attachment in slot_id and return it to inventory."""
        if slot_id not in gun_item.attachments:
            return
        val      = gun_item.attachments.pop(slot_id)
        old_type = ItemType(val)
        inventory.add_item(Item(old_type, 1))

    # ── Private: helpers ─────────────────────────────────────────────────────

    def _refresh_gun_list(self, inventory: "Inventory") -> None:
        """Rebuild the list of moddable guns currently in inventory."""
        self._gun_items = [
            (i, item)
            for i, item in enumerate(inventory.get_slots())
            if item is not None and item.item_type in _MODDABLE
        ]
        # Clamp selection
        if self._selected_gun_idx >= len(self._gun_items):
            self._selected_gun_idx = len(self._gun_items) - 1

    def _make_ghost(self, item: Item) -> pygame.Surface:
        from frontend.inventory.item_sprites import get_sprite
        size = 52
        ghost = pygame.Surface((size, size), pygame.SRCALPHA)
        _rr(ghost, (60, 60, 68, 160), pygame.Rect(0, 0, size, size), 6)
        sp = get_sprite(item.item_type, size - 12)
        ghost.blit(sp, sp.get_rect(center=(size // 2, size // 2)))
        return ghost
