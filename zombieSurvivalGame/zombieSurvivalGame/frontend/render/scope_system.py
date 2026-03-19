"""
scope_system.py — Sniper scope effect for weapons with has_scope=True.

Effect (long-press LMB while holding Mosin-Nagant):
  1. Camera zoom-out: world shrinks so the player sees a wider area
     (achieved by setting camera.scale < 1.0 each frame).
  2. Directional cone overlay: a fan-shaped clear window points toward the
     player's aim angle (mouse). Everything outside the cone gradually
     darkens and appears blurred via layered semi-transparent polygons.
  3. Crosshair: a classic mil-dot style reticle drawn at the mouse position
     when fully scoped.

State machine
-------------
IDLE      → ENTERING  on update() when mouse held + weapon has_scope
ENTERING  → SCOPED    when _progress reaches 1.0
SCOPED    → EXITING   when mouse released
EXITING   → IDLE      when _progress reaches 0.0

Usage (main.py) every frame
---------------------------
    scope_system.update(dt, mouse_held, player, weapon_system)
    camera.scale = scope_system.get_world_scale()
    # … all Layer 1-5 rendering (camera.apply() now includes scale) …
    scope_system.draw_overlay(screen, player.angle, mouse_pos)
"""

from __future__ import annotations

import math
import pygame
from enum import Enum, auto
from typing import TYPE_CHECKING

from shared.constants import WINDOW_WIDTH, WINDOW_HEIGHT

if TYPE_CHECKING:
    pass   # avoid circular imports


# ---------------------------------------------------------------------------
# Tuning constants
# ---------------------------------------------------------------------------

_SCOPE_ZOOM_OUT      = 2.0     # world visible range multiplier (2 = see 2× area)
_CONE_HALF_ANGLE     = math.radians(28)   # half-angle of clear fan (total = 56°)
_ENTER_TIME          = 0.35    # seconds to fully enter scope
_EXIT_TIME           = 0.12    # seconds to fully exit scope
_HOLD_THRESHOLD      = 0.18   # seconds
_RING_LAYERS         = 8
_MAX_DARK_ALPHA      = 210

# Per-scope zoom-out multiplier lookup.
# zoom_level 4  → show 4× wider area → camera scale = 1/4 = 0.25
# zoom_level 16 → show 16× wider area → camera scale = 1/16 ≈ 0.0625
_ZOOM_OUT_FOR_LEVEL: dict[int, float] = {4: 4.0, 16: 16.0}
_DEFAULT_ZOOM_OUT = 4.0   # fallback if zoom_level missing

# Crosshair appearance
_CROSSHAIR_COLOR     = (200, 220, 200, 220)
_CROSSHAIR_GAP       = 18      # gap from centre to line start (pixels)
_CROSSHAIR_LEN       = 28      # length of each crosshair arm
_CROSSHAIR_THICKNESS = 1
_DOT_RADIUS          = 2


# ---------------------------------------------------------------------------
# Easing
# ---------------------------------------------------------------------------

def _ease_in_out(t: float) -> float:
    """Smooth cubic ease-in-out for progress [0, 1]."""
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------

class _ScopeState(Enum):
    IDLE     = auto()
    ENTERING = auto()
    SCOPED   = auto()
    EXITING  = auto()


# ---------------------------------------------------------------------------
# ScopeSystem
# ---------------------------------------------------------------------------

