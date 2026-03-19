"""
ZombieSpawner — manages zombie creation and A* path updates.

Spawn behaviour:
  - Spawns zombies around the player at a configurable radius.
  - Respects a cooldown between spawns and a max cap.
  - Stagger-recomputes A* paths so not all zombies repath on the same frame.
"""

import math
import random
from frontend.entities.zombie import Zombie
from frontend.pathfinding.pathfinder import NavGrid, find_path


# How often each zombie recomputes its path (seconds between repaths).
# Stagger prevents all zombies calling A* in the same frame.
REPATH_INTERVAL = 1.5


class ZombieSpawner:
    def __init__(
        self,
        spawn_interval: float = 3.0,   # seconds between spawns
        max_zombies: int = 20,          # hard cap
        spawn_radius_min: float = 400,  # minimum distance from player to spawn
        spawn_radius_max: float = 700,  # maximum distance from player to spawn
    ):
        self.spawn_interval = spawn_interval
        self.max_zombies = max_zombies
        self.spawn_radius_min = spawn_radius_min
        self.spawn_radius_max = spawn_radius_max

        self._spawn_timer = 0.0
        self.zombies: list[Zombie] = []
        self._nav: NavGrid | None = None
        # Per-zombie path timers (staggered)
        self._repath_timers: list[float] = []

    # ------------------------------------------------------------------ #
    #  Public interface                                                    #
    # ------------------------------------------------------------------ #

    def set_nav_grid(self, nav: NavGrid):
        """Provide the pre-built NavGrid so the spawner can do A* pathfinding."""
        self._nav = nav

    def update(self, dt: float, player_x: float, player_y: float):
        """Call once per frame with the current player world position."""
        # --- Spawn new zombies ---
        self._spawn_timer += dt
        if self._spawn_timer >= self.spawn_interval:
            self._spawn_timer = 0.0
            self._maybe_spawn(player_x, player_y)

        # --- Update zombie movement & combat timers ---
        for i, zombie in enumerate(self.zombies):
            # Tick hit-flash and death animation timers
            zombie.update(dt)

            if zombie.dead:
                continue   # dead zombies don't path or move

            # Decrement this zombie's repath timer
            self._repath_timers[i] -= dt
            if self._repath_timers[i] <= 0:
                self._repath_timers[i] = REPATH_INTERVAL
                # Compute a fresh A* path to the player
                if self._nav is not None:
                    new_path = find_path(
                        self._nav,
                        zombie.x, zombie.y,
                        player_x, player_y,
                    )
                    if new_path:
                        zombie.path = new_path
                    else:
                        # A* gave up — fall back to direct line
                        zombie.path = [(player_x, player_y)]

            # Advance zombie along its current path
            zombie.follow_path(dt)

        # --- Remove zombies whose death animation has finished ---
        alive_pairs = [
            (z, t) for z, t in zip(self.zombies, self._repath_timers)
            if not z.should_remove
        ]
        if len(alive_pairs) < len(self.zombies):
            self.zombies        = [p[0] for p in alive_pairs]
            self._repath_timers = [p[1] for p in alive_pairs]



    def draw(self, surface, camera):
        """Draw all living zombies."""
        for zombie in self.zombies:
            zombie.draw(surface, camera)

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    def _maybe_spawn(self, px: float, py: float):
        if len(self.zombies) >= self.max_zombies:
            return

        # Pick a random angle and distance around the player
        angle = random.uniform(0, math.pi * 2)
        dist  = random.uniform(self.spawn_radius_min, self.spawn_radius_max)

        spawn_x = px + math.cos(angle) * dist
        spawn_y = py + math.sin(angle) * dist

        # Zombie faces toward the player at birth
        zombie = Zombie(spawn_x, spawn_y)
        zombie.angle = math.atan2(py - spawn_y, px - spawn_x)

        self.zombies.append(zombie)

        # Stagger initial repath timer so zombies don't all repath at once
        stagger = random.uniform(0, REPATH_INTERVAL)
        self._repath_timers.append(stagger)
