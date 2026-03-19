"""
weapon.py — Firearm stats loader.

All tunable values (damage, spread, patterns, ranges …) live in:
    shared/config/weapons.json

This module reads that file at import time and exposes the same public API
that the rest of the codebase already uses, so no other file needs to change.

Public API
----------
WEAPON_STATS    : dict[ItemType, dict]         — per-weapon stat dicts
WEAPON_PATTERNS : dict[ItemType, list[float]]  — per-weapon spray patterns
get_weapon_stats(item_type)  -> dict | None
get_weapon_pattern(item_type) -> list[float]
is_weapon(item_type)          -> bool
"""

from __future__ import annotations

import json
from pathlib import Path

from shared.item import ItemType

# ---------------------------------------------------------------------------
# Load config
# ---------------------------------------------------------------------------

_CONFIG_PATH = Path(__file__).parent / "config" / "weapons.json"

def _load() -> tuple[dict[ItemType, dict], dict[ItemType, list[float]]]:
    """Parse weapons.json and return (WEAPON_STATS, WEAPON_PATTERNS)."""
    with _CONFIG_PATH.open(encoding="utf-8") as fh:
        raw = json.load(fh)

    # Map JSON key strings  → ItemType enum values
    _key_to_type: dict[str, ItemType] = {e.value: e for e in ItemType}

    stats:    dict[ItemType, dict]         = {}
    patterns: dict[ItemType, list[float]]  = {}

    for _name, entry in raw["weapons"].items():
        type_key = entry["item_type"]         # e.g. "mosin_nagant"
        itype = _key_to_type.get(type_key)
        if itype is None:
            raise ValueError(
                f"weapons.json: unknown item_type {type_key!r}. "
                f"Valid values: {list(_key_to_type)}"
            )
        stats[itype]    = entry["stats"]
        patterns[itype] = entry.get("pattern", [0.0])

    return stats, patterns


WEAPON_STATS, WEAPON_PATTERNS = _load()

# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def get_weapon_stats(item_type: ItemType) -> dict | None:
    """Return the stats dict for *item_type*, or None if it is not a firearm."""
    return WEAPON_STATS.get(item_type)


def get_weapon_pattern(item_type: ItemType) -> list[float]:
    """Return the fixed spray pattern for *item_type* (falls back to [0.0])."""
    return WEAPON_PATTERNS.get(item_type, [0.0])


def is_weapon(item_type: ItemType) -> bool:
    """Return True when *item_type* is a firearm."""
    return item_type in WEAPON_STATS
