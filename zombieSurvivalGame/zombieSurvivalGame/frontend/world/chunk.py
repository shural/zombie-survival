"""
chunk.py — Chunk data model for the infinite streaming world.

A Chunk holds all game objects that belong to a 40m × 40m (1440px)
world tile.  It is generated on demand when the player approaches and
unloaded when the player moves far enough away.

Chunk coordinates (cx, cy) are integers; world origin of chunk (cx, cy)
is at pixel (cx * WORLD_CHUNK_SIZE, cy * WORLD_CHUNK_SIZE).
"""

from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Chunk:
    """All objects owned by one 40 × 40 m world tile."""
    cx: int
    cy: int
    obstacles:  list = field(default_factory=list)  # Building, Rock, Tree …
    streets:    list = field(default_factory=list)  # Street (visual only)
    loot:       list = field(default_factory=list)  # PickupItem

    # World-space pixel origin of this chunk
    @property
    def origin_x(self) -> float:
        from shared.constants import WORLD_CHUNK_SIZE
        return self.cx * WORLD_CHUNK_SIZE

    @property
    def origin_y(self) -> float:
        from shared.constants import WORLD_CHUNK_SIZE
        return self.cy * WORLD_CHUNK_SIZE
