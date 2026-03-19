"""
BuildingGenerator — owns all building placement decisions.

Responsibilities:
  - Rolling spawn chance
  - Weighted-random type selection from BUILDING_POOL
  - Safe-zone exclusion
  - Anti-overlap enforcement (MIN_BUILDING_GAP between bounding rects)
  - Translating variant relative coords → absolute world coords
  - Splitting wall segments at door positions
  - Constructing and returning a Building instance

world.py calls generate_chunk() once per chunk and appends the result
(if not None) to its obstacles list.
"""

from __future__ import annotations

import math
import random
import pygame

from frontend.entities.obstacle import Building
from shared.building_type import BUILDING_POOL, DoorSpec, BuildingVariant, WallDef
from shared.constants import (
    WORLD_CHUNK_SIZE,
    BUILDING_SPAWN_CHANCE,
)

# Minimum pixel gap required between any two buildings' bounding rects.
MIN_BUILDING_GAP: int = 30


# ---------------------------------------------------------------------------
# Rotation helper (used by CityGenerator for street-aligned buildings)
# ---------------------------------------------------------------------------

def rotate_variant(
    variant: BuildingVariant,
    origin_x: float,
    origin_y: float,
    angle_rad: float,
) -> tuple[list[tuple], list[tuple[float, float]]]:
    """
    Return (wall_segments, floor_vertices) with all coordinates rotated
    *angle_rad* radians around (origin_x, origin_y).

    The caller is responsible for translating variant relative coords to
    world space before passing them in, and for computing the new AABB.
    This function is ONLY used by CityGenerator; the normal wilderness
    BuildingGenerator.generate_chunk() path is unchanged.
    """
    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)

    def _rot(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - origin_x, y - origin_y
        return (origin_x + dx * cos_a - dy * sin_a,
                origin_y + dx * sin_a + dy * cos_a)

    walls = [w.rotated_around(origin_x, origin_y, cos_a, sin_a)
             for w in variant.walls]
    floor = [[_rot(vx, vy) for vx, vy in poly]
             for poly in variant.floor_polygons]
    return walls, floor


class BuildingGenerator:
    """
    Stateful generator that tracks already-placed buildings to enforce
    the anti-overlap constraint across the whole world.

    Create one instance per world.generate() call (or call reset() between
    regenerations).
    """

    def __init__(self):
        self._placed_rects: list[pygame.Rect] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Clear placement history.  Call before regenerating the world."""
        self._placed_rects.clear()

    def generate_chunk(
        self,
        rng: random.Random,
        chunk_x: float,
        chunk_y: float,
    ) -> Building | None:
        """
        Attempt to place one building inside the given chunk.

        Returns a fully constructed Building, or None if placement fails.
        """
        if rng.random() >= BUILDING_SPAWN_CHANCE:
            return None

        # Pick weighted-random building type + variant
        btype   = rng.choice(BUILDING_POOL)
        variant = rng.choice(btype.variants)

        bb_x, bb_y, bb_w, bb_h = variant.bounding_box

        # Building must fit within the chunk
        max_x = chunk_x + WORLD_CHUNK_SIZE - bb_w
        max_y = chunk_y + WORLD_CHUNK_SIZE - bb_h
        if max_x <= chunk_x or max_y <= chunk_y:
            return None

        bx = rng.randint(int(chunk_x), int(max_x))
        by = rng.randint(int(chunk_y), int(max_y))

        # --- World-space bounding rect ---
        world_bbox = pygame.Rect(bx + bb_x, by + bb_y, bb_w, bb_h)

        # --- Anti-overlap check ---
        if self._overlaps_existing(world_bbox):
            return None

        # --- Translate wall segments to world coords (preserving WallDef style) ---
        abs_walls = [w.translated(bx, by) for w in variant.walls]

        # --- Apply door gaps (split wall segments) ---
        final_walls = _apply_doors(abs_walls, variant.doors)

        # --- Translate floor polygons to world coords ---
        abs_floor = [[(bx + vx, by + vy) for vx, vy in poly]
                     for poly in variant.floor_polygons]

        # --- Register and return ---
        self._register(world_bbox)

        return Building(
            x=float(bx), y=float(by),
            wall_segments=final_walls,
            floor_polygons=abs_floor,
            bounding_box=world_bbox,
            wall_thickness=btype.wall_thickness,
            building_type_id=btype.id,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _overlaps_existing(self, candidate: pygame.Rect) -> bool:
        inflated = candidate.inflate(MIN_BUILDING_GAP * 2, MIN_BUILDING_GAP * 2)
        for placed in self._placed_rects:
            if inflated.colliderect(placed):
                return True
        return False

    def _register(self, rect: pygame.Rect) -> None:
        self._placed_rects.append(rect.copy())


# ---------------------------------------------------------------------------
# Door gap utility
# ---------------------------------------------------------------------------

def _apply_doors(
    wall_segments: list[tuple],
    doors: tuple,
) -> list[tuple]:
    """
    For each DoorSpec, split the referenced wall segment at the given offset ±
    half the door width, producing two sub-segments (or one if the gap is at
    the end).  Returns a new flat list of all surviving segments.
    """
    segs: list[tuple] = list(wall_segments)

    # Process doors in reverse index order so index positions stay stable
    for door in sorted(doors, key=lambda d: d.wall_idx, reverse=True):
        idx = door.wall_idx
        if idx < 0 or idx >= len(segs):
            continue

        seg = segs[idx]
        # Support both WallDef objects and plain (x1,y1,x2,y2) tuples
        if isinstance(seg, WallDef):
            x1, y1, x2, y2 = seg.x1, seg.y1, seg.x2, seg.y2
        else:
            x1, y1, x2, y2 = seg
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-6:
            continue

        # Direction unit vector along the wall
        ux = (x2 - x1) / length
        uy = (y2 - y1) / length

        gap_start = door.offset * length - door.width / 2
        gap_end   = door.offset * length + door.width / 2

        # Clamp to segment
        gap_start = max(0.0, gap_start)
        gap_end   = min(length, gap_end)

        def _make_seg(ax1, ay1, ax2, ay2):
            """Create a sub-segment preserving WallDef style if available."""
            if isinstance(seg, WallDef):
                return seg.with_coords(ax1, ay1, ax2, ay2)
            return ax1, ay1, ax2, ay2

        new_segs = []
        if gap_start > 1.0:
            new_segs.append(_make_seg(
                x1, y1,
                x1 + ux * gap_start, y1 + uy * gap_start,
            ))
        if gap_end < length - 1.0:
            new_segs.append(_make_seg(
                x1 + ux * gap_end, y1 + uy * gap_end,
                x2, y2,
            ))

        # Replace the original segment with the split pieces
        segs[idx:idx + 1] = new_segs

    return segs
