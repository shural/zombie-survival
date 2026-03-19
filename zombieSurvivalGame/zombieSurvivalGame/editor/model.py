"""
editor/model.py — Data model, constants and spatial helpers.

Owns:
  • Layout / colour constants
  • Coordinate helpers  (w2s, s2w, snap_to_grid, …)
  • Wall data class
  • EditorState (all drawing / undo state)
  • EndpointDrag (unified deferred-drag state machine)
  • find_nearest_* spatial query functions
"""

import datetime
import json
import math
import os
import sys
from dataclasses import dataclass

import pygame

# ── Platform modifier key (⌘ on Mac, Ctrl elsewhere) ─────────────────────────
_IS_MAC    = sys.platform == 'darwin'
_MOD_KEY   = pygame.KMOD_META if _IS_MAC else pygame.KMOD_CTRL
_MOD_LABEL = '⌘' if _IS_MAC else 'Ctrl'

# ── Paths ─────────────────────────────────────────────────────────────────────
# __file__ lives inside editor/, so go up one level to reach the project root.
_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDINGS_DIR  = os.path.join(_DIR, 'shared', 'config', 'buildings')
TEXTURES_DIR   = os.path.join(_DIR, 'frontend', 'assets', 'textures')
BUILDINGS_JSON = os.path.join(_DIR, 'shared', 'config', 'buildings.json')

# ── Layout ────────────────────────────────────────────────────────────────────
WIN_W,  WIN_H  = 1280, 848
MENU_H         = 28
PANEL_W        = 90
CANVAS_W       = WIN_W - PANEL_W
STATUS_H       = 36
GRID_SMALL     = 36          # 1 m = 36 px
GRID_LARGE     = 36 * 5      # 5 m major line
SNAP_RADIUS    = 14          # screen px for endpoint snap

# ── Colours ───────────────────────────────────────────────────────────────────
BG           = (18, 20, 28)
GRID_DIM     = (30, 32, 42)
GRID_BRIGHT  = (50, 54, 68)
PANEL_BG     = (22, 26, 36)
PANEL_BORDER = (45, 50, 68)
BTN_BG       = (30, 34, 50)
BTN_HOVER    = (42, 48, 70)
BTN_ACTIVE   = (60, 90, 140)
BTN_TEXT     = (180, 190, 160)
BTN_TEXT_ACT = (230, 240, 200)

WALL_COL       = (160, 200, 140)
WALL_SEL_COL   = (255, 220, 80)
WALL_HOVER_COL = (200, 230, 200)
PREVIEW_COL    = (100, 180, 100)
ENDPOINT_COL   = (255, 240, 180)
SNAP_COL       = (255, 160, 60)
FLOOR_COL      = (60, 110, 180)
FLOOR_V_COL    = (80, 150, 220)
DOOR_COL       = (255, 100, 80)
DOOR_SEL_COL   = (255, 60, 40)
RULER_COL      = (120, 140, 100)
STATUS_COL     = (100, 110, 90)


# ── Coordinate helpers ────────────────────────────────────────────────────────

def _canvas_cy():
    """Screen-Y of the canvas vertical centre (excludes menu bar and status bar)."""
    return MENU_H + (WIN_H - MENU_H - STATUS_H) / 2

def w2s(wx, wy, cam_x, cam_y, zoom):
    return (int((wx - cam_x) * zoom + CANVAS_W / 2),
            int((wy - cam_y) * zoom + _canvas_cy()))

def s2w(sx, sy, cam_x, cam_y, zoom):
    return ((sx - CANVAS_W / 2) / zoom + cam_x,
            (sy - _canvas_cy()) / zoom + cam_y)

def snap_to_grid(wx, wy, grid=GRID_SMALL):
    return round(wx / grid) * grid, round(wy / grid) * grid

def dist_pt_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx*dx + dy*dy
    if l2 < 1e-9:
        return math.hypot(px - ax, py - ay), ax, ay
    t  = max(0.0, min(1.0, ((px - ax)*dx + (py - ay)*dy) / l2))
    cx_, cy_ = ax + t*dx, ay + t*dy
    return math.hypot(px - cx_, py - cy_), cx_, cy_

def on_canvas(mx, my):
    """True if screen point is inside the drawing canvas (below menu bar, above status)."""
    return mx < CANVAS_W and MENU_H <= my < WIN_H - STATUS_H


# ── Data model ────────────────────────────────────────────────────────────────

