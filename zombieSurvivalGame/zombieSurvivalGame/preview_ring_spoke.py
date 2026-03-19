"""
preview_ring_spoke.py  —  Radial branching city road preview.

Algorithm (per user spec):
  1. Emit N_INIT spokes from center (evenly spaced + jitter).
  2. At N_RINGS evenly-spaced radii (+ offset), sample each active spoke
     to get ring-intersection points.
  3. Connect consecutive ring points → ring polygon.
  4. After each ring, pick 2 random edges, find their midpoints, emit a
     new "branch" spoke that is perpendicular to the edge (+ jitter),
     pointing outward.  Branch spokes only exist for subsequent rings.
  5. Repeat until all rings are drawn.  Spokes extend slightly beyond
     the last ring.

Controls:
  R        — re-generate
  Scroll / +/- — zoom
  Drag     — pan
  Q / ESC  — quit
"""

import math
import random
import sys
import pygame

# ── Parameters ─────────────────────────────────────────────────────────────────
WORLD_R       = 1200    # outer radius in preview units
N_INIT        = 4       # initial spokes from centre
N_RINGS       = 3      # number of concentric rings
RING_JITTER   = 0.08    # radial noise on each ring-point (fraction of radius)
ANGLE_JITTER  = 0.18    # rad — initial spoke angle jitter
BRANCH_JITTER = 0.22    # rad — angular jitter on branch spokes
N_BRANCHES    = 0       # unused — branch count is dynamic: max(0, n_edges-4)
SPOKE_EXTEND  = 1.18    # spokes drawn this far beyond last ring (multiplier)
MERGE_ANGLE_DEG = 5.0  # merge ring nodes whose angular gap < this (degrees)

# Colours
BG_COL        = (12, 14, 20)
INIT_SPOKE_COL= (200, 180, 80)    # original spokes — gold
BRANCH_COLS   = [                  # branch spokes by generation
    (100, 200, 255),  (255, 130, 80),
    (120, 255, 150),  (255, 100, 200),
    (200, 200, 100),  (80,  200, 220),
]
RING_COLS = [                      # rings from inner → outer
    (200, 160, 255), (180, 140, 230),
    (150, 110, 200), (120,  90, 170),
    ( 90,  70, 140), ( 65,  50, 110),
]
NODE_COL      = (255, 240, 180)

RING_W        = 3
SPOKE_W       = 4
BRANCH_W      = 3
CROSS_W       = 2
CROSS_COL     = (70, 160, 160)   # cross-links between rings

# Building generation
BLD_HALF_W    = 20    # half-length along road direction  (world units)
BLD_HALF_H    = 11    # half-depth perpendicular to road
BLD_SIDE_DIST = 38    # perpendicular offset from road centre to building centre
BLD_INTERVAL  = 80    # spacing between buildings along a road segment
BLD_JITTER    = 4     # random position noise
BLD_ROAD_GAP  = 8     # min clearance: building edge → nearest road segment
BLD_BLD_GAP   = 2     # min gap between building bounding circles
BLD_FALLOFF   = 0.5   # radial prob falloff exponent for road-side buildings
BLD_COL       = (160, 200, 160)  # building fill colour (pale green)
BLD_EDGE_COL  = (80,  130,  80)  # building outline

# Interior fill buildings (smaller, in empty cells)
FILL_STEP_R     = 65     # radial grid step
FILL_STEP_TH    = 0.09   # angular grid step (rad)
FILL_R_MIN      = 70     # skip city centre within this radius
FILL_HALF_W     = 18     # interior building half-length (along tangent)
FILL_HALF_H     = 11     # interior building half-depth  (radial)
FILL_ROAD_GAP   = 16     # min distance from building centre to any road segment
FILL_JITTER     = 0.35   # fraction of step used as random jitter per axis
FILL_FALLOFF    = 0.8    # exponent for radial probability: 1=linear, 2=quadratic
FILL_COL        = (130, 165, 200)  # blue-grey fill buildings
FILL_EDGE_COL   = (60,  100, 140)

