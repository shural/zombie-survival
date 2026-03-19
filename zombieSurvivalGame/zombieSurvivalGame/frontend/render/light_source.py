"""
light_source.py — Pure data class describing a single light source.

Entities register LightSource objects into LightingSystem each frame;
they do not perform any rendering themselves.
"""

from dataclasses import dataclass
import math


@dataclass
class LightSource:
    """
    Describes a cone (or point) light source in world coordinates.

    Attributes
    ----------
    x, y          : World-space origin of the light.
    angle         : Direction the light faces, in radians (0 = right).
    half_angle    : Half-width of the cone in radians.
                    Use math.pi for a 360° omnidirectional point light.
    max_dist      : Maximum reach of the beam in pixels.
    color         : RGB tuple chosen freely by the registering entity.
    intensity     : Master brightness scalar in [0.0, 1.0].
    num_rays      : Override ray count for this light (0 = use global NUM_RAYS).
                    Use a small value (e.g. 36) for fast-moving/brief lights.
    skip_penumbra : When True, skip Pass A (penumbra/soft-shadow pass).
                    Cuts per-light cost nearly in half; fine for brief flashes.
    """

    x: float
    y: float
    angle: float
    half_angle: float
    max_dist: float
    color: tuple          # (R, G, B)
    intensity: float = 1.0
    num_rays: int    = 0      # 0 = use global NUM_RAYS
    skip_penumbra: bool = False