class Wall:
    _id_counter = 0
    def __init__(self, x1, y1, x2, y2, color=None, texture=None, thickness=None):
        Wall._id_counter += 1
        self.id      = Wall._id_counter
        self.x1, self.y1 = float(x1), float(y1)
        self.x2, self.y2 = float(x2), float(y2)
        self.doors:             list[dict]   = []
        self.color:             tuple | None = color
        self.texture:           str   | None = texture
        self.texture_mode:      str   | None = None
        self.texture_uv:        list  | None = None
        self.thickness_override: float | None = thickness

    def length(self):
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    def world_pt(self, offset):
        return (self.x1 + (self.x2 - self.x1)*offset,
                self.y1 + (self.y2 - self.y1)*offset)


# Tools
TOOLS = [
    ('wall',   'W', '🖊', 'Wall'),
    ('floor',  'F', '⬜', 'Floor'),
    ('door',   'D', '🚪', 'Door'),
    ('select', 'V', '✋', 'Select'),
    ('erase',  'E', '🗑', 'Erase'),
]
TOOL_KEYS = {letter: name for name, letter, _, _ in TOOLS}


# ── Unified endpoint drag state machine ───────────────────────────────────────

@dataclass
class EndpointDrag:
    """
    Single deferred-drag state for both wall endpoints and floor vertices.

    Created on MOUSEBUTTONDOWN when a hit is detected.
    Updated in MOUSEMOTION (threshold check → moved flag → live coordinate update).
    Consumed and cleared on MOUSEBUTTONUP (short-press semantics vs confirmed drag).

    kind='wall'  → wall / ep_idx carry the target
    kind='floor' → fv_idx carries the target
    """
    kind:     str    # 'wall' | 'floor'
    press_wx: float  # world-space X at press time
    press_wy: float  # world-space Y at press time
    moved:    bool  = False   # True once 4-world-unit threshold exceeded
    # wall endpoint fields (kind='wall')
    wall:     object = None   # Wall object
    ep_idx:   int    = None   # 1 = start endpoint, 2 = end endpoint
    # floor vertex fields (kind='floor')
    fv_idx:   int    = None   # index into state.floor_vertices


# ── EditorState ───────────────────────────────────────────────────────────────

