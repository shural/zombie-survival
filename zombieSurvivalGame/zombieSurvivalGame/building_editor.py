"""
building_editor.py — Pygame-based building editor.

Draw buildings as line segments (wall centerlines) and export to buildings.json format.

─────────────────────────────────────────────────────────────
TOOLBAR (right panel)          KEYBOARD SHORTCUTS
─────────────────────────────────────────────────────────────
 Wall     draw wall segments    W
 Floor    place floor polygon   F
 Door     place door on wall    D
 Select   select / drag walls   V
 Erase    click to delete wall  E
─────────────────────────────────────────────────────────────
 Snapping
   ⌘/Ctrl   grid snap (1 m)
   Shift     endpoint snap

 Camera
   Middle-drag  pan
   Scroll       zoom
   Home / 0     reset view

 Editing
   ⌘/Ctrl+Z   undo
   Delete      delete selected
   ←→  on door  adjust position
   -/+  on door  adjust width

 File
   ⌘/Ctrl+S   save to buildings.json
   ⌘/Ctrl+O   load from buildings.json
   ⌘/Ctrl+N   new canvas
   Tab         metadata dialog
   Q / Esc     quit
─────────────────────────────────────────────────────────────
"""

import json
import math
import os
import sys

import pygame

from shared.logger import setup_logging, get_logger

# ── Sub-modules ───────────────────────────────────────────────────────────────
from editor.model import (
    _IS_MAC, _MOD_KEY, _MOD_LABEL,
    _DIR, BUILDINGS_DIR, TEXTURES_DIR, BUILDINGS_JSON,
    WIN_W, WIN_H, MENU_H, PANEL_W, CANVAS_W, STATUS_H, GRID_SMALL, GRID_LARGE,
    SNAP_RADIUS, BG, PREVIEW_COL, FLOOR_V_COL,
    TOOLS, TOOL_KEYS,
    Wall, EditorState, EndpointDrag,
    w2s, s2w, snap_to_grid, on_canvas,
    find_nearest_endpoint, find_nearest_endpoint_on_wall, find_nearest_wall,
)
from editor.draw import (
    _find_cjk_font,
    draw_grid, draw_ruler_labels, draw_walls, draw_floor, draw_preview,
    draw_toolbar, draw_status, draw_menubar, menubar_hit,
    draw_ref_images, _apply_ref_drag,
    _walls_in_img, _apply_tex_stretch, _apply_tex_crop, _img_surface_to_path,
    _IMG_CTX_ITEMS, _IMG_CTX_ITEM_H, _IMG_CTX_W, draw_img_ctx_menu,
    show_flash,
    ctx_hit_field, draw_wall_context_panel,
)
from editor.dialogs import (
    _ask_open_file, _ask_save_file, _ask_image_file,
    open_load_dialog, open_meta_dialog,
)


# ── Toolbar hit testing ───────────────────────────────────────────────────────

