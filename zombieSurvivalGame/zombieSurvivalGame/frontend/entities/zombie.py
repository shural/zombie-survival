"""
Zombie entity.

Visually identical to the Player but rendered in red (COLOR_ZOMBIE).
Movement is driven by an A* path computed by ZombieSpawner.

Combat:
  Zombies have HP (max 100).  Only vital-spot hits ("crits") deal damage;
  body shots deal ZERO damage — this is by design for the hardcore feel.
  call take_shot(crit_chance, crit_damage) each time a bullet connects.
"""

import math
import random
import pygame
import pygame.gfxdraw
from shared.constants import COLOR_ZOMBIE, PLAYER_RADIUS
from frontend.collision.collider import CircleCollider


ZOMBIE_SPEED       = 120   # pixels per second
WAYPOINT_TOLERANCE = 20    # distance at which a waypoint is considered reached
ZOMBIE_MAX_HP      = 100   # hit points; only crit shots reduce this
DEATH_ANIM_DUR     = 0.35  # seconds for the death-burst fade-out


class Zombie:
    def __init__(self, x: float, y: float):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0              # radians; 0 = pointing right
        self.path: list[tuple[float, float]] = []  # remaining A* waypoints

        # ---- Combat state ----
        self.hp: int     = ZOMBIE_MAX_HP
        self.max_hp: int = ZOMBIE_MAX_HP
        self.dead: bool  = False

        # Death animation timer (counts down from DEATH_ANIM_DUR → 0)
        self._death_timer: float = 0.0

    # ------------------------------------------------------------------ #
    #  Collision                                                           #
    # ------------------------------------------------------------------ #

    def get_collider(self) -> CircleCollider:
        return CircleCollider(self.x, self.y, PLAYER_RADIUS)

    # ------------------------------------------------------------------ #
    #  Combat                                                              #
    # ------------------------------------------------------------------ #

    def take_shot(self, crit_chance: float, crit_damage: int) -> str:
        """
        Called when a bullet ray intersects this zombie.

        Returns:
          "crit" — vital hit → inflicted crit_damage (may have killed zombie)
          "miss" — body shot → 0 damage (bullet connected but missed vitals)
        """
        if self.dead:
            return "miss"

        if random.random() < crit_chance:
            # Vital hit!
            self.hp -= crit_damage
            if self.hp <= 0:
                self.hp = 0
                self._start_death()
            return "crit"
        else:
            return "miss"

    def _start_death(self):
        """Trigger the death animation; actual removal is done by ZombieSpawner."""
        self.dead = True
        self._death_timer = DEATH_ANIM_DUR

    # ------------------------------------------------------------------ #
    #  Movement                                                            #
    # ------------------------------------------------------------------ #

    def follow_path(self, dt: float):
        """Advance the zombie along its current path."""
        if not self.path:
            return

        # Target the next waypoint
        tx, ty = self.path[0]
        dx = tx - self.x
        dy = ty - self.y
        dist = math.hypot(dx, dy)

        if dist < WAYPOINT_TOLERANCE:
            # Reached this waypoint — pop it and continue
            self.path.pop(0)
            return

        # Move toward waypoint
        nx = dx / dist
        ny = dy / dist
        self.x += nx * ZOMBIE_SPEED * dt
        self.y += ny * ZOMBIE_SPEED * dt

        # Face the direction of travel
        self.angle = math.atan2(ny, nx)

    # ------------------------------------------------------------------ #
    #  Update                                                              #
    # ------------------------------------------------------------------ #

    def update(self, dt: float):
        """Tick timers. Returns True while the zombie should stay alive in the list."""
        if self.dead and self._death_timer > 0:
            self._death_timer = max(0.0, self._death_timer - dt)

    @property
    def should_remove(self) -> bool:
        """True once the death animation has finished."""
        return self.dead and self._death_timer <= 0.0

    # ------------------------------------------------------------------ #
    #  Rendering                                                           #
    # ------------------------------------------------------------------ #

    def draw(self, surface, camera):
        screen_x, screen_y = camera.apply(self.x, self.y)
        pos_x = int(screen_x)
        pos_y = int(screen_y)
        s = camera.scale   # zoom-out factor (1.0 = normal, < 1 = scoped)
        scaled_r = max(1, int(PLAYER_RADIUS * s))

        if self.dead:
            # ---- Death burst: expanding fading red ring ----
            t = 1.0 - (self._death_timer / DEATH_ANIM_DUR)  # 0 → 1
            burst_r = max(1, int((PLAYER_RADIUS + PLAYER_RADIUS * 2.0 * t) * s))
            alpha   = int(255 * (1.0 - t))
            if alpha > 0 and burst_r > 0:
                # Filled red circle fades out
                _draw_circle_alpha(
                    surface, (220, 30, 30, alpha), pos_x, pos_y, burst_r
                )
                # Bright white core flash
                core_r = max(1, int(PLAYER_RADIUS * 0.6 * (1.0 - t) * s))
                _draw_circle_alpha(
                    surface, (255, 200, 200, alpha), pos_x, pos_y, core_r
                )
            return   # don't draw the normal body during death

        # ---- Normal body ----
        body_color = COLOR_ZOMBIE

        # Hollow circle body
        thickness = max(1, int(5 * s))
        for i in range(thickness):
            r = scaled_r - i
            if r > 0:
                pygame.gfxdraw.aacircle(surface, pos_x, pos_y, r, body_color)

        # Directional triangle pointer
        tip_dist   = (PLAYER_RADIUS + PLAYER_RADIUS * 0.5) * s
        base_dist  = (PLAYER_RADIUS + PLAYER_RADIUS * 0.1) * s
        half_width =  PLAYER_RADIUS * 0.4 * s

        tip_x = screen_x + math.cos(self.angle) * tip_dist
        tip_y = screen_y + math.sin(self.angle) * tip_dist

        b1_x = screen_x + math.cos(self.angle) * base_dist + math.cos(self.angle - math.pi / 2) * half_width
        b1_y = screen_y + math.sin(self.angle) * base_dist + math.sin(self.angle - math.pi / 2) * half_width

        b2_x = screen_x + math.cos(self.angle) * base_dist + math.cos(self.angle + math.pi / 2) * half_width
        b2_y = screen_y + math.sin(self.angle) * base_dist + math.sin(self.angle + math.pi / 2) * half_width

        points = [(int(tip_x), int(tip_y)), (int(b1_x), int(b1_y)), (int(b2_x), int(b2_y))]
        pygame.gfxdraw.aapolygon(surface, points, body_color)
        pygame.gfxdraw.filled_polygon(surface, points, body_color)



# ---------------------------------------------------------------------------
# Drawing helper (local copy so zombie.py has no circular import)
# ---------------------------------------------------------------------------

def _draw_circle_alpha(surface, color, cx, cy, radius):
    if radius <= 0:
        return
    d = radius * 2
    tmp = pygame.Surface((d, d), pygame.SRCALPHA)
    pygame.draw.circle(tmp, color, (radius, radius), radius)
    surface.blit(tmp, (cx - radius, cy - radius))
