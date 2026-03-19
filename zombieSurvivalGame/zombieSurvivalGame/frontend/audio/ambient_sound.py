"""
Ambient Sound System
====================
Generates and plays looping weather-based ambient soundscapes entirely in
code — no external audio files required.

Channel layout:
    0 – hum      : electrical buzz  (CLEAR only)
    1 – wind     : whoosh layer     (OVERCAST / RAIN / THUNDERSTORM — rising)
    2 – rain     : white-noise rain (RAIN / THUNDERSTORM)
    3 – rumble   : bass roll        (THUNDERSTORM only)
    4 – thunder  : one-shot cracks  (pygame.mixer.Sound played directly, no loop)
"""

import os
import math
import random
import struct
import wave
import numpy as np
import pygame

from shared.constants import WeatherType

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SAMPLE_RATE   = 22050   # Hz  (half CD quality — keeps memory usage low)
CHANNELS      = 1       # Mono
SAMPLE_WIDTH  = 2       # 16-bit
LOOP_SECS     = 4.0     # Length of each looped clip
THUNDER_SECS  = 2.0     # Length of one-shot thunder crack

ASSETS_AUDIO  = os.path.join(os.path.dirname(__file__), '..', 'assets', 'audio')
_FILE_NAMES = {
    'hum':        'ambient_hum.wav',
    'wind':       'ambient_wind.wav',
    'rain':       'ambient_rain.wav',
    'rain_heavy': 'ambient_rain_heavy.wav',
    'rumble':     'ambient_rumble.wav',
    'thunder':    'ambient_thunder.wav',
}

# Desired volume for each layer per weather state.
# Key = WeatherType, value = dict {layer_name: 0.0–1.0}
_TARGET_VOLUMES = {
    WeatherType.CLEAR: {
        'hum':        0.5,
        'wind':       0.0,
        'rain':       0.0,
        'rain_heavy': 0.0,
        'rumble':     0.0,
    },
    WeatherType.OVERCAST: {
        'hum':        0.0,
        'wind':       0.45,
        'rain':       0.0,
        'rain_heavy': 0.0,
        'rumble':     0.0,
    },
    WeatherType.RAIN: {
        'hum':        0.0,
        'wind':       0.55,
        'rain':       0.75,
        'rain_heavy': 0.0,
        'rumble':     0.0,
    },
    WeatherType.THUNDERSTORM: {
        'hum':        0.0,
        'wind':       0.80,
        'rain':       0.55,   # regular rain stays underneath as texture
        'rain_heavy': 0.95,   # heavy downpour layer — makes it sound like a storm
        'rumble':     0.55,
    },
}

# Cross-fade speed (volume units per second)
_FADE_SPEED = 0.4


# ---------------------------------------------------------------------------
# WAV generation helpers
# ---------------------------------------------------------------------------

def _to_wav_bytes(samples: np.ndarray) -> bytes:
    """Convert a float32 array (values in [-1, 1]) to 16-bit PCM bytes."""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    return pcm.tobytes()


def _write_wav(path: str, samples: np.ndarray):
    data = _to_wav_bytes(samples)
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(data)


def _lp1(x: np.ndarray, cutoff: float) -> np.ndarray:
    """Simple one-pole low-pass filter (in-place safe)."""
    rc  = 1.0 / (2 * np.pi * cutoff)
    alpha = (1.0 / SAMPLE_RATE) / (rc + 1.0 / SAMPLE_RATE)
    out = np.empty_like(x)
    out[0] = alpha * x[0]
    for i in range(1, len(x)):
        out[i] = out[i - 1] + alpha * (x[i] - out[i - 1])
    return out


def _hp1(x: np.ndarray, cutoff: float) -> np.ndarray:
    """Simple one-pole high-pass filter."""
    return x - _lp1(x, cutoff)


def _generate_wind(duration: float) -> np.ndarray:
    """
    Wind: filtered noise with a slowly undulating bandpass centre frequency
    to capture the 'whoosh' quality of gusts.
    """
    n   = int(SAMPLE_RATE * duration)
    t   = np.linspace(0, duration, n, endpoint=False)

    # White noise base
    noise = np.random.normal(0, 1.0, n).astype(np.float64)

    # Low-pass at 800 Hz → removes high hiss
    sig = _lp1(noise, 800)
    # High-pass at 80 Hz  → removes sub-bass rumble
    sig = _hp1(sig, 80)

    # Slow amplitude undulation (gusts) between 0.5–1.0 at ~0.3 Hz
    gust_env = 0.75 + 0.25 * np.sin(2 * np.pi * 0.3 * t + random.uniform(0, 6.28))
    sig *= gust_env

    # Normalise
    peak = np.max(np.abs(sig)) + 1e-9
    sig = sig / peak * 0.85
    return sig.astype(np.float32)


