"""
item_sprites.py — Lazy-loading cache for item pixel-art sprites.

Sprites are loaded once from disk, scaled to the requested size, and cached.
The grey-scale checkerboard background (from the image generator) is removed
by making near-white/grey pixels transparent, so only the actual artwork shows.

Sprite filenames, display sizes, and per-item transform corrections are all
read from shared/config/items.json — no hardcoded paths here.
"""
from __future__ import annotations

import json
import os
import pygame
from pathlib import Path
from shared.item import ItemType

# ---------------------------------------------------------------------------
# Sprite directory
# ---------------------------------------------------------------------------
_SPRITES_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "assets", "sprites")
)

# ---------------------------------------------------------------------------
# Load sprite config from items.json
# ---------------------------------------------------------------------------
_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "shared" / "config" / "items.json"

def _load_sprite_config() -> tuple[dict[ItemType, str], dict[ItemType, int], dict[ItemType, dict]]:
    """Return (sprite_files, display_sizes, transforms) dicts keyed by ItemType."""
    with _CONFIG_PATH.open(encoding="utf-8") as fh:
        raw = json.load(fh).get("items", {})

    sprite_files:   dict[ItemType, str]  = {}
    display_sizes:  dict[ItemType, int]  = {}
    transforms:     dict[ItemType, dict] = {}

    _val_map = {e.value: e for e in ItemType}
    for key, data in raw.items():
        it = _val_map.get(key)
        if it is None:
            continue
        if "sprite_file" in data:
            sprite_files[it]  = data["sprite_file"]
        if "display_size" in data:
            display_sizes[it] = data["display_size"]
        if "transform" in data:
            transforms[it]    = data["transform"]

    return sprite_files, display_sizes, transforms


_SPRITE_FILES, _DISPLAY_SIZES, _TRANSFORMS = _load_sprite_config()

_DEFAULT_DISPLAY_SIZE = 28

# Public alias kept for backward compatibility
ITEM_DISPLAY_SIZE: dict[ItemType, int] = _DISPLAY_SIZES


def get_display_size(item_type: ItemType) -> int:
    """Return the recommended in-world sprite size for *item_type*."""
    return _DISPLAY_SIZES.get(item_type, _DEFAULT_DISPLAY_SIZE)


# ---------------------------------------------------------------------------
# Cache: (ItemType, size) → Surface
# ---------------------------------------------------------------------------
_cache: dict = {}