def toolbar_hit(mx, my):
    """Return tool name if (mx,my) is over a toolbar button, else None."""
    if mx < CANVAS_W or my >= WIN_H - STATUS_H or my < MENU_H: return None
    btn_h = 72
    for i, (name, *_) in enumerate(TOOLS):
        y = MENU_H + 8 + i * (btn_h + 6)
        if y <= my <= y + btn_h:
            return name
    return None


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Building Editor")
    clock  = pygame.time.Clock()
    _cjk, _cjk_sm = _find_cjk_font()
    font    = _cjk    or pygame.font.SysFont('monospace', 14)
    font_sm = _cjk_sm or pygame.font.SysFont('monospace', 11)

    state = EditorState()
    cam_x = cam_y = 0.0
    zoom  = 1.0

    pan_active, pan_start, pan_cam = False, (0,0), (0.0, 0.0)

    # ── Unified endpoint / floor-vertex deferred drag ──────────────────────
    # A single EndpointDrag instance replaces the former 7 separate variables:
    #   ep_drag_wall / ep_drag_idx / ep_drag_start / ep_drag_moved
    #   fv_drag_idx  / fv_drag_start / fv_drag_moved
    ep_drag: EndpointDrag | None = None

    flash_msg, flash_timer = '', 0
    hover_wall = None
    hover_btn  = None

    def flash(msg, col=(200, 220, 160)):
        nonlocal flash_msg, flash_timer
        flash_msg = msg; flash_timer = 120

    while True:
        mx, my = pygame.mouse.get_pos()
        mods = pygame.key.get_mods()
        shift = bool(mods & pygame.KMOD_SHIFT)
        mod   = bool(mods & _MOD_KEY)

        raw_wx, raw_wy = s2w(mx, my, cam_x, cam_y, zoom)
        snap_pt = find_nearest_endpoint(state, raw_wx, raw_wy, zoom) if shift else None
        if snap_pt:
            wx, wy = snap_pt
        elif mod:
            wx, wy = snap_to_grid(raw_wx, raw_wy)
        else:
            wx, wy = raw_wx, raw_wy

        # Hover detection
        hover_btn = toolbar_hit(mx, my)
        if on_canvas(mx, my) and not state.floor_mode and state.tool not in ('erase',):
            _hover_ep_w, _hover_ep_i = find_nearest_endpoint_on_wall(state, raw_wx, raw_wy, zoom)
            if _hover_ep_w is not None:
                hover_wall = None   # endpoint takes priority — don't highlight whole wall
            else:
                hit = find_nearest_wall(state, raw_wx, raw_wy, zoom)
                hover_wall = hit[0] if hit else None
        else:
            _hover_ep_w, _hover_ep_i = None, None
            hover_wall = None

        # Mode string
        if state.tool == 'wall':
            if state.drawing:
                dx_ = wx - state.draw_start[0]; dy_ = wy - state.draw_start[1]
                mode_str = (f"Click end-point  {math.hypot(dx_,dy_)/36:.1f}m  "
                            f"({int(dx_)},{int(dy_)})  RClick=cancel")
            else:
                mode_str = "Click to start wall segment"
        elif state.tool == 'floor':
            cur = state.floor_vertices[-1] if state.floor_vertices else []
            n = len(cur)
            sfv = state.selected_floor_vert
            if sfv >= 0 and sfv < n:
                mode_str = (f"Floor {n} verts — vertex {sfv} selected  "
                            f"Del=delete  RClick=deselect")
            elif not state.floor_drawing and n >= 3:
                n_total = sum(len(p) for p in state.floor_vertices)
                n_polys = len(state.floor_vertices)
                mode_str = (f"Floor: {n_polys} polygon(s) — last closed ({n} verts)  "
                            f"Click=new polygon  Enter=exit  {_MOD_LABEL}+Z=reopen")
            elif n >= 3:
                mode_str = (f"Click near 1st vertex to close ({n} placed)  "
                            f"RClick vert=select  Enter=close now")
            else:
                mode_str = (f"Click to place floor vertices ({n} placed)  "
                            f"RClick vert=select to delete")
        elif state.tool == 'door':
            mode_str = "Click on a wall to place door"
        elif state.tool == 'select':
            mode_str = "Click to select  •  Drag endpoint to move  •  Del=delete"
        elif state.tool == 'erase':
            mode_str = "Click on a wall to erase it"
        else:
            mode_str = ''

        # ── Events ────────────────────────────────────────────────────────────
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 2:
                    pan_active = True; pan_start = (mx, my); pan_cam = (cam_x, cam_y)
                elif ev.button == 4:
                    zoom = min(zoom * 1.12, 20.0)
                elif ev.button == 5:
                    zoom = max(zoom / 1.12, 0.05)

                elif ev.button == 1:
                    # ── Img context menu click ─────────────────────────────
                    if state.img_ctx_pos is not None:
                        cx_pos = state.img_ctx_pos
                        cx0 = min(cx_pos[0], CANVAS_W - _IMG_CTX_W - 4)
                        cy0 = min(cx_pos[1], WIN_H - STATUS_H - len(_IMG_CTX_ITEMS)*_IMG_CTX_ITEM_H - 4)
                        clicked_action = None
                        for i, (action, _) in enumerate(_IMG_CTX_ITEMS):
                            r = pygame.Rect(cx0, cy0 + i*_IMG_CTX_ITEM_H,
                                            _IMG_CTX_W, _IMG_CTX_ITEM_H)
                            if r.collidepoint(mx, my):
                                clicked_action = action; break
                        if clicked_action is not None:
                            ci = state.img_ctx_img_idx
                            if 0 <= ci < len(state.ref_images):
                                cimg = state.ref_images[ci]
                                walls_affected = _walls_in_img(state.walls, cimg)
                                thickness = state.meta.get('wall_thickness', 14)
                                if clicked_action == 'stretch':
                                    state._push_snapshot()
                                    path_ = _img_surface_to_path(cimg)
                                    for cw in walls_affected: _apply_tex_stretch(cw, path_)
                                    flash(f"Stretch texture applied to {len(walls_affected)} wall(s)")
                                    state.unsaved = True
                                elif clicked_action == 'crop':
                                    state._push_snapshot()
                                    for cw in walls_affected: _apply_tex_crop(cw, cimg, thickness)
                                    flash(f"Crop texture applied to {len(walls_affected)} wall(s)")
                                    state.unsaved = True
                                elif clicked_action == 'floor':
                                    flash("Floor texture — coming soon")
                        state.img_ctx_pos = None
                        continue

                    # ── Ref-image handle / select ──────────────────────────
                    if state.tool == 'select' and state.ref_images and on_canvas(mx, my):
                        ai = state.ref_active
                        if 0 <= ai < len(state.ref_images):
                            handle = _img_hit_handle(
                                state.ref_images[ai], mx, my, cam_x, cam_y, zoom)
                            if handle:
                                img = state.ref_images[ai]
                                state.ref_drag_mode   = handle
                                state.ref_drag_origin = (raw_wx, raw_wy)
                                state.ref_rect_origin = [img['pos'][0], img['pos'][1],
                                                         img['w'], img['h']]
                                continue
                        hit_idx = -1
                        for i in range(len(state.ref_images)-1, -1, -1):
                            if _img_hit_interior(state.ref_images[i], mx, my, cam_x, cam_y, zoom):
                                hit_idx = i; break
                        if hit_idx >= 0:
                            if state.ref_active != hit_idx:
                                state.ref_active = hit_idx; continue
                            img = state.ref_images[hit_idx]
                            state.ref_drag_mode   = 'move'
                            state.ref_drag_origin = (raw_wx, raw_wy)
                            state.ref_rect_origin = [img['pos'][0], img['pos'][1],
                                                     img['w'], img['h']]
                            continue
                        if state.ref_active >= 0:
                            state.ref_active = -1; continue

                    # ── Menu bar click ─────────────────────────────────────
                    menu_action = menubar_hit(mx, my, font_sm)
                    if menu_action:
                        if menu_action == 'new':
                            state.clear(); state.ref_images.clear(); state.ref_active = -1
                            cam_x = cam_y = 0.0; zoom = 1.0; flash("New canvas")
                        elif menu_action == 'open':
                            entry = open_load_dialog(screen, font, font_sm, clock)
                            if entry:
                                state.load_from_entry(entry)
                                state.ref_images.clear(); state.ref_active = -1
                                bx, by, bw, bh = state.bounding_box()
                                cam_x, cam_y = bx+bw/2, by+bh/2
                                flash(f"Loaded: {state.meta['id']}")
                        elif menu_action == 'save':
                            expected = os.path.join(BUILDINGS_DIR, f"{state.meta['id']}.json")
                            if os.path.exists(expected):
                                p = state.save_to_json()
                                flash(f"Saved → {os.path.basename(p)}")
                            else:
                                p = _ask_save_file(title="Save building",
                                                   default_name=f"{state.meta['id']}.json",
                                                   initial_dir=BUILDINGS_DIR)
                                if p:
                                    entry2 = dict(state.meta)
                                    entry2['variants'] = [state.to_json_variant()]
                                    with open(p, 'w', encoding='utf-8') as f2:
                                        json.dump(entry2, f2, indent=2)
                                    state.unsaved = False
                                    flash(f"Saved → {os.path.basename(p)}")
                        elif menu_action == 'saveas':
                            p = _ask_save_file(title="Save building as",
                                               default_name=f"{state.meta['id']}.json",
                                               initial_dir=BUILDINGS_DIR)
                            if p:
                                new_id = os.path.splitext(os.path.basename(p))[0]
                                state.meta['id'] = new_id
                                os.makedirs(os.path.dirname(p), exist_ok=True)
                                entry2 = dict(state.meta)
                                entry2['variants'] = [state.to_json_variant()]
                                with open(p, 'w', encoding='utf-8') as f2:
                                    json.dump(entry2, f2, indent=2, ensure_ascii=False)
                                state.unsaved = False
                                flash(f"Saved As → {os.path.basename(p)}")
                            else:
                                flash("Save As cancelled")
                        elif menu_action == 'importimg':
                            img_path = _ask_image_file(title="Import reference image",
                                                        initial_dir=TEXTURES_DIR)
                            if img_path and img_path != 'CANCELLED':
                                try:
                                    raw = pygame.image.load(img_path).convert_alpha()
                                    entry_img = {
                                        'surface': raw,
                                        'pos': [cam_x - raw.get_width()/2,
                                                cam_y - raw.get_height()/2],
                                        'w': float(raw.get_width()),
                                        'h': float(raw.get_height()),
                                        'opacity': 120,
                                    }
                                    state.ref_images.append(entry_img)
                                    state.ref_active = len(state.ref_images) - 1
                                    state.tool = 'select'
                                    flash(f"Image {state.ref_active+1} imported: "
                                          f"{os.path.basename(img_path)}")
                                except Exception as e:
                                    flash(f"Failed to load image: {e}", (220, 80, 80))
                            elif img_path != 'CANCELLED':
                                flash("No image selected")
                        elif menu_action == 'meta':
                            nm = open_meta_dialog(screen, font, font_sm, clock, state.meta)
                            if nm: state.meta = nm; state.unsaved = True
                        elif menu_action == 'undo':
                            state.undo(); flash("Undo")
                        elif menu_action == 'preview':
                            state.preview_on = not state.preview_on
                        continue

                    # ── Context panel click ────────────────────────────────
                    if state.ctx_wall:
                        field_hit = ctx_hit_field(state, mx, my)
                        if field_hit is None:
                            state.apply_ctx(); state.close_ctx()
                        elif field_hit >= 0:
                            state.apply_ctx(); state.ctx_field = field_hit
                        continue

                    # ── Toolbar click ──────────────────────────────────────
                    ht = toolbar_hit(mx, my)
                    if ht:
                        state.set_tool(ht); flash(f"Tool: {ht}"); continue
                    if not on_canvas(mx, my):
                        continue

                    # ── Canvas click by tool ───────────────────────────────
                    if state.tool == 'wall':
                        if not state.drawing:
                            dw_ep, di_ep = find_nearest_endpoint_on_wall(
                                state, raw_wx, raw_wy, zoom)
                            if dw_ep:
                                # Deferred: MOUSEUP decides draw-from-here vs drag-endpoint
                                ep_drag = EndpointDrag(
                                    kind='wall', press_wx=raw_wx, press_wy=raw_wy,
                                    wall=dw_ep, ep_idx=di_ep)
                                state.drag_wall     = dw_ep   # visual highlight
                                state.drag_endpoint = di_ep
                            else:
                                state.drawing = True
                                state.draw_start = (wx, wy)
                        else:
                            x1, y1 = state.draw_start
                            if math.hypot(wx-x1, wy-y1) > 1:
                                state.add_wall(x1, y1, wx, wy)
                            state.drawing = False

                    elif state.tool == 'floor':
                        # Work on the LAST (current) polygon
                        verts   = state.floor_vertices[-1] if state.floor_vertices else []
                        PICK_R  = max(14, 14 / zoom)
                        CLOSE_R = max(18, 18 / zoom)

                        # Priority 1: close polygon (only if currently drawing)
                        closed = False
                        if len(verts) >= 3 and state.floor_drawing:
                            fx0, fy0 = verts[0]
                            if math.hypot(wx - fx0, wy - fy0) <= CLOSE_R:
                                state.floor_drawing = False
                                state.selected_floor_vert = -1
                                flash(f"Floor closed — {len(verts)} vertices  "
                                      f"(click empty=new polygon  Enter=exit)")
                                closed = True
                        if closed: continue

                        # Priority 2: press near existing vertex → deferred select/drag
                        best_i, best_d = -1, PICK_R
                        for i, (fx, fy) in enumerate(verts):
                            d = math.hypot(raw_wx - fx, raw_wy - fy)
                            if d < best_d: best_d = d; best_i = i
                        if best_i >= 0:
                            ep_drag = EndpointDrag(
                                kind='floor', press_wx=raw_wx, press_wy=raw_wy,
                                fv_idx=best_i)
                            continue  # wait for MOUSEUP to decide select vs drag

                        # Priority 3: place new vertex.
                        # If polygon is closed (floor_drawing=False), start a fresh polygon.
                        state.selected_floor_vert = -1
                        state._push_snapshot()
                        if not state.floor_drawing:
                            state.floor_vertices.append([])  # new independent polygon
                        state.floor_drawing = True
                        state.floor_vertices[-1].append((wx, wy))

                    elif state.tool == 'door':
                        hit = find_nearest_wall(state, raw_wx, raw_wy, zoom)
                        if hit:
                            w, t, _, _ = hit
                            state._push_snapshot()
                            door = {'offset': round(t, 4), 'width': 54}
                            w.doors.append(door)
                            state.selected_door = (w, door)
                            state.unsaved = True
                            flash("Door placed  ←→ move  -/+ resize  Del remove")

                    elif state.tool == 'select':
                        # 1. Door click
                        door_hit = None; door_hit_wall = None
                        DOOR_PICK_R = max(12, 10 / zoom)
                        for w in state.walls:
                            for d in w.doors:
                                dcx, dcy = w.world_pt(d['offset'])
                                if math.hypot(raw_wx - dcx, raw_wy - dcy) <= DOOR_PICK_R:
                                    door_hit = d; door_hit_wall = w; break
                            if door_hit: break
                        if door_hit:
                            state.selected_door  = (door_hit_wall, door_hit)
                            state.selected_wall  = None
                            state.selected_walls = []
                            flash("Door selected  ←→ move  -/+ resize  Del remove")
                            continue

                        # 2. Wall endpoint or body
                        dw, di = find_nearest_endpoint_on_wall(state, raw_wx, raw_wy, zoom)
                        if dw:
                            ep_drag = EndpointDrag(
                                kind='wall', press_wx=raw_wx, press_wy=raw_wy,
                                wall=dw, ep_idx=di)
                            state.drag_wall     = dw   # visual highlight
                            state.drag_endpoint = di
                            state.selected_wall = dw
                            state.selected_door = None
                        else:
                            hit = find_nearest_wall(state, raw_wx, raw_wy, zoom)
                            if hit and not mod:
                                state.selected_wall  = hit[0]
                                state.selected_walls = []
                                state.selected_door  = None
                            elif mod:
                                state.box_start = (raw_wx, raw_wy)
                                state.box_end   = (raw_wx, raw_wy)
                                state.selected_wall  = None
                                state.selected_walls = []
                            else:
                                state.selected_wall  = None
                                state.selected_walls = []
                                pan_active = True
                                pan_start  = (mx, my)
                                pan_cam    = (cam_x, cam_y)

                    elif state.tool == 'erase':
                        hit = find_nearest_wall(state, raw_wx, raw_wy, zoom)
                        if hit:
                            state.delete_wall(hit[0])
                            if state.selected_wall is hit[0]:
                                state.selected_wall = None

                elif ev.button == 3:
                    # Right-click on ref image → texture context menu
                    if (state.tool == 'select' and state.ref_images and on_canvas(mx, my)):
                        hit_idx = -1
                        for i in range(len(state.ref_images)-1, -1, -1):
                            if _img_hit_interior(state.ref_images[i], mx, my, cam_x, cam_y, zoom):
                                hit_idx = i; break
                        if hit_idx >= 0:
                            state.img_ctx_pos     = (mx, my)
                            state.img_ctx_img_idx = hit_idx
                            state.ref_active      = hit_idx
                            continue

                    state.img_ctx_pos = None
                    hit = find_nearest_wall(state, raw_wx, raw_wy, zoom)
                    if hit and on_canvas(mx, my) and not state.floor_mode:
                        state.open_ctx(hit[0], mx, my)
                    elif state.drawing:
                        state.drawing = False
                    elif state.floor_mode and state.floor_vertices and on_canvas(mx, my):
                        cur = state.floor_vertices[-1]
                        PICK_R = max(16, 16 / zoom)
                        best_i, best_d = -1, PICK_R
                        for i, (fx, fy) in enumerate(cur):
                            d = math.hypot(raw_wx - fx, raw_wy - fy)
                            if d < best_d: best_d = d; best_i = i
                        if best_i >= 0:
                            if state.selected_floor_vert == best_i:
                                state.selected_floor_vert = -1
                            else:
                                state.selected_floor_vert = best_i
                                flash(f"Floor vertex {best_i} selected — Del to delete")
                        else:
                            state.selected_floor_vert = -1
                            state.undo()
                            flash(f"Undo ({len(state.floor_vertices[-1]) if state.floor_vertices else 0} verts in current polygon)")
                    else:
                        state.close_ctx()

            elif ev.type == pygame.MOUSEBUTTONUP:
                if ev.button == 1:
                    state.ref_drag_mode = None

                # Pan release — single location (was duplicated in original)
                if ev.button == 2 or (ev.button == 1 and state.tool == 'select'
                                      and state.box_start is None):
                    pan_active = False

                if ev.button == 1:
                    # Finalize box selection
                    if state.box_start and state.box_end:
                        bx0 = min(state.box_start[0], state.box_end[0])
                        by0 = min(state.box_start[1], state.box_end[1])
                        bx1 = max(state.box_start[0], state.box_end[0])
                        by1 = max(state.box_start[1], state.box_end[1])
                        state.selected_walls = [
                            w for w in state.walls
                            if (bx0 <= w.x1 <= bx1 and by0 <= w.y1 <= by1) or
                               (bx0 <= w.x2 <= bx1 and by0 <= w.y2 <= by1)
                        ]
                        flash(f"{len(state.selected_walls)} walls selected  Del=delete")
                    state.box_start = None; state.box_end = None

                    # ── Unified endpoint / vertex drag finalize ────────────
                    state.drag_wall = None; state.drag_endpoint = None
                    if ep_drag is not None:
                        was, ep_drag = ep_drag, None
                        if not was.moved:
                            # Short press → semantic action
                            if was.kind == 'wall':
                                if state.tool == 'wall' and not state.drawing:
                                    # Wall mode: start drawing from this endpoint
                                    ex = was.wall.x1 if was.ep_idx == 1 else was.wall.x2
                                    ey = was.wall.y1 if was.ep_idx == 1 else was.wall.y2
                                    state.drawing = True; state.draw_start = (ex, ey)
                                # Select mode: selected_wall already set in MOUSEDOWN — no action needed
                            elif was.kind == 'floor':
                                # Toggle floor vertex selection
                                if state.selected_floor_vert == was.fv_idx:
                                    state.selected_floor_vert = -1
                                else:
                                    state.selected_floor_vert = was.fv_idx
                                    flash(f"Floor vertex {was.fv_idx} selected "
                                          "— Backspace to delete")

            elif ev.type == pygame.MOUSEMOTION:
                # Ref-image drag
                if state.ref_drag_mode and state.ref_images:
                    _apply_ref_drag(state, raw_wx, raw_wy)
                elif pan_active:
                    cam_x = pan_cam[0] - (mx - pan_start[0]) / zoom
                    cam_y = pan_cam[1] - (my - pan_start[1]) / zoom

                # Box selection update
                if state.box_start is not None:
                    state.box_end = (raw_wx, raw_wy)

                # ── Unified endpoint / vertex drag ─────────────────────────
                if ep_drag is not None:
                    dist = math.hypot(raw_wx - ep_drag.press_wx, raw_wy - ep_drag.press_wy)
                    if not ep_drag.moved and dist > 4:        # 4 world-units ≈ 4px @ zoom=1
                        state._push_snapshot()
                        ep_drag.moved = True
                    if ep_drag.moved:
                        if ep_drag.kind == 'wall' and ep_drag.wall:
                            if ep_drag.ep_idx == 1:
                                ep_drag.wall.x1, ep_drag.wall.y1 = wx, wy
                            else:
                                ep_drag.wall.x2, ep_drag.wall.y2 = wx, wy
                            state.unsaved = True
                        elif ep_drag.kind == 'floor' and ep_drag.fv_idx is not None:
                            cur = state.floor_vertices[-1] if state.floor_vertices else []
                            if 0 <= ep_drag.fv_idx < len(cur):
                                cur[ep_drag.fv_idx] = (wx, wy)
                                state.unsaved = True

            elif ev.type == pygame.KEYDOWN:
                # Context panel keyboard input
                if state.ctx_wall:
                    if ev.key == pygame.K_ESCAPE:
                        state.close_ctx()
                    elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        state.apply_ctx(); state.close_ctx()
                    elif ev.key == pygame.K_TAB:
                        state.apply_ctx(); state.ctx_field = (state.ctx_field + 1) % 3
                    elif ev.key == pygame.K_BACKSPACE:
                        state.ctx_values[state.ctx_field] = state.ctx_values[state.ctx_field][:-1]
                    elif ev.unicode and ev.unicode.isprintable():
                        state.ctx_values[state.ctx_field] += ev.unicode
                    continue

                # Tool shortcuts
                if ev.unicode.upper() in TOOL_KEYS and not mod:
                    tname = TOOL_KEYS[ev.unicode.upper()]
                    state.set_tool(tname); flash(f"Tool: {tname}")

                elif ev.unicode.upper() == 'P' and not mod:
                    state.preview_on = not state.preview_on
                    flash("Preview ON" if state.preview_on else "Preview OFF")

                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if state.floor_mode:
                        cur = state.floor_vertices[-1] if state.floor_vertices else []
                        if state.floor_drawing and len(cur) >= 3:
                            state.floor_drawing = False
                            flash(f"Floor closed — {len(cur)} vertices")
                        else:
                            state.set_tool('wall')
                            n_total = sum(len(p) for p in state.floor_vertices)
                            flash(f"Floor done — {len(state.floor_vertices)} polygon(s), {n_total} vertices total")

                elif ev.key == pygame.K_z and mod:
                    if state.drawing:
                        state.drawing = False
                    elif not state.undo():
                        flash("Nothing to undo", (160, 120, 80))
                    else:
                        flash("Undo")

                elif ev.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
                    if state.floor_mode and state.selected_floor_vert >= 0:
                        cur = state.floor_vertices[-1] if state.floor_vertices else []
                        idx = state.selected_floor_vert
                        if 0 <= idx < len(cur):
                            state._push_snapshot()
                            cur.pop(idx)
                            state.selected_floor_vert = -1
                            if not cur:                          # polygon gone empty
                                state.floor_vertices.pop()
                            elif len(cur) < 3:
                                state.floor_drawing = False
                            state.unsaved = True
                            n_left = len(state.floor_vertices[-1]) if state.floor_vertices else 0
                            flash(f"Floor vertex deleted ({n_left} left in current polygon)")
                    elif state.floor_mode:
                        pass
                    else:
                        ai = state.ref_active
                        if (state.ref_images and 0 <= ai < len(state.ref_images)
                                and not state.selected_door
                                and not state.selected_walls
                                and not state.selected_wall):
                            state.ref_images.pop(ai)
                            state.ref_active = min(ai, len(state.ref_images)-1)
                            flash("Reference image deleted")
                    if state.floor_mode:
                        pass
                    elif state.selected_door:
                        w, d = state.selected_door
                        if d in w.doors:
                            state._push_snapshot(); w.doors.remove(d)
                        state.selected_door = None; state.unsaved = True
                    elif state.selected_walls:
                        state._push_snapshot()
                        to_delete = set(id(w) for w in state.selected_walls)
                        state.walls = [w for w in state.walls if id(w) not in to_delete]
                        state.selected_walls = []; state.selected_wall = None
                        state.unsaved = True; flash("Deleted selected walls")
                    elif state.selected_wall:
                        state.delete_wall(state.selected_wall); state.selected_wall = None

                elif ev.key == pygame.K_LEFT and state.selected_door:
                    state._push_snapshot()
                    state.selected_door[1]['offset'] = max(0.05, state.selected_door[1]['offset'] - 0.05)
                    state.unsaved = True
                elif ev.key == pygame.K_RIGHT and state.selected_door:
                    state._push_snapshot()
                    state.selected_door[1]['offset'] = min(0.95, state.selected_door[1]['offset'] + 0.05)
                    state.unsaved = True
                elif ev.key == pygame.K_MINUS and state.selected_door:
                    state._push_snapshot()
                    state.selected_door[1]['width'] = max(18, state.selected_door[1]['width'] - 9)
                    state.unsaved = True
                elif ev.key == pygame.K_EQUALS and state.selected_door:
                    state._push_snapshot()
                    state.selected_door[1]['width'] = min(400, state.selected_door[1]['width'] + 9)
                    state.unsaved = True

                elif ev.key in (pygame.K_HOME, pygame.K_0):
                    cam_x = cam_y = 0.0; zoom = 1.0

                elif state.ref_images and ev.key == pygame.K_LEFTBRACKET:
                    ai = state.ref_active
                    if 0 <= ai < len(state.ref_images):
                        state.ref_images[ai]['opacity'] = max(0, state.ref_images[ai]['opacity']-20)
                elif state.ref_images and ev.key == pygame.K_RIGHTBRACKET:
                    ai = state.ref_active
                    if 0 <= ai < len(state.ref_images):
                        state.ref_images[ai]['opacity'] = min(255, state.ref_images[ai]['opacity']+20)

                elif ev.key == pygame.K_ESCAPE:
                    if state.drawing: state.drawing = False
                    else:
                        state.selected_wall  = None; state.selected_walls = []
                        state.selected_door  = None
                        state.box_start      = None; state.box_end = None

                elif ev.key == pygame.K_TAB:
                    state.meta = open_meta_dialog(screen, font, font_sm, clock, state.meta)
                    state.unsaved = True

                elif ev.key == pygame.K_s and mod:
                    try: flash(f"Saved → {os.path.relpath(state.save_to_json())}")
                    except Exception as e: flash(f"Error: {e}", (220, 80, 80))

                elif ev.key == pygame.K_o and mod:
                    entry = open_load_dialog(screen, font, font_sm, clock)
                    if entry:
                        state.load_from_entry(entry); zoom = 1.0
                        bx, by, bw, bh = state.bounding_box()
                        cam_x, cam_y = bx + bw/2, by + bh/2
                        flash(f"Loaded: {state.meta['id']}")

                elif ev.key == pygame.K_n and mod:
                    state.clear(); cam_x = cam_y = 0.0; zoom = 1.0; flash("New canvas")

                elif ev.key == pygame.K_q:
                    if state.unsaved:
                        flash(f"Unsaved! {_MOD_LABEL}+S to save, Q again to quit", (220,100,80))
                    else:
                        pygame.quit(); sys.exit()

        # ── Draw ──────────────────────────────────────────────────────────────
        screen.fill(BG)
        canvas_clip = pygame.Rect(0, 0, CANVAS_W, WIN_H - STATUS_H)
        screen.set_clip(canvas_clip)
        draw_grid(screen, cam_x, cam_y, zoom)
        draw_ruler_labels(screen, font_sm, cam_x, cam_y, zoom)
        draw_ref_images(screen, state, cam_x, cam_y, zoom)

        # Floor vertex hover (only last polygon is interactive)
        _hover_fv = -1
        if state.floor_mode and state.floor_vertices:
            cur = state.floor_vertices[-1]
            _fv_pick_r = max(16, 16 / zoom)
            for _fi, (_fx, _fy) in enumerate(cur):
                if math.hypot(raw_wx - _fx, raw_wy - _fy) < _fv_pick_r:
                    _hover_fv = _fi; break
        draw_floor(screen, state, cam_x, cam_y, zoom, hover_fv=_hover_fv)
        draw_walls(screen, state, cam_x, cam_y, zoom, hover_wall,
                   hover_ep=(_hover_ep_w, _hover_ep_i))

        if state.preview_on:
            draw_preview(screen, state, cam_x, cam_y, zoom)

        # Wall preview line
        if state.tool == 'wall' and state.drawing:
            sx1, sy1 = w2s(*state.draw_start, cam_x, cam_y, zoom)
            pygame.draw.line(screen, PREVIEW_COL, (sx1, sy1), (mx, my),
                             max(1, int(2 * max(zoom, 0.3))))

        # Floor preview rubber-band line (from last vertex of current polygon)
        if state.floor_mode and state.floor_drawing and state.floor_vertices and state.floor_vertices[-1]:
            lx, ly = w2s(*state.floor_vertices[-1][-1], cam_x, cam_y, zoom)
            pygame.draw.line(screen, FLOOR_V_COL, (lx, ly), (mx, my), 1)

        # Box selection rectangle
        if state.box_start and state.box_end:
            bsx1, bsy1 = w2s(*state.box_start, cam_x, cam_y, zoom)
            bsx2, bsy2 = w2s(*state.box_end,   cam_x, cam_y, zoom)
            rx = min(bsx1, bsx2); ry = min(bsy1, bsy2)
            rw = abs(bsx2 - bsx1); rh = abs(bsy2 - bsy1)
            box_surf = pygame.Surface((max(rw,1), max(rh,1)), pygame.SRCALPHA)
            box_surf.fill((80, 160, 240, 35))
            screen.blit(box_surf, (rx, ry))
            pygame.draw.rect(screen, (100, 180, 255), (rx, ry, max(rw,1), max(rh,1)), 1)

        # Snap indicator
        if snap_pt:
            ssx, ssy = w2s(*snap_pt, cam_x, cam_y, zoom)
            pygame.draw.circle(screen, (255, 160, 60), (ssx, ssy), max(6, int(8*zoom)), 2)

        # Crosshair cursor
        cx_, cy_ = w2s(wx, wy, cam_x, cam_y, zoom)
        pygame.draw.line(screen, (70, 80, 70), (cx_-12, cy_), (cx_+12, cy_))
        pygame.draw.line(screen, (70, 80, 70), (cx_, cy_-12), (cx_, cy_+12))
        screen.set_clip(None)

        # Selected wall / door info
        if state.selected_wall:
            w = state.selected_wall
            info = font_sm.render(
                f"Wall #{w.id}  {w.length()/36:.2f}m  "
                f"({w.x1:.0f},{w.y1:.0f})→({w.x2:.0f},{w.y2:.0f})  doors={len(w.doors)}",
                True, (180, 200, 160))
            screen.blit(info, (8, 8))
        if state.selected_door:
            w, d = state.selected_door
            screen.blit(font_sm.render(
                f"Door  offset={d['offset']:.2f}  width={d['width']}px={d['width']/36:.1f}m  "
                f"←→ move  -/+ resize  Del remove",
                True, (255,160,80)), (8, 24))

        draw_toolbar(screen, state, font_sm, hover_btn, mx, my)
        draw_menubar(screen, state, font_sm, mx, my)
        draw_status(screen, font_sm, state, mode_str, zoom)

        if flash_timer > 0:
            show_flash(screen, font_sm, flash_msg)
            flash_timer -= 1

        if state.img_ctx_pos is not None:
            draw_img_ctx_menu(screen, font_sm, state.img_ctx_pos)
        draw_wall_context_panel(screen, state, font, font_sm)

        pygame.display.flip()
        clock.tick(60)


if __name__ == '__main__':
    log_file = setup_logging('editor')
    _log = get_logger('building_editor')
    print(f"Log file: {log_file}")
    try:
        main()
    except Exception:
        import sys
        _log.critical('Editor crashed with unhandled exception', exc_info=True)
        print(f'\n[CRASH] See log for details: {log_file}', file=sys.stderr)
        sys.exit(1)
