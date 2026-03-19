"""
city_generator.py — Ring-Spoke city road generator.

Algorithm (ported from preview_ring_spoke.py):
  1. Emit N_INIT_SPOKES spokes from CBD centre (evenly spaced + angle jitter).
  2. At N_RINGS evenly-spaced radii (+ per-ring jitter), intersect all active
     spokes with each ring circle to get ring-intersection points.
  3. Connect consecutive ring points → ring polygon (circular road).
  4. After each ring, emit new "branch" spokes perpendicular to ring edges
     (outward direction, + jitter).  Number of branches ∝ density formula.
  5. Cross-link each ring-edge midpoint to the nearest vertex of the previous
     ring → alley-width connectors between rings.
  6. Extend spokes slightly beyond the last ring.
  7. Merge ring nodes that are angularly very close (< MERGE_ANGLE_DEG).
  8. Assign Street objects with avenue/road/alley widths by distance to CBD.
  9. Place rectangular buildings along road segments (radial prob falloff).
 10. Fill interior with smaller buildings on a polar grid (radial prob falloff).

Public interface (unchanged):
    streets, buildings = CityGenerator().generate(rng, world_center, safe_zone_radius)
"""

from __future__ import annotations

import math
import random

import pygame

from frontend.entities.street import Street
from frontend.entities.obstacle import Building
from frontend.world.population_density import PopulationDensityMap
from shared.building_type import BUILDING_POOL, LANDMARK_POOL, WallDef
from shared.constants import WORLD_CHUNK_SIZE
from frontend.world.building_generator import BuildingGenerator, _apply_doors

# ── World extents ──────────────────────────────────────────────────────────────
WORLD_SIZE   = WORLD_CHUNK_SIZE * 60   # 86 400 px  (≈ 2 400 m — room for 1 800 m city)
WORLD_HALF   = WORLD_SIZE / 2

# ── Ring-spoke road parameters ─────────────────────────────────────────────────
CITY_RADIUS     = int(WORLD_HALF * 0.75)   # outer city radius ≈ 32 400 px (900 m → 1 800 m ⌀)
N_INIT_SPOKES   = 4        # initial spokes from CBD centre  (matching preview: N_INIT=4)
N_RINGS         = 3        # concentric ring count  (matching preview: N_RINGS=3)
RING_JITTER     = 0.08     # radial position noise per ring-point (fraction of radius)
ANGLE_JITTER    = 0.18     # rad — initial spoke angle jitter
BRANCH_JITTER   = 0.22     # rad — branch spoke angle jitter
SPOKE_EXTEND    = 1.18     # spokes drawn this far beyond last ring (matching preview: 1.18)
MERGE_ANGLE_DEG = 5.0      # merge ring nodes whose angular gap < this (degrees)

# ── Road width by distance to CBD ─────────────────────────────────────────────
AVENUE_DIST  = int(CITY_RADIUS * 0.30)   # within → avenue
ROAD_DIST    = int(CITY_RADIUS * 0.70)   # within → road;  beyond → alley
AVENUE_W     = 432    # 12 m
ROAD_W       = 180    #  5 m
ALLEY_W      = 108    #  3 m
_SW_W        = 48     # sidewalk strip per side

# ── Road-side building parameters ─────────────────────────────────────────────
# All distance/size params scaled ×27 from preview (CITY_RADIUS/WORLD_R = 32400/1200)
BLD_HALF_W    = 540   # half-length along road direction  (world px)  [preview: 20]
BLD_HALF_H    = 297   # half-depth perpendicular to road              [preview: 11]
BLD_SIDE_DIST = 1026  # perpendicular offset road-centre → building-centre  [preview: 38]
BLD_INTERVAL  = 2160  # spacing between buildings along a road segment  [preview: 80]
BLD_JITTER    = 108   # random position noise                           [preview: 4]
BLD_ROAD_GAP  = 216   # min clearance: building edge → road segment     [preview: 8]
BLD_BLD_GAP   = 54    # min gap between building bounding circles        [preview: 2]
BLD_FALLOFF   = 0.5   # radial prob falloff exponent                    [preview: 0.5]

