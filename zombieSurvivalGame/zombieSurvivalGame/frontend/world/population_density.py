"""
population_density.py — Population density heatmap for city generation.

Generates a continuous density field over the world using:
  - One large Gaussian peak at the CBD (primary center)
  - Medium Gaussian peaks at sub-centers
  - Several small random peaks to break symmetry
  - Light uniform noise to prevent any perfect alignment

The density value at (x, y) ranges roughly [0.0, 1.0].
Higher values = more urban / denser development.

Reuse this map for zombie spawn density by calling sample(x, y).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass
class _GaussianPeak:
    cx: float
    cy: float
    sigma: float   # standard deviation in pixels
    weight: float  # peak height (before normalization)


class PopulationDensityMap:
    """
    Continuous population density field computed from a sum of Gaussian peaks.

    Usage:
        density_map = PopulationDensityMap(rng, world_center, world_size)
        value = density_map.sample(x, y)   # 0.0 … 1.0
        cbd_x, cbd_y = density_map.cbd_pos
        sub_centers  = density_map.sub_center_positions  # list[(x, y)]
    """

    def __init__(
        self,
        rng: random.Random,
        world_center: float,
        world_size: float,
        safe_zone_radius: float,
        num_sub_centers: int = 3,
        num_noise_peaks: int = 5,
    ) -> None:
        self._peaks: list[_GaussianPeak] = []
        self._world_center = world_center
        self._world_size   = world_size
        margin = 2000.0   # 55 m — keep peaks away from generation boundary

        # ----------------------------------------------------------------
        # 1. CBD — large peak, placed outside the safe zone
        #    150 – 400 m from origin  (5 400 – 14 400 px)
        # ----------------------------------------------------------------
        cbd_min_dist = safe_zone_radius + 5400
        cbd_max_dist = world_size / 2 - margin - 2000
        cbd_dist  = rng.uniform(cbd_min_dist, max(cbd_min_dist + 1, cbd_max_dist))
        cbd_angle = rng.uniform(0, 2 * math.pi)
        cbd_x = world_center + math.cos(cbd_angle) * cbd_dist
        cbd_y = world_center + math.sin(cbd_angle) * cbd_dist
        # Clamp within [center - half + margin, center + half - margin]
        half  = world_size / 2
        x_min = world_center - half + margin
        x_max = world_center + half - margin
        cbd_x = max(x_min, min(x_max, cbd_x))
        cbd_y = max(x_min, min(x_max, cbd_y))

        self.cbd_pos: tuple[float, float] = (cbd_x, cbd_y)
        self._peaks.append(_GaussianPeak(
            cx=cbd_x, cy=cbd_y,
            sigma=15360.0,   # 427 m — broader influence, reduces empty halves when CBD is off-centre
            weight=1.0,
        ))

        # ----------------------------------------------------------------
        # 2. Sub-centers — medium peaks around CBD
        #    150 – 280 m from CBD  (5 400 – 10 080 px)
        # ----------------------------------------------------------------
        self.sub_center_positions: list[tuple[float, float]] = []
        sub_min = 5400.0    # 150 m
        sub_max = 10080.0   # 280 m
        angle_step = (2 * math.pi) / num_sub_centers
        for i in range(num_sub_centers):
            angle = i * angle_step + rng.uniform(-0.35, 0.35)
            dist  = rng.uniform(sub_min, sub_max)
            sx = cbd_x + math.cos(angle) * dist
            sy = cbd_y + math.sin(angle) * dist
            sx = max(x_min, min(x_max, sx))
            sy = max(x_min, min(x_max, sy))
            # Skip if inside safe zone (40 m buffer)
            if math.hypot(sx - world_center, sy - world_center) < safe_zone_radius + 1440:
                continue
            self.sub_center_positions.append((sx, sy))
            self._peaks.append(_GaussianPeak(
                cx=sx, cy=sy,
                sigma=rng.uniform(4320.0, 7200.0),   # 120 – 200 m
                weight=rng.uniform(0.45, 0.65),
            ))

        # ----------------------------------------------------------------
        # 3. Small random noise peaks — break rotational symmetry
        #    sigma 40 – 100 m  (1 440 – 3 600 px)
        # ----------------------------------------------------------------
        for _ in range(num_noise_peaks):
            angle = rng.uniform(0, 2 * math.pi)
            dist  = rng.uniform(2000, world_size / 2 - margin)
            nx = world_center + math.cos(angle) * dist
            ny = world_center + math.sin(angle) * dist
            nx = max(x_min, min(x_max, nx))
            ny = max(x_min, min(x_max, ny))
            self._peaks.append(_GaussianPeak(
                cx=nx, cy=ny,
                sigma=rng.uniform(1440.0, 3600.0),   # 40 – 100 m
                weight=rng.uniform(0.05, 0.20),
            ))


        # Pre-compute a small uniform noise grid (128×128) seeded by rng
        # to add lightweight spatial randomness without scipy/numpy.
        self._noise_grid_size = 64
        self._noise_grid = [
            [rng.uniform(-0.05, 0.05)
             for _ in range(self._noise_grid_size)]
            for _ in range(self._noise_grid_size)
        ]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def sample(self, x: float, y: float) -> float:
        """Return density in [0, 1] at world position (x, y)."""
        val = 0.0
        for peak in self._peaks:
            dx = x - peak.cx
            dy = y - peak.cy
            val += peak.weight * math.exp(-(dx * dx + dy * dy) /
                                          (2.0 * peak.sigma * peak.sigma))

        # Add bilinear-sampled noise from the small grid
        # Use coordinates relative to world_center so negative-side positions
        # map correctly into the grid (absolute coords caused clamp artifacts).
        gx = ((x - self._world_center) / self._world_size + 0.5) * (self._noise_grid_size - 1)
        gy = ((y - self._world_center) / self._world_size + 0.5) * (self._noise_grid_size - 1)
        gxi, gyi = int(gx), int(gy)
        gxi = max(0, min(self._noise_grid_size - 2, gxi))
        gyi = max(0, min(self._noise_grid_size - 2, gyi))
        fx, fy = gx - gxi, gy - gyi
        noise = (self._noise_grid[gyi    ][gxi    ] * (1 - fx) * (1 - fy) +
                 self._noise_grid[gyi    ][gxi + 1] *      fx  * (1 - fy) +
                 self._noise_grid[gyi + 1][gxi    ] * (1 - fx) *      fy  +
                 self._noise_grid[gyi + 1][gxi + 1] *      fx  *      fy)
        val += noise

        return max(0.0, min(1.0, val))

    def gradient(self, x: float, y: float, step: float = 40.0) -> tuple[float, float]:
        """
        Return the density gradient (gx, gy) at (x, y) using finite differences.
        Points in the direction of steepest ascent.
        """
        gx = (self.sample(x + step, y) - self.sample(x - step, y)) / (2 * step)
        gy = (self.sample(x, y + step) - self.sample(x, y - step)) / (2 * step)
        return gx, gy