def _remove_checkerboard(surf: pygame.Surface) -> pygame.Surface:
    """
    Remove any baked-in grey checkerboard background from a sprite.

    Two-stage strategy
    ------------------
    Stage 1 — Alpha presence check:
        If >20 % of the image pixels already have alpha < 128, the generator
        delivered a proper RGBA image with real transparency.  In that case we
        leave the alpha channel untouched and return immediately.

    Stage 2 — Border flood-fill removal:
        When the image has an opaque background we:
          a) Sample ALL border pixels (not just 4 corners) to robustly collect
             the one or two checker shades (greyscale-ish pixels on the edge).
          b) Flood-fill inward from every border pixel whose colour matches a
             detected background shade, marking connected background cells.
          c) Set alpha=0 for every marked pixel.
        Flood-fill stops when a pixel's colour deviates too much from the
        background colours, preserving rifle/item pixels that happen to be
        a similar grey.
    """
    out = surf.convert_alpha()
    w, h = out.get_size()

    # ------------------------------------------------------------------ #
    # Stage 1: if significant alpha already present, skip keying          #
    # ------------------------------------------------------------------ #
    transparent_count = sum(
        1 for x in range(0, w, 2) for y in range(0, h, 2)
        if out.get_at((x, y))[3] < 128
    )
    sampled = (w // 2) * (h // 2)
    if sampled > 0 and transparent_count / sampled > 0.20:
        return out   # already has real transparency — leave as-is

    # ------------------------------------------------------------------ #
    # Stage 2: border sampling + flood-fill removal                       #
    # ------------------------------------------------------------------ #
    TOL = 22   # per-channel tolerance for "same background colour"

    # Collect candidate background colours from ALL border pixels
    border_pixels: list[tuple[int,int,int,int]] = []
    for x in range(w):
        border_pixels.append(out.get_at((x, 0)))
        border_pixels.append(out.get_at((x, h - 1)))
    for y in range(1, h - 1):
        border_pixels.append(out.get_at((0, y)))
        border_pixels.append(out.get_at((w - 1, y)))

    # Keep only opaque greyscale-ish border pixels as background seeds
    bg_colors: list[tuple[int,int,int]] = []
    for px in border_pixels:
        r, g, b, a = px[0], px[1], px[2], px[3]
        if a < 128:
            continue  # already transparent border — ignore
        if abs(int(r) - int(g)) < 20 and abs(int(g) - int(b)) < 20:
            # Greyscale-ish — likely a checker shade
            if not any(abs(int(r)-cr) < TOL and abs(int(g)-cg) < TOL
                       for cr, cg, _ in bg_colors):
                bg_colors.append((r, g, b))

    if not bg_colors:
        return out   # no background colours detected — leave as-is

    def _is_bg(r: int, g: int, b: int) -> bool:
        for cr, cg, cb in bg_colors:
            if (abs(int(r)-cr) <= TOL and
                    abs(int(g)-cg) <= TOL and
                    abs(int(b)-cb) <= TOL):
                return True
        return False

    # BFS flood-fill from all border pixels that match a background colour
    visited = [[False] * h for _ in range(w)]
    queue: list[tuple[int,int]] = []

    for x in range(w):
        for y in (0, h - 1):
            px = out.get_at((x, y))
            if _is_bg(px[0], px[1], px[2]):
                visited[x][y] = True
                queue.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            px = out.get_at((x, y))
            if not visited[x][y] and _is_bg(px[0], px[1], px[2]):
                visited[x][y] = True
                queue.append((x, y))

    head = 0
    while head < len(queue):
        cx, cy = queue[head]; head += 1
        out.set_at((cx, cy), (0, 0, 0, 0))   # erase background pixel
        for nx, ny in ((cx-1,cy),(cx+1,cy),(cx,cy-1),(cx,cy+1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[nx][ny]:
                px = out.get_at((nx, ny))
                if _is_bg(px[0], px[1], px[2]):
                    visited[nx][ny] = True
                    queue.append((nx, ny))

    return out


def _apply_transform(surf: pygame.Surface, transform: dict) -> pygame.Surface:
    """Apply JSON-configured post-load corrections (rotate / flip_x)."""
    if transform.get("flip_x"):
        surf = pygame.transform.flip(surf, True, False)
    if "rotate" in transform:
        surf = pygame.transform.rotate(surf, transform["rotate"])
    return surf


def get_sprite(item_type: ItemType, size: int = 32) -> pygame.Surface:
    """
    Return a sprite Surface for *item_type* scaled to *size* × *size* pixels.
    Results are cached; subsequent calls are free.
    """
    key = (item_type, size)
    if key in _cache:
        return _cache[key]

    filename = _SPRITE_FILES.get(item_type)
    if filename is None:
        # Fallback: empty transparent surface
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        _cache[key] = surf
        return surf

    path = os.path.join(_SPRITES_DIR, filename)
    try:
        raw = pygame.image.load(path).convert_alpha()
        # Scale DOWN first — cheaper checkerboard removal
        scaled_raw = pygame.transform.smoothscale(raw, (size, size))
        scaled = _remove_checkerboard(scaled_raw)
    except Exception:
        scaled = pygame.Surface((size, size), pygame.SRCALPHA)
        scaled.fill((180, 180, 180, 180))

    # Apply per-item transform corrections from config
    transform = _TRANSFORMS.get(item_type, {})
    if transform:
        scaled = _apply_transform(scaled, transform)

    _cache[key] = scaled
    return scaled