class EditorState:
    def __init__(self):
        self.walls:          list[Wall] = []
        self.floor_vertices: list[list[tuple]] = []  # list of polygons; last is in-progress when floor_drawing=True
        self.selected_wall:  Wall | None = None
        self.selected_door:  tuple | None = None
        self.tool:           str  = 'wall'
        self.preview_on:     bool = False
        self.floor_drawing:  bool = False
        self.selected_floor_vert: int = -1

        # Wall drawing state
        self.drawing:    bool  = False
        self.draw_start: tuple = (0.0, 0.0)

        # Select/drag state (visual feedback — set alongside ep_drag)
        self.drag_wall:      Wall | None = None
        self.drag_endpoint:  int  | None = None
        self.drag_offset:    tuple       = (0.0, 0.0)

        # Multi-selection (box select)
        self.selected_walls: list[Wall]  = []
        self.box_start:      tuple | None = None
        self.box_end:        tuple | None = None

        # Wall right-click context panel
        self.ctx_wall:   Wall | None = None
        self.ctx_pos:    tuple       = (0, 0)
        self.ctx_field:  int         = 0
        self.ctx_values: list[str]   = ['', '', '']

        self.meta = {
            'id':             'building_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S'),
            'label':          'New Building',
            'weight':         3,
            'landmark':       False,
            'wall_thickness': 14,
            'wall_color':     [90, 95, 120],
            'floor_color':    [55, 60, 80],
            'grid_color':     [44, 48, 64],
        }
        self.unsaved = False

        # Undo stack (snapshot-based)
        self._undo_stack: list[dict] = []

        # Reference image list (not saved to JSON)
        self.ref_images: list = []
        self.ref_active: int  = -1
        self.ref_drag_mode:   str | None = None
        self.ref_drag_origin: tuple = (0.0, 0.0)
        self.ref_rect_origin: list  = [0.0, 0.0, 0.0, 0.0]

        # Right-click context menu for ref images
        self.img_ctx_pos:     tuple | None = None
        self.img_ctx_img_idx: int   = -1

    # ── Convenience ──────────────────────────────────────────────────────────
    @property
    def floor_mode(self): return self.tool == 'floor'
    @property
    def door_mode(self):  return self.tool == 'door'

    def set_tool(self, name):
        if self.drawing:
            self.drawing = False
        self.drag_wall     = None
        self.drag_endpoint = None
        if name != 'select':
            self.ref_active = -1
        if name not in ('door', 'select'):
            self.selected_door = None
        if name != 'floor':
            self.floor_drawing = False
        self.tool = name

    # ── Snapshot helpers ──────────────────────────────────────────────────
    _UNDO_MAX = 60

    def _push_snapshot(self):
        """Save a full copy of mutable drawing state to the undo stack."""
        snap = {
            'walls': [
                {
                    'id':       w.id,
                    'x1': w.x1, 'y1': w.y1, 'x2': w.x2, 'y2': w.y2,
                    'color':        w.color,
                    'texture':      w.texture,
                    'texture_mode': w.texture_mode,
                    'texture_uv':   list(w.texture_uv) if w.texture_uv else None,
                    'thickness':    w.thickness_override,
                    'doors':        [dict(d) for d in w.doors],
                }
                for w in self.walls
            ],
            'floor_vertices': [list(p) for p in self.floor_vertices],
            'floor_drawing':  self.floor_drawing,
        }
        self._undo_stack.append(snap)
        if len(self._undo_stack) > self._UNDO_MAX:
            self._undo_stack.pop(0)

    def undo(self):
        """Restore the previous snapshot. Returns True if something was undone."""
        if not self._undo_stack:
            return False
        snap = self._undo_stack.pop()
        self.walls = []
        for wd in snap['walls']:
            w = Wall(wd['x1'], wd['y1'], wd['x2'], wd['y2'],
                     color=wd['color'], texture=wd['texture'],
                     thickness=wd['thickness'])
            w.id           = wd['id']
            w.texture_mode = wd['texture_mode']
            w.texture_uv   = wd['texture_uv']
            w.doors        = wd['doors']
            self.walls.append(w)
        self.floor_vertices = [list(p) for p in snap['floor_vertices']]
        self.floor_drawing  = snap.get('floor_drawing', False)
        self.selected_wall  = None
        self.selected_door  = None
        self.selected_walls = []
        self.drag_wall      = None
        self.drag_endpoint  = None
        self.ctx_wall       = None
        self.unsaved = True
        return True

    def add_wall(self, x1, y1, x2, y2):
        self._push_snapshot()
        w = Wall(x1, y1, x2, y2)
        self.walls.append(w)
        self.unsaved = True
        return w

    def delete_wall(self, wall):
        if wall in self.walls:
            self._push_snapshot()
            self.walls.remove(wall)
            self.unsaved = True

    def clear(self):
        self.walls.clear()
        self.floor_vertices.clear()
        self.selected_wall  = None
        self.selected_door  = None
        self.selected_walls = []
        self.drawing        = False
        self.drag_wall      = None
        self.drag_endpoint  = None
        self.box_start      = None
        self.box_end        = None
        self.ctx_wall       = None
        self.tool           = 'wall'
        self.unsaved        = False

    def open_ctx(self, wall, sx, sy):
        self.ctx_wall = wall
        self.ctx_pos  = (sx, sy)
        self.ctx_field = 0
        col = list(wall.color) if wall.color else ['', '', '']
        self.ctx_values = [
            f"{col[0]},{col[1]},{col[2]}" if wall.color else '',
            wall.texture or '',
            str(int(wall.thickness_override)) if wall.thickness_override is not None else '',
        ]

    def close_ctx(self):
        self.ctx_wall = None

    def apply_ctx(self):
        """Parse ctx_values and write back to ctx_wall."""
        w = self.ctx_wall
        if not w: return
        self._push_snapshot()
        col_s = self.ctx_values[0].strip()
        if col_s:
            parts = [p.strip() for p in col_s.split(',')]
            try:
                if len(parts) == 3: w.color = tuple(max(0,min(255,int(p))) for p in parts)
            except ValueError: pass
        else:
            w.color = None
        tex_s = self.ctx_values[1].strip()
        w.texture = tex_s if tex_s else None
        th_s = self.ctx_values[2].strip()
        try: w.thickness_override = float(th_s) if th_s else None
        except ValueError: pass
        self.unsaved = True

    def bounding_box(self):
        if not self.walls:
            return (0, 0, 0, 0)
        xs = [w.x1 for w in self.walls] + [w.x2 for w in self.walls]
        ys = [w.y1 for w in self.walls] + [w.y2 for w in self.walls]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    def to_json_variant(self):
        bx, by, bw, bh = self.bounding_box()
        def tx(x): return round(x - bx)
        def ty(y): return round(y - by)

        walls_out = []
        doors_out = []
        for wi, w in enumerate(self.walls):
            wd = {'x1': tx(w.x1), 'y1': ty(w.y1),
                  'x2': tx(w.x2), 'y2': ty(w.y2)}
            if w.color              is not None: wd['color']        = list(w.color)
            if w.texture            is not None: wd['texture']      = w.texture
            if w.texture_mode       is not None: wd['texture_mode'] = w.texture_mode
            if w.texture_uv         is not None: wd['texture_uv']   = w.texture_uv
            if w.thickness_override is not None: wd['thickness']    = w.thickness_override
            walls_out.append(wd)
            for d in w.doors:
                doors_out.append({'wall_idx': wi,
                                  'offset': round(d['offset'], 4),
                                  'width':  d['width']})

        # Export all closed polygons (≥3 pts); game reads first one as floor_vertices
        closed_polys = [p for p in self.floor_vertices if len(p) >= 3]
        floor_polys_out = [[[tx(fx), ty(fy)] for fx, fy in p] for p in closed_polys]
        return {
            '_comment': f"{round(bw/36)}m x {round(bh/36)}m ({round(bw)}x{round(bh)}px @ 36px/m)",
            'walls': walls_out, 'doors': doors_out,
            'floor_polygons': floor_polys_out,
            'floor_vertices': floor_polys_out[0] if floor_polys_out else [],  # backward compat
            'bounding_box': [0, 0, round(bw), round(bh)],
        }

    def save_to_json(self, path=None):
        """Save this building as shared/config/buildings/{id}.json."""
        # Lazy import to avoid circular dependency (draw imports model)
        from editor.draw import _persist_wall_textures
        os.makedirs(BUILDINGS_DIR, exist_ok=True)
        _persist_wall_textures(self.walls, self.meta['id'])
        out_path = os.path.join(BUILDINGS_DIR, f"{self.meta['id']}.json")
        entry = dict(self.meta)
        entry['variants'] = [self.to_json_variant()]
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(entry, f, indent=2, ensure_ascii=False)
        self.unsaved = False
        return out_path

    def load_from_entry(self, entry):
        self.clear()
        self.meta.update({k: entry[k] for k in (
            'id','label','weight','wall_thickness','wall_color','floor_color','grid_color'
        ) if k in entry})
        self.meta['landmark'] = bool(entry.get('landmark', False))
        if not entry.get('variants'): return
        v = entry['variants'][0]
        for wd in v['walls']:
            wall = Wall(wd['x1'], wd['y1'], wd['x2'], wd['y2'],
                        color   = tuple(wd['color']) if 'color' in wd else None,
                        texture = wd.get('texture'))
            wall.texture_mode = wd.get('texture_mode')
            wall.texture_uv   = wd.get('texture_uv')
            self.walls.append(wall)
        for d in v.get('doors', []):
            wi = d['wall_idx']
            if 0 <= wi < len(self.walls):
                self.walls[wi].doors.append({'offset': d['offset'], 'width': d['width']})
        # Load multi-polygon (new) or single polygon (old) floor data
        raw_fps = v.get('floor_polygons')
        if raw_fps:
            self.floor_vertices = [[tuple(pt) for pt in poly] for poly in raw_fps if poly]
        elif v.get('floor_vertices'):
            self.floor_vertices = [[tuple(fv) for fv in v['floor_vertices']]]


