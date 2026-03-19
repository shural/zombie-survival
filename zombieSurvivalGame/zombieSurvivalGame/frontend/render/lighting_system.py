"""
lighting_system.py — Central lighting manager.

Usage (every frame in main.py):
    lighting_system.clear()
    src = player.get_flashlight_source()
    if src:
        lighting_system.register(src)
    lighting_system.render(particle_surface, world, camera,
                           puddles=weather_system.puddles,
                           global_wetness=weather_system.global_wetness)
"""

import math
import numpy as np
import pygame
import pygame.gfxdraw
from typing import Optional, List

from frontend.render.light_source import LightSource
from frontend.render.ray_caster import compute_visibility_polygon

# ---------------------------------------------------------------------------
# Tuning constants
# ---------------------------------------------------------------------------

# Inverse-square falloff: brightness = 1 / (1 + FALLOFF_K * d²)
# Higher = faster falloff; tune so brightness at max_dist is imperceptibly small
FALLOFF_K = 0.0001


# Penumbra (soft cone edge) settings
# PENUMBRA_HALF: angular width of the transition zone OUTSIDE the main cone (radians)
PENUMBRA_HALF  = 0.008   # ≈ 10°
# PENUMBRA_RATIO: fraction of total intensity used for the penumbra pass.
# Main cone (bright) = (1 - RATIO) × intensity
# Penumbra zone      = RATIO × intensity  ← only the outer pass reaches here
PENUMBRA_RATIO = 0.35

# Shadow blur divisor: mask is downscaled to (sw//DIV, sh//DIV) then
# upscaled back to create a box-filter blur on shadow boundaries.
# Higher = softer shadow edge (penumbra zone).
SHADOW_BLUR_DIV = 3

# Puddle reflection: refl_color = light.color * WATER_BLEND + white * (1 - WATER_BLEND)
WATER_BLEND = 0.6
# Multiplier applied on top of the gradient brightness for puddle highlights.
# Higher = brighter specular sheen. Tune alongside FALLOFF_K.
REFL_INTENSITY = 4.0

# Wall glow: lit wall faces get a halo+core line highlight via BLEND_RGBA_ADD.
# INTENSITY multiplies the distance-falloff brightness so walls pop visually.
# Tune HALO_W / CORE_W for thicker-or-thinner streaks.
WALL_GLOW_INTENSITY = 1.5
WALL_GLOW_HALO_W    = 9     # px — soft outer halo
WALL_GLOW_CORE_W    = 3     # px — sharp bright core
# Blend ratio for wall glow colour (same scale as WATER_BLEND):
# 0.0 = pure white, 1.0 = pure light colour
WALL_GLOW_COLOR_BLEND = 0.5

# Number of base rays shot inside the cone
NUM_RAYS = 120


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _point_in_polygon(px: float, py: float, poly: List[tuple]) -> bool:
    """
    Ray-casting point-in-polygon test (integer-free, works for screen coords).
    """
    n = len(poly)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _falloff(d: float, intensity: float) -> float:
    """Return normalised brightness [0, 1] at distance d."""
    return intensity / (1.0 + FALLOFF_K * d * d)


def _blend_color(c1: tuple, c2: tuple, t: float) -> tuple:
    """Linear interpolation between two RGB tuples; t in [0, 1] → c2."""
    return (
        int(c1[0] * (1 - t) + c2[0] * t),
        int(c1[1] * (1 - t) + c2[1] * t),
        int(c1[2] * (1 - t) + c2[2] * t),
    )


# ---------------------------------------------------------------------------
# Main system
# ---------------------------------------------------------------------------