WIN_W, WIN_H  = 900, 900


# ── Geometry ───────────────────────────────────────────────────────────────────

def ray_circle_intersect(sx, sy, angle, r):
    """
    Intersect ray from (sx,sy) in direction 'angle' with circle |pt|=r.
    Returns the point at the FORWARD intersection (t > 0), or None.
    """
    ca, sa = math.cos(angle), math.sin(angle)
    # quadratic: t² + 2bt + c = 0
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


def polygon_area(pts):
    """Shoelace formula — returns unsigned area."""
    n = len(pts)
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i][0] * pts[j][1] - pts[j][0] * pts[i][1]
    return abs(area) * 0.5


def outward_perp(ax, ay, bx, by, ox=0.0, oy=0.0):
    """
    Outward-pointing perpendicular to edge A→B relative to centre (ox, oy).
    """
    mx, my = (ax + bx) / 2, (ay + by) / 2
    dx, dy = bx - ax, by - ay
    p1 = math.atan2(-dx, dy)
    p2 = math.atan2(dx, -dy)
    if (mx - ox) * math.cos(p1) + (my - oy) * math.sin(p1) >= 0:
        return p1
    return p2


# ── Generation ─────────────────────────────────────────────────────────────────


class Spoke:
    __slots__ = ('sx', 'sy', 'angle', 'born_ring', 'generation')
    def __init__(self, sx, sy, angle, born_ring, generation):
        self.sx, self.sy = sx, sy
        self.angle       = angle
        self.born_ring   = born_ring
        self.generation  = generation


