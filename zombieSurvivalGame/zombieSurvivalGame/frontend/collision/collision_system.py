"""
CollisionSystem — resolves collisions between dynamic entities and static obstacles.

Supports:
  - Circle vs Segment/Capsule (SegmentCollider) — primary wall collision
  - Circle vs Circle  (CircleCollider)           — entity–entity and tree trunks
  - Circle vs AABB    (RectCollider)             — DEPRECATED, kept for Rock backward compat

Uses iterative resolution (default 3 passes) for stable corner-case handling.
"""

import math
from frontend.collision.collider import CircleCollider, RectCollider, SegmentCollider


class CollisionSystem:
    """Stateless collision resolver.  All methods are pure functions."""

    # ------------------------------------------------------------------
    # Circle vs Capsule (SegmentCollider)   ← PRIMARY wall primitive
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_circle_vs_segment(
        cx: float, cy: float, radius: float,
        x1: float, y1: float, x2: float, y2: float,
        half_thickness: float,
    ) -> tuple:
        """
        Resolve a circle (cx, cy, radius) against a capsule wall.

        The capsule is the Minkowski sum of the segment and a disk of
        radius half_thickness.  The combined push-radius is:
            push = radius + half_thickness

        Returns (new_cx, new_cy, collided).
        """
        dx = x2 - x1
        dy = y2 - y1
        len_sq = dx * dx + dy * dy

        # Find closest point on segment to circle center
        if len_sq == 0:
            # Degenerate segment — treat as point
            cpx, cpy = x1, y1
        else:
            t = max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / len_sq))
            cpx = x1 + t * dx
            cpy = y1 + t * dy

        nx = cx - cpx
        ny = cy - cpy
        dist_sq = nx * nx + ny * ny
        push = radius + half_thickness

        if dist_sq >= push * push:
            return cx, cy, False  # No collision

        if dist_sq == 0:
            # Circle center is on the segment — push perpendicular to segment
            if len_sq == 0:
                nx, ny = 1.0, 0.0
            else:
                seg_len = math.sqrt(len_sq)
                # Perpendicular to segment
                nx = -dy / seg_len
                ny =  dx / seg_len
            return cx + nx * push, cy + ny * push, True

        dist = math.sqrt(dist_sq)
        overlap = push - dist
        nx /= dist
        ny /= dist
        return cx + nx * overlap, cy + ny * overlap, True

    # ------------------------------------------------------------------
    # Circle vs AABB  (RectCollider — DEPRECATED for walls)
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_circle_vs_rect(cx: float, cy: float, radius: float, rect) -> tuple:
        """
        Resolve a circle (cx, cy, radius) against an AABB rect.

        Returns (new_cx, new_cy, collided).
        DEPRECATED: prefer SegmentCollider for walls; kept for Rock compat.
        """
        closest_x = max(rect.left, min(cx, rect.right))
        closest_y = max(rect.top,  min(cy, rect.bottom))

        dx = cx - closest_x
        dy = cy - closest_y
        dist_sq = dx * dx + dy * dy

        if dist_sq >= radius * radius:
            return cx, cy, False

        if dist_sq == 0:
            pen_left   = cx - rect.left   + radius
            pen_right  = rect.right  - cx + radius
            pen_top    = cy - rect.top    + radius
            pen_bottom = rect.bottom - cy + radius
            min_pen = min(pen_left, pen_right, pen_top, pen_bottom)
            if min_pen == pen_left:
                return rect.left   - radius, cy, True
            elif min_pen == pen_right:
                return rect.right  + radius, cy, True
            elif min_pen == pen_top:
                return cx, rect.top    - radius, True
            else:
                return cx, rect.bottom + radius, True

        dist = math.sqrt(dist_sq)
        overlap = radius - dist
        return cx + dx / dist * overlap, cy + dy / dist * overlap, True

    # ------------------------------------------------------------------
    # Circle vs Circle   (entities + tree trunks)
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_circle_vs_circle(
        ax: float, ay: float, ra: float,
        bx: float, by: float, rb: float,
        a_pushable: bool = True,
        b_pushable: bool = True,
    ) -> tuple:
        """
        Resolve overlap between two circles.

        Returns (new_ax, new_ay, new_bx, new_by, collided).
        """
        dx = ax - bx
        dy = ay - by
        dist_sq = dx * dx + dy * dy
        min_dist = ra + rb

        if dist_sq >= min_dist * min_dist:
            return ax, ay, bx, by, False

        if dist_sq == 0:
            dx, dy = 1.0, 0.0
            dist = 0.0
        else:
            dist = math.sqrt(dist_sq)
            dx /= dist
            dy /= dist

        overlap = min_dist - dist

        if a_pushable and b_pushable:
            half = overlap / 2
            ax += dx * half;  ay += dy * half
            bx -= dx * half;  by -= dy * half
        elif a_pushable:
            ax += dx * overlap;  ay += dy * overlap
        elif b_pushable:
            bx -= dx * overlap;  by -= dy * overlap

        return ax, ay, bx, by, True

    # ------------------------------------------------------------------
    # Entity resolver — iterative multi-collider pass
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_entity(entity_x, entity_y, entity_radius, colliders, iterations=3):
        """
        Iteratively resolve a circle entity against a list of colliders.

        Args:
            entity_x, entity_y: current position
            entity_radius: collision radius
            colliders: list of SegmentCollider, CircleCollider, or RectCollider
            iterations: passes (higher = more stable in corners)

        Returns:
            (new_x, new_y)
        """
        cx, cy = entity_x, entity_y

        for _ in range(iterations):
            for collider in colliders:
                if isinstance(collider, SegmentCollider):
                    cx, cy, _ = CollisionSystem.resolve_circle_vs_segment(
                        cx, cy, entity_radius,
                        collider.x1, collider.y1, collider.x2, collider.y2,
                        collider.thickness / 2,
                    )
                elif isinstance(collider, RectCollider):
                    # Backward compat path for Rock (RectCollider still used there)
                    cx, cy, _ = CollisionSystem.resolve_circle_vs_rect(
                        cx, cy, entity_radius, collider.rect
                    )
                elif isinstance(collider, CircleCollider):
                    cx, cy, _, _, _ = CollisionSystem.resolve_circle_vs_circle(
                        cx, cy, entity_radius,
                        collider.x, collider.y, collider.radius,
                        a_pushable=True, b_pushable=False,
                    )

        return cx, cy