# ── Interior fill building parameters ─────────────────────────────────────────
FILL_STEP_R     = 1755   # radial grid step (px)                       [preview: 65]
FILL_STEP_TH    = 0.09   # angular grid step (rad)                     [preview: 0.09]
FILL_R_MIN      = 1890   # skip city centre within this radius          [preview: 70]
FILL_HALF_W     = 486    # interior building half-length (along tangent) [preview: 18]
FILL_HALF_H     = 297    # interior building half-depth  (radial)        [preview: 11]
FILL_ROAD_GAP   = 432    # min distance from building centre to any road segment  [preview: 16]
FILL_JITTER     = 0.35   # fraction of step used as random jitter per axis  [preview: 0.35]
FILL_FALLOFF    = 0.8    # radial probability exponent                   [preview: 0.8]

# ── Building placement ─────────────────────────────────────────────────────────
SAFE_MARGIN     = 60      # px extra around safe-zone
MIN_DENSITY     = 0.08    # skip buildings below this density

# ── Coordinate helpers ─────────────────────────────────────────────────────────

def _rotated_bbox(walls, floor_polygons) -> pygame.Rect:
    pts = []
    for seg in walls:
        if isinstance(seg, WallDef):
            pts += [(seg.x1, seg.y1), (seg.x2, seg.y2)]
        else:
            x1, y1, x2, y2 = seg
            pts += [(x1, y1), (x2, y2)]
    for poly in floor_polygons:
        pts += list(poly)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return pygame.Rect(min(xs), min(ys),
                       max(xs) - min(xs),
                       max(ys) - min(ys))


# ── Ring-spoke geometry helpers ────────────────────────────────────────────────

def _ray_circle_intersect(sx: float, sy: float, angle: float, r: float):
    """
    Intersect ray from (sx, sy) in direction 'angle' with circle |pt|=r.
    Returns the forward intersection point, or None.
    """
    ca, sa = math.cos(angle), math.sin(angle)
    b = sx * ca + sy * sa
    c = sx * sx + sy * sy - r * r
    disc = b * b - c
    if disc < 0:
        return None
    t = -b + math.sqrt(disc)
    if t < 0:
        t = -b - math.sqrt(disc)
    if t < 0:
        return None
    return sx + ca * t, sy + sa * t


def _outward_perp(ax: float, ay: float, bx: float, by: float,
                  ox: float = 0.0, oy: float = 0.0) -> float:
    """Outward-pointing perpendicular angle to edge A→B relative to (ox, oy)."""
    mx, my = (ax + bx) / 2, (ay + by) / 2
    dx, dy = bx - ax, by - ay
    p1 = math.atan2(-dx, dy)
    p2 = math.atan2(dx, -dy)
    if (mx - ox) * math.cos(p1) + (my - oy) * math.sin(p1) >= 0:
        return p1
    return p2