def _generate_rain(duration: float) -> np.ndarray:
    """
    Rain: wideband white noise shaped to emphasise the 2–8 kHz splash range,
    mixed with a subtle low-freq rumble bed.
    """
    n   = int(SAMPLE_RATE * duration)
    t   = np.linspace(0, duration, n, endpoint=False)

    # White noise
    noise = np.random.normal(0, 1.0, n).astype(np.float64)

    # Band-pass 500 Hz – 8 kHz
    lp = _lp1(noise, 8000)
    bp = _hp1(lp, 500)

    # Very subtle low-frequency drone (rain on roof feel)
    low_noise = np.random.normal(0, 0.15, n).astype(np.float64)
    low_sig   = _lp1(low_noise, 120)

    sig = bp * 0.8 + low_sig * 0.2

    # Tiny random amplitude flickers to simulate individual drops
    flicker = 1.0 + 0.05 * np.sin(2 * np.pi * 8.7 * t) * np.sin(2 * np.pi * 5.3 * t)
    sig *= flicker

    peak = np.max(np.abs(sig)) + 1e-9
    sig = sig / peak * 0.80
    return sig.astype(np.float32)


def _generate_rumble(duration: float) -> np.ndarray:
    """
    Distant thunder rumble: very low-frequency filtered noise (20–120 Hz)
    with a slow swell envelope.
    """
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)

    noise = np.random.normal(0, 1.0, n).astype(np.float64)

    # Low-pass at 120 Hz — keeps only sub-bass thud
    sig = _lp1(noise, 120)
    # High-pass at 20 Hz — removes DC offset
    sig = _hp1(sig, 20)

    # Slow swell (0.2 Hz) — distant rolling thunder feel
    swell = 0.55 + 0.45 * np.sin(2 * np.pi * 0.2 * t + 1.2)
    sig *= swell

    peak = np.max(np.abs(sig)) + 1e-9
    sig = sig / peak * 0.90
    return sig.astype(np.float32)


def _generate_thunder_crack(duration: float) -> np.ndarray:
    """
    Thunder crack: a sharp transient (low-pass noise burst) followed by a
    decaying rumble tail. Duration ~2 s.
    """
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)

    # Sharp impact: broad-band noise shaped by a very fast attack/decay envelope
    impact_env = np.exp(-6.0 * t)   # decays to ~0.002 in 1 s
    impact_noise = np.random.normal(0, 1.0, n).astype(np.float64) * impact_env

    # Low-pass the impact at 400 Hz for a deep "crack" not a hiss
    crack = _lp1(impact_noise, 400)

    # Tail rumble: filtered noise with a slower decay
    tail_env  = np.exp(-1.5 * t)
    tail_noise = np.random.normal(0, 1.0, n).astype(np.float64) * tail_env
    tail = _lp1(tail_noise, 80)

    # Pitch wobble to make each crack slightly unique
    wobble = 0.5 + 0.5 * np.sin(2 * np.pi * random.uniform(1.5, 3.5) * t)
    sig = crack * 0.7 + tail * 0.3 * wobble

    peak = np.max(np.abs(sig)) + 1e-9
    sig = sig / peak * 0.95
    return sig.astype(np.float32)


# ---------------------------------------------------------------------------
# Hum generator (clean version — no scipy, no internal import error)
# ---------------------------------------------------------------------------

def _generate_hum_v2(duration: float) -> np.ndarray:
    """
    Electrical hum: 60 Hz fundamental + harmonics + slow tremolo.
    Pure numpy, no scipy.
    """
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)

    sig  = 0.45 * np.sin(2 * np.pi * 60.0  * t)
    sig += 0.20 * np.sin(2 * np.pi * 120.0 * t)
    sig += 0.10 * np.sin(2 * np.pi * 180.0 * t)
    sig += 0.05 * np.sin(2 * np.pi * 300.0 * t)

    # Slow amplitude tremolo (0.4 Hz)
    tremolo = 1.0 - 0.08 * np.sin(2 * np.pi * 0.4 * t)
    sig = sig * tremolo

    # Subtle high-frequency band-pass crackle around 3 kHz (via LP subtraction)
    raw_noise = np.random.normal(0, 0.035, n).astype(np.float64)
    lp_hi = _lp1(raw_noise, 3200)
    lp_lo = _lp1(raw_noise, 2800)
    crackle = (lp_hi - lp_lo)
    sig = sig + crackle

    peak = np.max(np.abs(sig)) + 1e-9
    sig = sig / peak * 0.60
    return sig.astype(np.float32)


# ---------------------------------------------------------------------------
# AmbientSoundSystem
# ---------------------------------------------------------------------------