# ── Spatial helpers ───────────────────────────────────────────────────────────

def find_nearest_endpoint(state, wx, wy, zoom, threshold_screen=SNAP_RADIUS):
    threshold_world = threshold_screen / zoom
    best, best_d = None, threshold_world
    for w in state.walls:
        for ex, ey in ((w.x1, w.y1), (w.x2, w.y2)):
            d = math.hypot(wx - ex, wy - ey)
            if d < best_d: best_d = d; best = (ex, ey)
    for poly in state.floor_vertices:
        for fx, fy in poly:
            d = math.hypot(wx - fx, wy - fy)
            if d < best_d: best_d = d; best = (fx, fy)
    return best


def find_nearest_endpoint_on_wall(state, wx, wy, zoom, threshold_screen=SNAP_RADIUS):
    """Return (wall, endpoint_index 1or2) for dragging."""
    threshold_world = threshold_screen / zoom
    best, best_d, best_w, best_i = None, threshold_world, None, None
    for w in state.walls:
        for i, (ex, ey) in enumerate([(w.x1, w.y1), (w.x2, w.y2)], 1):
            d = math.hypot(wx - ex, wy - ey)
            if d < best_d: best_d = d; best = (ex, ey); best_w = w; best_i = i
    return (best_w, best_i) if best_w else (None, None)


def find_nearest_wall(state, wx, wy, zoom, threshold_screen=10):
    threshold_world = threshold_screen / zoom
    best, best_d = None, threshold_world
    for w in state.walls:
        d, cx_, cy_ = dist_pt_seg(wx, wy, w.x1, w.y1, w.x2, w.y2)
        if d < best_d:
            best_d = d
            dx, dy = w.x2 - w.x1, w.y2 - w.y1
            l2 = dx*dx + dy*dy
            t = max(0.0, min(1.0, ((wx-w.x1)*dx+(wy-w.y1)*dy)/l2)) if l2>1e-9 else 0.0
            best = (w, t, cx_, cy_)
    return best
