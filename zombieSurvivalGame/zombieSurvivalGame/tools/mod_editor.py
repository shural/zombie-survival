#!/usr/bin/env python3
"""
tools/mod_editor.py — 改枪插槽可视化编辑器

用法：
    cd /Users/xiong/zombieSurvivalGame
    source .venv/bin/activate
    python tools/mod_editor.py

功能：
  - 左侧：枪支列表，点击切换
  - 中央：枪支精灵图 + 插槽方块（左键拖拽重定位，右键删除）
  - 右侧：选中插槽属性编辑 / 新增插槽表单
  - Ctrl+S 保存至 shared/config/mods.json
  - Ctrl+Z 单级撤销
"""
from __future__ import annotations

import copy
import json
import math
import os
import sys
from pathlib import Path

# ── Adjust sys.path so we can import shared.* ─────────────────────────────
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import pygame
import pygame.gfxdraw

# ---------------------------------------------------------------------------
# Load mods.json (raw, preserve comment keys)
# ---------------------------------------------------------------------------
_CONFIG_PATH = _ROOT / "shared" / "config" / "mods.json"


def _load_raw() -> dict:
    with _CONFIG_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _save_raw(data: dict) -> None:
    with _CONFIG_PATH.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[ModEditor] Saved → {_CONFIG_PATH}")


