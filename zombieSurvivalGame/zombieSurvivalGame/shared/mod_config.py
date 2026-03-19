"""
mod_config.py — Gun modification slot loader.

All slot definitions live in:
    shared/config/mods.json
    slot["accepts"] = list of attachment_category strings (NOT ItemType values)

Attachment stat bonuses (e.g. spread multipliers) live in:
    shared/config/attachments.json  →  {item_type_value: {"spread": 0.70}}

Attachment categories and which ItemTypes belong to each category are defined
per-item in:
    shared/config/items.json  →  attachment_category: "scope" | "stock" | "light" | ...

Public API
----------
MOD_SLOTS               : dict[str, list[dict]]  — per-weapon slot defs
get_mod_slots(item_type) -> list[dict]
get_attachment_category(item_type) -> str | None
get_attachment_item_types() -> set[ItemType]    — all items with item_type="attachment"
slot_accepts(slot_def, item_type) -> bool       — category-aware match
get_spread_multiplier_for_attachments(attachments) -> float
"""
from __future__ import annotations

import json
from pathlib import Path

from shared.item import ItemType

# ---------------------------------------------------------------------------
# Config file paths
# ---------------------------------------------------------------------------

_CONFIG_PATH      = Path(__file__).parent / "config" / "mods.json"
_WEAPONS_PATH     = Path(__file__).parent / "config" / "weapons.json"
_ATTACHMENTS_PATH = Path(__file__).parent / "config" / "attachments.json"
_ITEMS_PATH       = Path(__file__).parent / "config" / "items.json"


# ---------------------------------------------------------------------------
# Sync helpers
# ---------------------------------------------------------------------------

def _sync_weapons(raw: dict) -> bool:
    """
    Ensure every weapon key in weapons.json is present in mods.json.
    Adds missing weapons as empty slot lists.
    Returns True if the file was modified and needs to be re-saved.
    """
    try:
        with _WEAPONS_PATH.open(encoding="utf-8") as fh:
            weapons_raw = json.load(fh)
    except Exception:
        return False

    dirty = False
    for weapon_key in weapons_raw.get("weapons", {}):
        if weapon_key not in raw["weapons"]:
            raw["weapons"][weapon_key] = []
            dirty = True

    if dirty:
        with _CONFIG_PATH.open("w", encoding="utf-8") as fh:
            json.dump(raw, fh, ensure_ascii=False, indent=2)

    return dirty


# ---------------------------------------------------------------------------
# Load functions
# ---------------------------------------------------------------------------

def _load() -> dict[str, list[dict]]:
    """Parse mods.json (auto-syncing missing weapons from weapons.json first).
    slot["accepts"] stores plain category strings — no ItemType conversion.
    """
    with _CONFIG_PATH.open(encoding="utf-8") as fh:
        raw = json.load(fh)

    _sync_weapons(raw)

    slots: dict[str, list[dict]] = {}
    for weapon_key, slot_list in raw["weapons"].items():
        resolved: list[dict] = []
        for entry in slot_list:
            resolved.append({
                "id":      entry["id"],
                "label":   entry["label"],
                "accepts": list(entry["accepts"]),   # category strings, kept as-is
                "rel_pos": tuple(entry["rel_pos"]),
            })
        slots[weapon_key] = resolved

    return slots


def _load_attachment_metadata() -> tuple[dict[str, str], set[ItemType]]:
    """
    Build:
      category_map : {item_type_value: attachment_category_str}  — from attachments.json
      att_types    : set of ItemType values with item_type='attachment' — from items.json
    """
    category_map: dict[str, str] = {}
    att_types: set[ItemType] = set()
    _val_map = {e.value: e for e in ItemType}

    # attachment_category lives in attachments.json
    try:
        with _ATTACHMENTS_PATH.open(encoding="utf-8") as fh:
            att_raw = json.load(fh).get("attachments", {})
        for key, data in att_raw.items():
            if "attachment_category" in data:
                category_map[key] = data["attachment_category"]
    except Exception:
        pass

    # which ItemTypes are attachments is declared in items.json
    try:
        with _ITEMS_PATH.open(encoding="utf-8") as fh:
            items_raw = json.load(fh).get("items", {})
        for key, data in items_raw.items():
            if data.get("item_type") == "attachment":
                it = _val_map.get(key)
                if it:
                    att_types.add(it)
    except Exception:
        pass

    return category_map, att_types


def _load_attachment_bonuses() -> dict[str, dict]:
    """
    Load per-attachment bonus dicts from attachments.json.
    Returns {item_type_value: {"spread": float, ...}}
    """
    try:
        with _ATTACHMENTS_PATH.open(encoding="utf-8") as fh:
            raw = json.load(fh).get("attachments", {})
        return dict(raw)
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Module-level data (loaded once at import time)
# ---------------------------------------------------------------------------

MOD_SLOTS                        = _load()
_ATTACHMENT_CATEGORY_MAP, _ATTACHMENT_ITEM_TYPES = _load_attachment_metadata()
_ITEM_BONUSES                    = _load_attachment_bonuses()


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def get_mod_slots(item_type: ItemType) -> list[dict]:
    """Return the list of attachment slot defs for *item_type*, or []."""
    return MOD_SLOTS.get(item_type.value, [])


def get_attachment_category(item_type: ItemType) -> str | None:
    """Return the attachment_category string for *item_type*, or None."""
    return _ATTACHMENT_CATEGORY_MAP.get(item_type.value)


def get_attachment_item_types() -> set[ItemType]:
    """Return the set of all ItemTypes whose item_type in items.json is 'attachment'."""
    return _ATTACHMENT_ITEM_TYPES


def slot_accepts(slot_def: dict, item_type: ItemType) -> bool:
    """
    Return True if *item_type* is allowed in *slot_def*.
    Matching is done by attachment_category, not by ItemType value directly.
    """
    category = get_attachment_category(item_type)
    if category is None:
        return False
    return category in slot_def["accepts"]


def get_spread_multiplier_for_attachments(attachments: dict) -> float:
    """
    Compute cumulative spread multiplier from all currently installed
    attachments (excluding scope zoom, which is handled by ScopeSystem).

    Parameters
    ----------
    attachments : the Item.attachments dict of the held weapon
                  {slot_id: ItemType.value, ...}
    """
    mult = 1.0
    for att_type_value in attachments.values():
        bonuses = _ITEM_BONUSES.get(att_type_value, {})
        mult *= bonuses.get("spread", 1.0)
    return mult


def get_attachment_config(item_type_value: str) -> dict:
    """Return the full attachment config dict for *item_type_value*, or {}."""
    return _ITEM_BONUSES.get(item_type_value, {})