def _merge_close_angles(
    rings: list, spoke_paths: list, cross_links: list,
    cx: float = 0.0, cy: float = 0.0,
    min_deg: float = MERGE_ANGLE_DEG,
):
    """
    Merge ring nodes that are angularly too close (< min_deg), updating
    spoke_paths and cross_links to point at merged locations.
    """
    threshold = math.radians(min_deg)
    remap: dict = {}

    def canonical(pt):
        seen = set()
        while pt in remap and pt not in seen:
            seen.add(pt)
            pt = remap[pt]
        return pt

    for ring in rings:
        if len(ring) < 3:
            continue
        verts = [canonical(v) for v in ring[:-1]]
        verts = sorted(set(verts), key=lambda v: math.atan2(v[1] - cy, v[0] - cx))

        changed = True
        while changed:
            changed = False
            i = 0
            merged_verts = []
            while i < len(verts):
                if merged_verts:
                    prev = merged_verts[-1]
                    curr = verts[i]
                    ap = math.atan2(prev[1] - cy, prev[0] - cx)
                    ac = math.atan2(curr[1] - cy, curr[0] - cx)
                    delta = abs(ac - ap)
                    if delta > math.pi:
                        delta = math.tau - delta
                    if delta < threshold:
                        mid = ((prev[0] + curr[0]) / 2, (prev[1] + curr[1]) / 2)
                        remap[canonical(prev)] = mid
                        remap[canonical(curr)] = mid
                        merged_verts[-1] = mid
                        changed = True
                        i += 1
                        continue
                merged_verts.append(verts[i])
                i += 1
            verts = merged_verts

    if not remap:
        return rings, spoke_paths, cross_links

    def remap_pt(pt):
        return canonical(pt)

    def dedup(seq):
        out = [seq[0]]
        for v in seq[1:]:
            if v != out[-1]:
                out.append(v)
        return out

    new_rings = []
    for ring in rings:
        remapped = [remap_pt(v) for v in ring]
        deduped = dedup(remapped)
        if len(deduped) > 1 and deduped[0] != deduped[-1]:
            deduped.append(deduped[0])
        new_rings.append(deduped)

    new_paths = []
    for path in spoke_paths:
        remapped = [remap_pt(v) for v in path]
        new_paths.append(dedup(remapped))

    new_cross = []
    for a, b in cross_links:
        na, nb = remap_pt(a), remap_pt(b)
        if na != nb:
            new_cross.append((na, nb))

    return new_rings, new_paths, new_cross


# ── Spoke dataclass ────────────────────────────────────────────────────────────

class _Spoke:
    __slots__ = ('sx', 'sy', 'angle', 'born_ring', 'generation')

    def __init__(self, sx, sy, angle, born_ring, generation):
        self.sx, self.sy = sx, sy
        self.angle       = angle
        self.born_ring   = born_ring
        self.generation  = generation


# ── Generator ──────────────────────────────────────────────────────────────────

