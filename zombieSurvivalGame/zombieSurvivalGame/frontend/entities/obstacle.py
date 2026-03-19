"""
Obstacle entities for the game world.

Obstacles are static (non-moving) objects that block entity movement.
Each obstacle provides collision shapes and a draw method.
"""

import pygame
from frontend.collision.collider import CircleCollider, RectCollider, SegmentCollider
from shared.building_type import WallDef


class Obstacle:
    """Base class for all static obstacles."""

    def get_colliders(self):
        """Return a list of collider primitives for this obstacle."""
        raise NotImplementedError

    def get_bounding_rect(self) -> pygame.Rect:
        """Return a bounding rect in world coords for broad-phase culling."""
        raise NotImplementedError


class Building(Obstacle):
    """
    A building obstacle defined by a set of wall segments and a floor polygon.

    Geometry is provided externally (from a BuildingVariant template translated
    to world coordinates) rather than computed internally.  This allows any
    polygon shape, including angled/diagonal walls, without changes to this class.

    wall_segments    : list of (x1, y1, x2, y2) absolute world-space centerlines
    floor_polygons   : list of polygon vertex lists, each list is one [(x,y),...] polygon
    bounding_box     : pygame.Rect in world space for broad-phase queries
    building_type_id : string key into BUILDING_TYPES registry for visual style
    """

    def __init__(
        self,
        x: float,
        y: float,
        wall_segments:    list[tuple],
        floor_polygons:   list[list[tuple[float, float]]],
        bounding_box:     'pygame.Rect',
        wall_thickness:   float = 16,
        building_type_id: str   = 'warehouse',
    ):
        self.x = x
        self.y = y
        self.wall_thickness   = wall_thickness
        self.building_type_id = building_type_id
        self.bounding_rect    = bounding_box
        self.floor_polygons   = floor_polygons            # list[list[tuple]]
        self._wall_segments   = wall_segments   # already in absolute world coords

    @property
    def floor_vertices(self) -> list[tuple[float, float]]:
        """First polygon — backward compat."""
        return self.floor_polygons[0] if self.floor_polygons else []

    def get_colliders(self):
        """Return SegmentCollider for each wall segment, respecting per-wall thickness."""
        result = []
        for seg in self._wall_segments:
            if isinstance(seg, WallDef):
                t = seg.thickness if seg.thickness is not None else self.wall_thickness
                result.append(SegmentCollider(seg.x1, seg.y1, seg.x2, seg.y2, t))
            else:
                x1, y1, x2, y2 = seg
                result.append(SegmentCollider(x1, y1, x2, y2, self.wall_thickness))
        return result


    def get_edge_segments(self) -> list[tuple[float, float, float, float]]:
        """
        Return world-coord edge segments for ray-cast / lighting occlusion.

        Derived directly from self._wall_segments (absolute world coords).
        For each wall segment, we emit both the outer edge and inner edge
        (each offset ± half_thickness perpendicular to the segment direction).
        This replaces the old axis-aligned logic that relied on width/height.
        Works for any segment angle.
        """
        import math
        ht   = self.wall_thickness / 2
        segs = []

        for seg in self._wall_segments:
            if isinstance(seg, WallDef):
                x1, y1, x2, y2 = seg.x1, seg.y1, seg.x2, seg.y2
            else:
                x1, y1, x2, y2 = seg
            dx = x2 - x1
            dy = y2 - y1
            length = math.hypot(dx, dy)
            if length < 1e-6:
                continue

            # Perpendicular unit vector (pointing "outward")
            nx = -dy / length
            ny =  dx / length

            # Outer face (offset by +ht perpendicular)
            segs.append((
                x1 + nx * ht, y1 + ny * ht,
                x2 + nx * ht, y2 + ny * ht,
            ))
            # Inner face (offset by -ht perpendicular)
            segs.append((
                x1 - nx * ht, y1 - ny * ht,
                x2 - nx * ht, y2 - ny * ht,
            ))

        return segs

    def get_bounding_rect(self):
        return self.bounding_rect



class Tree(Obstacle):
    """A round tree with a circle collision trunk."""

    def __init__(self, x: float, y: float, radius: float = 20):
        self.x = x
        self.y = y
        self.radius = radius
        # Visual canopy is bigger than the collision trunk
        self.canopy_radius = radius * 2.5

    def get_colliders(self):
        return [CircleCollider(self.x, self.y, self.radius)]

    def get_bounding_rect(self):
        r = self.canopy_radius
        return pygame.Rect(self.x - r, self.y - r, r * 2, r * 2)


class Rock(Obstacle):
    """An irregularly shaped rock, using AABB for collision."""

    def __init__(self, x: float, y: float, width: float, height: float):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.rect = pygame.Rect(x, y, width, height)

    def get_colliders(self):
        return [RectCollider(self.rect)]

    def get_edge_segments(self) -> list[tuple[float, float, float, float]]:
        """Return world-coord edge segments of the rock rect for ray casting."""
        x, y, w, h = self.x, self.y, self.width, self.height
        return [
            (x,     y,     x + w, y    ),  # top
            (x + w, y,     x + w, y + h),  # right
            (x + w, y + h, x,     y + h),  # bottom
            (x,     y + h, x,     y    ),  # left
        ]

    def get_bounding_rect(self):
        return self.rect