class LightingSystem:
    """
    Collects LightSource registrations each frame and renders them all
    onto a SRCALPHA surface that is later blit with BLEND_RGBA_ADD.
    """

    def __init__(self):
        self._lights: list[LightSource] = []
        # Reusable full-screen surfaces — reallocated only when screen size changes
        self._grad_surf: pygame.Surface = None
        self._mask_surf: pygame.Surface = None
        self._surf_size: tuple = (0, 0)
        # Pre-baked radial gradient surfaces keyed by (color, intensity, max_dist).
        # Built once with NumPy; reused every frame while light params are unchanged.
        self._prebaked: dict = {}
        # Per-puddle smoothed brightness for reflection (keyed by id(puddle)).
        # Exponential moving average eliminates discrete jumps when the cone
        # edge sweeps across individual sample points.
        self._puddle_brightness: dict = {}

    # ------------------------------------------------------------------
    # Registration API
    # ------------------------------------------------------------------

    def clear(self):
        """Call at the start of every frame before registering lights."""
        self._lights.clear()

    def register(self, light: Optional[LightSource]):
        """Register a light source for this frame. Silently ignores None."""
        if light is not None:
            self._lights.append(light)

    # ------------------------------------------------------------------
    # Pre-baked gradient cache
    # ------------------------------------------------------------------

    def _get_prebaked_gradient(self, color: tuple, intensity: float,
                               max_dist: float) -> pygame.Surface:
        """
        Return (and permanently cache) a radial gradient surface of size
        (2r+1, 2r+1) centred at (r, r), where r = int(max_dist).

        NumPy vectorises the entire distance → brightness computation in one
        call, so this is only expensive on the *first* frame for each unique
        set of light parameters.  For a player flashlight whose params never
        change, the surface is built exactly once.
        """
        key = (color, round(intensity, 4), int(max_dist))
        if key in self._prebaked:
            return self._prebaked[key]

        r    = int(max_dist)
        size = 2 * r + 1
        cr, cg, cb = color

        # --- NumPy: compute per-pixel alpha from inverse-square falloff ---
        y_idx, x_idx = np.ogrid[0:size, 0:size]
        dist_sq  = ((x_idx - r) ** 2 + (y_idx - r) ** 2).astype(np.float32)
        # brightness ∈ [0, 1] per pixel
        brightness = np.clip(
            intensity / (1.0 + FALLOFF_K * dist_sq),
            0.0, 1.0
        )   # shape (size, size), numpy row=y / col=x

        # BLEND_RGBA_ADD adds RGB directly and ignores alpha, so we MUST
        # store premultiplied RGB: R_stored = brightness × R_color.
        # Without this, far pixels (brightness≈0) would still add full R=255.
        r_chan = np.clip(brightness * cr, 0, 255).astype(np.uint8)  # (size, size)
        g_chan = np.clip(brightness * cg, 0, 255).astype(np.uint8)
        b_chan = np.clip(brightness * cb, 0, 255).astype(np.uint8)
        a_chan = np.clip(brightness * 255, 0, 255).astype(np.uint8)

        # --- Fill a pygame SRCALPHA surface via surfarray ---
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))

        # pixels3d → (width, height, 3) in pygame (x, y) convention
        # numpy arrays are (height, width); transpose before assigning.
        rgb_arr = pygame.surfarray.pixels3d(surf)
        rgb_arr[:, :, 0] = r_chan.T
        rgb_arr[:, :, 1] = g_chan.T
        rgb_arr[:, :, 2] = b_chan.T
        del rgb_arr

        # pixels_alpha → (width, height) in pygame (x, y) convention
        a_arr = pygame.surfarray.pixels_alpha(surf)
        a_arr[:] = a_chan.T
        del a_arr

        self._prebaked[key] = surf
        return surf

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def render(
        self,
        surface: pygame.Surface,
        world,
        camera,
        puddles: list = None,
        global_wetness: float = 0.0,
        extra_segs: list = None,
    ):
        """
        Render all registered lights onto *surface*.

        Parameters
        ----------
        surface        : SRCALPHA pygame.Surface (particle/emissive layer).
        world          : World instance — used to query occluder segments.
        camera         : Camera instance for world→screen conversion.
        puddles        : List of Puddle objects from WeatherSystem (optional).
        global_wetness : Current global wetness scalar from WeatherSystem.
        extra_segs     : Additional occluder segments (e.g. character bodies)
                         in world coords, each as (x1, y1, x2, y2).
        """
        for light in self._lights:
            self._render_one(surface, light, world, camera,
                             puddles, global_wetness, extra_segs or [])

    # ------------------------------------------------------------------
    # Per-light rendering
    # ------------------------------------------------------------------

    def _render_one(
        self,
        surface: pygame.Surface,
        light: LightSource,
        world,
        camera,
        puddles,
        global_wetness: float,
        extra_segs: list = None,
    ):
        segs = world.get_light_segments(light.x, light.y, light.max_dist + 60)
        if extra_segs:
            segs = segs + extra_segs   # character bodies as additional occluders

        sw, sh = surface.get_size()
        if self._surf_size != (sw, sh):
            self._grad_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            self._mask_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            self._surf_size = (sw, sh)
        grad_surf = self._grad_surf
        mask_surf = self._mask_surf
        r = int(light.max_dist)
        ox_s, oy_s = camera.apply(light.x, light.y)
        ox_s, oy_s = int(ox_s), int(oy_s)

        def _draw(poly, prebaked, blur):
            """Blit prebaked gradient masked to poly; blur softens shadow edges."""
            if len(poly) < 3:
                return
            poly_s = [
                (int(camera.apply(wx, wy)[0]), int(camera.apply(wx, wy)[1]))
                for wx, wy in poly
            ]
            grad_surf.fill((0, 0, 0, 0))
            grad_surf.blit(prebaked, (ox_s - r, oy_s - r),
                           special_flags=pygame.BLEND_RGBA_ADD)
            mask_surf.fill((0, 0, 0, 0))
            try:
                pygame.gfxdraw.filled_polygon(mask_surf, poly_s, (255, 255, 255, 255))
            except Exception:
                pass
            if blur:
                div = SHADOW_BLUR_DIV
                small = pygame.transform.smoothscale(mask_surf, (sw // div, sh // div))
                pygame.transform.smoothscale(small, (sw, sh), mask_surf)
            grad_surf.blit(mask_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(grad_surf, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # Per-light ray count: honour override, fall back to global default
        n_rays = light.num_rays if light.num_rays > 0 else NUM_RAYS

        # Pass A: extended cone, dim (PENUMBRA_RATIO), no blur.
        #   Fills penumbra + main cone with base-level brightness.
        #   Skipped when light.skip_penumbra=True (halves cost).
        if not light.skip_penumbra:
            world_poly_ext = compute_visibility_polygon(
                origin=(light.x, light.y), angle=light.angle,
                half_angle=light.half_angle + PENUMBRA_HALF,
                segments=segs, max_dist=light.max_dist, num_rays=n_rays,
            )
            _draw(world_poly_ext,
                  self._get_prebaked_gradient(light.color,
                                              light.intensity * PENUMBRA_RATIO,
                                              light.max_dist),
                  blur=False)

        # Pass B: main cone, full brightness (or 1.0 when penumbra skipped), WITH blur.
        b_intensity = light.intensity if light.skip_penumbra else light.intensity * (1.0 - PENUMBRA_RATIO)
        world_poly_main = compute_visibility_polygon(
            origin=(light.x, light.y), angle=light.angle,
            half_angle=light.half_angle,
            segments=segs, max_dist=light.max_dist, num_rays=n_rays,
        )
        _draw(world_poly_main,
              self._get_prebaked_gradient(light.color, b_intensity, light.max_dist),
              blur=not light.skip_penumbra)  # no blur needed when penumbra already off


        # Pass C: puddle reflections
        if puddles and global_wetness > 0.01 and len(world_poly_main) >= 3:
            screen_poly_main = [
                (int(camera.apply(wx, wy)[0]), int(camera.apply(wx, wy)[1]))
                for wx, wy in world_poly_main
            ]
            self._render_puddle_reflections(
                surface, light, world_poly_main, screen_poly_main,
                puddles, global_wetness, camera,
            )

        # Pass D: wall glow
        if len(world_poly_main) >= 3:
            self._render_wall_glow(surface, light, segs, world_poly_main, camera)

    def _render_puddle_reflections(
        self,
        surface: pygame.Surface,
        light: LightSource,
        world_poly: list,
        screen_poly: list,
        puddles: list,
        global_wetness: float,
        camera,
    ):
        """
        For every puddle whose centre lies inside the lit visibility polygon,
        render a gradient-shaded reflection that matches the radial light falloff.

        Optimised: every surface operation (fill / blit / MULT) is confined to
        the puddle's tight bounding box rather than the full screen.
        """
        grad_surf = self._grad_surf
        mask_surf = self._mask_surf
        r         = int(light.max_dist)
        sw, sh    = surface.get_size()
        screen_rect = pygame.Rect(0, 0, sw, sh)

        # Screen position of the light (gradient centre)
        ox_s, oy_s = camera.apply(light.x, light.y)
        ox_s, oy_s = int(ox_s), int(oy_s)

        refl_color = _blend_color((255, 255, 255), light.color, WATER_BLEND)
        LERP       = 0.18  # EMA smoothing (~5-6 frames to 67 %)

        # Pre-baked gradient — built once per unique (color, intensity, dist).
        refl_gradient = self._get_prebaked_gradient(
            refl_color,
            light.intensity * REFL_INTENSITY,
            light.max_dist,
        )

        active_ids = set()

        for puddle in puddles:
            pid = id(puddle)
            active_ids.add(pid)

            # ------------------------------------------------------------------
            # 0. Fast distance pre-reject
            #    If the puddle centre is beyond the light radius, skip the
            #    expensive visibility sampling and just decay the EMA to 0.
            # ------------------------------------------------------------------
            dx = puddle.x - light.x
            dy = puddle.y - light.y
            d  = math.hypot(dx, dy)
            if d > light.max_dist:
                current = self._puddle_brightness.get(pid, 0.0)
                self._puddle_brightness[pid] = current * (1.0 - LERP)
                continue

            # ------------------------------------------------------------------
            # 1. Weighted visibility fraction
            # ------------------------------------------------------------------
            pts  = puddle.points
            step = max(1, len(pts) // 8)
            smpls = [(puddle.x, puddle.y)]
            for i in range(0, len(pts), step):
                ox_pt, oy_pt = pts[i]
                smpls.append((puddle.x + ox_pt, puddle.y + oy_pt))

            hits_w = total_w = 0.0
            for sx, sy in smpls:
                w = _falloff(math.hypot(sx - light.x, sy - light.y), light.intensity)
                total_w += w
                if _point_in_polygon(sx, sy, world_poly):
                    hits_w += w
            frac = hits_w / total_w if total_w > 0.0 else 0.0

            # ------------------------------------------------------------------
            # 2 & 3. Target brightness + EMA smoothing
            # ------------------------------------------------------------------
            target  = _falloff(d, light.intensity) * global_wetness * frac
            current = self._puddle_brightness.get(pid, target)
            smooth  = current + LERP * (target - current)
            self._puddle_brightness[pid] = smooth

            if smooth <= 0.004:
                continue

            # ------------------------------------------------------------------
            # 4. Gradient-masked polygon → BLEND_RGBA_ADD
            #
            # KEY OPTIMISATION: all surface operations are confined to the
            # puddle's tight bounding box (typically ~80×60 px) rather than
            # the full screen (e.g. 1920×1080), yielding a ~400× pixel
            # reduction per puddle.
            #
            #   a) Compute screen-space polygon + tight bbox.
            #   b) Reject if bbox is fully off-screen.
            #   c) set_clip(bbox) so grad_surf fill + gradient blit touch only
            #      that region.
            #   d) Draw puddle mask on mask_surf (also bbox-clipped).
            #   e) subsurface() gives zero-copy views for the BLEND_RGBA_MULT.
            #   f) Composite only the bbox strip onto the lighting surface.
            # ------------------------------------------------------------------

            # a) screen polygon + bounding box
            puddle_poly_s = [
                (int(camera.apply(puddle.x + ox, puddle.y + oy)[0]),
                 int(camera.apply(puddle.x + ox, puddle.y + oy)[1]))
                for ox, oy in puddle.points
            ]
            if len(puddle_poly_s) < 3:
                continue

            xs   = [p[0] for p in puddle_poly_s]
            ys   = [p[1] for p in puddle_poly_s]
            bbox = pygame.Rect(
                min(xs) - 1, min(ys) - 1,
                max(xs) - min(xs) + 2,
                max(ys) - min(ys) + 2,
            ).clip(screen_rect)

            # b) off-screen reject
            if bbox.width <= 0 or bbox.height <= 0:
                continue

            # c) gradient layer — only within bbox
            grad_surf.fill((0, 0, 0, 0), bbox)
            grad_surf.set_clip(bbox)
            grad_surf.blit(refl_gradient, (ox_s - r, oy_s - r),
                           special_flags=pygame.BLEND_RGBA_ADD)
            grad_surf.set_clip(None)

            # d) puddle-shape mask — only within bbox
            mask_surf.fill((0, 0, 0, 0), bbox)
            mask_alpha = min(255, int(smooth * 255))
            mask_surf.set_clip(bbox)
            try:
                pygame.gfxdraw.filled_polygon(
                    mask_surf, puddle_poly_s,
                    (255, 255, 255, mask_alpha),
                )
            except Exception:
                mask_surf.set_clip(None)
                continue
            mask_surf.set_clip(None)

            # e) zero-copy subsurface views → MULT clips gradient to puddle shape
            grad_surf.subsurface(bbox).blit(
                mask_surf.subsurface(bbox), (0, 0),
                special_flags=pygame.BLEND_RGBA_MULT,
            )

            # f) composite only the bbox strip onto the lighting surface
            surface.blit(grad_surf, bbox.topleft, bbox,
                         special_flags=pygame.BLEND_RGBA_ADD)

        # Prune brightness cache for puddles that no longer exist.
        self._puddle_brightness = {
            k: v for k, v in self._puddle_brightness.items() if k in active_ids
        }

    def _render_wall_glow(
        self,
        surface: pygame.Surface,
        light: LightSource,
        segs: list,
        world_poly: list,
        camera,
    ):
        """
        Pass D: draw a coloured glow highlight on wall faces that are
        directly illuminated by *light*.

        Per-segment pipeline:
          1. Distance pre-reject    — midpoint outside light radius → skip.
          2. Facing test            — outward normal dot light-dir must be ≥
                                      WALL_GLOW_MIN_FACING (back-faces are dark).
          3. Visibility test        — a point 2 px inward toward the light must
                                      lie inside world_poly (face in shadow → skip).
          4. Brightness             — inverse-square falloff × facing strength ×
                                      WALL_GLOW_INTENSITY.
          5. Draw (bbox-clipped)    — halo line (wide, low alpha) + core line
                                      (narrow, high alpha) via BLEND_RGBA_ADD.
        """
        INSET      = 2.0             # world-px to push test point toward light
        MIN_FACING = 0.05            # cosine threshold — ignore near-edge-on faces

        glow_color = _blend_color(light.color, (255, 255, 255), WALL_GLOW_COLOR_BLEND)
        gr, gg, gb = glow_color

        grad_surf   = self._grad_surf
        sw, sh      = surface.get_size()
        screen_rect = pygame.Rect(0, 0, sw, sh)

        # Convert visibility polygon to screen coords once — used per-segment
        # to mask the glow so only the lit portion of each wall lights up.
        screen_poly = [
            (int(camera.apply(wx, wy)[0]), int(camera.apply(wx, wy)[1]))
            for wx, wy in world_poly
        ] if len(world_poly) >= 3 else []

        for seg in segs:
            x1, y1, x2, y2 = seg

            # 1. Midpoint + distance pre-reject
            mx = (x1 + x2) * 0.5
            my = (y1 + y2) * 0.5
            ldx = light.x - mx
            ldy = light.y - my
            d   = math.hypot(ldx, ldy)
            if d > light.max_dist or d < 1e-6:
                continue

            # 2. Facing test — choose the normal that points toward the light
            seg_dx = x2 - x1
            seg_dy = y2 - y1
            seg_len = math.hypot(seg_dx, seg_dy)
            if seg_len < 1e-6:
                continue
            # Two candidate normals (perpendicular to segment)
            nx, ny = -seg_dy / seg_len, seg_dx / seg_len
            if nx * ldx + ny * ldy < 0:
                nx, ny = -nx, -ny  # flip to face-toward-light normal
            face_dot = (nx * ldx + ny * ldy) / d  # cosine, already normalised
            if face_dot < MIN_FACING:
                continue

            # 3. Visibility test — inset test point just inside the lit polygon
            test_x = mx + (ldx / d) * INSET
            test_y = my + (ldy / d) * INSET
            if not _point_in_polygon(test_x, test_y, world_poly):
                continue

            # 4. Brightness
            brightness = _falloff(d, light.intensity) * face_dot * WALL_GLOW_INTENSITY
            if brightness < 0.004:
                continue

            # 5. Draw — bbox-clipped halo + core lines
            sx1, sy1 = camera.apply(x1, y1)
            sx2, sy2 = camera.apply(x2, y2)
            p1 = (int(sx1), int(sy1))
            p2 = (int(sx2), int(sy2))

            half_halo = WALL_GLOW_HALO_W // 2 + 1
            bbox = pygame.Rect(
                min(p1[0], p2[0]) - half_halo,
                min(p1[1], p2[1]) - half_halo,
                abs(p2[0] - p1[0]) + half_halo * 2,
                abs(p2[1] - p1[1]) + half_halo * 2,
            ).clip(screen_rect)
            if bbox.width <= 0 or bbox.height <= 0:
                continue

            grad_surf.fill((0, 0, 0, 0), bbox)
            grad_surf.set_clip(bbox)

            # Halo — wide, ~40 % of full brightness
            # BLEND_RGBA_ADD adds RGB directly; alpha has no effect on the blend
            # result. So we must premultiply the colour by brightness here —
            # exactly as the prebaked gradient does with NumPy.
            halo_scale = min(1.0, brightness * 0.4)
            halo_r = min(255, int(gr * halo_scale))
            halo_g = min(255, int(gg * halo_scale))
            halo_b = min(255, int(gb * halo_scale))
            if halo_r + halo_g + halo_b > 0:
                pygame.draw.line(
                    grad_surf,
                    (halo_r, halo_g, halo_b, 255),
                    p1, p2,
                    WALL_GLOW_HALO_W,
                )

            # Core — narrow, full brightness
            core_scale = min(1.0, brightness)
            core_r = min(255, int(gr * core_scale))
            core_g = min(255, int(gg * core_scale))
            core_b = min(255, int(gb * core_scale))
            if core_r + core_g + core_b > 0:
                pygame.draw.line(
                    grad_surf,
                    (core_r, core_g, core_b, 255),
                    p1, p2,
                    WALL_GLOW_CORE_W,
                )

            grad_surf.set_clip(None)

            # Mask glow to the lit visibility polygon (bbox-clipped).
            # Without this, the full wall segment glows even if only part of
            # it is inside the flashlight cone.  Mirrors puddle reflection logic.
            if screen_poly:
                mask_surf = self._mask_surf
                mask_surf.fill((0, 0, 0, 0), bbox)
                mask_surf.set_clip(bbox)
                try:
                    pygame.gfxdraw.filled_polygon(
                        mask_surf, screen_poly, (255, 255, 255, 255)
                    )
                except Exception:
                    pass
                mask_surf.set_clip(None)
                # Zero-copy MULT: clips glow lines to the visible volume
                grad_surf.subsurface(bbox).blit(
                    mask_surf.subsurface(bbox), (0, 0),
                    special_flags=pygame.BLEND_RGBA_MULT,
                )

            surface.blit(grad_surf, bbox.topleft, bbox,
                         special_flags=pygame.BLEND_RGBA_ADD)
