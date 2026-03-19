"""
gun_effects.py — Short-lived visual effects for firearm discharge.

Managed by GunEffects which is updated and drawn once per frame in main.py.

Effects
-------
_Bullet            : physical projectile that travels at bullet_speed px/s.
                     Draws a bright capsule head + fading wake trail.
                     Stops when it reaches the precomputed wall-hit distance.
_MuzzleFlash       : layered polygon fireball at the muzzle, fades with t^0.35 decay.
_HitMarker         : brief world-space hit feedback.
                     'crit' → blood spray fan + spawns _BloodParticles.
                     'miss' → small grey ring (bullet connected, but missed vitals).
_BloodParticle     : physics-based blood droplet — gravity, drag, shrinks over time.
                     On landing it registers a blood decal in BloodDecalManager.
BloodDecalManager  : persistent ground-layer stains that slowly fade to ~60 alpha.
"""

import pygame
import math
import random


# ---------------------------------------------------------------------------
# Bullet (physical projectile)
# ---------------------------------------------------------------------------

_TRAIL_LEN = 10   # number of past positions kept for the wake trail


class _Bullet:
    """
    A real moving projectile.

    Each frame it advances by  speed × dt  world-pixels along *angle*.
    It stops and becomes inactive once *traveled* reaches *max_dist*
    (the precomputed hitscan wall-hit distance).

    Draws:
      • Wake trail: last N world positions, each as a fading bright dot.
      • Bullet head: short bright capsule (drawn as two overlapping lines).
    """

    def __init__(
        self,
        wx:       float, wy:    float,
        angle:    float,
        speed:    float,
        max_dist: float,
    ):
        self.wx, self.wy = wx, wy
        self.angle       = angle
        self.vx          = math.cos(angle) * speed
        self.vy          = math.sin(angle) * speed
        self.speed       = speed
        self.max_dist    = max_dist
        self.traveled    = 0.0
        self.alive       = True
        # Circular trail buffer: list of (wx, wy)
        self.trail: list[tuple[float, float]] = [(wx, wy)]

    def update(self, dt: float) -> None:
        if not self.alive:
            return
        step = self.speed * dt
        remaining = self.max_dist - self.traveled
        actual = min(step, remaining)
        self.wx      += self.vx / self.speed * actual
        self.wy      += self.vy / self.speed * actual
        self.traveled += actual
        self.trail.append((self.wx, self.wy))
        if len(self.trail) > _TRAIL_LEN:
            self.trail.pop(0)
        if self.traveled >= self.max_dist:
            self.alive = False

    def draw(self, surface: pygame.Surface, camera) -> None:
        if len(self.trail) < 1:
            return

        n = len(self.trail)

        # Wake trail — older positions are more faded
        for i, (tw, ty_w) in enumerate(self.trail[:-1]):
            fade = (i + 1) / n           # 0 → oldest, 1 → newest
            a    = int(fade ** 2 * 160)  # quadratic fade; dim tail
            if a <= 0:
                continue
            sx, sy = camera.apply(tw, ty_w)
            r = max(1, int(fade * 3))
            _draw_circle_alpha(surface, (255, 230, 140, a), int(sx), int(sy), r)

        # Bullet head — bright capsule along travel direction
        hx, hy = camera.apply(self.wx, self.wy)
        ca, sa  = math.cos(self.angle), math.sin(self.angle)
        tail_sx = hx - ca * 7
        tail_sy = hy - sa * 7
        tip_sx  = hx + ca * 7
        tip_sy  = hy + sa * 7

        # Outer glow
        _draw_aa_line(surface, (255, 200, 80, 140),
                      (tail_sx, tail_sy), (tip_sx, tip_sy), width=4)
        # Core
        _draw_aa_line(surface, (255, 255, 220, 255),
                      (tail_sx, tail_sy), (tip_sx, tip_sy), width=2)
        # Bright centre
        _draw_aa_line(surface, (255, 255, 255, 255),
                      (tail_sx, tail_sy), (tip_sx, tip_sy), width=1)



# ---------------------------------------------------------------------------
# BloodDecalManager  (persistent ground-layer blood stains)
# ---------------------------------------------------------------------------

_DECAL_FADE_START  = 200    # initial alpha
_DECAL_FADE_STOP   =  55    # stop fading here — permanent dark stain
_DECAL_FADE_RATE   =  18    # alpha units per second