def generate(seed: int):
    rng = random.Random(seed)

    # Ring radii (evenly spaced + per-ring jitter)
    base_step = WORLD_R / (N_RINGS + 0.5)
    ring_radii = [
        base_step * (k + 1) * rng.uniform(0.90, 1.10)
        for k in range(N_RINGS)
    ]

    # Initial spokes
    base_a = math.tau / N_INIT
    spokes: list[Spoke] = []
    for i in range(N_INIT):
        a = base_a * i + rng.uniform(-ANGLE_JITTER, ANGLE_JITTER)
        spokes.append(Spoke(0.0, 0.0, a, born_ring=-1, generation=0))

    rings: list[list[tuple]]       = []
    spoke_paths: list[list[tuple]] = [[(s.sx, s.sy)] for s in spokes]
    cross_links: list[tuple]       = []  # (x1,y1, x2,y2) cross-connections
    prev_poly:   list[tuple]       = []  # polygon of previous ring

    for ring_k, r in enumerate(ring_radii):
        # ── Intersect all active spokes with this ring ──
        ring_pts = []   # (x, y, spoke_idx)
        for si, spoke in enumerate(spokes):
            if spoke.born_ring >= ring_k:
                continue  # this spoke wasn't born yet at ring_k
            pt = ray_circle_intersect(spoke.sx, spoke.sy, spoke.angle, r)
            if pt is None:
                continue
            # Add radial jitter
            jitter_r = r * RING_JITTER
            px = pt[0] + rng.uniform(-jitter_r, jitter_r)
            py = pt[1] + rng.uniform(-jitter_r, jitter_r)
            ring_pts.append((px, py, si))
            spoke_paths[si].append((px, py))

        if len(ring_pts) < 2:
            rings.append([])
            continue

        # Sort by angle around origin
        ring_pts.sort(key=lambda p: math.atan2(p[1], p[0]))
        poly = [(p[0], p[1]) for p in ring_pts]
        rings.append(poly + [poly[0]])  # closed

        # ── Cross-links: each edge midpoint → nearest vertex in prev ring ──
        if prev_poly:
            for ei in range(len(poly)):
                ax, ay = poly[ei]
                bx, by = poly[(ei + 1) % len(poly)]
                mx, my = (ax + bx) / 2, (ay + by) / 2
                # Find nearest vertex in previous ring
                nearest = min(prev_poly, key=lambda p: (p[0]-mx)**2 + (p[1]-my)**2)
                cross_links.append(((mx, my), nearest))

        prev_poly = poly  # remember for next iteration

        # ── Emit branch spokes from N_BRANCHES random edges ──
        n_edges = len(poly)
        # Constant-density formula: N(r) ∝ r  →  ΔN = N * (r_next/r - 1)
        r_next = (ring_radii[ring_k + 1] if ring_k + 1 < len(ring_radii)
                  else r * SPOKE_EXTEND)
        n_branches = max(0, round(n_edges * (r_next / r - 1)))
        chosen = rng.sample(range(n_edges), min(n_branches, n_edges))
        for ei in chosen:
            ax, ay = poly[ei]
            bx, by = poly[(ei + 1) % n_edges]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            perp = outward_perp(ax, ay, bx, by)
            perp += rng.uniform(-BRANCH_JITTER, BRANCH_JITTER)
            gen = 1  # for now track as generation 1 branch
            new_spoke = Spoke(mx, my, perp, born_ring=ring_k, generation=gen)
            spokes.append(new_spoke)
            spoke_paths.append([(mx, my)])

    # Extend spokes slightly beyond last ring
    outer_r = ring_radii[-1] * SPOKE_EXTEND
    for si, spoke in enumerate(spokes):
        pt = ray_circle_intersect(spoke.sx, spoke.sy, spoke.angle, outer_r)
        if pt:
            spoke_paths[si].append(pt)

    # Merge first (cross_links will be recomputed below, so just discard them)
    rings, spoke_paths, _ = _merge_close_angles(rings, spoke_paths, cross_links)

    # Recompute cross-links from scratch on the merged rings so midpoints are fresh
    cross_links = []
    for k in range(1, len(rings)):
        prev_poly = rings[k - 1][:-1]  # without closing duplicate
        curr_ring = rings[k]
        if not prev_poly or len(curr_ring) < 2:
            continue
        for i in range(len(curr_ring) - 1):
            ax, ay = curr_ring[i]
            bx, by = curr_ring[i + 1]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            nearest = min(prev_poly, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
            cross_links.append(((mx, my), nearest))

    buildings, placed_circles = _place_buildings(rings, spoke_paths, spokes, cross_links, rng)

    # Collect all road segments for fill's clearance check
    fill_road_segs = []
    for ring in rings:
        for i in range(len(ring) - 1):
            fill_road_segs.append((ring[i], ring[i + 1]))
    for path in spoke_paths:
        for i in range(len(path) - 1):
            fill_road_segs.append((path[i], path[i + 1]))
    for a, b in cross_links:
        fill_road_segs.append((a, b))

    fill_blds = _fill_interior_buildings(fill_road_segs, placed_circles, rng)
    return rings, spoke_paths, spokes, cross_links, buildings, fill_blds


def _place_buildings(rings, spoke_paths, spokes, cross_links, rng):
    """
    Place rectangular buildings along road segments in priority order.
    Priority: blue branch spokes (ring0) > orange (ring1) > cyan cross-links
              > gold initial spokes > purple ring edges.
    Returns list of (cx, cy, half_w, half_h, angle_rad).
    """
    # ── 1. Collect all segments flat (for road-clearance check) ──────────────
    all_road_segs = []
    for ring in rings:
        for i in range(len(ring) - 1):
            all_road_segs.append((ring[i], ring[i + 1]))
    for path in spoke_paths:
        for i in range(len(path) - 1):
            all_road_segs.append((path[i], path[i + 1]))
    for a, b in cross_links:
        all_road_segs.append((a, b))

    # ── 2. Build prioritised candidate road list ──────────────────────────────
    # Priority tiers (highest first):
    #   0 = blue branch (born_ring=0)
    #   1 = orange branch (born_ring=1)
    #   2 = cyan cross-links
    #   3 = gold initial spokes (generation=0)
    #   4 = purple ring edges
    prio_segs = []   # [(priority, (A, B)), ...]
    for si, path in enumerate(spoke_paths):
        spk = spokes[si]
        for i in range(len(path) - 1):
            seg = (path[i], path[i + 1])
            if spk.generation == 0:
                prio_segs.append((3, seg))
            else:
                prio_segs.append((min(spk.born_ring, 1), seg))
    for a, b in cross_links:
        prio_segs.append((2, (a, b)))
    for ring in rings:
        for i in range(len(ring) - 1):
            prio_segs.append((4, (ring[i], ring[i + 1])))
    prio_segs.sort(key=lambda x: x[0])

    # ── 3. Helpers ────────────────────────────────────────────────────────────
    bld_r = math.sqrt(BLD_HALF_W ** 2 + BLD_HALF_H ** 2)   # bounding radius

    def dist_pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        len2 = dx * dx + dy * dy
        if len2 < 1e-9:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2))
        return math.hypot(px - ax - t * dx, py - ay - t * dy)

    def too_close_to_road(cx, cy):
        # Use BLD_HALF_H (perpendicular depth) not bld_r (diagonal);
        # buildings face the road with their short side.
        threshold = BLD_ROAD_GAP + BLD_HALF_H
        for (ax, ay), (bx, by) in all_road_segs:
            if dist_pt_seg(cx, cy, ax, ay, bx, by) < threshold:
                return True
        return False

    placed_circles = []   # (cx, cy, radius)

    def too_close_to_building(cx, cy):
        min_d = 2 * bld_r + BLD_BLD_GAP
        for bcx, bcy, _ in placed_circles:
            if math.hypot(cx - bcx, cy - bcy) < min_d:
                return True
        return False

    # ── 4. Main placement loop ────────────────────────────────────────────────
    buildings = []
    for _, ((ax, ay), (bx, by)) in prio_segs:
        dx, dy = bx - ax, by - ay
        seg_len = math.hypot(dx, dy)
        if seg_len < BLD_INTERVAL * 0.5:
            continue
        ux, uy = dx / seg_len, dy / seg_len   # unit along road
        px, py = -uy, ux                       # unit perpendicular (left)

        n = max(1, int(seg_len / BLD_INTERVAL))
        for i in range(n):
            t = (i + 0.5) / n
            bx_t = ax + t * dx
            by_t = ay + t * dy
            for side in (1, -1):
                cx = bx_t + side * px * BLD_SIDE_DIST + rng.uniform(-BLD_JITTER, BLD_JITTER)
                cy = by_t + side * py * BLD_SIDE_DIST + rng.uniform(-BLD_JITTER, BLD_JITTER)
                if too_close_to_road(cx, cy):
                    continue
                if too_close_to_building(cx, cy):
                    continue
                # Radial density falloff
                prob = max(0.0, 1.0 - math.hypot(cx, cy) / WORLD_R) ** BLD_FALLOFF
                if rng.random() > prob:
                    continue
                angle = math.atan2(dy, dx)
                buildings.append((cx, cy, BLD_HALF_W, BLD_HALF_H, angle))
                placed_circles.append((cx, cy, bld_r))

    print(f"[buildings] placed={len(buildings)}  (bld_r={math.sqrt(BLD_HALF_W**2+BLD_HALF_H**2):.1f}  "
          f"road_threshold={BLD_ROAD_GAP+math.sqrt(BLD_HALF_W**2+BLD_HALF_H**2):.1f}  "
          f"side_dist={BLD_SIDE_DIST})")
    return buildings, placed_circles


