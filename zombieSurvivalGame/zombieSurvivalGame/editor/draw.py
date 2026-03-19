"""
editor/draw.py — All rendering functions for the building editor.

Owns:
  • CJK font helper
  • draw_grid, draw_ruler_labels, draw_walls, draw_floor, draw_preview
  • draw_toolbar, draw_status, draw_menubar, menubar_rects, menubar_hit
  • Reference image drawing + drag + texture application helpers
  • Wall right-click context panel
  • show_flash
"""

import math
import os
import sys
import tempfile

import pygame

from editor.model import (
    _IS_MAC, _MOD_LABEL, _DIR, TEXTURES_DIR,
    WIN_W, WIN_H, MENU_H, PANEL_W, CANVAS_W, STATUS_H, GRID_SMALL, GRID_LARGE,
    BG, GRID_DIM, GRID_BRIGHT, PANEL_BG, PANEL_BORDER,
    BTN_BG, BTN_HOVER, BTN_ACTIVE, BTN_TEXT, BTN_TEXT_ACT,
    WALL_COL, WALL_SEL_COL, WALL_HOVER_COL, PREVIEW_COL,
    ENDPOINT_COL, SNAP_COL, FLOOR_COL, FLOOR_V_COL,
    DOOR_COL, DOOR_SEL_COL, RULER_COL, STATUS_COL,
    TOOLS, _canvas_cy, w2s, s2w,
)


# ── CJK/Unicode font helper ──────────────────────────────────────────────────

