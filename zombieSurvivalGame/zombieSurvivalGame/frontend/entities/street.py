"""
street.py — Street ground-tile entity.

A Street is a visual-only road segment at any angle.  It carries no
collision geometry and is never added to World.obstacles; it lives in
World.streets and is drawn by WorldRenderer.draw_streets() below
all building geometry.

Data model:
  (x1, y1) → (x2, y2)  centerline endpoints in world space
  width                  full lane width in pixels
  street_type            'road' | 'sidewalk' | 'alley'
"""

from __future__ import annotations

import math
import pygame


def _bbox(x1: float, y1: float, x2: float, y2: float,
          half_w: float) -> pygame.Rect:
    """Return axis-aligned bounding rect for a thick segment."""
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return pygame.Rect(x1 - half_w, y1 - half_w,
                           half_w * 2, half_w * 2)
    nx = -dy / length * half_w
    ny =  dx / length * half_w
    corners_x = [x1 + nx, x1 - nx, x2 + nx, x2 - nx]
    corners_y = [y1 + ny, y1 - ny, y2 + ny, y2 - ny]
    min_x, max_x = min(corners_x), max(corners_x)
    min_y, max_y = min(corners_y), max(corners_y)
    return pygame.Rect(int(min_x), int(min_y),
                       int(max_x - min_x) + 1,
                       int(max_y - min_y) + 1)


class Street:
    """
    A road / sidewalk / alley segment at any angle.

    Visual only — no get_colliders(), no get_edge_segments().
    """

    ROAD_WIDTH     = 48   # px — main lane total width
    SIDEWALK_WIDTH = 16   # px — pavement strip on each side
    ALLEY_WIDTH    = 24   # px — narrow back-alley
    AVENUE_WIDTH   = 72   # px — wide connector road (CBD ↔ sub-center)

    def __init__(
        self,
        x1: float, y1: float,
        x2: float, y2: float,
        width: float = ROAD_WIDTH,
        street_type: str = 'road',
    ):
        self.x1         = x1
        self.y1         = y1
        self.x2         = x2
        self.y2         = y2
        self.width      = width
        self.street_type = street_type
        self._bbox      = _bbox(x1, y1, x2, y2, width / 2)

    # ------------------------------------------------------------------
    # Spatial query helpers (used by WorldRenderer for culling)
    # ------------------------------------------------------------------

    def get_bounding_rect(self) -> pygame.Rect:
        return self._bbox