class BloodDecalManager:
    """
    Stores and draws persistent blood stains on the ground layer.

    Stains fade from _DECAL_FADE_START down to _DECAL_FADE_STOP, then hold.
    Call draw() in Layer 2 (before entities) so stains appear on the ground.
    """

    def __init__(self):
        # Each entry: [wx, wy, radius, alpha]
        self._stains: list[list] = []

    def add(self, wx: float, wy: float, radius: int) -> None:
        """Register a new blood stain at world position (wx, wy)."""
        self._stains.append([wx, wy, radius, float(_DECAL_FADE_START)])

    def update(self, dt: float) -> None:
        for s in self._stains:
            if s[3] > _DECAL_FADE_STOP:
                s[3] = max(_DECAL_FADE_STOP, s[3] - _DECAL_FADE_RATE * dt)

    def draw(self, surface: pygame.Surface, camera) -> None:
        s = camera.scale
        for s_entry in self._stains:
            wx, wy, r, alpha = s_entry
            sx, sy = camera.apply(wx, wy)
            cx, cy = int(sx), int(sy)
            a = int(alpha)
            sr = max(1, int(r * s))
            if a > 0 and sr > 0:
                _draw_circle_alpha(surface, (100, 4, 4, a), cx, cy, sr)
                inner = max(1, sr * 2 // 3)
                _draw_circle_alpha(surface, (60, 2, 2, min(255, a + 40)), cx, cy, inner)


# ---------------------------------------------------------------------------
# _BloodParticle  (physics-based flying droplet)
# ---------------------------------------------------------------------------

_GRAVITY    = 340.0   # world-px / s²  (top-down tweak: gives arc feel)
_DRAG       = 0.88    # velocity multiplier per second (exponential drag)
_PART_LIFE  = 0.55    # max lifetime of a particle in seconds


class _BloodParticle:
    """
    A single blood droplet spawned on zombie hit.

    Physics (top-down view approximation):
      - Initial velocity: bullet-forward direction ± random spread.
      - A vertical-like gravity component is applied along the world-y axis
        to simulate the droplet arcing and decelerating.
      - The particle shrinks linearly and darkens with age.
      - When it expires (age >= life) it registers a stain in BloodDecalManager.
    """

    def __init__(
        self,
        wx: float, wy: float,
        vx: float, vy: float,
        radius: int,
        decal_mgr: BloodDecalManager,
    ):
        self.wx, self.wy = wx, wy
        self.vx, self.vy = vx, vy
        self.radius      = radius
        self._decal_mgr  = decal_mgr
        self.life        = random.uniform(_PART_LIFE * 0.6, _PART_LIFE)
        self.age         = 0.0
        self.alive       = True

    def update(self, dt: float) -> None:
        if not self.alive:
            return
        self.age += dt
        # Drag
        drag = _DRAG ** dt
        self.vx *= drag
        self.vy *= drag
        # Gravity (world-y axis only → gives arc in top-down)
        self.vy += _GRAVITY * dt
        # Move
        self.wx += self.vx * dt
        self.wy += self.vy * dt
        if self.age >= self.life:
            self.alive = False
            # Stain starts at the same radius as the particle so it looks like
            # the droplet simply hit the ground without a visual pop.
            self._decal_mgr.add(self.wx, self.wy, self.radius)

    def draw(self, surface: pygame.Surface, camera) -> None:
        if not self.alive:
            return
        t = self.age / self.life
        fade_start = 0.85
        if t < fade_start:
            a = 230
        else:
            a = int(230 * (1.0 - (t - fade_start) / (1.0 - fade_start)))
        if a <= 0:
            return
        r = max(1, int(self.radius * camera.scale))
        sx, sy = camera.apply(self.wx, self.wy)
        _draw_circle_alpha(surface, (130, 5, 8, a), int(sx), int(sy), r)


# ---------------------------------------------------------------------------
# HitMarker
# ---------------------------------------------------------------------------

_CRIT_DUR = 0.55   # seconds the blood spray lasts

_MISS_DUR = 0.30   # seconds the miss ring lasts


class _HitMarker:
    """
    Short-lived world-space hit indicator.

    kind == 'crit': central burst flash + physics blood particles only
                    (no static polygon fans — particles carry all visual weight).
    kind == 'miss': small grey ring — bullet connected but missed vitals.
    """

    def __init__(
        self,
        wx: float, wy: float,
        kind: str,
        angle: float = 0.0,
        decal_mgr: BloodDecalManager | None = None,
    ):
        self.wx   = wx
        self.wy   = wy
        self.kind = kind
        self.age  = 0.0
        self.dur  = _CRIT_DUR if kind == "crit" else _MISS_DUR

        # ---- Spawn physics blood particles (crit only) ----
        self._particles: list[_BloodParticle] = []
        if kind == "crit" and decal_mgr is not None:
            _spawn_blood_particles(self._particles, wx, wy, angle, decal_mgr)

    @property
    def alive(self) -> bool:
        return self.age < self.dur or any(p.alive for p in self._particles)

    def update(self, dt: float) -> None:
        """Tick particles."""
        for p in self._particles:
            p.update(dt)
        self._particles = [p for p in self._particles if p.alive]

    @property
    def _t(self) -> float:
        """Normalised age: 0 → 1."""
        return min(1.0, self.age / self.dur)

    def draw(self, surface: pygame.Surface, camera) -> None:
        """Draw non-particle hit feedback onto surface (emissive/particle layer)."""
        t  = self._t
        sx, sy = camera.apply(self.wx, self.wy)
        cx, cy = int(sx), int(sy)

        if self.kind == "crit":
            # ---- Central burst flash (first 30% only) ----
            # This is emissive / self-illuminating, so it belongs on particle_surface.
            if t < 0.30:
                core_fi = 1.0 - t / 0.30
                core_a  = int(core_fi ** 0.45 * 255)
                core_r  = int(22 * core_fi) + 5
                _draw_circle_alpha(surface, (255, 40, 40, core_a), cx, cy, core_r)
                _draw_circle_alpha(surface, (255, 210, 210, int(core_a * 0.50)),
                                   cx, cy, max(2, core_r // 2))
            # NOTE: blood particles are drawn by GunEffects.draw_blood_particles()
            #       on the regular screen surface to avoid BLEND_RGBA_ADD brightening.

        else:  # 'miss'
            # ---- Subtle grey ring: bullet hit but no damage ----
            fade_t = max(0.0, (t - 0.20) / 0.80)
            fi     = (1.0 - fade_t) ** 0.55
            ring_r = int(5 + 10 * t)
            alpha  = int(fi * 90)
            if alpha > 0 and ring_r > 1:
                _draw_circle_alpha(surface, (180, 180, 180, alpha), cx, cy, ring_r)
                if ring_r > 2:
                    _draw_circle_alpha(surface, (0, 0, 0, 0), cx, cy, ring_r - 2)

    def draw_particles(self, surface: pygame.Surface, camera) -> None:
        """Draw physics blood particles onto *surface* with normal blending."""
        for p in self._particles:
            p.draw(surface, camera)


# ---------------------------------------------------------------------------
# MuzzleFlash
# ---------------------------------------------------------------------------

class _MuzzleFlash:
    """
    Visual muzzle-flash rendered as a cluster of tapered flame petals.

    Each petal is a filled triangle pointing outward from the muzzle at a
    specific angle relative to the barrel direction.  7 petals form:
      • 1 primary forward lobe (longest, brightest)
      • 2 secondary side lobes (±~20°)
      • 2 tertiary far lobes  (±~35°)
      • 2 near-perpendicular wisps (±~85°, very short)

    Per-shot randomisation: each petal gets an independent length scale
    factor [0.8–1.2] and an overall angle wobble [±7°].

    Intensity decays as  (1 - t)^0.35 — fast start, slow tail.
    """

    # (angle_offset_rad, length_mult, width_mult, RGB, alpha_factor)
    # Angle spread: primary + secondary at ±28° + tertiary at ±55° + wisps at ±88°
    _PETALS = [
        ( 0.00, 1.00, 0.11, (255, 230,  80), 0.95),  # primary — forward spike
        ( 0.31, 0.55, 0.08, (255, 160,  30), 0.80),  # upper side  (±18°)
        (-0.31, 0.55, 0.08, (255, 160,  30), 0.80),  # lower side  (±18°)
        ( 0.58, 0.28, 0.05, (240, 100,  15), 0.70),  # far upper   (±33°)
        (-0.58, 0.28, 0.05, (240, 100,  15), 0.70),  # far lower   (±33°)
    ]

    def __init__(self, wx: float, wy: float, angle: float, duration: float):
        self.wx, self.wy  = wx, wy
        self.angle        = angle
        self.duration     = duration
        self.age          = 0.0

        self.core_r       = random.uniform(4.0, 7.0)
        # Larger absolute base length for a more impactful flash
        self.base_len     = random.uniform(70.0, 95.0)
        self.angle_offset = random.uniform(-0.10, 0.10)
        self.petal_scales = [random.uniform(0.80, 1.20) for _ in self._PETALS]


    @property
    def intensity(self) -> float:
        if self.duration <= 0:
            return 0.0
        t = min(1.0, self.age / self.duration)
        return (1.0 - t) ** 0.35

    def draw(self, surface: pygame.Surface, camera) -> None:
        fi = self.intensity
        if fi <= 0.0:
            return

        sx, sy = camera.apply(self.wx, self.wy)
        cx, cy = int(sx), int(sy)
        a      = self.angle + self.angle_offset

        # ---- Flame petals (no background glow — keeps shape readable) ----
        base = self.base_len * fi
        for i, (ang_off, len_m, wid_m, col, alpha_f) in enumerate(self._PETALS):
            petal_len = base * len_m * self.petal_scales[i]
            petal_wid = max(1.5, base * wid_m)
            petal_a   = int(fi * 255 * alpha_f)
            if petal_a > 0 and petal_len > 1.0:
                _draw_petal(surface, cx, cy, a + ang_off,
                            petal_len, petal_wid, col, petal_a)

        # ---- Hot white core ----
        core_a = int(fi * 255)
        if core_a > 0:
            r = max(1, int(self.core_r * fi))
            _draw_circle_alpha(surface, (255, 255, 250, core_a), cx, cy, r)


# ---------------------------------------------------------------------------
# GunEffects manager
# ---------------------------------------------------------------------------

class GunEffects:
    """
    Collects and renders short-lived gun visual effects.

    Usage (main.py):
        gun_effects = GunEffects()
        # on fire:
        gun_effects.add_tracer(start_world, end_world, duration)
        gun_effects.add_muzzle_flash(wx, wy, angle, duration)
        # every frame:
        gun_effects.update(dt)
        gun_effects.draw(screen, camera)
    """

# ---------------------------------------------------------------------------
# Helper: spawn blood particles from a hit point
# ---------------------------------------------------------------------------

def _spawn_blood_particles(
    out: list,
    wx: float, wy: float,
    angle: float,
    decal_mgr: BloodDecalManager,
) -> None:
    """
    Spawn 18–28 blood droplets at (wx, wy).

    ~65 % fly in the exit cone (forward ±65°),
    ~35 % fly backward ±45° (entry blowback).

    Particles are the sole visual representation of the blood spray
    (no polygon fans), so count and speed are tuned for full coverage.
    """
    n_total = random.randint(18, 28)
    n_exit  = int(n_total * 0.65)

    for i in range(n_total):
        if i < n_exit:
            # Forward exit cone — high speed, wide spread
            spread = random.uniform(-math.radians(65), math.radians(65))
            a      = angle + spread
            speed  = random.uniform(120, 340)
        else:
            # Backward blowback — lower speed
            spread = random.uniform(-math.radians(45), math.radians(45))
            a      = angle + math.pi + spread
            speed  = random.uniform(60, 160)

        vx = math.cos(a) * speed
        vy = math.sin(a) * speed
        r  = random.randint(2, 6)
        out.append(_BloodParticle(wx, wy, vx, vy, r, decal_mgr))


class GunEffects:
    """
    Collects and renders short-lived gun visual effects.

    Usage (main.py):
        gun_effects = GunEffects()
        # on fire:
        gun_effects.add_bullet(pos_world, angle, speed, max_dist)
        gun_effects.add_muzzle_flash(pos_world, angle, duration)
        # every frame:
        gun_effects.update(dt)
        gun_effects.draw(particle_surface, camera)     # emissive layer
        blood_decals.draw(screen, camera)              # ground layer (Layer 2)
        blood_decals.update(dt)
    """

    def __init__(self):
        self._bullets: list[_Bullet]        = []
        self._flashes: list[_MuzzleFlash]   = []
        self._markers: list[_HitMarker]     = []
        self.blood_decals = BloodDecalManager()  # public: drawn in Layer 2 by main.py

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_bullet(
        self,
        pos_world: tuple[float, float],
        angle:     float,
        speed:     float,
        max_dist:  float,
    ) -> None:
        """Spawn a physical bullet projectile (world coordinates)."""
        wx, wy = pos_world
        self._bullets.append(_Bullet(wx, wy, angle, speed, max_dist))

    def add_muzzle_flash(
        self,
        pos_world: tuple[float, float],
        angle:     float,
        duration:  float = 0.08,
    ) -> None:
        """Spawn a muzzle flash fireball at *pos_world* pointing in *angle* (radians)."""
        wx, wy = pos_world
        self._flashes.append(_MuzzleFlash(wx, wy, angle, duration))

    def add_hit_marker(
        self,
        world_pos: tuple[float, float],
        kind: str,
        angle: float = 0.0,
    ) -> None:
        """Spawn a hit marker at *world_pos*.
        kind='crit' or 'miss'; angle is the bullet's fire angle in radians."""
        wx, wy = world_pos
        self._markers.append(_HitMarker(wx, wy, kind, angle, self.blood_decals))

    def update(self, dt: float) -> None:
        """Advance all effects; discard expired ones."""
        for b in self._bullets:
            if b.alive:
                b.update(dt)
            elif b.trail:
                # Drain trail so it visually fades out after impact
                b.trail.pop(0)
        for f in self._flashes:
            f.age += dt
        for m in self._markers:
            m.age += dt
            m.update(dt)    # tick blood particles inside the marker
        self.blood_decals.update(dt)
        self._bullets = [b for b in self._bullets if b.alive or b.trail]
        self._flashes = [f for f in self._flashes if f.intensity > 0.0]
        self._markers = [m for m in self._markers if m.alive]

    def draw(self, surface: pygame.Surface, camera) -> None:
        """Render emissive effects onto *surface* (particle_surface, BLEND_RGBA_ADD).

        Does NOT draw blood particles — call draw_blood_particles() separately
        on the regular screen surface so colours are not distorted by additive blend.
        """
        # Hit markers: only the central burst flash (emissive)
        for m in self._markers:
            m.draw(surface, camera)
        # Muzzle flashes
        for f in self._flashes:
            f.draw(surface, camera)
        # Bullets on top
        for b in self._bullets:
            b.draw(surface, camera)

    def draw_blood_particles(self, surface: pygame.Surface, camera) -> None:
        """Draw blood particles onto *surface* with NORMAL blending (Layer 2 / screen).

        Call this on the plain screen surface BEFORE the emissive layer so that
        dark red tones are not washed out by BLEND_RGBA_ADD.
        """
        for m in self._markers:
            m.draw_particles(surface, camera)



# ---------------------------------------------------------------------------
# Drawing primitives
# ---------------------------------------------------------------------------

def _draw_poly_alpha(
    surface: pygame.Surface,
    color: tuple,
    points: list[tuple[int, int]],
) -> None:
    """Draw a filled polygon with per-pixel alpha onto *surface* (SRCALPHA)."""
    if len(points) < 3:
        return
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    sw, sh = surface.get_size()
    min_x = max(0, min(xs) - 1)
    min_y = max(0, min(ys) - 1)
    max_x = min(sw, max(xs) + 2)
    max_y = min(sh, max(ys) + 2)
    if max_x <= min_x or max_y <= min_y:
        return
    r, g, b, a = color[0], color[1], color[2], color[3]
    tmp = pygame.Surface((max_x - min_x, max_y - min_y), pygame.SRCALPHA)
    local_pts = [(p[0] - min_x, p[1] - min_y) for p in points]
    pygame.draw.polygon(tmp, (r, g, b, a), local_pts)
    surface.blit(tmp, (min_x, min_y))


def _draw_petal(
    surface: pygame.Surface,
    cx: int, cy: int,
    angle: float,
    length: float,
    width: float,
    color: tuple,
    alpha: int,
) -> None:
    """
    Draw a single tapered flame petal as a filled triangle.

    The triangle has its base centred at (cx, cy) (width across) and its
    tip at (cx + cos(angle)*length, cy + sin(angle)*length).
    """
    if length < 1.0 or width < 0.5 or alpha <= 0:
        return

    cos_a, sin_a = math.cos(angle), math.sin(angle)
    # Perpendicular direction for the base width
    perp_cos = -sin_a
    perp_sin  =  cos_a

    tip_x  = cx + cos_a * length
    tip_y  = cy + sin_a * length
    base1x = cx + perp_cos * width
    base1y = cy + perp_sin * width
    base2x = cx - perp_cos * width
    base2y = cy - perp_sin * width

    pts = [
        (int(tip_x),  int(tip_y)),
        (int(base1x), int(base1y)),
        (int(base2x), int(base2y)),
    ]

    # Bounding box for the minimal temp surface
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    sw, sh = surface.get_size()
    min_x = max(0, min(xs) - 1)
    min_y = max(0, min(ys) - 1)
    max_x = min(sw, max(xs) + 2)
    max_y = min(sh, max(ys) + 2)
    if max_x <= min_x or max_y <= min_y:
        return

    tmp = pygame.Surface((max_x - min_x, max_y - min_y), pygame.SRCALPHA)
    r, g, b = color[0], color[1], color[2]
    local_pts = [(p[0] - min_x, p[1] - min_y) for p in pts]
    pygame.draw.polygon(tmp, (r, g, b, alpha), local_pts)
    surface.blit(tmp, (min_x, min_y))


def _draw_circle_alpha(
    surface: pygame.Surface,
    color: tuple,
    cx: int, cy: int,
    radius: int,
) -> None:
    """Draw a filled circle with per-pixel alpha onto *surface*."""
    if radius <= 0:
        return
    d = radius * 2
    tmp = pygame.Surface((d, d), pygame.SRCALPHA)
    r, g, b, a = color[0], color[1], color[2], color[3]
    pygame.draw.circle(tmp, (r, g, b, a), (radius, radius), radius)
    surface.blit(tmp, (cx - radius, cy - radius))


def _draw_ellipse_alpha(
    surface: pygame.Surface,
    color:   tuple,
    cx: int, cy: int,
    angle: float,
    w_r: int, h_r: int,
) -> None:
    """
    Draw a filled, rotated ellipse with alpha ADD blending.
    The ellipse is elongated along *angle* with half-widths (w_r, h_r).
    """
    if w_r <= 0 or h_r <= 0:
        return

    # Draw unrotated ellipse into a temp surface, then rotate
    tmp_w, tmp_h = h_r * 2 + 4, h_r * 2 + 4
    tmp = pygame.Surface((tmp_w, tmp_h), pygame.SRCALPHA)
    r, g, b, a = color[0], color[1], color[2], color[3]
    rect = pygame.Rect(tmp_w // 2 - w_r, tmp_h // 2 - h_r, w_r * 2, h_r * 2)
    pygame.draw.ellipse(tmp, (r, g, b, a), rect)

    # Rotate so elongation points along *angle*
    # pygame rotates CCW in degrees; angle=0 means right (east), so subtract 90°
    deg = -(math.degrees(angle) - 90.0)
    rotated = pygame.transform.rotate(tmp, deg)
    rw, rh = rotated.get_size()
    surface.blit(rotated, (cx - rw // 2, cy - rh // 2))


def _draw_aa_line(
    surface: pygame.Surface,
    color:   tuple,
    p1:      tuple[float, float],
    p2:      tuple[float, float],
    width:   int = 1,
) -> None:
    """Draw an anti-aliased line with alpha using a temporary SRCALPHA surface."""
    x1, y1 = int(p1[0]), int(p1[1])
    x2, y2 = int(p2[0]), int(p2[1])

    min_x = min(x1, x2) - width - 1
    min_y = min(y1, y2) - width - 1
    max_x = max(x1, x2) + width + 2
    max_y = max(y1, y2) + width + 2

    sw, sh = surface.get_size()
    min_x = max(0, min_x); min_y = max(0, min_y)
    max_x = min(sw, max_x); max_y = min(sh, max_y)
    if max_x <= min_x or max_y <= min_y:
        return

    tmp = pygame.Surface((max_x - min_x, max_y - min_y), pygame.SRCALPHA)
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 255
    lx1, ly1 = x1 - min_x, y1 - min_y
    lx2, ly2 = x2 - min_x, y2 - min_y

    if width == 1:
        pygame.draw.aaline(tmp, (r, g, b, a), (lx1, ly1), (lx2, ly2))
    else:
        pygame.draw.line(tmp, (r, g, b, a), (lx1, ly1), (lx2, ly2), width)

    surface.blit(tmp, (min_x, min_y))
