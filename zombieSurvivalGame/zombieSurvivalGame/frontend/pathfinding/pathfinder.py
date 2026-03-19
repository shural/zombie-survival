"""
NavGrid + A* Pathfinder — sliding-window edition.

The grid covers a square window centred on the player, exactly
(2*NAV_RADIUS + 1) chunks wide/tall.  When the player crosses a chunk
boundary World.update() returns True and the caller should call
NavGrid.rebuild(world, px, py) to re-centrate the window.

Window size  = (2*10+1) = 21 chunks = 21 * 1440 = 30 240 px
Cell size    = 40 px
Cells/side   = 30 240 / 40 = 756
Total cells  = 756² ≈ 571 k  (fast enough to rebuild in < 10 ms)
"""

import heapq
import math
import pygame
from shared.constants import WORLD_CHUNK_SIZE, LOAD_RADIUS, PLAYER_RADIUS


# ---------------------------------------------------------------------------
# Tuneable constants
# ---------------------------------------------------------------------------

CELL_SIZE    = 40    # world pixels per nav-grid cell
GRID_MARGIN  = PLAYER_RADIUS + 4   # extra clearance around obstacles

# The window spans the full load diameter so zombies can always path-find.
_DIAM        = 2 * LOAD_RADIUS + 1              # number of chunks per side
_SIDE_PX     = _DIAM * WORLD_CHUNK_SIZE         # pixel width of window
GRID_COLS    = _SIDE_PX // CELL_SIZE            # cells per row
GRID_ROWS    = _SIDE_PX // CELL_SIZE            # cells per column


# ---------------------------------------------------------------------------
# NavGrid — sliding-window obstacle rasterisation
# ---------------------------------------------------------------------------

