"""
World — infinite procedural environment with real-time chunk streaming.

The world is divided into 40m × 40m (1440px) chunks addressed by integer
coordinates (cx, cy).  Chunks are generated on demand as the player moves
and unloaded once they are far enough away.

City data (streets + buildings) is pre-generated once at startup and binned
into chunk buckets by world position.  When a chunk loads, its city streets
and buildings are injected without re-computation.  When a chunk unloads,
that data is released from memory — only the neighbourhood stays live.

Generation pipeline (per chunk):
  City bucket          →  City Streets + Buildings  (if any)
  BuildingGenerator    →  Wild Building obstacles   (outside city)
  CoverGenerator       →  Rock obstacles
  (inline)             →  PickupItem loot drops

Key API:
  world.start(seed, px, py)    — initial load around spawn point
  world.update(px, py)         — call every frame; returns True if chunks changed
  world.draw_streets(ctx)      — Layer 1.1
  world.draw_floors(ctx)       — Layer 1.5
  world.draw_obstacles(ctx)    — Layer 2.5
"""

import math
import random
import pygame
from frontend.entities.obstacle import Building, Rock
from frontend.entities.pickup_item import PickupItem
from frontend.world.chunk import Chunk
from frontend.world.building_generator import BuildingGenerator
from frontend.world.cover_generator import CoverGenerator
from frontend.world.city_generator import CityGenerator
from frontend.render.world_renderer import WorldRenderer
from frontend.render.render_context import RenderContext
from shared.item import Item, ItemType
from shared.constants import (
    WORLD_CHUNK_SIZE,
    LOAD_RADIUS,
    UNLOAD_RADIUS,
    PLAYER_RADIUS,
)