def _fill_interior_buildings(all_road_segs, placed_circles, rng):
    """
    Fill empty interior cells with small buildings on a polar grid.
    Buildings are aligned tangentially (perpendicular to radial direction).
    """
    fill_r = math.sqrt(FILL_HALF_W ** 2 + FILL_HALF_H ** 2)
    min_sep = 2 * fill_r + 2   # min centre-to-centre with other fills
    road_thresh = FILL_ROAD_GAP + FILL_HALF_H

    def dist_pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        len2 = dx * dx + dy * dy
        if len2 < 1e-9:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2))
        return math.hypot(px - ax - t * dx, py - ay - t * dy)

    # Combine existing placed circles with fill-placed ones
    all_circles = list(placed_circles)   # (cx, cy, r)
    fill_buildings = []

    r = FILL_R_MIN
    while r <= WORLD_R:
        circumference = math.tau * r
        n_theta = max(6, int(circumference / (FILL_STEP_TH * r)))
        d_theta  = math.tau / n_theta
        theta = rng.uniform(0, d_theta)   # random phase per ring
        for _ in range(n_theta):
            # Jitter in polar coords then convert
            jr = rng.uniform(-FILL_STEP_R * FILL_JITTER, FILL_STEP_R * FILL_JITTER)
            jt = rng.uniform(-d_theta * FILL_JITTER, d_theta * FILL_JITTER)
            cr = r + jr
            ct = theta + jt
            cx = cr * math.cos(ct)
            cy = cr * math.sin(ct)

            if math.hypot(cx, cy) > WORLD_R:
                theta += d_theta
                continue

            # Road clearance
            too_close = False
            for (ax, ay), (bx, by) in all_road_segs:
                if dist_pt_seg(cx, cy, ax, ay, bx, by) < road_thresh:
                    too_close = True
                    break
            if too_close:
                theta += d_theta
                continue

            # Building clearance (road-side + already placed fill)
            for bcx, bcy, br in all_circles:
                if math.hypot(cx - bcx, cy - bcy) < br + fill_r + 2:
                    too_close = True
                    break
            if too_close:
                theta += d_theta
                continue

            # Radial probability falloff: dense centre, sparse edge
            actual_r = math.hypot(cx, cy)
            prob = max(0.0, 1.0 - actual_r / WORLD_R) ** FILL_FALLOFF
            if rng.random() > prob:
                theta += d_theta
                continue

            # Align tangentially (perp to radial = local "street" direction)
            angle = math.atan2(cy, cx) + math.pi / 2
            fill_buildings.append((cx, cy, FILL_HALF_W, FILL_HALF_H, angle))
            all_circles.append((cx, cy, fill_r))
            theta += d_theta

        r += FILL_STEP_R

    return fill_buildings