class NavGrid:
    """
    Rasterises static world obstacles into a 2-D boolean walkability grid.

    The grid is a fixed-size window that re-centres on the player each time
    rebuild() is called.  World coordinates are converted to grid coordinates
    by subtracting the window's world-space origin.
    """

    def __init__(self):
        self._walkable: list[bool] = [True] * (GRID_ROWS * GRID_COLS)
        # World-space pixel origin of the top-left corner of the window
        self._origin_x: float = 0.0
        self._origin_y: float = 0.0

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def rebuild(self, world, px: float, py: float) -> None:
        """
        Re-centre the window on (px, py) and rasterise all loaded obstacles.
        Call whenever world.update() returns True.
        """
        from frontend.collision.collider import RectCollider, CircleCollider, SegmentCollider

        # Snap origin to the top-left corner of the window (in chunk units)
        pcx = int(px // WORLD_CHUNK_SIZE)
        pcy = int(py // WORLD_CHUNK_SIZE)
        origin_cx = pcx - LOAD_RADIUS
        origin_cy = pcy - LOAD_RADIUS
        self._origin_x = origin_cx * WORLD_CHUNK_SIZE
        self._origin_y = origin_cy * WORLD_CHUNK_SIZE

        # Reset all cells to walkable
        self._walkable = [True] * (GRID_ROWS * GRID_COLS)

        for obs in world.obstacles:
            for collider in obs.get_colliders():
                if isinstance(collider, SegmentCollider):
                    self._block_segment(
                        collider.x1, collider.y1, collider.x2, collider.y2,
                        collider.thickness / 2 + GRID_MARGIN,
                    )
                elif isinstance(collider, RectCollider):
                    expanded = pygame.Rect(
                        collider.rect.x - GRID_MARGIN,
                        collider.rect.y - GRID_MARGIN,
                        collider.rect.width  + GRID_MARGIN * 2,
                        collider.rect.height + GRID_MARGIN * 2,
                    )
                    self._block_rect(expanded)
                elif isinstance(collider, CircleCollider):
                    self._block_circle(collider.x, collider.y,
                                       collider.radius + GRID_MARGIN)

    # Keep old name as alias for backward compat
    def build(self, obstacles) -> None:
        """Legacy alias — use rebuild(world, px, py) instead."""
        pass   # no-op; caller should migrate to rebuild()

    def is_walkable(self, col: int, row: int) -> bool:
        if col < 0 or row < 0 or col >= GRID_COLS or row >= GRID_ROWS:
            return False
        return self._walkable[row * GRID_COLS + col]

    # ------------------------------------------------------------------
    # Converters: world ↔ grid
    # ------------------------------------------------------------------

    def world_to_cell(self, wx: float, wy: float) -> tuple[int, int]:
        lx = wx - self._origin_x
        ly = wy - self._origin_y
        return int(lx // CELL_SIZE), int(ly // CELL_SIZE)

    def cell_to_world_center(self, col: int, row: int) -> tuple[float, float]:
        return (self._origin_x + col * CELL_SIZE + CELL_SIZE / 2,
                self._origin_y + row * CELL_SIZE + CELL_SIZE / 2)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _block_rect(self, rect: pygame.Rect) -> None:
        # Convert to local (window) pixel coords
        lx0 = rect.left   - self._origin_x
        ly0 = rect.top    - self._origin_y
        lx1 = rect.right  - self._origin_x
        ly1 = rect.bottom - self._origin_y
        c0 = max(0, int(lx0 // CELL_SIZE))
        c1 = min(GRID_COLS - 1, int(lx1 // CELL_SIZE))
        r0 = max(0, int(ly0 // CELL_SIZE))
        r1 = min(GRID_ROWS - 1, int(ly1 // CELL_SIZE))
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                self._walkable[r * GRID_COLS + c] = False

    def _block_segment(self, x1: float, y1: float, x2: float, y2: float,
                       reach: float) -> None:
        lx1, ly1 = x1 - self._origin_x, y1 - self._origin_y
        lx2, ly2 = x2 - self._origin_x, y2 - self._origin_y
        x_min = min(lx1, lx2) - reach
        x_max = max(lx1, lx2) + reach
        y_min = min(ly1, ly2) - reach
        y_max = max(ly1, ly2) + reach
        c0 = max(0, int(x_min // CELL_SIZE))
        c1 = min(GRID_COLS - 1, int(x_max // CELL_SIZE))
        r0 = max(0, int(y_min // CELL_SIZE))
        r1 = min(GRID_ROWS - 1, int(y_max // CELL_SIZE))
        dx = lx2 - lx1
        dy = ly2 - ly1
        len_sq = dx * dx + dy * dy
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                wx = c * CELL_SIZE + CELL_SIZE / 2
                wy = r * CELL_SIZE + CELL_SIZE / 2
                if len_sq > 0:
                    t = max(0.0, min(1.0,
                        ((wx - lx1) * dx + (wy - ly1) * dy) / len_sq))
                    cpx = lx1 + t * dx
                    cpy = ly1 + t * dy
                else:
                    cpx, cpy = lx1, ly1
                if (wx - cpx) ** 2 + (wy - cpy) ** 2 <= reach * reach:
                    self._walkable[r * GRID_COLS + c] = False

    def _block_circle(self, cx: float, cy: float, radius: float) -> None:
        lcx = cx - self._origin_x
        lcy = cy - self._origin_y
        c_center = lcx // CELL_SIZE
        r_center = lcy // CELL_SIZE
        cells_r = int(radius // CELL_SIZE) + 1
        for dr in range(-cells_r, cells_r + 1):
            for dc in range(-cells_r, cells_r + 1):
                c = int(c_center + dc)
                r = int(r_center + dr)
                if c < 0 or r < 0 or c >= GRID_COLS or r >= GRID_ROWS:
                    continue
                wx = c * CELL_SIZE + CELL_SIZE / 2
                wy = r * CELL_SIZE + CELL_SIZE / 2
                if (wx - lcx) ** 2 + (wy - lcy) ** 2 <= radius * radius:
                    self._walkable[r * GRID_COLS + c] = False


# ---------------------------------------------------------------------------
# A* Pathfinder (unchanged logic)
# ---------------------------------------------------------------------------

_NEIGHBOURS = [
    (-1,  0, 1.0), ( 1,  0, 1.0), ( 0, -1, 1.0), ( 0,  1, 1.0),
    (-1, -1, 1.414), ( 1, -1, 1.414), (-1,  1, 1.414), ( 1,  1, 1.414),
]


def _heuristic(ac: int, ar: int, bc: int, br: int) -> float:
    dc = abs(ac - bc)
    dr = abs(ar - br)
    return max(dc, dr) + (math.sqrt(2) - 1) * min(dc, dr)


def find_path(
    nav: NavGrid,
    start_wx: float, start_wy: float,
    goal_wx:  float, goal_wy:  float,
    max_cells: int = 8000,
) -> list[tuple[float, float]]:
    sc, sr = nav.world_to_cell(start_wx, start_wy)
    gc, gr = nav.world_to_cell(goal_wx,  goal_wy)

    sc = max(0, min(GRID_COLS - 1, sc))
    sr = max(0, min(GRID_ROWS - 1, sr))
    gc = max(0, min(GRID_COLS - 1, gc))
    gr = max(0, min(GRID_ROWS - 1, gr))

    if (sc, sr) == (gc, gr):
        return []

    open_heap: list[tuple[float, int, int]] = []
    heapq.heappush(open_heap, (0.0, sc, sr))
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {(sc, sr): None}
    g_score:   dict[tuple[int, int], float]                  = {(sc, sr): 0.0}
    expanded = 0

    while open_heap:
        _, cc, cr = heapq.heappop(open_heap)
        if (cc, cr) == (gc, gr):
            path = []
            node: tuple[int, int] | None = (gc, gr)
            while node is not None:
                path.append(nav.cell_to_world_center(node[0], node[1]))
                node = came_from[node]
            path.reverse()
            if path:
                path[-1] = (goal_wx, goal_wy)
            return path
        expanded += 1
        if expanded > max_cells:
            break
        for dc, dr, cost in _NEIGHBOURS:
            nc, nr = cc + dc, cr + dr
            if not nav.is_walkable(nc, nr):
                continue
            tentative_g = g_score[(cc, cr)] + cost
            if tentative_g < g_score.get((nc, nr), float('inf')):
                came_from[(nc, nr)] = (cc, cr)
                g_score[(nc, nr)]   = tentative_g
                f = tentative_g + _heuristic(nc, nr, gc, gr)
                heapq.heappush(open_heap, (f, nc, nr))

    return []