class World:
    """
    Manages all static obstacles in the game world using infinite chunk streaming.

    loaded_chunks: dict[(cx, cy) -> Chunk] — only chunks near the player are held.

    City data is stored in _city_buckets: dict[(cx, cy) -> {streets, obstacles}]
    This lightweight index is built once at startup; actual Street/Building objects
    are only live while their chunk is loaded.
    """

    def __init__(self):
        self.loaded_chunks:  dict[tuple[int, int], Chunk] = {}
        self.streets:        list = []   # flattened street list for renderer
        self._seed:          int  = 42
        self._last_chunk:    tuple[int, int] | None = None

        # City positions (CBD first, then sub-centers) — for AI / HUD
        self.city_positions: list[tuple[float, float]] = []

        # City chunk buckets — built once in start(), never mutated afterwards.
        # Keys are (cx, cy); values are dicts with 'streets' and 'obstacles' lists.
        self._city_buckets: dict[tuple[int, int], dict] = {}

        # Bounding set of all chunk keys that contain any city data (fast lookup)
        self._city_chunk_keys: set[tuple[int, int]] = set()

        self._renderer = WorldRenderer()

    # ------------------------------------------------------------------
    # Public init / streaming API
    # ------------------------------------------------------------------

    def start(self, seed: int = 42, px: float = 0.0, py: float = 0.0) -> None:
        """Initial chunk load around the player spawn position."""
        self._seed = seed
        self.loaded_chunks.clear()
        self.streets.clear()
        self._last_chunk = None
        self._city_buckets.clear()
        self._city_chunk_keys.clear()

        # ── Generate city ─────────────────────────────────────────────────────
        city_rng = random.Random(seed ^ 0xC177)
        _safe_radius  = 300.0
        _world_center = 0.0
        city_streets, city_buildings = CityGenerator().generate(
            city_rng, _world_center, _safe_radius
        )

        # ── Extract CBD / sub-center positions ───────────────────────────────
        from frontend.world.population_density import PopulationDensityMap
        from frontend.world.city_generator import WORLD_SIZE
        dm_rng = random.Random(seed ^ 0xC177)
        dm = PopulationDensityMap(dm_rng, _world_center, WORLD_SIZE, _safe_radius)
        self.city_positions = [dm.cbd_pos] + list(dm.sub_center_positions)

        # ── Bin city streets into chunk buckets ───────────────────────────────
        # A street segment is added to every chunk that either endpoint falls in,
        # to avoid visual gaps when segments cross chunk boundaries.
        for seg in city_streets:
            keys = {
                (int(seg.x1 // WORLD_CHUNK_SIZE), int(seg.y1 // WORLD_CHUNK_SIZE)),
                (int(seg.x2 // WORLD_CHUNK_SIZE), int(seg.y2 // WORLD_CHUNK_SIZE)),
            }
            for key in keys:
                bucket = self._city_buckets.setdefault(key, {'streets': [], 'obstacles': []})
                bucket['streets'].append(seg)
                self._city_chunk_keys.add(key)

        # ── Bin city buildings into chunk buckets ─────────────────────────────
        # Each building goes into exactly one chunk (by its bounding-box centre).
        for bld in city_buildings:
            br   = bld.get_bounding_rect()
            bcx  = br.centerx
            bcy  = br.centery
            key  = (int(bcx // WORLD_CHUNK_SIZE), int(bcy // WORLD_CHUNK_SIZE))
            bucket = self._city_buckets.setdefault(key, {'streets': [], 'obstacles': []})
            bucket['obstacles'].append(bld)
            self._city_chunk_keys.add(key)

        # ── Flood-fill city boundary: mark every chunk inside CITY_RADIUS ────
        # Chunks that have no road/building data but fall within the city
        # perimeter would otherwise trigger wild building generation.
        from frontend.world.city_generator import CITY_RADIUS
        cbd_x, cbd_y = self.city_positions[0]
        radius_chunks = math.ceil(CITY_RADIUS / WORLD_CHUNK_SIZE) + 1
        cbd_cx = int(cbd_x // WORLD_CHUNK_SIZE)
        cbd_cy = int(cbd_y // WORLD_CHUNK_SIZE)
        city_r2 = CITY_RADIUS * CITY_RADIUS
        for dcx in range(-radius_chunks, radius_chunks + 1):
            for dcy in range(-radius_chunks, radius_chunks + 1):
                # Use chunk-centre distance to test against city circle
                cx_key = cbd_cx + dcx
                cy_key = cbd_cy + dcy
                centre_x = cx_key * WORLD_CHUNK_SIZE + WORLD_CHUNK_SIZE / 2
                centre_y = cy_key * WORLD_CHUNK_SIZE + WORLD_CHUNK_SIZE / 2
                dx = centre_x - cbd_x
                dy = centre_y - cbd_y
                if dx * dx + dy * dy <= city_r2:
                    key = (cx_key, cy_key)
                    self._city_buckets.setdefault(key, {'streets': [], 'obstacles': []})
                    self._city_chunk_keys.add(key)

        self.update(px, py)

    def update(self, px: float, py: float) -> bool:
        """
        Load / unload chunks based on the player's current position.
        Returns True if the chunk set changed (useful for NavGrid rebuilds).
        """
        pcx = int(px // WORLD_CHUNK_SIZE)
        pcy = int(py // WORLD_CHUNK_SIZE)

        if self._last_chunk == (pcx, pcy):
            return False

        self._last_chunk = (pcx, pcy)

        # --- Load new chunks within LOAD_RADIUS ---
        for dcx in range(-LOAD_RADIUS, LOAD_RADIUS + 1):
            for dcy in range(-LOAD_RADIUS, LOAD_RADIUS + 1):
                key = (pcx + dcx, pcy + dcy)
                if key not in self.loaded_chunks:
                    chunk = self._generate_chunk(*key)
                    self.loaded_chunks[key] = chunk

        # --- Unload chunks outside LOAD_RADIUS ---
        to_remove = [
            key for key in list(self.loaded_chunks)
            if abs(key[0] - pcx) > LOAD_RADIUS or
               abs(key[1] - pcy) > LOAD_RADIUS
        ]
        for key in to_remove:
            self.loaded_chunks.pop(key)

        # Rebuild flat streets list from all loaded chunks
        self.streets = [
            s for chunk in self.loaded_chunks.values()
            for s in chunk.streets
        ]

        return True

    # ------------------------------------------------------------------
    # Chunk generation
    # ------------------------------------------------------------------

    def _generate_chunk(self, cx: int, cy: int) -> Chunk:
        """
        Deterministically generate one chunk.
        City streets/buildings come from the pre-built bucket; wild content
        is generated only outside the city footprint.
        """
        chunk_seed = self._seed ^ (hash((cx, cy)) & 0xFFFF_FFFF)
        rng  = random.Random(chunk_seed)

        chunk_x = cx * WORLD_CHUNK_SIZE
        chunk_y = cy * WORLD_CHUNK_SIZE

        chunk = Chunk(cx=cx, cy=cy)

        # ── Inject city data from bucket (if this chunk is in the city) ───────
        key = (cx, cy)
        if key in self._city_buckets:
            bucket = self._city_buckets[key]
            chunk.streets   = list(bucket['streets'])
            chunk.obstacles = list(bucket['obstacles'])
            # City chunks skip wild content — no further generation needed.
            return chunk

        # ── Wild chunk generation ──────────────────────────────────────────────
        bgen      = BuildingGenerator()
        cover_gen = CoverGenerator()

        building = bgen.generate_chunk(rng, chunk_x, chunk_y)
        if building is not None:
            chunk.obstacles.append(building)

        rock = cover_gen.generate_chunk(rng, chunk_x, chunk_y)
        if rock is not None:
            chunk.obstacles.append(rock)

        # --- Loot pickup ---
        _LOOT_POOL = [
            (ItemType.AMMO,   4),
            (ItemType.FOOD,   3),
            (ItemType.MEDKIT, 2),
            (ItemType.KEY,    1),
        ]
        _LOOT_TYPES  = [t for t, w in _LOOT_POOL for _ in range(w)]
        _LOOT_CHANCE = 0.3

        if rng.random() < _LOOT_CHANCE:
            margin = 60
            lx = rng.uniform(chunk_x + margin, chunk_x + WORLD_CHUNK_SIZE - margin)
            ly = rng.uniform(chunk_y + margin, chunk_y + WORLD_CHUNK_SIZE - margin)
            itype = rng.choice(_LOOT_TYPES)
            qty   = rng.randint(1, 3) if itype in (ItemType.AMMO, ItemType.FOOD) else 1
            chunk.loot.append(PickupItem(lx, ly, Item(itype, qty)))

        return chunk

    # ------------------------------------------------------------------
    # Backward-compatible properties / helpers
    # ------------------------------------------------------------------

    @property
    def obstacles(self) -> list:
        """Flat list of all obstacles across loaded chunks."""
        return [obs for chunk in self.loaded_chunks.values()
                for obs in chunk.obstacles]

    @property
    def loot_pickups(self) -> list:
        """Flat list of all loot pickups across loaded chunks."""
        result = []
        for chunk in self.loaded_chunks.values():
            result.extend(chunk.loot)
        return result

    @loot_pickups.setter
    def loot_pickups(self, value: list) -> None:
        """Allow main.py to do: world.loot_pickups = [p for p if not collected]"""
        by_chunk: dict[tuple, list] = {}
        for chunk in self.loaded_chunks.values():
            by_chunk[(chunk.cx, chunk.cy)] = []
        for item in value:
            cx = int(item.x // WORLD_CHUNK_SIZE)
            cy = int(item.y // WORLD_CHUNK_SIZE)
            if (cx, cy) in by_chunk:
                by_chunk[(cx, cy)].append(item)
        for key, chunk in self.loaded_chunks.items():
            chunk.loot = by_chunk.get(key, [])

    # ------------------------------------------------------------------
    # Spatial queries
    # ------------------------------------------------------------------

    def get_excluded_rects(self, margin: float = 20) -> list:
        """Return bounding rects for puddle spawn exclusion."""
        rects = []
        for obs in self.obstacles:
            br = obs.get_bounding_rect()
            rects.append(pygame.Rect(
                br.x - margin, br.y - margin,
                br.width + margin * 2, br.height + margin * 2,
            ))
        return rects

    def get_light_segments(self, x: float, y: float, radius: float) -> list[tuple]:
        """Return wall segments within *radius* for ray-cast lighting."""
        query_rect = pygame.Rect(x - radius, y - radius, radius * 2, radius * 2)
        segs = []
        for obs in self.obstacles:
            if query_rect.colliderect(obs.get_bounding_rect()):
                if hasattr(obs, 'get_edge_segments'):
                    segs.extend(obs.get_edge_segments())
        return segs

    def get_nearby_colliders(self, x: float, y: float, query_radius: float = 300):
        """Return collider primitives for obstacles near (x, y)."""
        query_rect = pygame.Rect(
            x - query_radius, y - query_radius,
            query_radius * 2, query_radius * 2,
        )
        result = []
        for obs in self.obstacles:
            if query_rect.colliderect(obs.get_bounding_rect()):
                result.extend(obs.get_colliders())
        return result

    # ------------------------------------------------------------------
    # Draw methods
    # ------------------------------------------------------------------

    def draw_streets(self, ctx: RenderContext) -> None:
        """Draw street ground segments (Layer 1.1)."""
        self._renderer.draw_streets(self.streets, ctx)

    def draw_floors(self, ctx: RenderContext) -> None:
        """Draw floor layers of all visible obstacles (Layer 1.5)."""
        self._renderer.draw_floors(self.obstacles, ctx)

    def draw_obstacles(self, ctx: RenderContext) -> None:
        """Draw obstacle bodies of all visible obstacles (Layer 2.5)."""
        self._renderer.draw_obstacles(self.obstacles, ctx)
