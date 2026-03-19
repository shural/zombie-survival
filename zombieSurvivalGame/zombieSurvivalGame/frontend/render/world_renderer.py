"""
WorldRenderer — draws all static world obstacles.

All visual logic that was previously embedded in Building.draw(),
Rock.draw(), Tree.draw() now lives here.  Obstacles expose only data
interfaces (get_colliders, get_edge_segments, etc.); this module
handles all pygame draw calls.

Usage (via World):
    ctx = RenderContext(screen, camera.scroll_x, camera.scroll_y, camera.scale)
    world_renderer.draw_floors(obstacles, ctx)
    world_renderer.draw_obstacles(obstacles, ctx)
"""

from __future__ import annotations

import math
import pygame
import pygame.gfxdraw

from frontend.render.render_context import RenderContext
from shared.building_type import BUILDING_TYPES
from frontend.entities.street import Street


class WorldRenderer:
    """
    Stateless renderer for world obstacles.

    One instance lives in World.  All draw methods are side-effect only
    (write to ctx.surface); no state is stored between frames.
    """

    # ------------------------------------------------------------------
    # Public API  (called by World)
    # ------------------------------------------------------------------

    def draw_streets(self, streets: list, ctx: RenderContext) -> None:
        """Draw street / sidewalk ground segments (Layer 1.1, before building floors)."""
        vr = ctx.view_rect()
        for street in streets:
            if not vr.colliderect(street.get_bounding_rect()):
                continue
            if street.street_type == 'road':
                self._draw_road(street, ctx)
            elif street.street_type == 'avenue':
                self._draw_avenue(street, ctx)
            elif street.street_type == 'sidewalk':
                self._draw_sidewalk(street, ctx)
            else:
                self._draw_road(street, ctx)  # alley — same shape, darker colour

    def draw_floors(self, obstacles: list, ctx: RenderContext) -> None:
        """Draw floor / ground layers of all visible obstacles (Layer 1.5)."""
        vr = ctx.view_rect()
        for obs in obstacles:
            if not vr.colliderect(obs.get_bounding_rect()):
                continue
            cls = type(obs).__name__
            if cls == 'Building':
                self._draw_building_floor(obs, ctx)
            elif cls == 'Tree':
                self._draw_tree_shadow(obs, ctx)
            elif cls == 'Rock':
                self._draw_rock_shadow(obs, ctx)

    def draw_obstacles(self, obstacles: list, ctx: RenderContext) -> None:
        """Draw wall bodies of all visible obstacles (Layer 2.5)."""
        vr = ctx.view_rect()
        for obs in obstacles:
            if not vr.colliderect(obs.get_bounding_rect()):
                continue
            cls = type(obs).__name__
            if cls == 'Building':
                self._draw_building_walls(obs, ctx)
            elif cls == 'Tree':
                self._draw_tree(obs, ctx)
            elif cls == 'Rock':
                self._draw_rock(obs, ctx)

    # ------------------------------------------------------------------
    # Building
    # ------------------------------------------------------------------

    def _draw_building_floor(self, b, ctx: RenderContext) -> None:
        """Draw all building floor polygons."""
        for poly_verts in b.floor_polygons:
            if len(poly_verts) >= 3:
                self._draw_single_floor_poly(poly_verts, b, ctx)

    def _draw_single_floor_poly(self, verts, b, ctx: RenderContext) -> None:
        """Draw one floor polygon: base fill, rotated grid, border accent."""
        style      = BUILDING_TYPES.get(b.building_type_id)
        base_color = style.floor_color if style else (65, 68, 70)
        grid_color = style.grid_color  if style else (50, 52, 55)

        verts = list(verts)
        if len(verts) < 3:
            return

        # Base polygon fill
        pts = [(int(sx), int(sy))
               for sx, sy in (ctx.to_screen(vx, vy) for vx, vy in verts)]
        pygame.draw.polygon(ctx.surface, base_color, pts)

        # ── Rotated grid clipped to the floor polygon ─────────────────
        # Derive building orientation from the first floor-polygon edge.
        ax, ay = verts[0]
        bx_, by_ = verts[1]
        edx, edy = bx_ - ax, by_ - ay
        edge_len  = math.hypot(edx, edy)
        if edge_len < 1e-6:
            return   # degenerate polygon, skip grid
        # Local axes in world space
        ux, uy =  edx / edge_len,  edy / edge_len   # along first edge
        vx_, vy_ = -uy, ux                           # perpendicular

        # Project all vertices onto local axes to find local bounds
        cx_ = sum(w for w, _ in verts) / len(verts)
        cy_ = sum(h for _, h in verts) / len(verts)
        u_coords = [(wx - cx_) * ux + (wy - cy_) * uy for wx, wy in verts]
        v_coords = [(wx - cx_) * vx_ + (wy - cy_) * vy_ for wx, wy in verts]
        u_min, u_max = min(u_coords), max(u_coords)
        v_min, v_max = min(v_coords), max(v_coords)

        # Grid spacing in world pixels (40 px = ~1 m at 36px/m scale)
        grid_w = 40.0
        lw = max(1, ctx.to_screen_len(2))

        def _wld_to_scr(u, v):
            wx = cx_ + u * ux + v * vx_
            wy = cy_ + u * uy + v * vy_
            return ctx.to_screen(wx, wy)

        # ── Grid lines clipped to the polygon via segment intersection ────────
        def _inside_polygon(px, py, poly):
            """Ray-casting point-in-polygon test (screen integer coords)."""
            inside = False
            n = len(poly)
            j = n - 1
            for i in range(n):
                xi, yi = poly[i]
                xj, yj = poly[j]
                if ((yi > py) != (yj > py)) and \
                   (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
                    inside = not inside
                j = i
            return inside

        def _draw_clipped(p1, p2):
            """Draw grid line segment p1→p2 clipped to screen polygon `pts`."""
            x1, y1 = float(p1[0]), float(p1[1])
            x2, y2 = float(p2[0]), float(p2[1])
            dx, dy = x2 - x1, y2 - y1
            t_vals = [0.0, 1.0]
            n = len(pts)
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                ex, ey = bx - ax, by - ay
                denom = dx * ey - dy * ex
                if abs(denom) < 1e-8:
                    continue
                t = ((ax - x1) * ey - (ay - y1) * ex) / denom
                s = ((ax - x1) * dy - (ay - y1) * dx) / denom
                if 0.0 <= t <= 1.0 and 0.0 <= s <= 1.0:
                    t_vals.append(t)
            t_vals.sort()
            for i in range(len(t_vals) - 1):
                t_mid = (t_vals[i] + t_vals[i + 1]) * 0.5
                mx = x1 + t_mid * dx
                my = y1 + t_mid * dy
                if _inside_polygon(mx, my, pts):
                    sx1 = int(x1 + t_vals[i] * dx)
                    sy1 = int(y1 + t_vals[i] * dy)
                    sx2 = int(x1 + t_vals[i + 1] * dx)
                    sy2 = int(y1 + t_vals[i + 1] * dy)
                    pygame.draw.line(ctx.surface, grid_color,
                                     (sx1, sy1), (sx2, sy2), lw)

        u = (u_min // grid_w) * grid_w
        while u <= u_max + grid_w:
            _draw_clipped(_wld_to_scr(u, v_min), _wld_to_scr(u, v_max))
            u += grid_w

        v = (v_min // grid_w) * grid_w
        while v <= v_max + grid_w:
            _draw_clipped(_wld_to_scr(u_min, v), _wld_to_scr(u_max, v))
            v += grid_w

        # Inner border accent along the polygon edge
        pygame.draw.polygon(ctx.surface, (45, 48, 50), pts, max(1, lw))

    # Simple texture cache: path → surface (None = failed to load)
    _tex_cache: dict = {}

    def _get_texture(self, path: str) -> 'pygame.Surface | None':
        if path not in self._tex_cache:
            import os
            full = os.path.join(
                os.path.dirname(__file__), '..', 'assets', 'textures', path
            )
            try:
                self._tex_cache[path] = pygame.image.load(full).convert()
            except Exception:
                self._tex_cache[path] = None
        return self._tex_cache[path]

    # Absolute-path texture cache (for ref-image extracted textures)
    _tex_cache_abs: dict = {}

    def _get_texture_abs(self, abs_path: str) -> 'pygame.Surface | None':
        if abs_path not in self._tex_cache_abs:
            try:
                self._tex_cache_abs[abs_path] = pygame.image.load(abs_path).convert()
            except Exception:
                self._tex_cache_abs[abs_path] = None
        return self._tex_cache_abs[abs_path]

    # ── Two-level texture cache ────────────────────────────────────────────────
    # Level 1: sampled+rotated tex surface per (path, mode, uv, len_s, tck_s, angle)
    # Level 2: composite (base_arr, mask_3) numpy arrays per (wall_hash, brw, brh)
    # Both are invariant to camera pan; only invalidated by zoom changes.
    _tex_surf_cache:    dict = {}
    _TEX_SURF_CACHE_MAX: int = 2000
    _composite_cache:   dict = {}
    _COMPOSITE_CACHE_MAX: int = 500

    def _draw_building_walls(self, b, ctx: RenderContext) -> None:
        """
        Draw building wall segments as oriented rectangles.

        Per-wall colour and texture overrides are read from WallDef.
        If a wall has a texture path and the asset exists it is tiled along
        the wall rectangle; otherwise flat colour is used.
        Walls without a colour override inherit the building-type wall_color.
        """
        from shared.building_type import WallDef
        style         = BUILDING_TYPES.get(b.building_type_id)
        default_color = style.wall_color if style else (100, 105, 110)
        shadow_color  = (30, 35, 40)
        border_color  = (25, 28, 30)

        for seg in b._wall_segments:
            # Unpack coords + per-wall overrides
            if isinstance(seg, WallDef):
                x1, y1, x2, y2 = seg.x1, seg.y1, seg.x2, seg.y2
                wall_color = seg.color if seg.color is not None else default_color
                # Texture priority: per-wall → building-type default → None
                texture = seg.texture if seg.texture is not None else (
                    style.wall_texture if style else None
                )
                # Thickness priority: per-wall override → building default
                ht = (seg.thickness / 2) if seg.thickness is not None else (b.wall_thickness / 2)
            else:
                x1, y1, x2, y2 = seg
                wall_color = default_color
                texture    = style.wall_texture if style else None
                ht         = b.wall_thickness / 2

            dx = x2 - x1; dy = y2 - y1
            length = math.hypot(dx, dy)
            if length < 1e-6:
                continue

            nx = -dy / length; ny = dx / length
            corners_world = [
                (x1 + nx*ht, y1 + ny*ht),
                (x2 + nx*ht, y2 + ny*ht),
                (x2 - nx*ht, y2 - ny*ht),
                (x1 - nx*ht, y1 - ny*ht),
            ]
            corners = [(int(sx), int(sy))
                       for sx, sy in (ctx.to_screen(wx, wy) for wx, wy in corners_world)]

            # Shadow
            shadow_off = max(1, ctx.to_screen_len(5))
            pygame.draw.polygon(ctx.surface, shadow_color,
                                [(x+shadow_off, y+shadow_off) for x,y in corners])

            # Wall body: texture tile, stretch, crop, or flat colour
            tex_surf      = None
            tex_is_rotated = False
            tex_mode = seg.texture_mode if isinstance(seg, WallDef) else None
            tex_uv   = seg.texture_uv   if isinstance(seg, WallDef) else None
            angle_deg = math.degrees(math.atan2(dy, dx))
            angle_r   = round(angle_deg * 2) / 2   # nearest 0.5° for cache key
            if texture:
                if tex_mode == 'stretch':
                    raw_tex = self._get_texture_abs(texture)
                    if raw_tex:
                        wall_len_s = max(1, int(ctx.to_screen_len(length)))
                        wall_tck_s = max(1, int(ctx.to_screen_len(ht * 2)))
                        _tk = (texture, 'stretch', None, wall_len_s, wall_tck_s, angle_r)
                        if _tk not in self._tex_surf_cache:
                            _ts = pygame.transform.smoothscale(raw_tex, (wall_len_s, wall_tck_s))
                            if len(self._tex_surf_cache) > self._TEX_SURF_CACHE_MAX:
                                self._tex_surf_cache.clear()
                            self._tex_surf_cache[_tk] = pygame.transform.rotate(_ts, -angle_deg)
                        tex_surf = self._tex_surf_cache[_tk]
                        tex_is_rotated = True

                elif tex_mode == 'crop' and tex_uv and len(tex_uv) == 8:
                    import numpy as np
                    raw_tex = self._get_texture_abs(texture)
                    if raw_tex:
                        wall_len_s = max(1, int(ctx.to_screen_len(length)))
                        wall_tck_s = max(1, int(ctx.to_screen_len(ht * 2)))
                        _tk = (texture, 'crop8', tuple(tex_uv), wall_len_s, wall_tck_s, angle_r)
                        if _tk not in self._tex_surf_cache:
                            arr = pygame.surfarray.array3d(raw_tex)
                            img_w, img_h = arr.shape[0], arr.shape[1]
                            p0 = np.array([tex_uv[0], tex_uv[1]], dtype=float)
                            p1 = np.array([tex_uv[2], tex_uv[3]], dtype=float)
                            p3 = np.array([tex_uv[6], tex_uv[7]], dtype=float)
                            u  = (np.arange(wall_len_s) + 0.5) / wall_len_s
                            v  = (np.arange(wall_tck_s) + 0.5) / wall_tck_s
                            uu, vv = np.meshgrid(u, v)
                            dp01 = p1 - p0;  dp03 = p3 - p0
                            src_x = p0[0] + uu * dp01[0] + vv * dp03[0]
                            src_y = p0[1] + uu * dp01[1] + vv * dp03[1]
                            xi = np.clip(src_x.astype(int), 0, img_w - 1)
                            yi = np.clip(src_y.astype(int), 0, img_h - 1)
                            out = arr[xi, yi]
                            _ts = pygame.surfarray.make_surface(out.transpose(1, 0, 2).copy())
                            _ts = pygame.transform.rotate(_ts, -angle_deg)
                            if len(self._tex_surf_cache) > self._TEX_SURF_CACHE_MAX:
                                self._tex_surf_cache.clear()
                            self._tex_surf_cache[_tk] = _ts
                        tex_surf = self._tex_surf_cache[_tk]
                        tex_is_rotated = True

                elif tex_mode == 'crop' and tex_uv and len(tex_uv) == 5:
                    raw_tex = self._get_texture_abs(texture)
                    if raw_tex:
                        cx_, cy_, len_px, thick_px, ang = tex_uv
                        wall_len_s = max(1, int(ctx.to_screen_len(length)))
                        wall_tck_s = max(1, int(ctx.to_screen_len(ht * 2)))
                        _tk = (texture, 'crop5', tuple(tex_uv), wall_len_s, wall_tck_s, angle_r)
                        if _tk not in self._tex_surf_cache:
                            rotated = pygame.transform.rotate(raw_tex, -ang)
                            rw, rh = rotated.get_size()
                            orig_cx = raw_tex.get_width()  / 2
                            orig_cy = raw_tex.get_height() / 2
                            off_x = cx_ - orig_cx;  off_y = cy_ - orig_cy
                            ang_rad = math.radians(ang)
                            cos_a_, sin_a_ = math.cos(ang_rad), math.sin(ang_rad)
                            off_x_rot =  off_x * cos_a_ + off_y * sin_a_
                            off_y_rot = -off_x * sin_a_ + off_y * cos_a_
                            r_cx = rw/2 + off_x_rot;  r_cy = rh/2 + off_y_rot
                            crop_x = max(0, int(r_cx - len_px/2))
                            crop_y = max(0, int(r_cy - thick_px/2))
                            crop_w = max(1, min(int(len_px), rw - crop_x))
                            crop_h = max(1, min(int(thick_px), rh - crop_y))
                            _ts = None
                            if crop_w > 0 and crop_h > 0:
                                cropped = rotated.subsurface((crop_x, crop_y, crop_w, crop_h))
                                _ts = pygame.transform.smoothscale(cropped, (wall_len_s, wall_tck_s))
                                _ts = pygame.transform.rotate(_ts, -ang)
                            if len(self._tex_surf_cache) > self._TEX_SURF_CACHE_MAX:
                                self._tex_surf_cache.clear()
                            self._tex_surf_cache[_tk] = _ts
                        tex_surf = self._tex_surf_cache[_tk]
                        if tex_surf:
                            tex_is_rotated = True
                else:
                    # Legacy: tile from assets/textures/walls/
                    tex_surf = self._get_texture(texture)

            if tex_surf:
                xs = [p[0] for p in corners]; ys = [p[1] for p in corners]
                brx, bry = int(min(xs)), int(min(ys))
                brw = max(1, int(max(xs)) - brx)
                brh = max(1, int(max(ys)) - bry)

                # ── Composite cache: base_arr + mask_3 are invariant to camera pan ──
                # brw/brh encode zoom + angle; hash(seg) encodes wall identity.
                # Only needs recomputation when zoom changes significantly.
                _ck = (hash(seg) if isinstance(seg, WallDef) else id(seg), brw, brh)
                if _ck in self._composite_cache:
                    base_arr, mask_3 = self._composite_cache[_ck]
                else:
                    import numpy as np
                    base = pygame.Surface((brw, brh))
                    tw, th = tex_surf.get_size()
                    if tex_is_rotated:
                        bx_ = (brw - tw) // 2;  by_ = (brh - th) // 2
                        base.blit(tex_surf, (bx_, by_))
                    else:
                        for ty_ in range(0, brh, max(1, th)):
                            for tx_ in range(0, brw, max(1, tw)):
                                base.blit(tex_surf, (tx_, ty_))
                    mask_rgb = pygame.Surface((brw, brh))
                    mask_rgb.fill((0, 0, 0))
                    poly_local = [(x - brx, y - bry) for x, y in corners]
                    pygame.draw.polygon(mask_rgb, (255, 255, 255), poly_local)
                    mask_arr = pygame.surfarray.array3d(mask_rgb)[:, :, 0]
                    mask_3   = (mask_arr.astype(np.float32) / 255.0)[:, :, np.newaxis]
                    base_arr = pygame.surfarray.array3d(base)   # copy, not view
                    if len(self._composite_cache) > self._COMPOSITE_CACHE_MAX:
                        self._composite_cache.clear()
                    self._composite_cache[_ck] = (base_arr, mask_3)

                # ── Per-frame: clip to screen and blend with live screen pixels ──
                cx0 = max(0, brx); cy0 = max(0, bry)
                cx1 = min(ctx.surface.get_width(),  brx + brw)
                cy1 = min(ctx.surface.get_height(), bry + brh)
                lx, ly   = cx0 - brx, cy0 - bry
                w_actual = min(cx1 - cx0, brw - lx)
                h_actual = min(cy1 - cy0, brh - ly)
                if w_actual > 0 and h_actual > 0:
                    import numpy as np
                    ctx_ptr = None
                    try:
                        ctx_ptr = pygame.surfarray.pixels3d(ctx.surface)
                        region  = ctx_ptr[cx0:cx0+w_actual, cy0:cy0+h_actual]
                        tex_reg = base_arr[lx:lx+w_actual, ly:ly+h_actual]
                        m3_reg  = mask_3  [lx:lx+w_actual, ly:ly+h_actual]
                        blended = (tex_reg.astype(np.float32) * m3_reg
                                   + region.astype(np.float32) * (1.0 - m3_reg))
                        region[:] = blended.astype(np.uint8)
                    finally:
                        del ctx_ptr
            else:
                pygame.draw.polygon(ctx.surface, wall_color, corners)

            highlight_color = tuple(min(255, c+30) for c in wall_color)
            border_w = max(1, ctx.to_screen_len(2))
            pygame.draw.polygon(ctx.surface, border_color, corners, border_w)
            pygame.draw.line(ctx.surface, highlight_color, corners[0], corners[1],
                             max(1, ctx.to_screen_len(2)))


    # ------------------------------------------------------------------
    # Street / sidewalk
    # ------------------------------------------------------------------

    def _street_corners(
        self, street: 'Street', ctx: RenderContext
    ) -> list[tuple[int, int]] | None:
        """
        Compute the 4 screen-space corners of a thick road segment.
        Returns None if the segment is degenerate.
        """
        x1, y1, x2, y2 = street.x1, street.y1, street.x2, street.y2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return None
        ht = street.width / 2
        nx = -dy / length
        ny =  dx / length
        world_corners = [
            (x1 + nx * ht, y1 + ny * ht),
            (x2 + nx * ht, y2 + ny * ht),
            (x2 - nx * ht, y2 - ny * ht),
            (x1 - nx * ht, y1 - ny * ht),
        ]
        return [(int(sx), int(sy))
                for sx, sy in (ctx.to_screen(wx, wy) for wx, wy in world_corners)]

    def _draw_road(self, street: 'Street', ctx: RenderContext) -> None:
        corners = self._street_corners(street, ctx)
        if not corners:
            return

        colour = (42, 42, 46) if street.street_type == 'road' else (35, 33, 31)
        pygame.draw.polygon(ctx.surface, colour, corners)

        # kerb line
        kerb_w = max(1, ctx.to_screen_len(2))
        kerb_c = (28, 28, 30)
        pygame.draw.polygon(ctx.surface, kerb_c, corners, kerb_w)

        if street.street_type != 'road':
            return  # alley — no centre line

        # White dashed centre line
        sx1, sy1 = ctx.to_screen(street.x1, street.y1)
        sx2, sy2 = ctx.to_screen(street.x2, street.y2)
        seg_len_px = math.hypot(sx2 - sx1, sy2 - sy1)
        if seg_len_px < 2:
            return
        dash_on  = max(4, ctx.to_screen_len(24))
        dash_off = max(2, ctx.to_screen_len(16))
        period   = dash_on + dash_off
        ux = (sx2 - sx1) / seg_len_px
        uy = (sy2 - sy1) / seg_len_px
        t = 0.0
        while t < seg_len_px:
            t_end = min(t + dash_on, seg_len_px)
            p1 = (int(sx1 + ux * t),    int(sy1 + uy * t))
            p2 = (int(sx1 + ux * t_end), int(sy1 + uy * t_end))
            pygame.draw.line(ctx.surface, (210, 210, 190), p1, p2,
                             max(1, ctx.to_screen_len(2)))
            t += period

    def _draw_avenue(self, street: 'Street', ctx: RenderContext) -> None:
        """
        Avenue — wide connector road between CBD and sub-centers.
        Darker asphalt than a regular road, double solid yellow centre lines.
        """
        corners = self._street_corners(street, ctx)
        if not corners:
            return

        # Asphalt body — slightly darker/bluer than regular road
        pygame.draw.polygon(ctx.surface, (38, 38, 42), corners)

        # Kerb
        kerb_w = max(1, ctx.to_screen_len(3))
        pygame.draw.polygon(ctx.surface, (22, 22, 24), corners, kerb_w)

        # Double solid yellow centre lines
        sx1, sy1 = ctx.to_screen(street.x1, street.y1)
        sx2, sy2 = ctx.to_screen(street.x2, street.y2)
        seg_len_px = math.hypot(sx2 - sx1, sy2 - sy1)
        if seg_len_px < 2:
            return
        ux = (sx2 - sx1) / seg_len_px
        uy = (sy2 - sy1) / seg_len_px
        # Perpendicular offset for double-line separation
        perp_off = max(1, ctx.to_screen_len(4))
        lw = max(1, ctx.to_screen_len(2))
        for sign in (+1, -1):
            ox = -uy * perp_off * sign
            oy =  ux * perp_off * sign
            p1 = (int(sx1 + ox), int(sy1 + oy))
            p2 = (int(sx2 + ox), int(sy2 + oy))
            pygame.draw.line(ctx.surface, (220, 190, 50), p1, p2, lw)

    def _draw_sidewalk(self, street: 'Street', ctx: RenderContext) -> None:
        corners = self._street_corners(street, ctx)
        if not corners:
            return

        pygame.draw.polygon(ctx.surface, (78, 75, 68), corners)
        # Note: concrete slab lines removed — with 400 overlapping sidewalks
        # the per-segment grid created a dense mesh artifact across the city.

    # ------------------------------------------------------------------
    # Tree
    # ------------------------------------------------------------------

    def _draw_tree_shadow(self, t, ctx: RenderContext) -> None:
        sx, sy = ctx.to_screen(t.x, t.y)
        cr = t.canopy_radius
        shadow_w = ctx.to_screen_len(cr * 2.4)
        shadow_h = ctx.to_screen_len(cr * 1.6)
        shadow_surf = pygame.Surface((max(1, shadow_w), max(1, shadow_h)),
                                     pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (0, 0, 0, 30), shadow_surf.get_rect())
        ctx.surface.blit(shadow_surf, (
            int(sx - shadow_surf.get_width()  / 2 + ctx.to_screen_len(5)),
            int(sy - shadow_surf.get_height() / 2 + ctx.to_screen_len(8)),
        ))

    def _draw_tree(self, t, ctx: RenderContext) -> None:
        sx, sy = ctx.to_screen(t.x, t.y)
        pos_x, pos_y = int(sx), int(sy)

        canopy_r         = max(1, ctx.to_screen_len(t.canopy_radius))
        canopy_color     = (34, 85, 34)
        canopy_highlight = (50, 110, 50)

        pygame.gfxdraw.aacircle(ctx.surface, pos_x, pos_y, canopy_r, canopy_color)
        pygame.gfxdraw.filled_circle(ctx.surface, pos_x, pos_y, canopy_r, canopy_color)

        hl_off = max(1, ctx.to_screen_len(4))
        pygame.gfxdraw.filled_circle(ctx.surface,
                                     pos_x - hl_off, pos_y - hl_off,
                                     max(1, int(canopy_r * 0.6)),
                                     canopy_highlight)

        trunk_r     = max(1, ctx.to_screen_len(t.radius * 0.7))
        trunk_color = (80, 55, 30)
        pygame.gfxdraw.aacircle(ctx.surface, pos_x, pos_y, trunk_r, trunk_color)
        pygame.gfxdraw.filled_circle(ctx.surface, pos_x, pos_y, trunk_r, trunk_color)

    # ------------------------------------------------------------------
    # Rock
    # ------------------------------------------------------------------

    def _draw_rock_shadow(self, r, ctx: RenderContext) -> None:
        sx, sy = ctx.to_screen(r.x + 3, r.y + 3)
        sw = ctx.to_screen_len(r.width)
        sh = ctx.to_screen_len(r.height)
        shadow_surf = pygame.Surface((max(1, sw), max(1, sh)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (0, 0, 0, 25), shadow_surf.get_rect())
        ctx.surface.blit(shadow_surf, (int(sx), int(sy)))

    def _draw_rock(self, r, ctx: RenderContext) -> None:
        sx, sy = ctx.to_screen(r.x, r.y)
        sw = ctx.to_screen_len(r.width)
        sh = ctx.to_screen_len(r.height)
        screen_rect = pygame.Rect(int(sx), int(sy), sw, sh)

        rock_color      = (110, 105, 100)
        highlight_color = (135, 130, 125)

        pygame.draw.rect(ctx.surface, rock_color, screen_rect, border_radius=6)

        hl_pad = max(1, ctx.to_screen_len(3))
        hl_rect = pygame.Rect(
            screen_rect.x + hl_pad,
            screen_rect.y + max(1, ctx.to_screen_len(2)),
            max(1, sw - hl_pad * 2),
            max(1, sh // 2),
        )
        pygame.draw.rect(ctx.surface, highlight_color, hl_rect, border_radius=4)
