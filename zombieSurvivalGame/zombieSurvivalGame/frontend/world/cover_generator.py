"""
CoverGenerator — owns all rock / natural cover placement decisions.

Responsibilities:
  - Rolling spawn chance
  - Selecting rock size
  - Safe-zone exclusion
  - Constructing and returning a Rock instance

This module is the future home of:
  - Rock cluster generation (feature #7)
  - Fence / ruin segment generation (feature #8)

world.py calls generate_chunk() once per chunk and appends the result
(if not None) to its obstacles list.
"""

from __future__ import annotations

import random

from frontend.entities.obstacle import Rock
from shared.constants import (
    WORLD_CHUNK_SIZE,
    ROCK_SPAWN_CHANCE,
    ROCK_MIN_SIZE,
    ROCK_MAX_SIZE,
)


class CoverGenerator:
    """
    Stateless generator for natural cover obstacles (rocks, future: clusters).

    Unlike BuildingGenerator, rocks do not need inter-object gap enforcement,
    so no placement history is kept.
    """

    def generate_chunk(
        self,
        rng: random.Random,
        chunk_x: float,
        chunk_y: float,
    ) -> Rock | None:
        """
        Attempt to place one rock inside the given chunk.

        Returns a Rock instance, or None if the roll fails or the rock doesn't fit.
        """
        if rng.random() >= ROCK_SPAWN_CHANCE:
            return None

        rw = rng.randint(ROCK_MIN_SIZE, ROCK_MAX_SIZE)
        rh = rng.randint(ROCK_MIN_SIZE, ROCK_MAX_SIZE)

        max_rx = chunk_x + WORLD_CHUNK_SIZE - rw
        max_ry = chunk_y + WORLD_CHUNK_SIZE - rh
        if max_rx <= chunk_x or max_ry <= chunk_y:
            return None

        rx = rng.randint(int(chunk_x), int(max_rx))
        ry = rng.randint(int(chunk_y), int(max_ry))

        return Rock(rx, ry, rw, rh)
