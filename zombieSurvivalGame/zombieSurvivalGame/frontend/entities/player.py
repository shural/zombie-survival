import math
import pygame
import pygame.gfxdraw
from shared.constants import COLOR_PLAYER, PLAYER_RADIUS
from frontend.collision.collider import CircleCollider
from frontend.inventory.inventory import Inventory

class Player:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.angle = 0.0  # in radians, 0 is pointing right
        self.inventory = Inventory()

    def get_collider(self) -> CircleCollider:
        """Return a CircleCollider representing this player's collision shape."""
        return CircleCollider(self.x, self.y, PLAYER_RADIUS)

    @property
    def right_hand_pos(self) -> tuple:
        """
        World-space position of the player's right hand.

        Uses the same FORWARD / SIDE offsets as draw() so the light / bullet
        origin visually matches the held-item sprite position.
        """
        FORWARD = PLAYER_RADIUS * 1.4
        SIDE    = PLAYER_RADIUS * 0.8
        right_angle = self.angle + math.pi / 2
        hx = self.x + math.cos(self.angle) * FORWARD + math.cos(right_angle) * SIDE
        hy = self.y + math.sin(self.angle) * FORWARD + math.sin(right_angle) * SIDE
        return hx, hy

    def draw(self, surface, camera):
        # Apply camera offset to world position to get screen position
        screen_x, screen_y = camera.apply(self.x, self.y)
        s = camera.scale   # zoom-out scale factor (1.0 = normal, < 1 = scoped)

        pos_x = int(screen_x)
        pos_y = int(screen_y)

        # Scaled radius for all drawing
        scaled_r = max(1, int(PLAYER_RADIUS * s))

        # 0. Draw held item sprite BEHIND the player circle (so it tucks under)
        held = self.inventory.held_item
        if held is not None:
            from frontend.inventory.item_sprites import get_sprite, get_display_size
            base_size = get_display_size(held.item_type)
            ITEM_SIZE = max(4, int(base_size * s))   # scale sprite with zoom
            # Position: bow goes straight ahead; guns go forward + right
            from shared.item import ItemType as _IT
            if held.item_type == _IT.COMPOUND_BOW:
                # Center the bow directly in front of the player
                FORWARD = PLAYER_RADIUS * 1.8 * s
                item_cx = screen_x + math.cos(self.angle) * FORWARD
                item_cy = screen_y + math.sin(self.angle) * FORWARD
            else:
                FORWARD     = PLAYER_RADIUS * 1.4 * s   # scaled offsets
                SIDE        = PLAYER_RADIUS * 0.8 * s
                right_angle = self.angle + math.pi / 2
                item_cx = (screen_x
                           + math.cos(self.angle)  * FORWARD
                           + math.cos(right_angle) * SIDE)
                item_cy = (screen_y
                           + math.sin(self.angle)  * FORWARD
                           + math.sin(right_angle) * SIDE)

            sprite  = get_sprite(held.item_type, ITEM_SIZE)
            deg     = -math.degrees(self.angle)
            rotated = pygame.transform.rotate(sprite, deg)
            rw, rh  = rotated.get_size()
            surface.blit(rotated, (int(item_cx) - rw // 2, int(item_cy) - rh // 2))

            # Draw installed attachment sprites on top of the gun sprite
            if held.attachments:
                from shared.mod_config import get_mod_slots
                from shared.item import ItemType as _IT
                slots = {sd["id"]: sd for sd in get_mod_slots(held.item_type)}
                for slot_id, att_val in held.attachments.items():
                    slot_def = slots.get(slot_id)
                    if slot_def is None:
                        continue
                    rx, ry = slot_def["rel_pos"]
                    # Scale factor: rel_pos ±0.5 maps to ±12.5% of ITEM_SIZE,
                    # keeping the attachment snug against the gun body.
                    ATTACH_SCALE = 0.20
                    lx = rx * ITEM_SIZE * ATTACH_SCALE
                    ly = ry * ITEM_SIZE * ATTACH_SCALE
                    cos_a = math.cos(self.angle)
                    sin_a = math.sin(self.angle)
                    ox =  lx * cos_a - ly * sin_a
                    oy =  lx * sin_a + ly * cos_a
                    att_type  = _IT(att_val)
                    att_size  = max(4, int(get_display_size(att_type) * 0.45 * s))
                    att_spr   = get_sprite(att_type, att_size)
                    att_rot   = pygame.transform.rotate(att_spr, deg)
                    aw, ah    = att_rot.get_size()
                    surface.blit(att_rot, (int(item_cx + ox) - aw // 2,
                                           int(item_cy + oy) - ah // 2))

        # 1. Draw the hollow circle for the player body with anti-aliasing
        thickness = max(1, int(5 * s))
        for i in range(thickness):
            r = scaled_r - i
            if r > 0:
                pygame.gfxdraw.aacircle(surface, pos_x, pos_y, r, COLOR_PLAYER)

        # 2. Draw the directional triangle pointer
        tip_dist   = (PLAYER_RADIUS + PLAYER_RADIUS * 0.5) * s
        base_dist  = (PLAYER_RADIUS + PLAYER_RADIUS * 0.1) * s
        half_width =  PLAYER_RADIUS * 0.4 * s

        tip_x = screen_x + math.cos(self.angle) * tip_dist
        tip_y = screen_y + math.sin(self.angle) * tip_dist

        b1_x = screen_x + math.cos(self.angle) * base_dist + math.cos(self.angle - math.pi/2) * half_width
        b1_y = screen_y + math.sin(self.angle) * base_dist + math.sin(self.angle - math.pi/2) * half_width

        b2_x = screen_x + math.cos(self.angle) * base_dist + math.cos(self.angle + math.pi/2) * half_width
        b2_y = screen_y + math.sin(self.angle) * base_dist + math.sin(self.angle + math.pi/2) * half_width

        points = [(int(tip_x), int(tip_y)), (int(b1_x), int(b1_y)), (int(b2_x), int(b2_y))]
        pygame.gfxdraw.aapolygon(surface, points, COLOR_PLAYER)
        pygame.gfxdraw.filled_polygon(surface, points, COLOR_PLAYER)

    def point_towards(self, mouse_x, mouse_y, camera):
        """Update facing angle to point toward screen coordinates (mouse)."""
        # We need to know where the player is ON SCREEN to compare with mouse ON SCREEN
        screen_x, screen_y = camera.apply(self.x, self.y)
        dx = mouse_x - screen_x
        dy = mouse_y - screen_y
        self.angle = math.atan2(dy, dx)
        
    def compute_velocity(self, dx: float, dy: float, dt: float) -> tuple[float, float]:
        """
        Compute the world-space displacement for this frame WITHOUT applying it.

        Returns (vx, vy) — the pixel delta the player would travel.
        Call apply_displacement() one or more times (sub-stepping) to actually
        move the player.
        """
        if dx != 0 and dy != 0:
            length = math.hypot(dx, dy)
            dx /= length
            dy /= length

        from shared.constants import PLAYER_SPEED
        return dx * PLAYER_SPEED * dt, dy * PLAYER_SPEED * dt

    def apply_displacement(self, vx: float, vy: float) -> None:
        """Apply a pre-computed displacement directly (used by sub-stepping in main)."""
        self.x += vx
        self.y += vy

    def move(self, dx: float, dy: float, dt: float) -> None:
        """Move the player based on direction and delta time (single-step, legacy)."""
        vx, vy = self.compute_velocity(dx, dy, dt)
        self.apply_displacement(vx, vy)