def _merge_close_angles(rings, spoke_paths, cross_links, cx=0.0, cy=0.0, min_deg=MERGE_ANGLE_DEG):
    """
    Simplify by merging ring nodes that are angularly close from (cx,cy).

    For each ring, iterate through consecutive vertex pairs in angle-sorted order.
    If the angular gap < min_deg, merge both into their midpoint.
    All references to either original node in rings and spoke_paths are remapped.
    """
    threshold = math.radians(min_deg)

    # remap[pt] = surviving merged pt (chase the chain to get canonical)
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
        # Work on the unique vertices (drop the closing duplicate)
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
                        # Merge curr into midpoint-with-prev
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
        """Remove consecutive duplicates."""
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

    # Remap cross-links and drop self-loops
    new_cross = []
    for a, b in cross_links:
        na, nb = remap_pt(a), remap_pt(b)
        if na != nb:
            new_cross.append((na, nb))

    return new_rings, new_paths, new_cross




# ── Renderer ───────────────────────────────────────────────────────────────────

def w2s(x, y, ox, oy, scale):
    return int(WIN_W / 2 + (x + ox) * scale), int(WIN_H / 2 + (y + oy) * scale)


def polyline(surf, pts, col, w, ox, oy, scale):
    if len(pts) < 2:
        return
    spts = [w2s(x, y, ox, oy, scale) for x, y in pts]
    pygame.draw.lines(surf, col, False, spts, max(1, w))


