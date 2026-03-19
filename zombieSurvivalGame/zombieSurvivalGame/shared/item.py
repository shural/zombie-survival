"""
shared/item.py — Item type definitions and Item dataclass.

Static per-type data (names, labels, colours, etc.) live in
    shared/config/items.json
and are loaded once at import time.  To add a new item type:
  1. Add the enum value here (ItemType)
  2. Add the corresponding entry in items.json
"""
from __future__ import annotations

import json
import enum
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------------------
# ItemType enum — the single source of type identity
# ---------------------------------------------------------------------------

class ItemType(enum.Enum):
    MEDKIT       = "medkit"
    AMMO         = "ammo"
    FOOD         = "food"
    KEY          = "key"
    FLASHLIGHT   = "flashlight"
    SCOPE         = "scope"
    SNIPER_SCOPE  = "sniper_scope"
    GUNSTOCK     = "gunstock"
    MOSIN_NAGANT = "mosin_nagant"
    AK47         = "ak47"
    MP5          = "mp5"
    COMPOUND_BOW = "compound_bow"


# ---------------------------------------------------------------------------
# Load items.json
# ---------------------------------------------------------------------------

_CONFIG_PATH = Path(__file__).parent / "config" / "items.json"


def _load_items() -> dict:
    with _CONFIG_PATH.open(encoding="utf-8") as fh:
        raw = json.load(fh)
    return raw.get("items", {})


_ITEMS_RAW: dict = _load_items()


def _get(item_type: ItemType, field_name: str, default=None):
    """Retrieve a field value for an ItemType from the loaded JSON data."""
    return _ITEMS_RAW.get(item_type.value, {}).get(field_name, default)


# ---------------------------------------------------------------------------
# Public lookup helpers (same API as before, now JSON-backed)
# ---------------------------------------------------------------------------

def item_name(item_type: ItemType) -> str:
    return _get(item_type, "name", item_type.value)


def item_label(item_type: ItemType) -> str:
    return _get(item_type, "label", "?")


def item_color(item_type: ItemType) -> tuple:
    c = _get(item_type, "color", [128, 128, 128])
    return tuple(c)


def item_description(item_type: ItemType) -> str:
    return _get(item_type, "description", "")


def item_stackable(item_type: ItemType) -> bool:
    return _get(item_type, "stackable", False)


def item_attachment_tag(item_type: ItemType) -> str | None:
    """Return the short display tag for this type when used as an attachment, or None."""
    return _get(item_type, "attachment_tag", None)


# ---------------------------------------------------------------------------
# Legacy dict-style aliases (keeps existing code that uses ITEM_NAMES[x] etc.)
# ---------------------------------------------------------------------------

ITEM_NAMES      = {t: item_name(t)        for t in ItemType}
ITEM_LABELS     = {t: item_label(t)       for t in ItemType}
ITEM_COLORS     = {t: item_color(t)       for t in ItemType}
ITEM_DESC       = {t: item_description(t) for t in ItemType}
ITEM_STACKABLE  = {t: item_stackable(t)   for t in ItemType}


# ---------------------------------------------------------------------------
# Item dataclass
# ---------------------------------------------------------------------------

@dataclass
class Item:
    item_type:   ItemType
    quantity:    int  = 1
    attachments: dict = field(default_factory=dict)
    # key = slot id ("scope"/"stock"), value = ItemType.value ("scope"/"gunstock")

    @property
    def name(self) -> str:
        base = item_name(self.item_type)
        tags = [
            item_attachment_tag(ItemType(v))
            for v in self.attachments.values()
            if item_attachment_tag(ItemType(v)) is not None
        ]
        return f"{base} [{', '.join(tags)}]" if tags else base

    @property
    def description(self) -> str:
        return item_description(self.item_type)

    @property
    def color(self) -> tuple:
        return item_color(self.item_type)

    @property
    def label(self) -> str:
        return item_label(self.item_type)

    @property
    def stackable(self) -> bool:
        return item_stackable(self.item_type)