class AmbientSoundSystem:
    """
    Manages four looping ambient audio channels (hum, wind, rain, rumble) and
    one-shot thunder cracks. Volumes are cross-faded smoothly based on the
    current weather type.
    """

    def __init__(self):
        # Ensure mixer is initialised (main.py calls pygame.init() before us)
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=CHANNELS, buffer=1024)

        # Reserve 9 channels: 5 ambient loops + 4 for one-shots (thunder)
        pygame.mixer.set_num_channels(9)

        self._channels = {
            'hum':        pygame.mixer.Channel(0),
            'wind':       pygame.mixer.Channel(1),
            'rain':       pygame.mixer.Channel(2),
            'rain_heavy': pygame.mixer.Channel(3),
            'rumble':     pygame.mixer.Channel(4),
        }
        self._thunder_channels = [
            pygame.mixer.Channel(5),
            pygame.mixer.Channel(6),
            pygame.mixer.Channel(7),
            pygame.mixer.Channel(8),
        ]
        self._thunder_ch_idx = 0  # round-robin through the 4 thunder channels

        # Current actual volumes (smoothly tracked)
        self._current_vol = {k: 0.0 for k in self._channels}
        self._target_vol  = {k: 0.0 for k in self._channels}

        # Load (or generate) all sounds
        os.makedirs(ASSETS_AUDIO, exist_ok=True)
        self._sounds    = self._load_or_generate_sounds()
        self._thunder   = self._sounds.get('thunder')

        # Flag to avoid re-triggering thunder for the same flash
        self._last_flash_level = 0.0
        self._thunder_threshold = 0.3   # flash must cross this to trigger a crack

        # Start all looping channels at volume 0
        for name, ch in self._channels.items():
            snd = self._sounds.get(name)
            if snd:
                ch.play(snd, loops=-1)
                ch.set_volume(0.0)

        # Set initial weather to CLEAR
        self._apply_weather(WeatherType.CLEAR)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update(self, weather_type: WeatherType, lightning_flash: float, dt: float):
        """
        Call once per frame.
        :param weather_type:   current WeatherType enum value
        :param lightning_flash: float 0–1, current flash intensity from WeatherSystem
        :param dt:             delta time in seconds
        """
        self._apply_weather(weather_type)
        self._fade_volumes(dt)
        self._maybe_trigger_thunder(weather_type, lightning_flash)

    def shutdown(self):
        """Stop all channels cleanly."""
        for ch in self._channels.values():
            ch.stop()
        for ch in self._thunder_channels:
            ch.stop()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _apply_weather(self, weather_type: WeatherType):
        """Set target volumes based on current weather."""
        targets = _TARGET_VOLUMES.get(weather_type, _TARGET_VOLUMES[WeatherType.CLEAR])
        for name, vol in targets.items():
            self._target_vol[name] = vol

    def _fade_volumes(self, dt: float):
        """Smoothly animate current volumes toward target volumes."""
        for name, ch in self._channels.items():
            cur = self._current_vol[name]
            tgt = self._target_vol[name]
            if abs(cur - tgt) < 0.005:
                cur = tgt
            elif cur < tgt:
                cur = min(tgt, cur + _FADE_SPEED * dt)
            else:
                cur = max(tgt, cur - _FADE_SPEED * dt)
            self._current_vol[name] = cur
            ch.set_volume(cur)

    def _maybe_trigger_thunder(self, weather_type: WeatherType, lightning_flash: float):
        """Fire a one-shot thunder crack when a lightning flash starts."""
        if weather_type != WeatherType.THUNDERSTORM:
            self._last_flash_level = 0.0
            return

        # Detect rising edge: flash crossed threshold from below
        if (self._last_flash_level < self._thunder_threshold and
                lightning_flash >= self._thunder_threshold and
                self._thunder is not None):

            # Small random delay variation already baked into the sound,
            # but add slight volume randomisation for realism
            vol = random.uniform(0.5, 1.0)
            ch = self._thunder_channels[self._thunder_ch_idx % len(self._thunder_channels)]
            self._thunder_ch_idx += 1
            ch.set_volume(vol)
            ch.play(self._thunder)

        self._last_flash_level = lightning_flash

    def _load_or_generate_sounds(self) -> dict:
        """Return a dict of layer_name → pygame.mixer.Sound, generating WAVs if needed."""
        generators = {
            'hum':        lambda: _generate_hum_v2(LOOP_SECS),
            'wind':       lambda: _generate_wind(LOOP_SECS),
            'rain':       lambda: _generate_rain(LOOP_SECS),
            'rain_heavy': None,   # downloaded real file, no fallback generator
            'rumble':     lambda: _generate_rumble(LOOP_SECS),
            'thunder':    lambda: _generate_thunder_crack(THUNDER_SECS),
        }
        sounds = {}
        for name, gen_fn in generators.items():
            fpath = os.path.join(ASSETS_AUDIO, _FILE_NAMES[name])
            if not os.path.exists(fpath):
                print(f"[AmbientSound] Generating {_FILE_NAMES[name]}…")
                samples = gen_fn()
                _write_wav(fpath, samples)
            try:
                sounds[name] = pygame.mixer.Sound(fpath)
            except Exception as e:
                print(f"[AmbientSound] WARNING – could not load {fpath}: {e}")
        return sounds
