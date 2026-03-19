"""
building_type.py — Building type registry.

Loads all building types from shared/config/buildings.json at import time.
Provides:
  BUILDING_TYPES  — dict[str, BuildingType]  (id → type)
  BUILDING_POOL   — list[BuildingType]        (weighted list for normal random placement)
  LANDMARK_POOL   — list[BuildingType]        (large landmark buildings for CBD placement)
"""

from __future__ import annotations
import json
import os
from dataclasses import dataclass
from typing import Optional

# ── Path to config ────────────────────────────────────────────────────────────
_CONFIG_DIR  = os.path.join(os.path.dirname(__file__), 'config', 'buildings')
_CONFIG_LEGACY = os.path.join(os.path.dirname(__file__), 'config', 'buildings.json')


# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class DoorSpec:
    """A gap in one wall of a building variant."""
    wall_idx: int    # index into the variant's wall list
    offset:   float  # 0–1 along the wall segment (0 = start, 1 = end)
    width:    float  # door gap width in pixels


@dataclass(frozen=True)
class WallDef:
    """
    A single wall segment with optional per-wall style overrides.

    color        : RGB tuple override, or None to use BuildingType.wall_color
    texture      : asset path (absolute or relative to project root), or None
    texture_mode : 'stretch' | 'crop' | None
    texture_uv   : crop UV data —
                   8 values  [x0,y0, x1,y1, x2,y2, x3,y3]  (new: 4 corners in image px)
                   5 values  [cx, cy, len_px, thick_px, ang] (legacy)
    thickness    : wall half-thickness override in px, or None (use building default)
    """
    x1: float
    y1: float
    x2: float
    y2: float
    color:        Optional[tuple] = None
    texture:      Optional[str]   = None
    texture_mode: Optional[str]   = None   # 'stretch' | 'crop'
    texture_uv:   Optional[tuple] = None   # stored as tuple so WallDef is hashable
    thickness:    Optional[float] = None

    # ------------------------------------------------------------------
    # Coordinate-transform helpers (all style fields are preserved)
    # ------------------------------------------------------------------

    def translated(self, dx: float, dy: float) -> 'WallDef':
        """Return a copy with (x1,y1,x2,y2) shifted by (dx, dy)."""
        return WallDef(
            x1=self.x1 + dx, y1=self.y1 + dy,
            x2=self.x2 + dx, y2=self.y2 + dy,
            color=self.color, texture=self.texture,
            texture_mode=self.texture_mode, texture_uv=self.texture_uv,
            thickness=self.thickness,
        )

    def rotated_around(self, ox: float, oy: float,
                       cos_a: float, sin_a: float) -> 'WallDef':
        """Return a copy with (x1,y1,x2,y2) rotated around (ox, oy)."""
        def _rot(x: float, y: float):
            dx, dy = x - ox, y - oy
            return ox + dx * cos_a - dy * sin_a, oy + dx * sin_a + dy * cos_a
        rx1, ry1 = _rot(self.x1, self.y1)
        rx2, ry2 = _rot(self.x2, self.y2)
        return WallDef(
            x1=rx1, y1=ry1, x2=rx2, y2=ry2,
            color=self.color, texture=self.texture,
            texture_mode=self.texture_mode, texture_uv=self.texture_uv,
            thickness=self.thickness,
        )

    def with_coords(self, x1: float, y1: float,
                    x2: float, y2: float) -> 'WallDef':
        """Return a copy with new coordinates but identical style fields."""
        return WallDef(
            x1=x1, y1=y1, x2=x2, y2=y2,
            color=self.color, texture=self.texture,
            texture_mode=self.texture_mode, texture_uv=self.texture_uv,
            thickness=self.thickness,
        )