# ---------------------------------------------------------------------------
# Gun sprite helper (reuse item_sprites if available)
# ---------------------------------------------------------------------------
def _get_sprite(weapon_key: str, size: int) -> pygame.Surface:
    """Return a scaled sprite surface for a weapon key, or a placeholder."""
    try:
        from shared.item import ItemType
        from frontend.inventory.item_sprites import get_sprite
        it = ItemType(weapon_key)
        return get_sprite(it, size)
    except Exception:
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        surf.fill((50, 50, 60, 180))
        f = pygame.font.Font(None, max(14, size // 5))
        lbl = f.render(weapon_key[:8], True, (160, 160, 170))
        surf.blit(lbl, lbl.get_rect(center=(size // 2, size // 2)))
        return surf


# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
_BG         = (14,  14,  18)
_PANEL_L    = (20,  20,  26)
_PANEL_R    = (18,  18,  24)
_CENTRE_BG  = (12,  12,  16)
_TITLE_C    = (180, 165, 110)
_TEXT_C     = (200, 200, 205)
_DIM_C      = (90,  90,  95)
_SEL_BG     = (50,  58,  42)
_HOVER_BG   = (35,  35,  44)
_SLOT_DEF   = (30,  30,  40,  200)
_SLOT_SEL   = (60,  90,  60,  220)
_SLOT_HOV   = (50,  50,  70,  210)
_SLOT_DRAG  = (80, 110,  80,  230)
_SLOT_BD    = (80,  80,  90)
_SLOT_BD_S  = (100, 160, 100)
_INPUT_BG   = (22,  22,  30)
_INPUT_ACT  = (28,  28,  42)
_INPUT_BD   = (60,  60,  72)
_INPUT_ACT_BD = (80, 130, 100)
_BTN_ADD    = (40,  90,  55)
_BTN_DEL    = (90,  40,  40)
_BTN_SAVE   = (40,  70, 100)
_BTN_UNDO   = (70,  60,  40)
_BTN_HOV    = (200, 200, 200)

# ---------------------------------------------------------------------------
# Layout constants
# ---------------------------------------------------------------------------
_W         = 980
_H         = 660
_LEFT_W    = 170
_RIGHT_W   = 240
_CENTRE_W  = _W - _LEFT_W - _RIGHT_W  # 570
_GUN_SZ    = 240
_SLOT_SZ   = 52
_TITLE_H   = 38

_FONT_CACHE: dict = {}

# macOS / Linux CJK font candidates (tried in order)
_CJK_FONT_PATHS = [
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode MS.ttf",
    # Windows
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simsun.ttc",
]

_BASE_FONT_PATH: str | None = None


def _find_cjk_font() -> str | None:
    global _BASE_FONT_PATH
    if _BASE_FONT_PATH is not None:
        return _BASE_FONT_PATH
    for p in _CJK_FONT_PATHS:
        if os.path.exists(p):
            _BASE_FONT_PATH = p
            return p
    return None


def _font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    if key not in _FONT_CACHE:
        path = _find_cjk_font()
        if path:
            try:
                _FONT_CACHE[key] = pygame.font.Font(path, size)
                return _FONT_CACHE[key]
            except Exception:
                pass
        # Fallback: SysFont (may not support CJK on all platforms)
        try:
            _FONT_CACHE[key] = pygame.font.SysFont(
                "pingfang sc,microsoftyahei,noto sans cjk sc,segoeui,arial", size, bold=bold
            )
        except Exception:
            _FONT_CACHE[key] = pygame.font.Font(None, size)
    return _FONT_CACHE[key]


def _rr(surf: pygame.Surface, color, rect: pygame.Rect, r: int = 6) -> None:
    if rect.width <= 0 or rect.height <= 0:
        return
    tmp = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    c4 = color if len(color) == 4 else (*color, 255)
    pygame.draw.rect(tmp, c4, (0, 0, rect.width, rect.height), border_radius=r)
    surf.blit(tmp, rect.topleft)


def _rrb(surf: pygame.Surface, color, rect: pygame.Rect, width: int = 1, r: int = 6) -> None:
    pygame.draw.rect(surf, color, rect, width, border_radius=r)


# ---------------------------------------------------------------------------
# Input box helper
# ---------------------------------------------------------------------------
class InputBox:
    """Single-line text input widget."""

    def __init__(self, rect: pygame.Rect, placeholder: str = "", value: str = ""):
        self.rect        = rect
        self.placeholder = placeholder
        self.text        = value
        self.active      = False
        self.cursor_tick = 0

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True if consumed."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
            return self.active
        if event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE):
                self.active = False
            else:
                if event.unicode and event.unicode.isprintable():
                    self.text += event.unicode
            return True
        return False

    def draw(self, surf: pygame.Surface) -> None:
        bg  = _INPUT_ACT if self.active else _INPUT_BG
        bd  = _INPUT_ACT_BD if self.active else _INPUT_BD
        _rr(surf, bg, self.rect, 4)
        _rrb(surf, bd, self.rect, 1, 4)
        f   = _font(11)
        if self.text:
            ts = f.render(self.text, True, _TEXT_C)
        else:
            ts = f.render(self.placeholder, True, _DIM_C)
        clip_rect = self.rect.inflate(-6, 0)
        surf.set_clip(clip_rect)
        surf.blit(ts, (self.rect.x + 4, self.rect.y + (self.rect.height - ts.get_height()) // 2))
        surf.set_clip(None)
        # Cursor
        if self.active:
            self.cursor_tick += 1
            if (self.cursor_tick // 20) % 2 == 0:
                tw = f.size(self.text)[0]
                cx = min(self.rect.x + 4 + tw, self.rect.right - 4)
                cy = self.rect.y + 4
                pygame.draw.line(surf, _TEXT_C, (cx, cy), (cx, self.rect.bottom - 4), 1)


def _btn(surf: pygame.Surface, rect: pygame.Rect, label: str, color, hover: bool) -> None:
    c = tuple(min(255, v + 30) for v in color) if hover else color
    _rr(surf, c, rect, 5)
    f  = _font(11, bold=True)
    ts = f.render(label, True, (230, 230, 230))
    surf.blit(ts, ts.get_rect(center=rect.center))


# ---------------------------------------------------------------------------
# Main editor
# ---------------------------------------------------------------------------
class ModEditor:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("改枪插槽编辑器  |  Ctrl+S 保存  Ctrl+Z 撤销")
        self._screen = pygame.display.set_mode((_W, _H), pygame.RESIZABLE)
        self._clock  = pygame.time.Clock()

        # Raw data
        self._raw: dict = _load_raw()
        self._weapons_raw: dict = self._raw["weapons"]  # mutable reference

        # Working copies per weapon
        self._weapon_keys: list[str] = list(self._weapons_raw.keys())
        self._selected_weapon: str   = self._weapon_keys[0] if self._weapon_keys else ""

        # Slot working copy; list of dicts with string accepts for editing
        self._slots: list[dict]      = []
        self._selected_slot: int     = -1       # index in _slots, for right panel

        # Drag
        self._drag_idx: int          = -1
        self._drag_offset: tuple     = (0, 0)   # pixel offset from slot centre to mouse

        # Undo
        self._undo_snap: list | None = None     # single-level undo (copy of _slots)

        # Right-panel input boxes (rebuilt on slot selection)
        self._ip_id:     InputBox | None = None
        self._ip_label:  InputBox | None = None
        self._ip_accepts:InputBox | None = None

        # New-slot input boxes (persistent)
        self._np_id:     InputBox | None = None
        self._np_label:  InputBox | None = None
        self._np_accepts:InputBox | None = None

        # Hover tracking
        self._hover_gun:  int = -1
        self._hover_slot: int = -1
        self._hover_btn:  str = ""

        # Saved flash timer
        self._saved_timer: int = 0

        self._load_weapon(self._selected_weapon)

    # ── Data helpers ─────────────────────────────────────────────────────────

    def _load_weapon(self, key: str) -> None:
        self._selected_weapon = key
        raw_slots = self._weapons_raw.get(key, [])
        self._slots = []
        for s in raw_slots:
            self._slots.append({
                "id":      s["id"],
                "label":   s["label"],
                "accepts": ",".join(s["accepts"]),   # str for editing
                "rel_pos": list(s["rel_pos"]),
            })
        self._selected_slot = -1
        self._drag_idx      = -1
        self._undo_snap     = None
        self._rebuild_inputs()

    def _commit_slots(self) -> None:
        """Write working _slots back into _weapons_raw."""
        out = []
        for s in self._slots:
            accepts_list = [a.strip() for a in s["accepts"].split(",") if a.strip()]
            out.append({
                "id":      s["id"],
                "label":   s["label"],
                "accepts": accepts_list,
                "rel_pos": s["rel_pos"],
            })
        self._weapons_raw[self._selected_weapon] = out

    def _push_undo(self) -> None:
        self._undo_snap = copy.deepcopy(self._slots)

    def _undo(self) -> None:
        if self._undo_snap is not None:
            self._slots     = self._undo_snap
            self._undo_snap = None
            self._selected_slot = -1
            self._rebuild_inputs()

    def _save(self) -> None:
        self._commit_slots()
        _save_raw(self._raw)
        self._saved_timer = 120

    # ── Layout: pixel regions ─────────────────────────────────────────────────

    @property
    def _W(self) -> int: return self._screen.get_width()
    @property
    def _H(self) -> int: return self._screen.get_height()

    def _left_rect(self) -> pygame.Rect:
        return pygame.Rect(0, _TITLE_H, _LEFT_W, self._H - _TITLE_H)

    def _centre_rect(self) -> pygame.Rect:
        return pygame.Rect(_LEFT_W, _TITLE_H,
                           self._W - _LEFT_W - _RIGHT_W,
                           self._H - _TITLE_H)

    def _right_rect(self) -> pygame.Rect:
        return pygame.Rect(self._W - _RIGHT_W, _TITLE_H,
                           _RIGHT_W, self._H - _TITLE_H)

    def _centre_cx(self) -> int:
        cr = self._centre_rect()
        return cr.x + cr.width  // 2

    def _centre_cy(self) -> int:
        cr = self._centre_rect()
        return cr.y + cr.height // 2

    def _slot_px(self, slot: dict) -> tuple[int, int]:
        rx, ry = slot["rel_pos"]
        return (
            self._centre_cx() + int(rx * _GUN_SZ),
            self._centre_cy() + int(ry * _GUN_SZ),
        )

    def _px_to_rel(self, px: int, py: int) -> list[float]:
        dx = (px - self._centre_cx()) / _GUN_SZ
        dy = (py - self._centre_cy()) / _GUN_SZ
        return [round(dx, 3), round(dy, 3)]

    def _slot_rect(self, slot: dict) -> pygame.Rect:
        sx, sy = self._slot_px(slot)
        return pygame.Rect(sx - _SLOT_SZ // 2, sy - _SLOT_SZ // 2, _SLOT_SZ, _SLOT_SZ)

    def _slot_at(self, x: int, y: int) -> int:
        """Return slot index at screen pos, or -1."""
        for i, s in enumerate(self._slots):
            if self._slot_rect(s).collidepoint(x, y):
                return i
        return -1

    # ── Input-box rebuild ────────────────────────────────────────────────────

    def _rebuild_inputs(self) -> None:
        rr   = self._right_rect()
        rx   = rr.x + 10
        IW   = rr.width - 20
        IH   = 22

        if self._selected_slot >= 0 and self._selected_slot < len(self._slots):
            s = self._slots[self._selected_slot]
            y0 = rr.y + 90
            self._ip_id      = InputBox(pygame.Rect(rx, y0,      IW, IH), value=s["id"])
            self._ip_label   = InputBox(pygame.Rect(rx, y0 + 34, IW, IH), value=s["label"])
            self._ip_accepts = InputBox(pygame.Rect(rx, y0 + 68, IW, IH), value=s["accepts"])
        else:
            self._ip_id = self._ip_label = self._ip_accepts = None

        # New-slot row (always at bottom of right panel)
        y_new = rr.y + rr.height - 150
        self._np_id      = InputBox(pygame.Rect(rx, y_new,      IW, IH), placeholder="id (英文)")
        self._np_label   = InputBox(pygame.Rect(rx, y_new + 34, IW, IH), placeholder="标签")
        self._np_accepts = InputBox(pygame.Rect(rx, y_new + 68, IW, IH), placeholder="accepts (逗号隔开)")

    # ── Main loop ─────────────────────────────────────────────────────────────

    def run(self) -> None:
        running = True
        while running:
            self._clock.tick(60)
            for event in pygame.event.get():
                if not self._handle_event(event):
                    running = False
                    break
            if not running:
                break
            self._draw()
            pygame.display.flip()
            if self._saved_timer > 0:
                self._saved_timer -= 1

    # ── Event handling ────────────────────────────────────────────────────────

    def _handle_event(self, event: pygame.event.Event) -> bool:
        """Return False to quit."""
        if event.type == pygame.QUIT:
            pygame.quit()
            return False

        # Window resize → rebuild input boxes
        if event.type == pygame.VIDEORESIZE:
            self._rebuild_inputs()
            return True

        # ── Keyboard ─────────────────────────────────────────────────────────
        if event.type == pygame.KEYDOWN:
            mods = pygame.key.get_mods()
            if event.key == pygame.K_s and (mods & pygame.KMOD_CTRL):
                self._save()
                return True
            if event.key == pygame.K_z and (mods & pygame.KMOD_CTRL):
                self._undo()
                return True

        # Route keypresses to active input box first
        for box in self._all_inputs():
            if box and box.active:
                if box.handle_event(event):
                    # Sync input values back to slot data
                    self._sync_inputs_to_slot()
                    return True

        # ── Mouse motion ─────────────────────────────────────────────────────
        if event.type == pygame.MOUSEMOTION:
            mx, my = event.pos
            self._hover_gun  = self._gun_at(mx, my)
            if self._drag_idx >= 0:
                # Live drag: update rel_pos
                new_rel = self._px_to_rel(
                    mx - self._drag_offset[0],
                    my - self._drag_offset[1],
                )
                self._slots[self._drag_idx]["rel_pos"] = new_rel
            else:
                self._hover_slot = self._slot_at(mx, my)
            self._hover_btn = self._btn_at(mx, my)
            return True

        # ── Mouse button down ─────────────────────────────────────────────────
        if event.type == pygame.MOUSEBUTTONDOWN:
            mx, my = event.pos

            # Deactivate all inputs if click outside
            for box in self._all_inputs():
                if box:
                    box.handle_event(event)

            # Gun list click
            gi = self._gun_at(mx, my)
            if gi >= 0:
                if event.button == 1:
                    self._commit_slots()
                    self._load_weapon(self._weapon_keys[gi])
                return True

            # Slot in centre
            si = self._slot_at(mx, my)
            if si >= 0:
                if event.button == 1:
                    # Select & start drag
                    self._push_undo()
                    sr = self._slot_rect(self._slots[si])
                    self._drag_idx    = si
                    self._drag_offset = (mx - sr.centerx, my - sr.centery)
                    if self._selected_slot != si:
                        self._selected_slot = si
                        self._rebuild_inputs()
                elif event.button == 3:
                    # Right-click → delete
                    self._push_undo()
                    self._slots.pop(si)
                    if self._selected_slot >= len(self._slots):
                        self._selected_slot = len(self._slots) - 1
                    self._rebuild_inputs()
                return True

            # Buttons
            btn = self._btn_at(mx, my)
            if event.button == 1:
                if btn == "save":
                    self._save()
                elif btn == "undo":
                    self._undo()
                elif btn == "update":
                    self._sync_inputs_to_slot()
                elif btn == "delete_slot":
                    if self._selected_slot >= 0:
                        self._push_undo()
                        self._slots.pop(self._selected_slot)
                        self._selected_slot = -1
                        self._rebuild_inputs()
                elif btn == "add_slot":
                    self._add_slot()
            return True

        # ── Mouse button up ───────────────────────────────────────────────────
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._drag_idx >= 0:
                # Clamp rel_pos to reasonable range
                s = self._slots[self._drag_idx]
                s["rel_pos"][0] = max(-1.0, min(1.0, s["rel_pos"][0]))
                s["rel_pos"][1] = max(-1.0, min(1.0, s["rel_pos"][1]))
                self._drag_idx  = -1
            return True

        return True

    def _all_inputs(self) -> list:
        boxes = [self._ip_id, self._ip_label, self._ip_accepts,
                 self._np_id, self._np_label, self._np_accepts]
        return boxes

    def _sync_inputs_to_slot(self) -> None:
        if self._selected_slot >= 0 and self._selected_slot < len(self._slots):
            s = self._slots[self._selected_slot]
            if self._ip_id:      s["id"]      = self._ip_id.text
            if self._ip_label:   s["label"]   = self._ip_label.text
            if self._ip_accepts: s["accepts"]  = self._ip_accepts.text

    def _add_slot(self) -> None:
        sid     = (self._np_id.text      if self._np_id      else "").strip()
        label   = (self._np_label.text   if self._np_label   else "").strip()
        accepts = (self._np_accepts.text if self._np_accepts  else "").strip()
        if not sid:
            return
        self._push_undo()
        self._slots.append({
            "id":      sid,
            "label":   label or sid,
            "accepts": accepts,
            "rel_pos": [0.0, 0.0],
        })
        # Clear new-slot fields
        if self._np_id:      self._np_id.text      = ""
        if self._np_label:   self._np_label.text   = ""
        if self._np_accepts: self._np_accepts.text = ""
        # Select the new slot
        self._selected_slot = len(self._slots) - 1
        self._rebuild_inputs()

    # ── Button hit testing ────────────────────────────────────────────────────

    def _btn_rects(self) -> dict[str, pygame.Rect]:
        rr = self._right_rect()
        rx = rr.x + 10
        w2 = (rr.width - 26) // 2
        rects = {}
        # Title bar buttons
        rects["save"] = pygame.Rect(self._W - 180, 6, 80, 26)
        rects["undo"] = pygame.Rect(self._W - 93,  6, 80, 26)
        # Selected slot actions
        if self._selected_slot >= 0:
            y0 = rr.y + 90 + 140
            rects["update"]     = pygame.Rect(rx,          y0, w2, 26)
            rects["delete_slot"]= pygame.Rect(rx + w2 + 6, y0, w2, 26)
        # Add slot button
        y_new = rr.y + rr.height - 150
        rects["add_slot"] = pygame.Rect(rx, y_new + 102 + 28, rr.width - 20, 26)
        return rects

    def _btn_at(self, x: int, y: int) -> str:
        for name, r in self._btn_rects().items():
            if r.collidepoint(x, y):
                return name
        return ""

    # ── Gun list hit testing ──────────────────────────────────────────────────

    def _gun_list_y(self, i: int) -> int:
        return _TITLE_H + 12 + i * 44

    def _gun_at(self, x: int, y: int) -> int:
        if x >= _LEFT_W:
            return -1
        for i in range(len(self._weapon_keys)):
            r = pygame.Rect(4, self._gun_list_y(i), _LEFT_W - 8, 40)
            if r.collidepoint(x, y):
                return i
        return -1

    # ── Drawing ───────────────────────────────────────────────────────────────

    def _draw(self) -> None:
        screen = self._screen
        screen.fill(_BG)

        self._draw_title(screen)
        self._draw_left(screen)
        self._draw_centre(screen)
        self._draw_right(screen)

    def _draw_title(self, surf: pygame.Surface) -> None:
        # Title bar background
        pygame.draw.rect(surf, (16, 16, 22), (0, 0, self._W, _TITLE_H))
        pygame.draw.line(surf, (40, 38, 30), (0, _TITLE_H - 1), (self._W, _TITLE_H - 1), 1)

        tf = _font(14, bold=True)
        ts = tf.render("改枪插槽编辑器", True, _TITLE_C)
        surf.blit(ts, (16, (_TITLE_H - ts.get_height()) // 2))

        # Save / Undo buttons
        btns = self._btn_rects()
        if "save" in btns:
            label = "✓ 已保存" if self._saved_timer > 0 else "💾 保存"
            color = (30, 80, 50) if self._saved_timer > 0 else _BTN_SAVE
            _btn(surf, btns["save"], label, color, self._hover_btn == "save")
        if "undo" in btns:
            _btn(surf, btns["undo"], "↩ 撤销", _BTN_UNDO, self._hover_btn == "undo")

    def _draw_left(self, surf: pygame.Surface) -> None:
        lr = self._left_rect()
        pygame.draw.rect(surf, _PANEL_L, lr)
        pygame.draw.line(surf, (35, 33, 28), (lr.right - 1, lr.top), (lr.right - 1, lr.bottom), 1)

        hf  = _font(11, bold=True)
        hs  = hf.render("枪支列表", True, _TITLE_C)
        surf.blit(hs, (10, _TITLE_H + 6))

        gf = _font(12)
        for i, key in enumerate(self._weapon_keys):
            gy = self._gun_list_y(i)
            r  = pygame.Rect(4, gy, _LEFT_W - 8, 40)
            if key == self._selected_weapon:
                _rr(surf, _SEL_BG, r, 6)
                _rrb(surf, (90, 130, 60), r, 1, 6)
            elif i == self._hover_gun:
                _rr(surf, _HOVER_BG, r, 6)
            label = key.replace("_", " ").upper()
            ls = gf.render(label, True, _TEXT_C)
            surf.blit(ls, (r.x + 8, r.y + (r.height - ls.get_height()) // 2))

    def _draw_centre(self, surf: pygame.Surface) -> None:
        cr = self._centre_rect()
        pygame.draw.rect(surf, _CENTRE_BG, cr)

        cx, cy = self._centre_cx(), self._centre_cy()

        # Cross-hair guide
        guide_col = (30, 30, 40)
        pygame.draw.line(surf, guide_col, (cr.x, cy), (cr.right, cy), 1)
        pygame.draw.line(surf, guide_col, (cx, cr.y), (cx, cr.bottom), 1)

        # Gun sprite
        try:
            spr = _get_sprite(self._selected_weapon, _GUN_SZ)
            surf.blit(spr, spr.get_rect(center=(cx, cy)))
        except Exception:
            pass

        # Slot bounding box (ghost)
        hw = _GUN_SZ // 2
        ghost_r = pygame.Rect(cx - hw, cy - hw, _GUN_SZ, _GUN_SZ)
        pygame.draw.rect(surf, (28, 28, 38), ghost_r, 1, border_radius=4)

        # Slots
        for i, s in enumerate(self._slots):
            sr = self._slot_rect(s)
            is_dragging = (i == self._drag_idx)
            is_selected = (i == self._selected_slot)
            is_hover    = (i == self._hover_slot and self._drag_idx < 0)

            if is_dragging:
                bg = _SLOT_DRAG;  bd = _SLOT_BD_S
            elif is_selected:
                bg = _SLOT_SEL;   bd = _SLOT_BD_S
            elif is_hover:
                bg = _SLOT_HOV;   bd = _SLOT_BD
            else:
                bg = _SLOT_DEF;   bd = _SLOT_BD

            _rr(surf, bg, sr, 6)
            _rrb(surf, bd, sr, 2, 6)

            sf = _font(10)
            lbl = sf.render(s["label"] or s["id"], True, _TEXT_C)
            surf.blit(lbl, lbl.get_rect(center=sr.center))

            # Slot index badge
            bf = _font(9)
            bs = bf.render(str(i + 1), True, _DIM_C)
            surf.blit(bs, (sr.x + 3, sr.y + 3))

            # rel_pos hint below
            pf  = _font(9)
            pos_s = pf.render(f"({s['rel_pos'][0]:.2f},{s['rel_pos'][1]:.2f})", True, _DIM_C)
            surf.blit(pos_s, pos_s.get_rect(centerx=sr.centerx, top=sr.bottom + 2))

        # Hint
        hint_f = _font(10)
        hints = "左键拖动插槽 · 右键删除插槽 · 点击选中后可在右侧编辑属性"
        hs = hint_f.render(hints, True, _DIM_C)
        surf.blit(hs, (cr.x + (cr.width - hs.get_width()) // 2, cr.bottom - 20))

    def _draw_right(self, surf: pygame.Surface) -> None:
        rr = self._right_rect()
        pygame.draw.rect(surf, _PANEL_R, rr)
        pygame.draw.line(surf, (35, 33, 28), (rr.x, rr.top), (rr.x, rr.bottom), 1)

        rx  = rr.x + 10
        ff  = _font(11)
        fh  = _font(11, bold=True)
        df  = _font(10)

        y   = rr.y + 10

        # ── Selected slot properties ─────────────────────────────────────────
        h1 = fh.render("▌ 插槽属性", True, _TITLE_C)
        surf.blit(h1, (rx, y)); y += 26

        if self._selected_slot >= 0 and self._selected_slot < len(self._slots):
            # Sync current values from slot into inputs if not actively editing
            s = self._slots[self._selected_slot]

            def label_input(surf, y, lbl, box):
                ls = df.render(lbl, True, _DIM_C)
                surf.blit(ls, (rx, y))
                if box:
                    box.rect.y = y + 14
                    box.rect.x = rx
                    box.draw(surf)
                return y + 40

            y = label_input(surf, y, "ID（英文）", self._ip_id)
            y = label_input(surf, y, "标签（中文）", self._ip_label)
            y = label_input(surf, y, "接受配件（逗号分隔）", self._ip_accepts)

            y += 6
            btns = self._btn_rects()
            if "update" in btns:
                btns["update"] = pygame.Rect(rx, y, (rr.width - 26) // 2, 26)
                _btn(surf, btns["update"], "✓ 更新", (35, 70, 45), self._hover_btn == "update")
            if "delete_slot" in btns:
                btns["delete_slot"] = pygame.Rect(rx + (rr.width - 26) // 2 + 6, y,
                                                  (rr.width - 26) // 2, 26)
                _btn(surf, btns["delete_slot"], "✕ 删除槽", _BTN_DEL, self._hover_btn == "delete_slot")
            y += 34
        else:
            ns = ff.render("（未选中插槽）", True, _DIM_C)
            surf.blit(ns, (rx, y)); y += 30

        # ── Divider ──────────────────────────────────────────────────────────
        pygame.draw.line(surf, (35, 35, 46), (rr.x + 6, y + 10), (rr.right - 6, y + 10), 1)
        y += 22

        # ── New slot form (anchored to bottom) ────────────────────────────────
        y_new = rr.bottom - 180
        h2 = fh.render("▌ 新增插槽", True, _TITLE_C)
        surf.blit(h2, (rx, y_new)); y_new += 24

        def label_new(surf, y, lbl, box):
            ls = df.render(lbl, True, _DIM_C)
            surf.blit(ls, (rx, y))
            if box:
                box.rect.y = y + 14
                box.rect.x = rx
                box.draw(surf)
            return y + 40

        y_new = label_new(surf, y_new, "ID", self._np_id)
        y_new = label_new(surf, y_new, "标签", self._np_label)
        y_new = label_new(surf, y_new, "接受配件", self._np_accepts)

        btns = self._btn_rects()
        if "add_slot" in btns:
            add_r = pygame.Rect(rx, y_new + 4, rr.width - 20, 28)
            _btn(surf, add_r, "+ 新增插槽", _BTN_ADD, self._hover_btn == "add_slot")

        # Slot count info
        cf = _font(10)
        cs = cf.render(f"当前武器插槽数: {len(self._slots)}", True, _DIM_C)
        surf.blit(cs, (rx, rr.bottom - 20))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    editor = ModEditor()
    editor.run()


if __name__ == "__main__":
    main()
