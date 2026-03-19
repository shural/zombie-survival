"""
ray_caster.py — NumPy-vectorised 2-D visibility polygon computation.

All (ray × segment) intersections are computed in one batched matrix
operation instead of a Python loop, giving ~20-40× speedup over the
pure-Python version.

Public API is identical to the original — only internals changed.
"""

import math
import numpy as np
from typing import List, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_EPS = 1e-10        # denominator threshold for parallel-ray guard
_EPS_ANGLE = 0.00015  # ±ε for endpoint-aligned rays (radians)


# ---------------------------------------------------------------------------
# NumPy batch intersection
# ---------------------------------------------------------------------------

def _cast_rays_numpy(
    ox: float, oy: float,
    angles: np.ndarray,          # shape (R,)
    ax: np.ndarray,              # shape (S,)  segment start x
    ay: np.ndarray,              # shape (S,)  segment start y
    bx: np.ndarray,              # shape (S,)  segment end   x
    by: np.ndarray,              # shape (S,)  segment end   y
    max_dist: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Vectorised ray-segment intersection for R rays × S segments.

    For each ray i (origin O, direction D_i) and segment j (A_j → B_j):

        let diff = A_j - O
        let ba   = B_j - A_j

        denom[i,j] = cross(D_i, ba_j)   = D_i.x * ba_j.y - D_i.y * ba_j.x
        t_num[j]   = cross(diff_j, ba_j) = diff_j.x * ba_j.y - diff_j.y * ba_j.x  ← depends only on j
        u_num[i,j] = cross(diff_j, D_i)  = diff_j.x * D_i.y - diff_j.y * D_i.x

        t = t_num / denom   (ray parameter, must be >= 0)
        u = u_num / denom   (segment parameter, must be in [0,1])

    Returns
    -------
    hit_x, hit_y : np.ndarray of shape (R,)
        World-coord hit point for each ray (or point at max_dist if no hit).
    """
    R = len(angles)
    S = len(ax) if len(ax) > 0 else 0

    # Ray direction vectors  (R,)
    dx = np.cos(angles)   # (R,)
    dy = np.sin(angles)   # (R,)

    if S == 0:
        # No segments: every ray goes the full distance
        return ox + dx * max_dist, oy + dy * max_dist

    # Segment vectors  (S,)
    ba_x = bx - ax        # (S,)
    ba_y = by - ay        # (S,)

    # diff = A - O  (S,)
    diff_x = ax - ox      # (S,)
    diff_y = ay - oy      # (S,)

    # denom[i,j] = dx[i]*ba_y[j] - dy[i]*ba_x[j]   → (R, S)
    # Using broadcasting: dx[:,None] * ba_y[None,:]
    denom  = dx[:, None] * ba_y[None, :] - dy[:, None] * ba_x[None, :]   # (R, S)

    # t_num depends only on j → (S,), broadcast to (R, S) automatically
    t_num  = diff_x * ba_y - diff_y * ba_x    # (S,)

    # u_num[i,j] = diff_x[j]*dy[i] - diff_y[j]*dx[i]  → (R, S)
    u_num  = diff_x[None, :] * dy[:, None] - diff_y[None, :] * dx[:, None]   # (R, S)

    # Compute t and u, guard against division by zero
    valid_denom = np.abs(denom) > _EPS
    t = np.where(valid_denom, t_num / np.where(valid_denom, denom, 1.0), np.inf)
    u = np.where(valid_denom, u_num / np.where(valid_denom, denom, 1.0), -1.0)

    # Mask invalid intersections
    valid = valid_denom & (t >= -_EPS) & (u >= -_EPS) & (u <= 1.0 + _EPS)
    t = np.where(valid, np.maximum(t, 0.0), np.inf)

    # Per ray: pick the closest hit; fall back to max_dist
    best_t = np.min(t, axis=1)                        # (R,)
    best_t = np.minimum(best_t, max_dist)

    hit_x = ox + dx * best_t
    hit_y = oy + dy * best_t
    return hit_x, hit_y


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_visibility_polygon(
    origin: Tuple[float, float],
    angle: float,
    half_angle: float,
    segments: List[Tuple[float, float, float, float]],
    max_dist: float,
    num_rays: int = 120,
) -> List[Tuple[float, float]]:
    """
    Compute the visibility polygon for a cone light source.

    Parameters
    ----------
    origin      : (x, y) world-space origin.
    angle       : Central direction of the cone in radians.
    half_angle  : Half-width of the cone in radians (e.g. π/6 for 30°).
    segments    : Occluder line segments as [(x1,y1,x2,y2), ...].
    max_dist    : Maximum ray reach in pixels.
    num_rays    : Number of uniformly-spaced base rays inside the cone.

    Returns
    -------
    List of world-coord (x, y) points forming the lit polygon,
    sorted by angle around `origin`.  The first point is `origin` itself.
    """
    ox, oy = origin
    lo = angle - half_angle
    hi = angle + half_angle

    # -----------------------------------------------------------------------
    # 1. Build angle list: uniform spread + cone caps + endpoint-aligned rays
    # -----------------------------------------------------------------------
    angle_set: List[float] = []

    # Uniform base rays (linspace includes both endpoints)
    angle_set.extend(np.linspace(lo, hi, num_rays + 1).tolist())

    # Endpoint-aligned rays: ±ε around each segment endpoint within the cone
    if segments:
        for x1, y1, x2, y2 in segments:
            for ex, ey in ((x1, y1), (x2, y2)):
                ea = math.atan2(ey - oy, ex - ox)
                for offset in (-_EPS_ANGLE, 0.0, _EPS_ANGLE):
                    a = ea + offset
                    # Normalise into cone window
                    while a < lo - _EPS_ANGLE:
                        a += 2 * math.pi
                    while a > hi + _EPS_ANGLE:
                        a -= 2 * math.pi
                    if lo - _EPS_ANGLE <= a <= hi + _EPS_ANGLE:
                        angle_set.append(a)

    # Clamp all angles to [lo, hi] and sort
    angles_arr = np.clip(np.array(angle_set, dtype=np.float64), lo, hi)
    angles_arr = np.sort(angles_arr)

    # Remove near-duplicates (< 1e-9 rad apart) to avoid redundant rays
    if len(angles_arr) > 1:
        keep = np.concatenate(([True], np.diff(angles_arr) > 1e-9))
        angles_arr = angles_arr[keep]

    # -----------------------------------------------------------------------
    # 2. Cast all rays in one NumPy batch
    # -----------------------------------------------------------------------
    if len(segments) > 0:
        seg_arr = np.array(segments, dtype=np.float64)   # (S, 4)
        ax_a, ay_a, bx_a, by_a = seg_arr[:, 0], seg_arr[:, 1], seg_arr[:, 2], seg_arr[:, 3]
    else:
        ax_a = ay_a = bx_a = by_a = np.empty(0, dtype=np.float64)

    hit_x, hit_y = _cast_rays_numpy(ox, oy, angles_arr, ax_a, ay_a, bx_a, by_a, max_dist)

    # -----------------------------------------------------------------------
    # 3. Build polygon: origin first, then hit points in angle order
    # -----------------------------------------------------------------------
    poly = [(ox, oy)] + list(zip(hit_x.tolist(), hit_y.tolist()))
    return poly