def _find_cjk_font():
    """Return (font14, font11) capable of rendering CJK characters, or (None, None)."""
    candidates = []
    if _IS_MAC:
        candidates = [
            '/System/Library/Fonts/PingFang.ttc',
            '/Library/Fonts/Arial Unicode MS.ttf',
            '/System/Library/Fonts/Supplemental/Arial Unicode MS.ttf',
            '/System/Library/Fonts/Hiragino Sans GB.ttc',
        ]
    elif sys.platform.startswith('win'):
        candidates = [
            'C:/Windows/Fonts/msyh.ttc',
            'C:/Windows/Fonts/simhei.ttf',
            'C:/Windows/Fonts/simsun.ttc',
        ]
    else:
        candidates = [
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
            '/usr/share/fonts/noto-cjk/NotoSansCJKsc-Regular.otf',
        ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return pygame.font.Font(path, 14), pygame.font.Font(path, 11)
            except Exception:
                continue
    return None, None


# ── Grid & ruler ──────────────────────────────────────────────────────────────

def draw_grid(surf, cam_x, cam_y, zoom):
    for gsize, col in ((GRID_LARGE, GRID_BRIGHT), (GRID_SMALL, GRID_DIM)):
        if zoom * gsize < 4: continue
        x0 = math.floor(((0 - CANVAS_W/2) / zoom + cam_x) / gsize) * gsize
        x = x0
        while True:
            sx, _ = w2s(x, 0, cam_x, cam_y, zoom)
            if sx > CANVAS_W: break
            if 0 <= sx <= CANVAS_W:
                pygame.draw.line(surf, col, (sx, 0), (sx, WIN_H - STATUS_H))
            x += gsize
        y0 = math.floor(((0 - (WIN_H-STATUS_H)/2) / zoom + cam_y) / gsize) * gsize
        y = y0
        while True:
            _, sy = w2s(0, y, cam_x, cam_y, zoom)
            if sy > WIN_H - STATUS_H: break
            if 0 <= sy <= WIN_H - STATUS_H:
                pygame.draw.line(surf, col, (0, sy), (CANVAS_W, sy))
            y += gsize


def draw_ruler_labels(surf, font_sm, cam_x, cam_y, zoom):
    if zoom * GRID_LARGE < 24: return
    x0 = math.floor(((0 - CANVAS_W/2) / zoom + cam_x) / GRID_LARGE) * GRID_LARGE
    x = x0
    while True:
        sx, _ = w2s(x, 0, cam_x, cam_y, zoom)
        if sx > CANVAS_W + 60: break
        if -30 <= sx <= CANVAS_W + 30:
            lbl = font_sm.render(f"{int(x//36)}m", True, RULER_COL)
            surf.blit(lbl, (sx + 2, WIN_H - STATUS_H - 16))
        x += GRID_LARGE


# ── Walls & floors ────────────────────────────────────────────────────────────

def draw_walls(surf, state, cam_x, cam_y, zoom, hover_wall, hover_ep=(None, None)):
    for w in state.walls:
        is_sel    = (w is state.selected_wall)
        in_box    = (w in state.selected_walls)
        is_hover  = (w is hover_wall) and not is_sel and not in_box
        drag_ep   = state.drag_wall is w
        col = (SNAP_COL        if drag_ep else
               WALL_SEL_COL   if is_sel  else
               (100, 220, 240) if in_box  else
               WALL_HOVER_COL if is_hover else WALL_COL)
        lw = max(1, int(3 * max(zoom, 0.3)))
        sx1, sy1 = w2s(w.x1, w.y1, cam_x, cam_y, zoom)
        sx2, sy2 = w2s(w.x2, w.y2, cam_x, cam_y, zoom)
        pygame.draw.line(surf, col, (sx1, sy1), (sx2, sy2), lw)
        for i, (ex, ey) in enumerate(((sx1, sy1), (sx2, sy2)), 1):
            ep_col = SNAP_COL if (hover_ep[0] is w and hover_ep[1] == i) else ENDPOINT_COL
            pygame.draw.circle(surf, ep_col, (ex, ey), max(3, int(4*zoom)))

        for d in w.doors:
            is_dsel = (state.selected_door is not None and
                       state.selected_door[0] is w and state.selected_door[1] is d)
            dcol = DOOR_SEL_COL if is_dsel else DOOR_COL
            dx_, dy_ = w.world_pt(d['offset'])
            dsx, dsy = w2s(dx_, dy_, cam_x, cam_y, zoom)
            hw = max(1, int(d['width'] * zoom / 2))
            ux = (w.x2 - w.x1) / (w.length() or 1)
            uy = (w.y2 - w.y1) / (w.length() or 1)
            pygame.draw.line(surf, dcol,
                             (int(dsx - ux*hw), int(dsy - uy*hw)),
                             (int(dsx + ux*hw), int(dsy + uy*hw)), max(2, lw+1))
            pygame.draw.circle(surf, dcol, (dsx, dsy), max(2, int(3*zoom)))


def draw_floor(surf, state, cam_x, cam_y, zoom, hover_fv=-1):
    if not state.floor_vertices: return
    n_polys = len(state.floor_vertices)

    # One shared alpha surface collects ALL polygon fills before blitting.
    # Drawing each polygon onto a separate surface and blitting individually
    # can cause compositing issues when canvas_clip is set.
    fill_surf = pygame.Surface((CANVAS_W, WIN_H - STATUS_H), pygame.SRCALPHA)

    for pi, poly in enumerate(state.floor_vertices):
        if not poly: continue
        spts = [w2s(vx, vy, cam_x, cam_y, zoom) for vx, vy in poly]
        if len(spts) >= 3:
            pygame.draw.polygon(fill_surf, (*FLOOR_COL, 55), spts)

    surf.blit(fill_surf, (0, 0))

    # Outlines and vertex dots drawn directly on surf (no alpha issues)
    for pi, poly in enumerate(state.floor_vertices):
        if not poly: continue
        spts = [w2s(vx, vy, cam_x, cam_y, zoom) for vx, vy in poly]
        if len(spts) >= 3:
            pygame.draw.polygon(surf, FLOOR_V_COL, spts, 2)
        elif len(spts) >= 2:
            pygame.draw.lines(surf, FLOOR_V_COL, False, spts, 2)
        is_active = (pi == n_polys - 1)
        for i, sp in enumerate(spts):
            sel = is_active and (state.selected_floor_vert == i)
            hov = is_active and (hover_fv == i)
            r   = max(3, int(4*zoom))
            col = (WALL_SEL_COL if sel else (SNAP_COL if hov else ENDPOINT_COL))
            pygame.draw.circle(surf, col, sp, r)


# ── In-game preview ───────────────────────────────────────────────────────────

def draw_preview(surf, state, cam_x, cam_y, zoom):
    """Render using the game's WorldRenderer so the editor preview matches in-game look."""
    if not state.walls: return

    from frontend.entities.obstacle import Building
    from frontend.render.world_renderer import WorldRenderer
    from shared.building_type import WallDef
    from frontend.world.building_generator import _apply_doors
    from shared.building_type import DoorSpec as _DoorSpec

    wall_defs = [
        WallDef(x1=w.x1, y1=w.y1, x2=w.x2, y2=w.y2,
                color=w.color, texture=w.texture,
                texture_mode=w.texture_mode, texture_uv=w.texture_uv,
                thickness=w.thickness_override)
        for w in state.walls
    ]

    door_specs = []
    for wi, w in enumerate(state.walls):
        for d in w.doors:
            door_specs.append(_DoorSpec(wall_idx=wi, offset=d['offset'], width=d['width']))
    plain_segs  = [(wd.x1, wd.y1, wd.x2, wd.y2) for wd in wall_defs]
    split_segs  = _apply_doors(plain_segs, tuple(door_specs))

    def _find_parent_walld(sx1, sy1, sx2, sy2):
        mx_, my_ = (sx1 + sx2) / 2, (sy1 + sy2) / 2
        for wd in wall_defs:
            ddx, ddy = wd.x2 - wd.x1, wd.y2 - wd.y1
            L2 = ddx * ddx + ddy * ddy
            if L2 < 1e-6: continue
            t = ((mx_ - wd.x1) * ddx + (my_ - wd.y1) * ddy) / L2
            if -0.05 <= t <= 1.05:
                perp = abs((mx_ - wd.x1) * ddy - (my_ - wd.y1) * ddx) / math.sqrt(L2)
                if perp < 2.0:
                    return wd
        return None

    final_wall_defs = []
    for seg in split_segs:
        parent = _find_parent_walld(*seg)
        if parent is not None:
            final_wall_defs.append(parent.with_coords(seg[0], seg[1], seg[2], seg[3]))
        else:
            final_wall_defs.append(WallDef(x1=seg[0], y1=seg[1], x2=seg[2], y2=seg[3]))

    # Pass all closed floor polygons so preview shows every floor area
    floor_polygons = [list(p) for p in state.floor_vertices if len(p) >= 3]

    xs = [w.x1 for w in state.walls] + [w.x2 for w in state.walls]
    ys = [w.y1 for w in state.walls] + [w.y2 for w in state.walls]
    mnx, mxx, mny, mxy = min(xs), max(xs), min(ys), max(ys)
    bbox = pygame.Rect(mnx, mny, max(1, mxx - mnx), max(1, mxy - mny))

    b = Building(x=mnx, y=mny,
                 wall_segments=final_wall_defs, floor_polygons=floor_polygons,
                 bounding_box=bbox, wall_thickness=state.meta['wall_thickness'],
                 building_type_id=state.meta['id'])

    class _EditorCtx:
        def __init__(self, surface, cam_x, cam_y, zoom):
            self.surface = surface
            self._cam_x  = cam_x; self._cam_y = cam_y; self._zoom = zoom

        def to_screen(self, wx, wy):
            return ((wx - self._cam_x) * self._zoom + CANVAS_W / 2,
                    (wy - self._cam_y) * self._zoom + _canvas_cy())

        def to_screen_len(self, world_len):
            return max(1, int(world_len * self._zoom))

        def view_rect(self, margin=100.0):
            return pygame.Rect(0, 0, CANVAS_W, WIN_H - STATUS_H)

    GROUND_COL = (215, 212, 200)
    GRID_COL   = (228, 225, 214)
    tmp = pygame.Surface((CANVAS_W, WIN_H - STATUS_H))
    tmp.fill(GROUND_COL)
    if zoom * GRID_SMALL >= 4:
        gsize = GRID_SMALL
        x0 = math.floor(((0 - CANVAS_W/2) / zoom + cam_x) / gsize) * gsize
        x = x0
        while True:
            sx = int((x - cam_x) * zoom + CANVAS_W / 2)
            if sx > CANVAS_W: break
            if 0 <= sx <= CANVAS_W:
                pygame.draw.line(tmp, GRID_COL, (sx, 0), (sx, WIN_H - STATUS_H))
            x += gsize
        y0 = math.floor(((0 - (WIN_H-STATUS_H)/2) / zoom + cam_y) / gsize) * gsize
        y = y0
        while True:
            sy = int((y - cam_y) * zoom + (WIN_H - STATUS_H) / 2)
            if sy > WIN_H - STATUS_H: break
            if 0 <= sy <= WIN_H - STATUS_H:
                pygame.draw.line(tmp, GRID_COL, (0, sy), (CANVAS_W, sy))
            y += gsize

    ctx = _EditorCtx(tmp, cam_x, cam_y, zoom)
    wr  = WorldRenderer()
    wr._tex_cache = {}
    wr._draw_building_floor(b, ctx)
    wr._draw_building_walls(b, ctx)
    tmp.set_alpha(230)
    surf.blit(tmp, (0, 0))
    hint = pygame.font.SysFont('monospace', 11).render(
        "PREVIEW MODE  —  P to exit", True, (200, 180, 80))
    surf.blit(hint, (8, 8))


# ── Menu bar ──────────────────────────────────────────────────────────────────

MENU_ACTIONS = [
    ('new',       'New'),
    ('open',      'Open'),
    ('save',      'Save'),
    ('saveas',    'Save As'),
    ('|', ''),
    ('importimg', 'Import Image'),
    ('|', ''),
    ('meta',      'Properties'),
    ('undo',      'Undo'),
    ('|', ''),
    ('preview',   'Preview'),
]

def menubar_rects(font_sm):
    rects = []
    x = 6
    for action, label in MENU_ACTIONS:
        if action == '|': x += 8; continue
        w = font_sm.size(label)[0] + 16
        rects.append((action, pygame.Rect(x, 2, w, MENU_H - 4)))
        x += w + 2
    return rects

def menubar_hit(mx, my, font_sm):
    if my >= MENU_H: return None
    for action, rect in menubar_rects(font_sm):
        if rect.collidepoint(mx, my): return action
    return None

def draw_menubar(surf, state, font_sm, mx, my):
    mod = '⌘' if _IS_MAC else 'Ctrl'
    pygame.draw.rect(surf, (14, 17, 26), (0, 0, WIN_W, MENU_H))
    pygame.draw.line(surf, (38, 43, 60), (0, MENU_H-1), (WIN_W, MENU_H-1))
    hover = menubar_hit(mx, my, font_sm)
    unsaved = ' ●' if state.unsaved else ''
    labels = {'save': f'Save{unsaved}', 'new': 'New', 'open': 'Open',
              'saveas': 'Save As', 'meta': 'Properties', 'importimg': 'Import Image',
              'undo': 'Undo', 'preview': 'Preview'}
    for action, rect in menubar_rects(font_sm):
        label = labels.get(action, action)
        is_h = (action == hover)
        pygame.draw.rect(surf, (48, 58, 90) if is_h else (14, 17, 26), rect, border_radius=3)
        col = (240, 248, 210) if is_h else (140, 148, 128)
        t = font_sm.render(label, True, col)
        surf.blit(t, (rect.x + (rect.w - t.get_width())//2,
                      rect.y + (rect.h - t.get_height())//2))
    hint = font_sm.render(
        f'{mod}+N New  {mod}+O Open  {mod}+S Save  Tab Props  Q Quit',
        True, (44, 50, 65))
    surf.blit(hint, (WIN_W - hint.get_width() - 8, (MENU_H - hint.get_height())//2))


# ── Toolbar & status ──────────────────────────────────────────────────────────

def draw_toolbar(surf, state, font_sm, hover_btn, mx, my):
    panel_rect = pygame.Rect(CANVAS_W, MENU_H, PANEL_W, WIN_H - MENU_H - STATUS_H)
    pygame.draw.rect(surf, PANEL_BG, panel_rect)
    pygame.draw.line(surf, PANEL_BORDER, (CANVAS_W, MENU_H), (CANVAS_W, WIN_H - STATUS_H))
    btn_h = 72
    for i, (name, letter, icon, label) in enumerate(TOOLS):
        y     = MENU_H + 8 + i * (btn_h + 6)
        rect  = pygame.Rect(CANVAS_W + 5, y, PANEL_W - 10, btn_h)
        is_active = state.tool == name
        is_hover  = (hover_btn == name)
        bg = BTN_ACTIVE if is_active else (BTN_HOVER if is_hover else BTN_BG)
        pygame.draw.rect(surf, bg, rect, border_radius=6)
        if is_active:
            pygame.draw.rect(surf, (100, 160, 220), rect, 2, border_radius=6)
        try:
            icon_surf = font_sm.render(icon, True, BTN_TEXT_ACT if is_active else BTN_TEXT)
        except Exception:
            icon_surf = font_sm.render(label[0], True, BTN_TEXT_ACT if is_active else BTN_TEXT)
        surf.blit(icon_surf, (rect.centerx - icon_surf.get_width()//2, rect.y + 8))
        lbl = font_sm.render(label, True, BTN_TEXT_ACT if is_active else BTN_TEXT)
        surf.blit(lbl, (rect.centerx - lbl.get_width()//2, rect.y + 30))
        key_lbl = font_sm.render(f"[{letter}]", True, (70, 80, 70))
        surf.blit(key_lbl, (rect.centerx - key_lbl.get_width()//2, rect.y + 50))


def draw_status(surf, font_sm, state, mode_str, zoom):
    y = WIN_H - STATUS_H
    pygame.draw.rect(surf, PANEL_BG, (0, y, WIN_W, STATUS_H))
    pygame.draw.line(surf, PANEL_BORDER, (0, y), (WIN_W, y))
    unsaved = " ●" if state.unsaved else ""
    ri = state.ref_images
    img_info = ''
    if ri:
        n = len(ri); ai = state.ref_active
        if 0 <= ai < n:
            img = ri[ai]
            img_info = (f"  | Img {ai+1}/{n}  {int(img['w'])}x{int(img['h'])}px"
                        f"  opacity={img['opacity']}"
                        f"  [/]opacity  Bksp=del")
        else:
            img_info = f"  | {n} ref image(s)  (click to select)"
    info = (f"  {state.meta['id']}{unsaved}  |  {state.tool.upper()}  |  "
            f"zoom {zoom:.2f}x  |  {mode_str}  |  "
            f"{_MOD_LABEL}=grid  Shift=endpoint  {_MOD_LABEL}+S save  Tab=meta{img_info}")
    surf.blit(font_sm.render(info, True, STATUS_COL), (4, y + 10))


# ── Reference image helpers ───────────────────────────────────────────────────

HANDLE_R = 6

def _img_screen_rect(img, cam_x, cam_y, zoom):
    sx, sy = w2s(img['pos'][0], img['pos'][1], cam_x, cam_y, zoom)
    return int(sx), int(sy), max(1, int(img['w']*zoom)), max(1, int(img['h']*zoom))

def _img_handle_centers(img, cam_x, cam_y, zoom):
    sx, sy, sw, sh = _img_screen_rect(img, cam_x, cam_y, zoom)
    mx_, my_ = sx+sw//2, sy+sh//2
    return {
        'TL':(sx,my_-sh//2), 'TC':(mx_,sy),      'TR':(sx+sw,sy),
        'ML':(sx,my_),                             'MR':(sx+sw,my_),
        'BL':(sx,sy+sh),     'BC':(mx_,sy+sh),    'BR':(sx+sw,sy+sh),
    }

def _img_hit_handle(img, mx, my, cam_x, cam_y, zoom):
    for name,(cx,cy) in _img_handle_centers(img, cam_x, cam_y, zoom).items():
        if abs(mx-cx) <= HANDLE_R and abs(my-cy) <= HANDLE_R:
            return name
    return None

def _img_hit_interior(img, mx, my, cam_x, cam_y, zoom):
    sx,sy,sw,sh = _img_screen_rect(img, cam_x, cam_y, zoom)
    return sx <= mx <= sx+sw and sy <= my <= sy+sh


def draw_ref_images(surf, state, cam_x, cam_y, zoom):
    for i, img in enumerate(state.ref_images):
        sw = max(1, int(img['w']*zoom))
        sh = max(1, int(img['h']*zoom))
        scaled = pygame.transform.smoothscale(img['surface'], (sw, sh))
        scaled.set_alpha(img['opacity'])
        sx, sy = w2s(img['pos'][0], img['pos'][1], cam_x, cam_y, zoom)
        surf.blit(scaled, (int(sx), int(sy)))
        if i == state.ref_active:
            pygame.draw.rect(surf, (80,160,255), (int(sx),int(sy),sw,sh), 1)
            for _, (cx,cy) in _img_handle_centers(img, cam_x, cam_y, zoom).items():
                pygame.draw.rect(surf,(255,255,255),(cx-HANDLE_R,cy-HANDLE_R,HANDLE_R*2,HANDLE_R*2))
                pygame.draw.rect(surf,(80,140,220),(cx-HANDLE_R,cy-HANDLE_R,HANDLE_R*2,HANDLE_R*2),1)


def _apply_ref_drag(state, wx, wy):
    if state.ref_active < 0 or state.ref_active >= len(state.ref_images): return
    img = state.ref_images[state.ref_active]
    ox, oy, ow, oh = state.ref_rect_origin
    mode = state.ref_drag_mode
    if mode == 'move':
        ddx = wx - state.ref_drag_origin[0]
        ddy = wy - state.ref_drag_origin[1]
        img['pos'] = [ox+ddx, oy+ddy]
        return
    nx, ny, nw, nh = ox, oy, ow, oh
    if 'L' in mode:  nw = max(10,(ox+ow)-wx);  nx = (ox+ow)-nw
    if 'R' in mode:  nw = max(10, wx-ox)
    if 'T' in mode:  nh = max(10,(oy+oh)-wy);  ny = (oy+oh)-nh
    if 'B' in mode:  nh = max(10, wy-oy)
    img['pos'][0]=nx; img['pos'][1]=ny; img['w']=nw; img['h']=nh


# ── Texture application ───────────────────────────────────────────────────────

def _walls_in_img(walls, img):
    ix, iy, iw, ih = img['pos'][0], img['pos'][1], img['w'], img['h']
    result = []
    for w in walls:
        mx = (w.x1 + w.x2) / 2; my = (w.y1 + w.y2) / 2
        if ix <= mx <= ix+iw and iy <= my <= iy+ih:
            result.append(w)
    return result


def _apply_tex_stretch(wall, img_path):
    wall.texture = img_path; wall.texture_mode = 'stretch'; wall.texture_uv = None


def _apply_tex_crop(wall, img, wall_thickness):
    ix, iy     = img['pos']
    iw_world   = img['w']; ih_world = img['h']
    img_px_w, img_px_h = img['surface'].get_size()
    scale_x = img_px_w / iw_world; scale_y = img_px_h / ih_world
    dx = wall.x2 - wall.x1; dy = wall.y2 - wall.y1
    length = math.hypot(dx, dy)
    if length < 1e-6: return
    ux, uy = dx / length, dy / length
    nx_, ny_ = -uy, ux
    ht = wall_thickness / 2.0
    def w2p(wx, wy): return ((wx - ix) * scale_x, (wy - iy) * scale_y)
    p0 = w2p(wall.x1 + nx_*ht, wall.y1 + ny_*ht)
    p1 = w2p(wall.x2 + nx_*ht, wall.y2 + ny_*ht)
    p2 = w2p(wall.x2 - nx_*ht, wall.y2 - ny_*ht)
    p3 = w2p(wall.x1 - nx_*ht, wall.y1 - ny_*ht)
    wall.texture      = _img_surface_to_path(img)
    wall.texture_mode = 'crop'
    wall.texture_uv   = [
        round(p0[0], 2), round(p0[1], 2),
        round(p1[0], 2), round(p1[1], 2),
        round(p2[0], 2), round(p2[1], 2),
        round(p3[0], 2), round(p3[1], 2),
    ]


_img_path_cache: dict = {}

def _img_surface_to_path(img):
    key = id(img['surface'])
    if key not in _img_path_cache:
        fd, path = tempfile.mkstemp(suffix='.png', prefix='refimg_')
        os.close(fd)
        pygame.image.save(img['surface'], path)
        _img_path_cache[key] = path
    return _img_path_cache[key]


def _persist_wall_textures(walls: list, building_id: str) -> None:
    """Copy temp-file textures to a permanent path inside TEXTURES_DIR/<building_id>/."""
    import shutil
    tex_dir    = os.path.join(TEXTURES_DIR, building_id)
    tmp_prefix = tempfile.gettempdir()
    for w in walls:
        if not w.texture: continue
        src = w.texture
        is_temp = (src.startswith(tmp_prefix) or
                   src.startswith('/var/folders') or
                   src.startswith('/tmp'))
        if not is_temp or not os.path.isfile(src): continue
        os.makedirs(tex_dir, exist_ok=True)
        dst_name = os.path.basename(src)
        dst = os.path.join(tex_dir, dst_name)
        if not os.path.isfile(dst):
            shutil.copy2(src, dst)
        w.texture = dst
        for cache_key, cached_path in list(_img_path_cache.items()):
            if cached_path == src:
                _img_path_cache[cache_key] = dst


# ── Image context menu ────────────────────────────────────────────────────────

_IMG_CTX_ITEMS = [
    ('stretch', 'Apply to walls — Stretch (whole image)'),
    ('crop',    'Apply to walls — Crop (aligned region)'),
    ('floor',   'Apply to floor — (coming soon)'),
]
_IMG_CTX_ITEM_H = 24
_IMG_CTX_W      = 280

def draw_img_ctx_menu(surf, font, pos):
    x, y = pos
    x = min(x, CANVAS_W - _IMG_CTX_W - 4)
    y = min(y, WIN_H - STATUS_H - len(_IMG_CTX_ITEMS)*_IMG_CTX_ITEM_H - 4)
    hit_rects = []
    pygame.draw.rect(surf, (28, 32, 44),
                     (x-1, y-1, _IMG_CTX_W+2, len(_IMG_CTX_ITEMS)*_IMG_CTX_ITEM_H+2))
    for i, (action, label) in enumerate(_IMG_CTX_ITEMS):
        ry = y + i * _IMG_CTX_ITEM_H
        r  = pygame.Rect(x, ry, _IMG_CTX_W, _IMG_CTX_ITEM_H)
        mx, my = pygame.mouse.get_pos()
        hover  = r.collidepoint(mx, my)
        pygame.draw.rect(surf, (50, 80, 130) if hover else (35, 40, 56), r)
        surf.blit(font.render(label, True, (210, 220, 240)), (x+6, ry+4))
        hit_rects.append((action, r))
    return hit_rects


# ── Flash message ─────────────────────────────────────────────────────────────

def show_flash(surf, font, msg, col=(200, 220, 160)):
    s = font.render(msg, True, col)
    pygame.draw.rect(surf, (20, 24, 36),
                     (CANVAS_W//2 - s.get_width()//2 - 6, 6,
                      s.get_width() + 12, s.get_height() + 6), border_radius=4)
    surf.blit(s, (CANVAS_W//2 - s.get_width()//2, 9))


# ── Wall context panel ────────────────────────────────────────────────────────

CTX_W, CTX_H          = 240, 172
CTX_FIELD_Y_START     = 26
CTX_FIELD_H           = 44

def ctx_panel_origin(state):
    px = min(state.ctx_pos[0], CANVAS_W - CTX_W - 4)
    py = min(state.ctx_pos[1], WIN_H - STATUS_H - CTX_H - 4)
    return max(px, 2), max(py, 2)

def ctx_hit_field(state, mx, my):
    """Return field index 0-2, -1 if inside panel but not a field, None if outside."""
    if not state.ctx_wall: return None
    px, py = ctx_panel_origin(state)
    if not (px <= mx <= px + CTX_W and py <= my <= py + CTX_H):
        return None
    for i in range(3):
        fy = py + CTX_FIELD_Y_START + i * CTX_FIELD_H
        if fy <= my <= fy + 38:
            return i
    return -1

def draw_wall_context_panel(surf, state, font, font_sm):
    w = state.ctx_wall
    if not w: return
    px, py = ctx_panel_origin(state)
    panel = pygame.Surface((CTX_W, CTX_H), pygame.SRCALPHA)
    panel.fill((20, 24, 38, 230))
    surf.blit(panel, (px, py))
    pygame.draw.rect(surf, (70, 90, 130), (px, py, CTX_W, CTX_H), 1, border_radius=4)
    bld_th = state.meta['wall_thickness']
    title  = font_sm.render(
        f"Wall #{w.id}  —  {w.length()/36:.2f}m  ({w.length():.0f}px)",
        True, (200, 220, 160))
    surf.blit(title, (px+6, py+5))
    pygame.draw.line(surf, (50, 60, 80), (px+4, py+20), (px+CTX_W-4, py+20))
    FIELDS = [
        ('Color R,G,B', 'e.g. 120,80,60'),
        ('Texture',     'filename.png'),
        ('Thickness',   f'px  (building={bld_th})'),
    ]
    for i, ((label, hint), val) in enumerate(zip(FIELDS, state.ctx_values)):
        fy     = py + CTX_FIELD_Y_START + i * CTX_FIELD_H
        active = (i == state.ctx_field)
        bg     = (35, 45, 70) if active else (25, 30, 48)
        pygame.draw.rect(surf, bg, (px+4, fy, CTX_W-8, 38), border_radius=3)
        if active:
            pygame.draw.rect(surf, (80, 120, 200), (px+4, fy, CTX_W-8, 38), 1, border_radius=3)
        lbl_s = font_sm.render(label, True, (120, 140, 120) if not active else (160, 200, 140))
        surf.blit(lbl_s, (px+8, fy+3))
        display = (val + '|') if active else (val or hint)
        val_col = (220, 230, 180) if val else (70, 80, 70)
        val_s   = font_sm.render(display[:28], True, val_col)
        surf.blit(val_s, (px+8, fy+19))
    foot = font_sm.render("Tab=next  Enter=apply  Esc=close", True, (60, 70, 90))
    surf.blit(foot, (px+6, py+CTX_H-16))