class ScopeSystem:
    """
    Manages the sniper scope zoom and overlay effect.

    Parameters
    ----------
    None — all tuning is in module-level constants.
    """

    def __init__(self) -> None:
        self._state: _ScopeState = _ScopeState.IDLE
        self._progress: float    = 0.0   # 0.0 = no scope, 1.0 = full scope

        # Pre-allocated reusable overlay surface (SRCALPHA)
        self._overlay = pygame.Surface(
            (WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA
        )
        # Pre-allocated scratch surface reused for edge-gradient rings
        # (avoids creating 8 full-screen SRCALPHA surfaces every frame)
        self._tmp = pygame.Surface(
            (WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA
        )
        # Pre-allocated scratch surface reused for crosshair drawing
        self._xhair_surf = pygame.Surface(
            (WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA
        )

    # ------------------------------------------------------------------
    # Public queries
    # ------------------------------------------------------------------

    @property
    def is_scoped(self) -> bool:
        """True when scope is fully open (progress == 1.0)."""
        return self._state is _ScopeState.SCOPED

    @property
    def is_active(self) -> bool:
        """True whenever any scope effect is in progress (incl. transitions)."""
        return self._progress > 0.0

    def toggle_scope(self, player) -> None:
        """
        Called on E key press.  If the held weapon has a scope, toggles
        between IDLE/EXITING and ENTERING/SCOPED.
        If the weapon has no scope, does nothing.
        """
        if not self._held_has_scope(player):
            return
        if self._state in (_ScopeState.IDLE, _ScopeState.EXITING):
            self._state = _ScopeState.ENTERING
        else:  # ENTERING or SCOPED
            self._state = _ScopeState.EXITING

    def get_progress(self) -> float:
        """Smoothed progress [0, 1] for eased visual interpolation."""
        return _ease_in_out(self._progress)

    def get_world_scale(self) -> float:
        """
        Camera scale to apply this frame.

        For a zoom_level-N scope: scale = 1/N at full zoom.
        Transitions smoothly between 1.0 and the target scale.
        """
        zoom_out = getattr(self, '_current_zoom_out', _DEFAULT_ZOOM_OUT)
        p = self.get_progress()
        return 1.0 - p * (1.0 - 1.0 / zoom_out)

    # ------------------------------------------------------------------
    # Per-frame update
    # ------------------------------------------------------------------

    def update(self, dt: float, player) -> None:
        """
        Advance scope animation each frame.
        """
        # Resolve zoom level from current scope attachment
        zoom_level = self._get_scope_zoom_level(player)
        self._current_zoom_out = _ZOOM_OUT_FOR_LEVEL.get(zoom_level, _DEFAULT_ZOOM_OUT)

        # Auto-exit scope if weapon no longer has one
        if self._state in (_ScopeState.ENTERING, _ScopeState.SCOPED):
            if not self._held_has_scope(player):
                self._state = _ScopeState.EXITING

        if self._state is _ScopeState.ENTERING:
            self._progress += dt / _ENTER_TIME
            if self._progress >= 1.0:
                self._progress = 1.0
                self._state    = _ScopeState.SCOPED

        elif self._state is _ScopeState.EXITING:
            self._progress -= dt / _EXIT_TIME
            if self._progress <= 0.0:
                self._progress = 0.0
                self._state    = _ScopeState.IDLE

    # ------------------------------------------------------------------
    # Overlay rendering
    # ------------------------------------------------------------------

    def draw_overlay(
        self,
        screen: pygame.Surface,
        aim_angle: float,
        mouse_screen_pos: tuple[int, int],
    ) -> None:
        """
        Draw the scope overlay onto *screen*.

        Must be called AFTER all world layers are rendered and BEFORE
        the HUD / UI layer.

        Parameters
        ----------
        screen           : destination surface (full screen)
        aim_angle        : player's current aim angle in radians
        mouse_screen_pos : (x, y) of the mouse cursor in screen space
        """
        p = self.get_progress()
        if p <= 0.0:
            return

        ov = self._overlay
        ov.fill((0, 0, 0, 0))   # clear

        cx = WINDOW_WIDTH  // 2
        cy = WINDOW_HEIGHT // 2

        # ------------------------------------------------------------------
        # Step 1: fill entire overlay with dark semi-transparent black
        # ------------------------------------------------------------------
        base_alpha = int(p * _MAX_DARK_ALPHA)
        if base_alpha > 0:
            ov.fill((0, 0, 0, base_alpha))

        # ------------------------------------------------------------------
        # Step 2: punch a clear fan-shaped hole along aim_angle
        # ------------------------------------------------------------------
        self._punch_cone(ov, cx, cy, aim_angle, p)

        # ------------------------------------------------------------------
        # Step 3: soft gradient rings at cone edge (simulate blur)
        # ------------------------------------------------------------------
        self._draw_edge_gradient(ov, cx, cy, aim_angle, p)

        # ------------------------------------------------------------------
        # Step 4: vignette darkening at screen corners
        # ------------------------------------------------------------------
        self._draw_vignette(ov, p)

        # Blit overlay onto screen
        screen.blit(ov, (0, 0))

        # ------------------------------------------------------------------
        # Step 5: crosshair (drawn directly onto screen, not overlay)
        # ------------------------------------------------------------------
        if p > 0.85:
            crosshair_alpha = int((p - 0.85) / 0.15 * 255)
            self._draw_crosshair(screen, mouse_screen_pos, crosshair_alpha)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _held_has_scope(player) -> bool:
        """Return True if the scope slot on the held weapon is occupied."""
        held = player.inventory.held_item
        if held is None:
            return False
        return "scope" in held.attachments

    @staticmethod
    def _get_scope_zoom_level(player) -> int:
        """
        Return the zoom_level of the scope installed in the 'scope' slot.
        The attachments dict stores {slot_id: item_type_value}, so we read
        the VALUE (e.g. "sniper_scope") and look that up in attachments.json.
        """
        held = player.inventory.held_item
        if held is None:
            return 4
        # 'scope' is the slot id; its value is the ItemType value of the installed scope
        scope_item_value = held.attachments.get("scope")
        if scope_item_value is None:
            return 4
        try:
            from shared.mod_config import get_attachment_config
            cfg = get_attachment_config(scope_item_value)
            return cfg.get("zoom_level", 4)
        except Exception:
            return 4

    @staticmethod
    def _fan_polygon(
        cx: int, cy: int,
        angle: float,
        half_angle: float,
        radius: float,
        segments: int = 32,
    ) -> list[tuple[int, int]]:
        """
        Build a fan polygon centred at (cx, cy), pointing along *angle*
        with angular half-width *half_angle* and given *radius*.
        """
        start = angle - half_angle
        pts: list[tuple[int, int]] = [(cx, cy)]
        for i in range(segments + 1):
            a = start + (half_angle * 2) * i / segments
            pts.append((
                int(cx + math.cos(a) * radius),
                int(cy + math.sin(a) * radius),
            ))
        return pts

    def _punch_cone(
        self,
        surface: pygame.Surface,
        cx: int, cy: int,
        aim_angle: float,
        progress: float,
    ) -> None:
        """
        Remove (set alpha=0) the clear fan region from *surface*.
        We draw a transparent polygon over the dark overlay so the
        world shows through clearly in the aim cone.
        """
        half_angle = _CONE_HALF_ANGLE * progress
        # Radius large enough to exceed screen diagonal
        radius = math.hypot(WINDOW_WIDTH, WINDOW_HEIGHT)
        pts = self._fan_polygon(cx, cy, aim_angle, half_angle, radius)
        if len(pts) >= 3:
            pygame.draw.polygon(surface, (0, 0, 0, 0), pts)

    def _draw_edge_gradient(
        self,
        surface: pygame.Surface,
        cx: int, cy: int,
        aim_angle: float,
        progress: float,
    ) -> None:
        """
        Draw several semi-transparent dark rings just outside the clear
        cone to simulate a soft focus / blur transition.
        Reuses self._tmp to avoid per-frame Surface allocations.
        """
        half_angle = _CONE_HALF_ANGLE * progress
        radius     = math.hypot(WINDOW_WIDTH, WINDOW_HEIGHT)

        for i in range(_RING_LAYERS):
            extra     = math.radians(i * 5 + 3)
            ring_half = half_angle + extra
            alpha     = int(progress * 160 * (1.0 - i / _RING_LAYERS))
            if alpha <= 0:
                break
            pts = self._fan_polygon(
                cx, cy, aim_angle, ring_half, radius, segments=32
            )
            if len(pts) >= 3:
                self._tmp.fill((0, 0, 0, 0))
                pygame.draw.polygon(self._tmp, (0, 0, 0, alpha), pts)
                surface.blit(self._tmp, (0, 0), special_flags=pygame.BLEND_RGBA_MAX)

    @staticmethod
    def _draw_vignette(surface: pygame.Surface, progress: float) -> None:
        """Draw a rounded-corner dark vignette at the screen edges."""
        alpha = int(progress * 80)
        if alpha <= 0:
            return
        w, h = WINDOW_WIDTH, WINDOW_HEIGHT
        # We approximate a vignette by drawing several concentric
        # rectangles with decreasing alpha from edge to center.
        layers = 6
        for i in range(layers):
            t = (i + 1) / layers        # 1 = outermost
            a = int(alpha * t ** 1.5)
            margin_x = int(w * 0.08 * i / layers)
            margin_y = int(h * 0.08 * i / layers)
            rect = pygame.Rect(margin_x, margin_y, w - 2 * margin_x, h - 2 * margin_y)
            border_width = max(1, int(30 * (1.0 - i / layers)))
            pygame.draw.rect(surface, (0, 0, 0, a), rect,
                             width=border_width, border_radius=8)

    def _draw_crosshair(
        self,
        surface: pygame.Surface,
        pos: tuple[int, int],
        alpha: int,
    ) -> None:
        """Draw a mil-dot sniper crosshair at *pos* using a cached scratch surface."""
        if alpha <= 0:
            return
        x, y   = pos
        color  = (*_CROSSHAIR_COLOR[:3], alpha)
        gap    = _CROSSHAIR_GAP
        length = _CROSSHAIR_LEN
        thick  = _CROSSHAIR_THICKNESS

        # Reuse pre-allocated surface — fill to clear, then draw
        tmp = self._xhair_surf
        tmp.fill((0, 0, 0, 0))

        # Horizontal arms
        pygame.draw.line(tmp, color, (x - gap - length, y), (x - gap,           y), thick)
        pygame.draw.line(tmp, color, (x + gap,           y), (x + gap + length, y), thick)
        # Vertical arms
        pygame.draw.line(tmp, color, (x, y - gap - length), (x, y - gap          ), thick)
        pygame.draw.line(tmp, color, (x, y + gap          ), (x, y + gap + length ), thick)

        # Centre dot
        if _DOT_RADIUS > 0:
            pygame.draw.circle(tmp, color, (x, y), _DOT_RADIUS)

        surface.blit(tmp, (0, 0))
