"""
Collider primitives for the collision system.

Three shapes are supported:
  - CircleCollider:  used for dynamic entities (Player, Zombie) and round obstacles (Tree)
  - SegmentCollider: used for wall segments (Building walls) — supports any angle
  - RectCollider:    DEPRECATED — kept for backward compatibility; migrate callers to SegmentCollider
"""

import math
import pygame


class CircleCollider:
    """A circle defined by a center point and a radius."""
    __slots__ = ('x', 'y', 'radius')

    def __init__(self, x: float, y: float, radius: float):
        self.x = x
        self.y = y
        self.radius = radius

    def get_bounding_rect(self) -> pygame.Rect:
        """Return an axis-aligned bounding rect for broad-phase checks."""
        return pygame.Rect(
            self.x - self.radius,
            self.y - self.radius,
            self.radius * 2,
            self.radius * 2,
        )

    def __repr__(self):
        return f"CircleCollider(x={self.x:.1f}, y={self.y:.1f}, r={self.radius:.1f})"


class SegmentCollider:
    """
    A wall segment described as a line from (x1,y1) to (x2,y2) with a total
    thickness.  Collision against this shape is circle-vs-capsule.

    Both axis-aligned and angled walls are represented identically.
    The capsule push-radius when resolving against a circle of radius r is:
        r + thickness / 2
    """
    __slots__ = ('x1', 'y1', 'x2', 'y2', 'thickness')

    def __init__(self, x1: float, y1: float, x2: float, y2: float, thickness: float):
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2
        self.thickness = thickness

    def get_bounding_rect(self) -> pygame.Rect:
        """Return an AABB bounding rect inflated by half-thickness for broad-phase checks."""
        half = self.thickness / 2
        x = min(self.x1, self.x2) - half
        y = min(self.y1, self.y2) - half
        w = abs(self.x2 - self.x1) + self.thickness
        h = abs(self.y2 - self.y1) + self.thickness
        return pygame.Rect(x, y, w, h)

    def closest_point(self, px: float, py: float) -> tuple[float, float]:
        """Return the point on the segment closest to (px, py)."""
        dx = self.x2 - self.x1
        dy = self.y2 - self.y1
        len_sq = dx * dx + dy * dy
        if len_sq == 0:
            return self.x1, self.y1
        t = max(0.0, min(1.0, ((px - self.x1) * dx + (py - self.y1) * dy) / len_sq))
        return self.x1 + t * dx, self.y1 + t * dy

    def __repr__(self):
        return (f"SegmentCollider(({self.x1:.1f},{self.y1:.1f})"
                f"→({self.x2:.1f},{self.y2:.1f}), t={self.thickness:.1f})")


class RectCollider:
    """
    DEPRECATED — use SegmentCollider for new walls.
    Kept for Rock.get_colliders() backward compatibility.
    An axis-aligned bounding box defined by a pygame.Rect (in world coordinates).
    """
    __slots__ = ('rect',)

    def __init__(self, rect: pygame.Rect):
        self.rect = rect

    @property
    def x(self):
        return self.rect.centerx

    @property
    def y(self):
        return self.rect.centery

    def __repr__(self):
        return f"RectCollider(rect={self.rect})"
