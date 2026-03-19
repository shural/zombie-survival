"""
GunSoundSystem
==============
Plays randomised gunshot sounds to avoid the monotonous "machine-gun" effect
on full-auto weapons.

Technique
---------
At first run, ffmpeg generates N speed-shifted variants of each source file
(e.g. 96 %, 98 %, 100 %, 102 %, 104 % playback speed) and caches them in
assets/audio/variants/. Each shot randomly picks one variant and applies a
small ±volume jitter so no two consecutive shots sound identical.

If ffmpeg is unavailable the single original file is used as a fallback.

Usage (main.py):
    gun_sound = GunSoundSystem()
    if result:
        gun_sound.play_shot(held_item_type)
    # on exit:
    gun_sound.shutdown()
"""

import os
import random
import shutil
import subprocess

import pygame

from shared.item import ItemType

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
_ASSETS_AUDIO = os.path.join(os.path.dirname(__file__), '..', 'assets', 'audio')
_VARIANTS_DIR = os.path.join(_ASSETS_AUDIO, 'variants')

# Source file for each weapon (relative to _ASSETS_AUDIO)
_GUN_FILES: dict[ItemType, str] = {
    ItemType.AK47:         'gun_ak47.mp3',
    ItemType.MOSIN_NAGANT: 'gun_mosin.mp3',
    ItemType.MP5:          'gun_ak47.mp3',   # reuse AK sound; replace with gun_mp5.mp3 when available
}

# Reload sound file for each weapon
_RELOAD_FILES: dict[ItemType, str] = {
    ItemType.AK47:         'reload_ak47.mp3',
    ItemType.MOSIN_NAGANT: 'reload_mosin.mp3',
    ItemType.MP5:          'reload_ak47.mp3',   # reuse AK reload sound
}

# Base volume per weapon
_GUN_VOLUMES: dict[ItemType, float] = {
    ItemType.AK47:         0.90,
    ItemType.MOSIN_NAGANT: 1.00,
    ItemType.MP5:          0.80,   # slightly quieter — 9mm is lighter than 7.62
}

# Speed ratios for generated variants (< 1.0 = lower pitch, > 1.0 = higher)
_SPEED_RATIOS = [0.95, 0.97, 1.00, 1.03, 1.06]

# Per-shot volume jitter range  (multiplied onto base volume)
_VOL_JITTER = 0.08   # ±8 %

# Mixer channels for gun one-shots (round-robin to allow overlap)
_NUM_GUN_CHANNELS = 6
_GUN_CHANNEL_START = 9   # channels 0–8 are used by the ambient system
_RELOAD_CHANNEL    = 15  # dedicated channel so reload isn't cut off by shots


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _variant_path(source_fname: str, ratio: float) -> str:
    """Return cache path for a speed-shifted variant."""
    base = os.path.splitext(source_fname)[0]
    tag  = f"{int(ratio * 100):03d}"   # e.g. 095, 100, 106
    return os.path.join(_VARIANTS_DIR, f"{base}_v{tag}.wav")


def _generate_variant(src_path: str, out_path: str, ratio: float) -> bool:
    """
    Use ffmpeg to create a speed-shifted variant.
    asetrate changes the pitch, aresample restores the sample-rate.
    Returns True on success.
    """
    sample_rate = 22050
    shifted_rate = int(sample_rate * ratio)
    cmd = [
        'ffmpeg', '-y', '-i', src_path,
        '-af', f'asetrate={shifted_rate},aresample={sample_rate}',
        '-ar', str(sample_rate), '-ac', '1',
        out_path
    ]
    try:
        subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


# ---------------------------------------------------------------------------
# GunSoundSystem
# ---------------------------------------------------------------------------

class GunSoundSystem:
    """Loads and plays per-weapon gunshot sounds with per-shot variation."""

    def __init__(self):
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=1024)

        total = max(_GUN_CHANNEL_START + _NUM_GUN_CHANNELS, _RELOAD_CHANNEL + 1)
        pygame.mixer.set_num_channels(total)

        self._channels = [
            pygame.mixer.Channel(_GUN_CHANNEL_START + i)
            for i in range(_NUM_GUN_CHANNELS)
        ]
        self._ch_idx = 0
        self._reload_channel = pygame.mixer.Channel(_RELOAD_CHANNEL)

        os.makedirs(_VARIANTS_DIR, exist_ok=True)
        ffmpeg_ok = shutil.which('ffmpeg') is not None

        # variants: ItemType → list[pygame.mixer.Sound]
        self._variants: dict[ItemType, list[pygame.mixer.Sound]] = {}

        for item_type, fname in _GUN_FILES.items():
            src = os.path.join(_ASSETS_AUDIO, fname)
            if not os.path.exists(src):
                print(f"[GunSound] WARNING – not found: {src}")
                continue

            loaded: list[pygame.mixer.Sound] = []

            if ffmpeg_ok:
                for ratio in _SPEED_RATIOS:
                    vpath = _variant_path(fname, ratio)
                    if not os.path.exists(vpath):
                        print(f"[GunSound] Generating variant {ratio:.0%} for {fname}…")
                        ok = _generate_variant(src, vpath, ratio)
                        if not ok:
                            continue
                    try:
                        loaded.append(pygame.mixer.Sound(vpath))
                    except Exception as e:
                        print(f"[GunSound] Could not load {vpath}: {e}")

            # Fallback: load original if no variants
            if not loaded:
                try:
                    loaded.append(pygame.mixer.Sound(src))
                    print(f"[GunSound] Loaded {fname} (no variants)")
                except Exception as e:
                    print(f"[GunSound] WARNING – could not load {src}: {e}")
                    continue

            self._variants[item_type] = loaded
            print(f"[GunSound] {item_type.name}: {len(loaded)} variant(s) ready")

        # ---- Reload sounds (no pitch variants needed) ----
        self._reload_sounds: dict[ItemType, pygame.mixer.Sound] = {}
        for item_type, fname in _RELOAD_FILES.items():
            src = os.path.join(_ASSETS_AUDIO, fname)
            if not os.path.exists(src):
                print(f"[GunSound] WARNING – reload sound not found: {src}")
                continue
            try:
                self._reload_sounds[item_type] = pygame.mixer.Sound(src)
                print(f"[GunSound] Reload sound loaded for {item_type.name}")
            except Exception as e:
                print(f"[GunSound] Could not load reload sound {src}: {e}")

    # ------------------------------------------------------------------

    def play_shot(self, item_type: ItemType) -> None:
        """Play a randomly chosen variant with slight volume jitter."""
        variants = self._variants.get(item_type)
        if not variants:
            return

        snd = random.choice(variants)

        base_vol = _GUN_VOLUMES.get(item_type, 0.9)
        jitter   = random.uniform(-_VOL_JITTER, _VOL_JITTER)
        vol      = max(0.05, min(1.0, base_vol + jitter))

        ch = self._channels[self._ch_idx % _NUM_GUN_CHANNELS]
        self._ch_idx += 1
        ch.set_volume(vol)
        ch.play(snd)

    def play_reload(self, item_type: ItemType) -> None:
        """Play the reload sound for *item_type* (interrupts previous reload)."""
        snd = self._reload_sounds.get(item_type)
        if snd is None:
            return
        self._reload_channel.stop()
        self._reload_channel.set_volume(0.85)
        self._reload_channel.play(snd)

    def stop_reload(self, item_type: ItemType) -> None:
        """Stop any playing reload sound (e.g. reload cancelled by firing)."""
        self._reload_channel.stop()

    def shutdown(self) -> None:
        for ch in self._channels:
            ch.stop()
