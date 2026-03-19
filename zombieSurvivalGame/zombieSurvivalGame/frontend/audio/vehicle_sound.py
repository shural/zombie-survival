"""
vehicle_sound.py – Engine and tyre sounds for the motorcycle.

Engine tone: synthesised sawtooth wave, pitch proportional to speed.
Skid sound:  synthesised noise burst (short, triggered on demand).
"""

import math
import threading
import numpy as np

try:
    import pygame
    import pygame.sndarray
    _PYGAME_OK = True
except ImportError:
    _PYGAME_OK = False

# ── Audio parameters ──────────────────────────────────────────────────────────
_SAMPLE_RATE  = 44_100
_ENGINE_BUF   = 2048      # samples per chunk
_IDLE_FREQ    = 80.0      # Hz at rest
_MAX_FREQ     = 420.0     # Hz at full speed
_ENGINE_VOL   = 0.18      # 0-1
_SKID_VOL     = 0.22


def _make_engine_chunk(freq: float, volume: float) -> np.ndarray:
    """Generate one sawtooth-wave chunk at the given frequency."""
    t = np.arange(_ENGINE_BUF, dtype=np.float32) / _SAMPLE_RATE
    # Sawtooth: fast rise, instant drop → gritty engine feel
    phase = (freq * t) % 1.0
    wave = (phase * 2.0 - 1.0) * volume
    # Add slight harmonic roughness
    wave += (((freq * 2 * t) % 1.0) * 2.0 - 1.0) * volume * 0.25
    wave = np.clip(wave, -1.0, 1.0)
    stereo = np.column_stack([wave, wave])
    return (stereo * 32767).astype(np.int16)


def _make_skid_sound() -> np.ndarray:
    """Short burst of filtered white noise for tyre squeal."""
    n = int(_SAMPLE_RATE * 0.25)
    noise = np.random.uniform(-1.0, 1.0, n).astype(np.float32)
    # Simple low-pass via cumulative sum → smoother screech
    lp = np.cumsum(noise * 0.1)
    lp = np.clip(lp / (np.max(np.abs(lp)) + 1e-6), -1.0, 1.0) * _SKID_VOL
    # Fade out
    envelope = np.linspace(1.0, 0.0, n, dtype=np.float32)
    lp *= envelope
    stereo = np.column_stack([lp, lp])
    return (stereo * 32767).astype(np.int16)


class VehicleSoundSystem:
    """Manages continuous engine tone and triggered tyre / skid sounds."""

    def __init__(self):
        self._running   = False
        self._channel: "pygame.mixer.Channel | None" = None
        self._skid_snd: "pygame.mixer.Sound | None"  = None
        self._cur_freq  = _IDLE_FREQ
        self._lock      = threading.Lock()

        if not _PYGAME_OK:
            return
        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=_SAMPLE_RATE, size=-16, channels=2,
                                  buffer=_ENGINE_BUF * 2)
            except Exception:
                return

        self._running = True
        # Reserve a dedicated channel for the engine loop
        pygame.mixer.set_num_channels(max(8, pygame.mixer.get_num_channels()))
        self._channel = pygame.mixer.find_channel(force=True)

        # Pre-build the skid one-shot
        try:
            arr = _make_skid_sound()
            self._skid_snd = pygame.sndarray.make_sound(arr)
        except Exception:
            self._skid_snd = None

        # Start engine at idle
        self._play_chunk(_IDLE_FREQ, 0.0)

    # ── Public API ────────────────────────────────────────────────────────────

    def update_engine(self, speed: float, max_speed: float, is_occupied: bool) -> None:
        """Call every frame to update engine pitch and volume."""
        if not self._running or self._channel is None:
            return

        ratio = abs(speed) / max(1.0, max_speed)
        freq  = _IDLE_FREQ + (_MAX_FREQ - _IDLE_FREQ) * ratio
        vol   = (_ENGINE_VOL * 0.35) if not is_occupied else (_ENGINE_VOL * (0.4 + 0.6 * ratio))

        # Only regenerate buffer if pitch changed noticeably
        if abs(freq - self._cur_freq) > 3.0:
            self._cur_freq = freq
            self._play_chunk(freq, vol)

    def play_skid(self) -> None:
        if self._skid_snd and self._running:
            try:
                self._skid_snd.play()
            except Exception:
                pass

    def shutdown(self) -> None:
        self._running = False
        if self._channel:
            try:
                self._channel.stop()
            except Exception:
                pass

    # ── Internal ──────────────────────────────────────────────────────────────

    def _play_chunk(self, freq: float, volume: float) -> None:
        if self._channel is None:
            return
        try:
            arr  = _make_engine_chunk(freq, volume)
            snd  = pygame.sndarray.make_sound(arr)
            self._channel.play(snd, loops=-1, fade_ms=60)
        except Exception:
            pass