@dataclass(frozen=True)
class BuildingVariant:
    """
    One concrete shape for a building type.

    All coordinates are **relative to the building's placement origin**
    (top-left of bounding_box).  The generator translates them to world
    coordinates when placing the building.

    floor_polygons holds one or more floor polygons, each as a tuple of (x,y).
    floor_vertices is a backward-compat property returning the first polygon.
    """
    walls:          tuple[WallDef, ...]
    doors:          tuple[DoorSpec, ...]
    floor_polygons: tuple  # tuple[tuple[tuple[float,float],...], ...]
    bounding_box:   tuple[float, float, float, float]   # (x, y, w, h) relative

    @property
    def floor_vertices(self) -> tuple:
        """First floor polygon — backward compat."""
        return self.floor_polygons[0] if self.floor_polygons else ()


@dataclass(frozen=True)
class BuildingType:
    """All static properties of one building type."""
    id:             str
    label:          str
    weight:         int
    landmark:       bool
    wall_thickness: float
    wall_color:     tuple
    floor_color:    tuple
    grid_color:     tuple
    wall_texture:   Optional[str]              # default texture for all walls (None = colour-only)
    floor_texture:  Optional[str]              # floor texture (reserved, not yet used)
    variants:       tuple


# ── Loader ────────────────────────────────────────────────────────────────────

def _load() -> tuple[dict, list, list]:
    # Load all per-building JSON files from buildings/ folder.
    # Falls back to the legacy buildings.json if the folder doesn't exist.
    if os.path.isdir(_CONFIG_DIR):
        raw = []
        for fname in sorted(os.listdir(_CONFIG_DIR)):
            if fname.endswith('.json'):
                with open(os.path.join(_CONFIG_DIR, fname), encoding='utf-8') as f:
                    raw.append(json.load(f))
    elif os.path.exists(_CONFIG_LEGACY):
        with open(_CONFIG_LEGACY, encoding='utf-8') as f:
            raw = json.load(f)
    else:
        raise FileNotFoundError(f'No buildings config found at {_CONFIG_DIR} or {_CONFIG_LEGACY}')

    types: dict = {}
    for entry in raw:
        variants = []
        for v in entry['variants']:
            walls = tuple(
                WallDef(
                    x1           = w['x1'],
                    y1           = w['y1'],
                    x2           = w['x2'],
                    y2           = w['y2'],
                    color        = tuple(w['color']) if 'color' in w else None,
                    texture      = w.get('texture'),
                    texture_mode = w.get('texture_mode'),
                    texture_uv   = tuple(w['texture_uv']) if w.get('texture_uv') is not None else None,
                )
                for w in v['walls']
            )
            doors = tuple(
                DoorSpec(d['wall_idx'], d['offset'], d['width'])
                for d in v.get('doors', [])
            )
            # Support new floor_polygons (list of polygons) and old floor_vertices (single polygon)
            raw_fps = v.get('floor_polygons')
            if raw_fps:
                fp = tuple(tuple(tuple(p) for p in poly) for poly in raw_fps if poly)
            else:
                raw_fv = tuple(tuple(p) for p in v.get('floor_vertices', []))
                fp = (raw_fv,) if raw_fv else ()
            bb = tuple(v['bounding_box'])
            variants.append(BuildingVariant(
                walls=walls,
                doors=doors,
                floor_polygons=fp,
                bounding_box=bb,
            ))

        bt = BuildingType(
            id=entry['id'],
            label=entry['label'],
            weight=entry['weight'],
            landmark=bool(entry.get('landmark', False)),
            wall_thickness=float(entry['wall_thickness']),
            wall_color=tuple(entry['wall_color']),
            floor_color=tuple(entry['floor_color']),
            grid_color=tuple(entry['grid_color']),
            wall_texture=entry.get('wall_texture'),    # optional
            floor_texture=entry.get('floor_texture'),  # optional, reserved
            variants=tuple(variants),
        )
        types[bt.id] = bt

    pool          = [bt for bt in types.values() if bt.weight > 0 and not bt.landmark
                     for _ in range(bt.weight)]
    landmark_pool = [bt for bt in types.values() if bt.landmark]
    return types, pool, landmark_pool


BUILDING_TYPES, BUILDING_POOL, LANDMARK_POOL = _load()