class CityGenerator:
    """
    Ring-Spoke city generator.

    Public interface (unchanged):
        streets, buildings = CityGenerator().generate(rng, world_center, safe_zone_radius)
    """

    # ── Organic boundary (kept from previous version) ─────────────────────────

    def _boundary_factor(self, wcx: float, wcy: float) -> float:
        dx = wcx - self._cbd_x
        dy = wcy - self._cbd_y
        c_ax, s_ax = math.cos(self._city_ax), math.sin(self._city_ax)
        along  = dx * c_ax + dy * s_ax
        perp   = -dx * s_ax + dy * c_ax
        norm_r = math.sqrt((along / self._r_major) ** 2
                           + (perp  / self._r_minor) ** 2)
        theta  = math.atan2(perp, along)
        noise  = sum(amp * math.sin(k * theta + ph)
                     for k, amp, ph in self._np)
        eff_r  = norm_r / max(0.30, 1.0 + noise)
        return max(0.0, min(1.0, 1.0 - (eff_r - 0.85) / 0.25))

    # ── Main entry ────────────────────────────────────────────────────────────

    def generate(
        self,
        rng:              random.Random,
        world_center:     float,
        safe_zone_radius: float,
    ) -> tuple[list[Street], list[Building]]:

        density = PopulationDensityMap(rng, world_center, WORLD_SIZE, safe_zone_radius)

        # Organic boundary ellipse
        cbd_wx, cbd_wy  = density.cbd_pos
        self._cbd_x     = cbd_wx
        self._cbd_y     = cbd_wy
        self._city_ax   = rng.uniform(0, math.pi)
        r_major         = WORLD_HALF * rng.uniform(0.55, 0.75)
        self._r_major   = r_major
        self._r_minor   = r_major * rng.uniform(0.50, 0.80)
        self._np = [
            (2,  0.15, rng.uniform(0, math.tau)),
            (5,  0.10, rng.uniform(0, math.tau)),
            (11, 0.05, rng.uniform(0, math.tau)),
        ]

        # ── 1. Generate ring-spoke road network ───────────────────────────────
        rings, spoke_paths, spokes, cross_links = self._generate_ring_spoke(
            cbd_wx, cbd_wy, rng
        )

        # ── 2. Build Street objects ───────────────────────────────────────────
        roads, sidewalks = self._streets_from_paths(
            rings, spoke_paths, spokes, cross_links, cbd_wx, cbd_wy
        )

        # ── 3. Collect all road segments (for building clearance) ─────────────
        all_segs: list[tuple] = []
        for ring in rings:
            for i in range(len(ring) - 1):
                all_segs.append((ring[i], ring[i + 1]))
        for path in spoke_paths:
            for i in range(len(path) - 1):
                all_segs.append((path[i], path[i + 1]))
        for a, b in cross_links:
            all_segs.append((a, b))

        # ── 4. Place buildings ────────────────────────────────────────────────
        bgen = BuildingGenerator()
        buildings: list[Building] = []

        placed_circles = self._place_roadside_buildings(
            rings, spoke_paths, spokes, cross_links, all_segs,
            cbd_wx, cbd_wy, world_center, safe_zone_radius,
            bgen, rng, density, buildings,
        )

        self._fill_interior_buildings(
            all_segs, placed_circles,
            cbd_wx, cbd_wy, world_center, safe_zone_radius,
            bgen, rng, density, buildings,
        )

        return roads + sidewalks, buildings

    # ── Core ring-spoke generation ────────────────────────────────────────────

    def _generate_ring_spoke(
        self,
        cbd_x: float, cbd_y: float,
        rng: random.Random,
    ) -> tuple:
        """
        Generate the ring-spoke road network centred at (cbd_x, cbd_y).
        Returns (rings, spoke_paths, spokes, cross_links) in world coordinates.
        All geometry is offset by (cbd_x, cbd_y) from the local-origin preview.
        """
        r_world = CITY_RADIUS

        # Ring radii (evenly spaced + per-ring jitter) — local coords (origin = CBD)
        base_step = r_world / (N_RINGS + 0.5)
        ring_radii = [
            base_step * (k + 1) * rng.uniform(0.90, 1.10)
            for k in range(N_RINGS)
        ]

        # Initial spokes from centre
        base_a = math.tau / N_INIT_SPOKES
        spokes: list[_Spoke] = []
        for i in range(N_INIT_SPOKES):
            a = base_a * i + rng.uniform(-ANGLE_JITTER, ANGLE_JITTER)
            spokes.append(_Spoke(0.0, 0.0, a, born_ring=-1, generation=0))

        rings: list[list[tuple]]       = []
        spoke_paths: list[list[tuple]] = [[(s.sx, s.sy)] for s in spokes]
        cross_links: list[tuple]       = []
        prev_poly:   list[tuple]       = []

        for ring_k, r in enumerate(ring_radii):
            ring_pts = []
            for si, spoke in enumerate(spokes):
                if spoke.born_ring >= ring_k:
                    continue
                pt = _ray_circle_intersect(spoke.sx, spoke.sy, spoke.angle, r)
                if pt is None:
                    continue
                jitter_r = r * RING_JITTER
                px = pt[0] + rng.uniform(-jitter_r, jitter_r)
                py = pt[1] + rng.uniform(-jitter_r, jitter_r)
                ring_pts.append((px, py, si))
                spoke_paths[si].append((px, py))

            if len(ring_pts) < 2:
                rings.append([])
                continue

            ring_pts.sort(key=lambda p: math.atan2(p[1], p[0]))
            poly = [(p[0], p[1]) for p in ring_pts]
            rings.append(poly + [poly[0]])  # closed

            # Cross-links: edge midpoint → nearest vertex in previous ring
            if prev_poly:
                for ei in range(len(poly)):
                    ax, ay = poly[ei]
                    bx, by = poly[(ei + 1) % len(poly)]
                    mx, my = (ax + bx) / 2, (ay + by) / 2
                    nearest = min(prev_poly,
                                  key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
                    cross_links.append(((mx, my), nearest))

            prev_poly = poly

            # Emit branch spokes
            n_edges = len(poly)
            r_next = (ring_radii[ring_k + 1] if ring_k + 1 < len(ring_radii)
                      else r * SPOKE_EXTEND)
            n_branches = max(0, round(n_edges * (r_next / r - 1)))
            chosen = rng.sample(range(n_edges), min(n_branches, n_edges))
            for ei in chosen:
                ax, ay = poly[ei]
                bx, by = poly[(ei + 1) % n_edges]
                mx, my = (ax + bx) / 2, (ay + by) / 2
                perp = _outward_perp(ax, ay, bx, by)
                perp += rng.uniform(-BRANCH_JITTER, BRANCH_JITTER)
                new_spoke = _Spoke(mx, my, perp, born_ring=ring_k, generation=1)
                spokes.append(new_spoke)
                spoke_paths.append([(mx, my)])

        # Extend spokes beyond last ring
        outer_r = ring_radii[-1] * SPOKE_EXTEND
        for si, spoke in enumerate(spokes):
            pt = _ray_circle_intersect(spoke.sx, spoke.sy, spoke.angle, outer_r)
            if pt:
                spoke_paths[si].append(pt)

        # Merge angularly-close ring nodes
        rings, spoke_paths, _ = _merge_close_angles(rings, spoke_paths, cross_links)

        # Recompute cross-links on merged rings
        cross_links = []
        for k in range(1, len(rings)):
            prv = rings[k - 1][:-1]
            cur = rings[k]
            if not prv or len(cur) < 2:
                continue
            for i in range(len(cur) - 1):
                ax, ay = cur[i]
                bx, by = cur[i + 1]
                mx, my = (ax + bx) / 2, (ay + by) / 2
                nearest = min(prv, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
                cross_links.append(((mx, my), nearest))

        # Translate all geometry from local (0,0)=CBD to world coordinates
        def shift(pt):
            return (pt[0] + cbd_x, pt[1] + cbd_y)

        w_rings = []
        for ring in rings:
            w_rings.append([shift(p) for p in ring])

        w_paths = []
        for path in spoke_paths:
            w_paths.append([shift(p) for p in path])

        w_cross = []
        for a, b in cross_links:
            w_cross.append((shift(a), shift(b)))

        # Update spoke origins too (for generation tagging used later)
        for spk in spokes:
            spk.sx += cbd_x
            spk.sy += cbd_y

        return w_rings, w_paths, spokes, w_cross

    # ── Street objects ────────────────────────────────────────────────────────

    def _streets_from_paths(
        self,
        rings, spoke_paths, spokes, cross_links,
        cbd_x: float, cbd_y: float,
    ) -> tuple[list[Street], list[Street]]:
        roads: list[Street] = []
        sidewalks: list[Street] = []

        def avg_dist_to_cbd(x1, y1, x2, y2):
            return (math.hypot(x1 - cbd_x, y1 - cbd_y) +
                    math.hypot(x2 - cbd_x, y2 - cbd_y)) / 2

        def road_grade(x1, y1, x2, y2):
            d = avg_dist_to_cbd(x1, y1, x2, y2)
            if d < AVENUE_DIST:
                return 'avenue', AVENUE_W
            elif d < ROAD_DIST:
                return 'road', ROAD_W
            return 'road', ALLEY_W

        def add_seg(x1, y1, x2, y2, rtype, rw):
            seg = Street(x1, y1, x2, y2, width=rw, street_type=rtype)
            roads.append(seg)
            self._add_sidewalk(seg, sidewalks)

        # Spokes
        for si, path in enumerate(spoke_paths):
            spk = spokes[si]
            for i in range(len(path) - 1):
                x1, y1 = path[i]
                x2, y2 = path[i + 1]
                if spk.generation == 0:
                    rtype, rw = road_grade(x1, y1, x2, y2)
                else:
                    rtype, rw = 'road', ROAD_W
                add_seg(x1, y1, x2, y2, rtype, rw)

        # Rings
        for ring in rings:
            for i in range(len(ring) - 1):
                x1, y1 = ring[i]
                x2, y2 = ring[i + 1]
                rtype, rw = road_grade(x1, y1, x2, y2)
                add_seg(x1, y1, x2, y2, rtype, rw)

        # Cross-links (alleys)
        for (x1, y1), (x2, y2) in cross_links:
            add_seg(x1, y1, x2, y2, 'road', ALLEY_W)

        return roads, sidewalks

    def _add_sidewalk(self, road: Street, sidewalks: list) -> None:
        dx = road.x2 - road.x1
        dy = road.y2 - road.y1
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        nx, ny = -dy / length, dx / length
        offset = road.width / 2 + _SW_W / 2
        for side in (+1, -1):
            sidewalks.append(Street(
                road.x1 + nx * side * offset,
                road.y1 + ny * side * offset,
                road.x2 + nx * side * offset,
                road.y2 + ny * side * offset,
                width=_SW_W,
                street_type='sidewalk',
            ))

    # ── Road-side buildings ───────────────────────────────────────────────────

    def _place_roadside_buildings(
        self,
        rings, spoke_paths, spokes, cross_links, all_road_segs,
        cbd_x, cbd_y, world_center, safe_zone_radius,
        bgen: BuildingGenerator, rng: random.Random,
        density: PopulationDensityMap,
        buildings: list,
    ) -> list:
        """
        Place buildings alongside road segments (both sides).
        Returns list of placed bounding circles (cx, cy, r).
        """
        bld_r = math.sqrt(BLD_HALF_W ** 2 + BLD_HALF_H ** 2)

        def dist_pt_seg(px, py, ax, ay, bx, by):
            dx, dy = bx - ax, by - ay
            len2   = dx * dx + dy * dy
            if len2 < 1e-9:
                return math.hypot(px - ax, py - ay)
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2))
            return math.hypot(px - ax - t * dx, py - ay - t * dy)

        threshold = BLD_ROAD_GAP + BLD_HALF_H

        def too_close_to_road(cx, cy):
            for (ax, ay), (bx, by) in all_road_segs:
                if dist_pt_seg(cx, cy, ax, ay, bx, by) < threshold:
                    return True
            return False

        placed_circles = []

        def too_close_to_bld(cx, cy):
            min_d = 2 * bld_r + BLD_BLD_GAP
            for bcx, bcy, _ in placed_circles:
                if math.hypot(cx - bcx, cy - bcy) < min_d:
                    return True
            return False

        # Prioritised segments — matching preview_ring_spoke.py priority order:
        #   0 = branch born_ring=0  (innermost branches, most urban)
        #   1 = branch born_ring≥1  (outer branches)
        #   2 = cross-links         (alley connectors between rings)
        #   3 = initial spokes (gen=0)
        #   4 = ring edges
        prio_segs = []
        for si, path in enumerate(spoke_paths):
            spk = spokes[si]
            for i in range(len(path) - 1):
                seg = (path[i], path[i + 1])
                if spk.generation == 0:
                    prio_segs.append((3, seg))          # gold initial spoke
                else:
                    prio_segs.append((min(spk.born_ring, 1), seg))  # branch by born_ring
        for a, b in cross_links:
            prio_segs.append((2, (a, b)))               # cyan cross-links
        for ring in rings:
            for i in range(len(ring) - 1):
                prio_segs.append((4, (ring[i], ring[i + 1])))  # ring edges last
        prio_segs.sort(key=lambda x: x[0])

        for _, ((ax, ay), (bx, by)) in prio_segs:
            dx, dy   = bx - ax, by - ay
            seg_len  = math.hypot(dx, dy)
            if seg_len < BLD_INTERVAL * 0.5:
                continue
            ux, uy = dx / seg_len, dy / seg_len
            px, py = -uy, ux   # perpendicular (left side)

            n = max(1, int(seg_len / BLD_INTERVAL))
            for i in range(n):
                t     = (i + 0.5) / n
                bx_t  = ax + t * dx
                by_t  = ay + t * dy
                for side in (1, -1):
                    cx = bx_t + side * px * BLD_SIDE_DIST + rng.uniform(-BLD_JITTER, BLD_JITTER)
                    cy = by_t + side * py * BLD_SIDE_DIST + rng.uniform(-BLD_JITTER, BLD_JITTER)

                    # Safe zone exclusion
                    if math.hypot(cx - world_center, cy - world_center) < safe_zone_radius + SAFE_MARGIN:
                        continue

                    if too_close_to_road(cx, cy):
                        continue
                    if too_close_to_bld(cx, cy):
                        continue

                    # Density check
                    raw_d = density.sample(cx, cy)
                    if raw_d < MIN_DENSITY:
                        continue

                    # Radial falloff from CBD
                    r_frac = math.hypot(cx - cbd_x, cy - cbd_y) / CITY_RADIUS
                    prob   = max(0.0, 1.0 - r_frac) ** BLD_FALLOFF
                    if rng.random() > prob:
                        continue

                    angle = math.atan2(dy, dx)
                    if self._place_building_at(
                        cx, cy, angle, bgen, rng, buildings
                    ):
                        placed_circles.append((cx, cy, bld_r))

        return placed_circles

    # ── Interior fill buildings ───────────────────────────────────────────────

    def _fill_interior_buildings(
        self,
        all_road_segs, placed_circles,
        cbd_x, cbd_y, world_center, safe_zone_radius,
        bgen: BuildingGenerator, rng: random.Random,
        density: PopulationDensityMap,
        buildings: list,
    ) -> None:
        """Fill empty city interior with buildings on a polar grid."""
        fill_r     = math.sqrt(FILL_HALF_W ** 2 + FILL_HALF_H ** 2)
        road_thresh = FILL_ROAD_GAP + FILL_HALF_H

        def dist_pt_seg(px, py, ax, ay, bx, by):
            dx, dy = bx - ax, by - ay
            len2   = dx * dx + dy * dy
            if len2 < 1e-9:
                return math.hypot(px - ax, py - ay)
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2))
            return math.hypot(px - ax - t * dx, py - ay - t * dy)

        all_circles = list(placed_circles)

        r = FILL_R_MIN
        while r <= CITY_RADIUS:
            circumference = math.tau * r
            n_theta = max(6, int(circumference / (FILL_STEP_TH * r)))
            d_theta  = math.tau / n_theta
            theta = rng.uniform(0, d_theta)

            for _ in range(n_theta):
                jr  = rng.uniform(-FILL_STEP_R * FILL_JITTER, FILL_STEP_R * FILL_JITTER)
                jt  = rng.uniform(-d_theta * FILL_JITTER, d_theta * FILL_JITTER)
                cr  = r + jr
                ct  = theta + jt
                # Local coords (CBD at origin)
                lx  = cr * math.cos(ct)
                ly  = cr * math.sin(ct)
                # World coords
                cx  = lx + cbd_x
                cy  = ly + cbd_y

                if math.hypot(lx, ly) > CITY_RADIUS:
                    theta += d_theta; continue

                # Safe zone exclusion
                if math.hypot(cx - world_center, cy - world_center) < safe_zone_radius + SAFE_MARGIN:
                    theta += d_theta; continue

                # Road clearance
                too_close = False
                for (ax, ay), (bx, by) in all_road_segs:
                    if dist_pt_seg(cx, cy, ax, ay, bx, by) < road_thresh:
                        too_close = True; break
                if too_close:
                    theta += d_theta; continue

                # Building clearance
                for bcx, bcy, br in all_circles:
                    if math.hypot(cx - bcx, cy - bcy) < br + fill_r + 2:
                        too_close = True; break
                if too_close:
                    theta += d_theta; continue

                # Density gate
                raw_d = density.sample(cx, cy)
                if raw_d < MIN_DENSITY:
                    theta += d_theta; continue

                # Radial probability falloff
                actual_r = math.hypot(lx, ly)
                prob = max(0.0, 1.0 - actual_r / CITY_RADIUS) ** FILL_FALLOFF
                bf   = max(0.3, self._boundary_factor(cx, cy))
                prob *= bf
                if rng.random() > prob:
                    theta += d_theta; continue

                # Tangentially aligned (perp to radial)
                angle = math.atan2(ly, lx) + math.pi / 2
                if self._place_building_at(cx, cy, angle, bgen, rng, buildings):
                    all_circles.append((cx, cy, fill_r))

                theta += d_theta

            r += FILL_STEP_R

    # ── Single building placement ─────────────────────────────────────────────

    def _place_building_at(
        self,
        cx: float, cy: float,
        angle: float,
        bgen: BuildingGenerator,
        rng: random.Random,
        buildings: list,
    ) -> bool:
        """Pick a random building type, place it at (cx, cy) rotated by angle."""
        btype   = rng.choice(BUILDING_POOL)
        variant = rng.choice(btype.variants)
        _, _, bb_w, bb_h = variant.bounding_box

        origin_x = cx - bb_w / 2
        origin_y = cy - bb_h / 2
        cos_a, sin_a = math.cos(angle), math.sin(angle)

        def _rot(px, py):
            ddx, ddy = px - cx, py - cy
            return (cx + ddx * cos_a - ddy * sin_a,
                    cy + ddx * sin_a + ddy * cos_a)

        # Translate preserving WallDef style (texture, uv, thickness, color)
        abs_walls = [w.translated(origin_x, origin_y) for w in variant.walls]
        abs_floor = [
            [(origin_x + vx, origin_y + vy) for vx, vy in poly]
            for poly in variant.floor_polygons
        ]

        # Rotate WallDef objects around building centre (preserves all style fields)
        rot_walls = [w.rotated_around(cx, cy, cos_a, sin_a) for w in abs_walls]
        rot_floor = [[_rot(vx, vy) for vx, vy in poly] for poly in abs_floor]
        final_walls = _apply_doors(rot_walls, variant.doors)
        world_bbox  = _rotated_bbox(final_walls, rot_floor)

        if bgen._overlaps_existing(world_bbox):
            return False

        bgen._register(world_bbox)
        buildings.append(Building(
            x=float(origin_x), y=float(origin_y),
            wall_segments=final_walls,
            floor_polygons=rot_floor,
            bounding_box=world_bbox,
            wall_thickness=btype.wall_thickness,
            building_type_id=btype.id,
        ))
        return True

    def _place_single_building(
        self,
        btype,
        cx: float, cy: float,
        angle: float,
        bgen: BuildingGenerator,
        buildings: list,
    ) -> bool:
        """Place a specific building type (for landmarks)."""
        variant   = btype.variants[0]
        _, _, w, h = variant.bounding_box
        origin_x  = cx - w / 2
        origin_y  = cy - h / 2
        cos_a, sin_a = math.cos(angle), math.sin(angle)

        def _rot(px, py):
            ddx, ddy = px - cx, py - cy
            return (cx + ddx * cos_a - ddy * sin_a,
                    cy + ddx * sin_a + ddy * cos_a)

        # Use 'wall' loop var to avoid shadowing bb_w ('w') from bounding_box unpack
        abs_walls = [wall.translated(origin_x, origin_y) for wall in variant.walls]
        abs_floor = [
            [(origin_x + vx, origin_y + vy) for vx, vy in poly]
            for poly in variant.floor_polygons
        ]

        rot_walls = [wall.rotated_around(cx, cy, cos_a, sin_a) for wall in abs_walls]
        rot_floor = [[_rot(vx, vy) for vx, vy in poly] for poly in abs_floor]
        final_walls = _apply_doors(rot_walls, variant.doors)
        world_bbox  = _rotated_bbox(final_walls, rot_floor)

        if bgen._overlaps_existing(world_bbox):
            return False

        bgen._register(world_bbox)
        buildings.append(Building(
            x=float(origin_x), y=float(origin_y),
            wall_segments=final_walls,
            floor_polygons=rot_floor,
            bounding_box=world_bbox,
            wall_thickness=btype.wall_thickness,
            building_type_id=btype.id,
        ))
        return True
