"""
RenderContext — immutable per-frame snapshot of camera/view parameters.

Constructed once in main.py each frame from the Camera state, then passed
to all draw methods.  Replaces the pattern of threading a (surface, camera)
pair through every obstacle draw call.

Benefits:
  - Obstacles (Building, Rock, Tree) no longer import pygame or know about Camera.
  - RenderContext is a pure value object — easy to stub in tests.
  - ScopeSystem scale is captured at context-build time; no implicit global state.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from shared.constants import WINDOW_WIDTH, WINDOW_HEIGHT

_W2 = WINDOW_WIDTH  / 2.0
_H2 = WINDOW_HEIGHT / 2.0


@dataclass(frozen=True)
class RenderContext:
    """
    Immutable snapshot of the rendering viewport for one frame.

    Attributes
    ----------
    surface  : destination pygame.Surface to draw onto
    scroll_x : camera left edge in world coordinates
    scroll_y : camera top  edge in world coordinates
    scale    : zoom factor (1.0 = normal, <1.0 = zoomed out for scope)
    """

    surface:  pygame.Surface
    scroll_x: float
    scroll_y: float
    scale:    float

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------

    def to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        """
        World → screen coordinates, identical to Camera.apply().

        When scale == 1.0 the result equals (wx - scroll_x, wy - scroll_y).
        When scale < 1.0 the world is shrunk around the screen centre.
        """
        bx = wx - self.scroll_x
        by = wy - self.scroll_y
        if self.scale == 1.0:
            return bx, by
        sx = (bx - _W2) * self.scale + _W2
        sy = (by - _H2) * self.scale + _H2
        return sx, sy

    def to_screen_len(self, world_len: float) -> int:
        """World length (px) → screen pixels, respecting current scale."""
        return max(1, int(world_len * self.scale))

    def view_rect(self, margin: float = 100.0) -> pygame.Rect:
        """
        The visible region of the world as a pygame.Rect, expanded by *margin*.
        Use for broad-phase visibility culling before drawing.

        When scale < 1 (scope zoom-out) the visible world area is larger than
        the unscaled viewport.  The world-space centre of the view is:
            (scroll_x + W/2,  scroll_y + H/2)
        and each axis extends  ±(W or H) / (2 * scale)  from that centre.
        Using scroll_x as the left edge (which equals centre - W/2) would miss
        the extra area on the left and top that only becomes visible with zoom.
        """
        half_w = WINDOW_WIDTH  / (2.0 * self.scale)
        half_h = WINDOW_HEIGHT / (2.0 * self.scale)
        # World-space position of the view centre (= player position)
        cx = self.scroll_x + WINDOW_WIDTH  / 2.0
        cy = self.scroll_y + WINDOW_HEIGHT / 2.0
        return pygame.Rect(
            cx - half_w - margin,
            cy - half_h - margin,
            (half_w + margin) * 2,
            (half_h + margin) * 2,
        )
