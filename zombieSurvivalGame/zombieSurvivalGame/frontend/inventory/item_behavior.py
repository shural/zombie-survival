"""
item_behavior.py — Per-frame "active use" behaviour for held items.

Each ItemType that has a continuous effect while held registers it here.
The behaviour function receives a *context* dict so it stays decoupled
from Player internals.

Usage (main.py, every frame):
    from frontend.inventory.item_behavior import apply_held_item
    apply_held_item(player, lighting_system)

Muzzle flash:
    Any held weapon automatically emits a muzzle-flash light while
    weapon_system.is_muzzle_flashing is True.  Individual weapons do NOT
    need to be registered — is_weapon() is used to detect firearms generically.
"""

import math

from shared.item import ItemType
from shared.weapon import is_weapon, get_weapon_stats
from frontend.render.light_source import LightSource
from frontend.render.lighting_system import LightingSystem

# WeaponSystem instance is injected by main.py so item_behavior stays
# decoupled from its construction.  Set via set_weapon_system().
_weapon_system = None

# Flashlight toggle state (True = on, False = off).
# Toggled by main.py via toggle_flashlight().
# Applies to both hand-held flashlight AND undergrip-mounted flashlight.
_flashlight_on: bool = True


def set_weapon_system(ws) -> None:
    """Called once by main.py after creating a WeaponSystem instance."""
    global _weapon_system
    _weapon_system = ws


def toggle_flashlight() -> bool:
    """Flip the flashlight state and return the new value."""
    global _flashlight_on
    _flashlight_on = not _flashlight_on
    return _flashlight_on


def get_flashlight_on() -> bool:
    return _flashlight_on


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def apply_held_item(player, lighting_system: LightingSystem) -> None:
    """
    Inspect the player's currently held item and apply its per-frame effect.

    - Any firearm automatically gets its muzzle-flash light registered
      (no per-weapon registration needed).
    - Non-weapon items with continuous effects are dispatched via _ITEM_HANDLERS.
    - Checks for undergrip flashlight attachment on any held item.
    """
    held = player.inventory.held_item
    if held is None:
        return

    # --- Generic muzzle flash for ALL firearms ---
    if is_weapon(held.item_type):
        _emit_muzzle_flash(player, lighting_system)
    else:
        # Non-weapon item handlers (flashlight, medkit, etc.)
        handler = _ITEM_HANDLERS.get(held.item_type)
        if handler is not None:
            handler(held, player, lighting_system)

    # --- Undergrip flashlight attachment (works on any held item) ---
    if held.attachments.get("undergrip") == "flashlight" and _flashlight_on:
        _emit_flashlight(player, lighting_system)


# ---------------------------------------------------------------------------
# Individual item handlers
# (private — add new ones here as the game grows)
# ---------------------------------------------------------------------------

def _emit_muzzle_flash(player, lighting_system: LightingSystem) -> None:
    """
    Register a 360° muzzle-flash light source when the weapon is firing.
    Peak intensity is read from the weapon's muzzle_flash_intensity field
    in weapons.json, then scaled by flash_intensity (exponential decay timer).
    """
    if _weapon_system is None:
        return
    fi = _weapon_system.flash_intensity   # [0, 1] — exponential decay
    if fi <= 0.0:
        return

    # Read per-weapon peak intensity from config
    held = player.inventory.held_item
    stats = get_weapon_stats(held.item_type) if held is not None else None
    peak = stats.get("muzzle_flash_intensity", 0.8) if stats else 0.8

    hx, hy = player.right_hand_pos
    effective = peak * fi                  # combined: weapon brightness × decay
    lighting_system.register(LightSource(
        x          = hx,
        y          = hy,
        angle      = player.angle,
        half_angle = math.pi,              # 360° omnidirectional
        max_dist   = 700 * effective,      # brighter → wider radius
        color      = (255, 200, 100),      # warm orange-white
        intensity  = effective,
    ))


def _emit_flashlight(player, lighting_system: LightingSystem) -> None:
    """Emit the flashlight cone from the player's hand position."""
    hx, hy = player.right_hand_pos
    lighting_system.register(LightSource(
        x=hx,
        y=hy,
        angle=player.angle,
        half_angle=math.radians(30),   # 60° total cone
        max_dist=700,
        color=(255, 220, 160),          # warm yellow
        intensity=1.0,
    ))


def _use_flashlight(item, player, lighting_system: LightingSystem) -> None:
    """Hand-held flashlight: register the light cone if toggled on."""
    if _flashlight_on:
        _emit_flashlight(player, lighting_system)


# ---------------------------------------------------------------------------
# Dispatch table  (ItemType → handler)
# Only NON-WEAPON items with per-frame effects go here.
# Firearms are handled generically in apply_held_item via is_weapon().
# ---------------------------------------------------------------------------

_ITEM_HANDLERS = {
    ItemType.FLASHLIGHT: _use_flashlight,
}