def dot(surf, x, y, col, r, ox, oy, scale):
    sx, sy = w2s(x, y, ox, oy, scale)
    pygame.draw.circle(surf, col, (sx, sy), max(2, r))


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H))
    pygame.display.set_caption("Radial Branch Preview  |  R=regen  scroll/+/-=zoom  drag=pan  Q=quit")
    clock = pygame.time.Clock()
    font  = pygame.font.SysFont("monospace", 13)

    seed = 42
    data = generate(seed)

    scale = 0.32
    off_x = 0.0
    off_y = 0.0
    drag  = False
    d_st  = (0, 0)
    d_off = (0.0, 0.0)

    def redraw():
        rings, spoke_paths, spokes, cross_links, buildings, fill_blds = data
        screen.fill(BG_COL)

        def draw_bld(bld_list, fill_col, edge_col):
            for cx, cy, hw, hh, angle in bld_list:
                sx, sy = w2s(cx, cy, off_x, off_y, scale)
                shw, shh = int(hw * scale), int(hh * scale)
                ca, sa = math.cos(angle), math.sin(angle)
                corners = [
                    (sx + ca * shw - sa * shh, sy + sa * shw + ca * shh),
                    (sx - ca * shw - sa * shh, sy - sa * shw + ca * shh),
                    (sx - ca * shw + sa * shh, sy - sa * shw - ca * shh),
                    (sx + ca * shw + sa * shh, sy + sa * shw - ca * shh),
                ]
                pts = [(int(x), int(y)) for x, y in corners]
                pygame.draw.polygon(screen, fill_col, pts)
                pygame.draw.polygon(screen, edge_col, pts, 1)

        # Interior fill buildings (blue-grey, drawn underneath road-side)
        draw_bld(fill_blds, FILL_COL, FILL_EDGE_COL)
        # Road-side buildings (green)
        draw_bld(buildings, BLD_COL, BLD_EDGE_COL)

        # Main rings
        for ri, ring in enumerate(rings):
            if len(ring) < 2:
                continue
            col = RING_COLS[min(ri, len(RING_COLS) - 1)]
            polyline(screen, ring, col, RING_W, off_x, off_y, scale)

        # Cross-links
        for (x1, y1), (x2, y2) in cross_links:
            polyline(screen, [(x1,y1),(x2,y2)], CROSS_COL, CROSS_W, off_x, off_y, scale)


        # Main spokes
        for si, path in enumerate(spoke_paths):
            spoke = spokes[si]
            if spoke.generation == 0:
                col = INIT_SPOKE_COL
                w   = SPOKE_W
            else:
                col = BRANCH_COLS[spoke.born_ring % len(BRANCH_COLS)]
                w   = BRANCH_W
            polyline(screen, path, col, w, off_x, off_y, scale)


        # Origin dot
        dot(screen, 0, 0, NODE_COL, 6, off_x, off_y, scale)

        # Ring intersection dots
        for ring in rings:
            for px, py in ring[:-1]:  # skip closing duplicate
                dot(screen, px, py, NODE_COL, 3, off_x, off_y, scale)

        info = font.render(
            f"seed={seed}  spokes={len(spokes)}  R=regen  scroll=zoom  drag  Q=quit",
            True, (140, 140, 160))
        screen.blit(info, (8, 8))
        pygame.display.flip()

    redraw()

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit(); sys.exit()
                elif event.key == pygame.K_r:
                    seed = random.randint(0, 0xFFFF)
                    data = generate(seed)
                    redraw()
                elif event.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                    scale *= 1.2; redraw()
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    scale /= 1.2; redraw()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    drag = True; d_st = event.pos; d_off = (off_x, off_y)
                elif event.button == 4:
                    scale *= 1.1; redraw()
                elif event.button == 5:
                    scale /= 1.1; redraw()
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    drag = False
            elif event.type == pygame.MOUSEMOTION:
                if drag:
                    dx = (event.pos[0] - d_st[0]) / scale
                    dy = (event.pos[1] - d_st[1]) / scale
                    off_x = d_off[0] + dx
                    off_y = d_off[1] + dy
                    redraw()
        clock.tick(60)


if __name__ == "__main__":
    main()
