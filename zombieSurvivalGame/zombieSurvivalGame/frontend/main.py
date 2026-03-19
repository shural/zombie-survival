import pygame
import sys
import os
import math as _math

# Add the project root to sys.path so we can import from shared safely
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


from shared.constants import WINDOW_WIDTH, WINDOW_HEIGHT, FPS, COLOR_BG, COLOR_NIGHT_OVERLAY, COLOR_OVERCAST_OVERLAY, COLOR_LIGHTNING, PLAYER_RADIUS, WORLD_CHUNK_SIZE
from frontend.entities.player import Player
from frontend.entities.zombie_spawner import ZombieSpawner
from frontend.pathfinding.pathfinder import NavGrid
from frontend.render.camera import Camera
from frontend.render.time_system import TimeSystem
from frontend.render.weather_system import WeatherSystem
from frontend.render.debug_panel import DebugPanel
from frontend.render.lighting_system import LightingSystem
from frontend.inventory.item_behavior import apply_held_item, set_weapon_system, toggle_flashlight, get_flashlight_on
from frontend.collision.collision_system import CollisionSystem
from frontend.world.world import World
from frontend.inventory.inventory_ui import InventoryUI
from frontend.inventory.hotbar_ui import HotbarUI
from frontend.entities.weapon_system import WeaponSystem
from frontend.render.gun_effects import GunEffects
from frontend.render.scope_system import ScopeSystem
from frontend.audio.ambient_sound import AmbientSoundSystem
from frontend.audio.gun_sound import GunSoundSystem
from frontend.world.mod_station import ModStation
from frontend.inventory.mod_ui import ModUI
from frontend.render.render_context import RenderContext
from frontend.entities.bow_system import BowSystem
from frontend.entities.motorcycle import Motorcycle
from frontend.render.vehicle_effects import VehicleEffects
from frontend.audio.vehicle_sound import VehicleSoundSystem
from shared.constants import MOTORCYCLE_RADIUS, MOTORCYCLE_MAX_SPEED, MOTORCYCLE_INTERACT_DIST

# ---------------------------------------------------------------------------
# Character occluder helpers
# ---------------------------------------------------------------------------
_CHAR_N   = 8           # polygon approximation sides for each character body
_CHAR_ANG = [2 * _math.pi * i / _CHAR_N for i in range(_CHAR_N)]


def _char_circle_segs(cx: float, cy: float, r: float) -> list:
    """Return 8 edge segments of a polygon approximating a circle."""
    pts = [(cx + r * _math.cos(a), cy + r * _math.sin(a)) for a in _CHAR_ANG]
    return [(pts[i][0], pts[i][1],
             pts[(i + 1) % _CHAR_N][0], pts[(i + 1) % _CHAR_N][1])
            for i in range(_CHAR_N)]



def draw_grid(surface, camera, grid_size=50):
    """Draw a large infinite-feeling grid so we can see the camera moving."""
    import pygame.gfxdraw
    s = camera.scale
    # Scale the visual grid cell size with the camera zoom
    screen_grid = max(4, int(grid_size * s))

    # Offset wraps within one scaled grid cell
    offset_x = int((-camera.scroll_x * s + WINDOW_WIDTH  / 2 * (1 - s))) % screen_grid
    offset_y = int((-camera.scroll_y * s + WINDOW_HEIGHT / 2 * (1 - s))) % screen_grid

    # Dim grey color for grid lines
    color = (230, 230, 230)

    # Vertical lines
    for x in range(offset_x, WINDOW_WIDTH + screen_grid, screen_grid):
        pygame.draw.line(surface, color, (x, 0), (x, WINDOW_HEIGHT))

    # Horizontal lines
    for y in range(offset_y, WINDOW_HEIGHT + screen_grid, screen_grid):
        pygame.draw.line(surface, color, (0, y), (WINDOW_WIDTH, y))

def main():
    # Initialize Pygame
    pygame.init()
    # SCALED (for modern pygame-ce) helps with high-DPI/Retina screens
    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SCALED)
    pygame.display.set_caption("Zombie Survival - Basic Map")
    clock = pygame.time.Clock()

    # Create the world and generate environment
    world = World()
    world.start(seed=42, px=0.0, py=0.0)
    # Pre-compute obstacle exclusion zones for puddle spawn filtering (rebuilt when chunks change)
    puddle_excluded_rects = world.get_excluded_rects(margin=20)

    # Build the navigation grid for A* zombie pathfinding
    nav_grid = NavGrid()
    nav_grid.rebuild(world, 0.0, 0.0)
    
    # Create the collision system
    collision_system = CollisionSystem()
    
    # Create the player at world origin (infinite world has no fixed centre)
    player = Player(0.0, 0.0)
    camera = Camera(0, 0)

    # Give the player starting weapons, mods, and tools
    from shared.item import Item, ItemType as IT
    player.inventory.add_item(Item(IT.FLASHLIGHT, 1))
    player.inventory.add_item(Item(IT.MOSIN_NAGANT, 1))
    player.inventory.add_item(Item(IT.AK47, 1))
    player.inventory.add_item(Item(IT.MP5, 1))
    player.inventory.add_item(Item(IT.COMPOUND_BOW, 1))
    player.inventory.add_item(Item(IT.AMMO, 90))
    player.inventory.add_item(Item(IT.SNIPER_SCOPE, 1))  # 16× scope for chunk load test
    player.inventory.add_item(Item(IT.SCOPE, 1))          # 4× scope
    player.inventory.add_item(Item(IT.GUNSTOCK, 1))


    # Create the lighting system
    lighting_system = LightingSystem()

    # Create the weapon system and gun effects, then inject into item_behavior
    weapon_system = WeaponSystem()
    gun_effects   = GunEffects()
    scope_system  = ScopeSystem()
    set_weapon_system(weapon_system)

    # Create the zombie spawner
    zombie_spawner = ZombieSpawner(
        spawn_interval=3.0,   # spawn one zombie every 3 seconds
        max_zombies=20,
        spawn_radius_min=400,
        spawn_radius_max=700,
    )
    zombie_spawner.set_nav_grid(nav_grid)
    
    # Initialize the time system
    time_system = TimeSystem()
    
    # Initialize the weather system
    weather_system = WeatherSystem()
    
    # Initialize the ambient sound system (generates WAV files on first run)
    ambient_sound = AmbientSoundSystem()
    
    # Initialize the gun sound system
    gun_sound = GunSoundSystem()
    
    # Pre-create a Surface for the night overlay that supports transparency (SRCALPHA)
    night_overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
    
    # Pre-create a Surface for the particles and emissive effects (Layer 4)
    particle_surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
    
    # Initialize the Debug Panel
    debug_panel = DebugPanel()

    # Create the inventory UI (hidden by default)
    inventory_ui = InventoryUI(WINDOW_WIDTH, WINDOW_HEIGHT)
    # Create the always-visible 2-slot hotbar
    hotbar_ui = HotbarUI(WINDOW_WIDTH, WINDOW_HEIGHT)
    # Create the gun mod station near spawn and its UI
    mod_station = ModStation(player.x + 160, player.y - 120)
    mod_ui      = ModUI(WINDOW_WIDTH, WINDOW_HEIGHT)
    # Create the bow system
    bow_system  = BowSystem()

    # ── Motorcycle setup ──────────────────────────────────────────────────
    motorcycle      = Motorcycle(300.0, 300.0)  # spawn near player start
    vehicle_effects = VehicleEffects()
    vehicle_sound   = VehicleSoundSystem()
    is_riding       = False      # True while player is mounted

    # Q-key hold tracking: tap → scope, long-press → undergrip
    _q_press_time: float = -1.0   # wall-clock seconds when Q was pressed, -1 = not held
    _Q_LONG_PRESS: float = 0.35   # seconds threshold

    running = True
    try:
      while running:
        dt = clock.tick(FPS) / 1000.0  # Delta time in seconds

        # Event handling
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if mod_ui.is_open:
                        mod_ui.close()
                    else:
                        debug_panel.toggle()
                elif event.key == pygame.K_b:
                    inventory_ui.toggle()
                elif event.key == pygame.K_f:
                    # Mount / dismount the motorcycle
                    import math as _mth
                    dist_to_bike = _mth.hypot(player.x - motorcycle.x,
                                              player.y - motorcycle.y)
                    if not is_riding and dist_to_bike < MOTORCYCLE_INTERACT_DIST:
                        is_riding = True
                        motorcycle.is_occupied = True
                    elif is_riding:
                        is_riding = False
                        motorcycle.is_occupied = False
                        # Eject player to the side of the bike
                        side_ang = motorcycle.angle + _math.pi / 2
                        player.x = motorcycle.x + _math.cos(side_ang) * 55
                        player.y = motorcycle.y + _math.sin(side_ang) * 55
                elif event.key == pygame.K_e:
                    # Flashlight toggle (E) — works when hand-held OR attached to undergrip
                    held = player.inventory.held_item
                    _has_flashlight = (
                        (held is not None and held.item_type.value == "flashlight") or
                        (held is not None and held.attachments.get("undergrip") == "flashlight")
                    )
                    if _has_flashlight and not mod_ui.is_open and not mod_station.is_player_near(player.x, player.y):
                        toggle_flashlight()
                    elif mod_ui.is_open:
                        mod_ui.close()
                    elif mod_station.is_player_near(player.x, player.y):
                        mod_ui.open(player.inventory)
                    else:
                        inventory_ui.toggle()
                elif event.key == pygame.K_q:
                    # Record press start time; action fires on key-up
                    import time as _time
                    _q_press_time = _time.monotonic()
                elif event.key == pygame.K_1:
                    player.inventory.switch_held(0)
                elif event.key == pygame.K_2:
                    player.inventory.switch_held(1)
                elif event.key == pygame.K_r and not inventory_ui.is_open and not mod_ui.is_open:
                    weapon_system.try_reload(player)
            elif event.type == pygame.KEYUP:
                if event.key == pygame.K_q and _q_press_time >= 0:
                    import time as _time
                    _held_dur = _time.monotonic() - _q_press_time
                    _q_press_time = -1.0
                    if not mod_ui.is_open:
                        if _held_dur < _Q_LONG_PRESS:
                            # Short tap → toggle scope
                            if scope_system._held_has_scope(player):
                                scope_system.toggle_scope(player)
                        else:
                            # Long press → toggle undergrip (flashlight)
                            held = player.inventory.held_item
                            if held is not None and held.attachments.get("undergrip") == "flashlight":
                                toggle_flashlight()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if not inventory_ui.is_open and not mod_ui.is_open:
                    if bow_system.is_bow_held(player):
                        # Bow: start drawing
                        bow_system.start_charge(player)
                    else:
                        # Guns: fire single-shot weapons
                        result = weapon_system.try_fire(
                            player, zombie_spawner.zombies, world, gun_effects,
                            is_scoped=scope_system.is_scoped,
                        )
                        if result is not None:
                            held = player.inventory.held_item
                            if held is not None:
                                gun_sound.play_shot(held.item_type)
                            if result.get("shot_result") and result.get("hit_world_pos"):
                                gun_effects.add_hit_marker(
                                    result["hit_world_pos"],
                                    result["shot_result"],
                                    result.get("fire_angle", 0.0),
                                )

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if not inventory_ui.is_open and not mod_ui.is_open:
                    if bow_system.is_charging:
                        # Bow: release arrow
                        bow_system.release(
                            player, zombie_spawner.zombies, world, gun_effects
                        )

            # Mod UI gets first priority for mouse events
            if mod_ui.handle_event(event, player.inventory):
                continue

            # If inventory is open, let it consume mouse events first
            if inventory_ui.handle_event(event, player.inventory):
                continue

            # Pass events to debug panel
            if debug_panel.is_active:
                debug_panel.handle_input(event, time_system, weather_system,
                                         weapon_system, player=player, world=world)

        # Scope system: advance animation each frame
        scope_system.update(dt, player)
        # Apply zoom-out scale to camera so all subsequent draw() calls use it
        camera.scale = scope_system.get_world_scale()

        # Full-auto: fire every frame while left mouse button is held
        # (Skip when bow is held — bow uses hold-and-release, not repeated fire)
        if (pygame.mouse.get_pressed()[0] and
                not inventory_ui.is_open and
                not mod_ui.is_open and
                not weapon_system.is_reloading and
                not bow_system.is_bow_held(player) and
                weapon_system.is_full_auto(player)):
            result = weapon_system.try_fire(
                player, zombie_spawner.zombies, world, gun_effects,
                is_scoped=scope_system.is_scoped,
            )
            if result is not None:
                held = player.inventory.held_item
                if held is not None:
                    gun_sound.play_shot(held.item_type)
                if result.get("shot_result") and result.get("hit_world_pos"):
                    gun_effects.add_hit_marker(
                        result["hit_world_pos"],
                        result["shot_result"],
                        result.get("fire_angle", 0.0),
                    )

        # Bow arrow physics: update all in-flight arrows
        for bow_hit in bow_system.update(dt, zombie_spawner.zombies, world, gun_effects):
            if bow_hit.get("shot_result") and bow_hit.get("hit_world_pos"):
                gun_effects.add_hit_marker(
                    bow_hit["hit_world_pos"],
                    bow_hit["shot_result"],
                    bow_hit.get("fire_angle", 0.0),
                )

        # Game Logic Update

        # 1. Update facing direction based on mouse (needs camera reference)
        mouse_x, mouse_y = pygame.mouse.get_pos()
        player.point_towards(mouse_x, mouse_y, camera)

        # 2. Input + movement
        keys = pygame.key.get_pressed()

        if is_riding:
            # ── Motorcycle physics branch ─────────────────────────────────
            # WASD drives the motorcycle; player is locked to bike centre.
            mvx, mvy = motorcycle.update(keys, dt, face_angle=player.angle)

            # Sub-stepped CCD for the motorcycle (same pattern as player)
            _SUBSTEP_MAX_MOTO = float(MOTORCYCLE_RADIUS)
            _mdist = _math.hypot(mvx, mvy)
            if _mdist > 0:
                _mn = max(1, _math.ceil(_mdist / _SUBSTEP_MAX_MOTO))
                _msx, _msy = mvx / _mn, mvy / _mn
                for _ in range(_mn):
                    motorcycle.apply_displacement(_msx, _msy)
                    _mc = world.get_nearby_colliders(
                        motorcycle.x, motorcycle.y, query_radius=350)
                    motorcycle.x, motorcycle.y = collision_system.resolve_entity(
                        motorcycle.x, motorcycle.y, MOTORCYCLE_RADIUS, _mc
                    )
                    # If the bike was stopped by a wall, bleed off speed
                    actual_vx = motorcycle.x - (motorcycle.x - _msx)
                    actual_vy = motorcycle.y - (motorcycle.y - _msy)

            # Sync player position to bike
            player.x = motorcycle.x
            player.y = motorcycle.y

            # Engine sound follows speed
            vehicle_sound.update_engine(motorcycle.speed, MOTORCYCLE_MAX_SPEED,
                                        is_occupied=True)

        else:
            # ── On-foot movement branch ───────────────────────────────────
            local_dx = 0
            local_dy = 0
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                local_dx += 1
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                local_dx -= 1
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                local_dy -= 1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                local_dy += 1

            world_dx = 0
            world_dy = 0
            if local_dx != 0 or local_dy != 0:
                import math
                length = math.hypot(local_dx, local_dy)
                local_dx /= length
                local_dy /= length
                world_dx = (local_dx * math.cos(player.angle)
                            - local_dy * math.sin(player.angle))
                world_dy = (local_dx * math.sin(player.angle)
                            + local_dy * math.cos(player.angle))

            _SUBSTEP_MAX = float(PLAYER_RADIUS)
            _vx, _vy = player.compute_velocity(world_dx, world_dy, dt)
            _dist = _math.hypot(_vx, _vy)
            if _dist > 0:
                _n = max(1, _math.ceil(_dist / _SUBSTEP_MAX))
                _sx, _sy = _vx / _n, _vy / _n
                for _ in range(_n):
                    player.apply_displacement(_sx, _sy)
                    _nc = world.get_nearby_colliders(
                        player.x, player.y, query_radius=300)
                    player.x, player.y = collision_system.resolve_entity(
                        player.x, player.y, PLAYER_RADIUS, _nc
                    )

            # Idle engine sound (bike left running)
            vehicle_sound.update_engine(motorcycle.speed, MOTORCYCLE_MAX_SPEED,
                                        is_occupied=False)

        # Vehicle visual effects
        vehicle_effects.update(dt, motorcycle)

        # Update camera to align with the new player position
        camera.update(player.x, player.y)

        # Chunk streaming: load/unload chunks around the player
        if world.update(player.x, player.y):
            nav_grid.rebuild(world, player.x, player.y)
            puddle_excluded_rects = world.get_excluded_rects(margin=20)

        # Update the time of day
        time_system.update(dt)
        
        # Update the weather state
        weather_system.update(dt)
        # Generate particles relative to camera, excluding building areas for puddle spawns
        weather_system.generate_particles(dt, camera, excluded_rects=puddle_excluded_rects)
        # Update ambient soundscape to match current weather
        ambient_sound.update(weather_system.current_weather, weather_system.lightning_flash, dt)

        # Update weapon system and gun visual effects
        weapon_system.update(dt)
        gun_effects.update(dt)

        # ---- Reload sound: play once per reload cycle ----
        if weapon_system.reload_sound_event is not None:
            gun_sound.play_reload(weapon_system.reload_sound_event)
            weapon_system.reload_sound_event = None

        # Update zombie spawner
        zombie_spawner.update(dt, player.x, player.y)

        # Update and collect loot pickups
        for pickup in world.loot_pickups:
            pickup.update(dt)
            if not pickup.collected and pickup.is_near(player.x, player.y):
                if not player.inventory.is_full:
                    added = player.inventory.add_item(pickup.item)
                    if added:
                        pickup.collected = True
        # Remove collected pickups from the list
        world.loot_pickups = [p for p in world.loot_pickups if not p.collected]

        # Collision resolution for zombies (sub-stepped CCD, same principle as player)
        for zombie in zombie_spawner.zombies:
            # 1. Push zombies out of world obstacles with sub-stepping
            _zvx = zombie.x - zombie._prev_x if hasattr(zombie, '_prev_x') else 0.0
            _zvy = zombie.y - zombie._prev_y if hasattr(zombie, '_prev_y') else 0.0
            zombie._prev_x, zombie._prev_y = zombie.x, zombie.y
            _zdist = _math.hypot(_zvx, _zvy)
            if _zdist > 0:
                _zn = max(1, _math.ceil(_zdist / _SUBSTEP_MAX))
                # Zombie already moved; revert and replay in sub-steps
                zombie.x -= _zvx;  zombie.y -= _zvy
                _zsx, _zsy = _zvx / _zn, _zvy / _zn
                for _ in range(_zn):
                    zombie.x += _zsx;  zombie.y += _zsy
                    _zc = world.get_nearby_colliders(zombie.x, zombie.y, query_radius=300)
                    zombie.x, zombie.y = collision_system.resolve_entity(
                        zombie.x, zombie.y, PLAYER_RADIUS, _zc
                    )
            else:
                z_colliders = world.get_nearby_colliders(zombie.x, zombie.y, query_radius=300)
                zombie.x, zombie.y = collision_system.resolve_entity(
                    zombie.x, zombie.y, PLAYER_RADIUS, z_colliders
                )

            # 2. Push zombie away from the player (player is immovable here)
            zombie.x, zombie.y, _, _, _ = collision_system.resolve_circle_vs_circle(
                zombie.x, zombie.y, PLAYER_RADIUS,
                player.x, player.y, PLAYER_RADIUS,
                a_pushable=True, b_pushable=False,
            )

        # 3. Separate zombies from each other (mutual push)
        zombies = zombie_spawner.zombies
        for i in range(len(zombies)):
            for j in range(i + 1, len(zombies)):
                za, zb = zombies[i], zombies[j]
                za.x, za.y, zb.x, zb.y, _ = collision_system.resolve_circle_vs_circle(
                    za.x, za.y, PLAYER_RADIUS,
                    zb.x, zb.y, PLAYER_RADIUS,
                    a_pushable=True, b_pushable=True,
                )

        # Rendering
        
        # --- [Layer 1] Base Environment ---
        # Clear screen with background color
        screen.fill(COLOR_BG)
        # Draw background grid
        draw_grid(screen, camera)  # debug grid — disabled
        
        # --- [Layer 1.5] Streets, building floors & obstacle shadows ---
        ctx = RenderContext(screen, camera.scroll_x, camera.scroll_y, camera.scale)
        world.draw_streets(ctx)   # asphalt / sidewalk ground (Layer 1.1)
        # Skid marks on the road surface (before floor so floors cover indoor marks)
        vehicle_effects.draw_skid_marks(screen, camera)
        world.draw_floors(ctx)

        # --- [Layer 2] Decals & Entities ---
        # Draw environment decals (e.g., dark puddle absorption bases)
        weather_system.draw_decals(screen, camera)
        # Draw persistent blood stains on the ground (under entities, above floor)
        gun_effects.blood_decals.draw(screen, camera)
        # Draw blood particles with NORMAL blending (must NOT go on particle_surface
        # which uses BLEND_RGBA_ADD — that would make dark red look bright red)
        gun_effects.draw_blood_particles(screen, camera)
        # Draw loot pickups (before player so they appear underneath entities)
        for pickup in world.loot_pickups:
            pickup.draw(screen, camera)
        # Draw the motorcycle body (below player so rider sits on top)
        motorcycle.draw(screen, camera)
        # Draw zombies (same layer as player)
        zombie_spawner.draw(screen, camera)
        # Draw the player
        player.draw(screen, camera)
        # Show mount prompt when player is near the unoccupied bike
        if not is_riding:
            import math as _mth2
            if _mth2.hypot(player.x - motorcycle.x,
                           player.y - motorcycle.y) < MOTORCYCLE_INTERACT_DIST:
                motorcycle.draw_indicator(screen, camera)
        # Draw bow arrows (in-flight + stuck) above player, below obstacles
        bow_system.draw(screen, camera)
        
        # --- [Layer 2.5] Obstacle bodies (walls, trees, rocks) ---
        world.draw_obstacles(ctx)
        # Draw the mod station bench (same layer as obstacles)
        mod_station.draw(screen, camera)
        # Show interaction prompt when player is near
        if mod_station.is_player_near(player.x, player.y) and not mod_ui.is_open:
            mod_station.draw_prompt(screen, camera)
        
        # --- [Layer 3] Global Lighting / Sky ---
        
        # 1. Base Night Darkness
        night_darkness = time_system.get_darkness_factor()
        
        # 2. Cloud Cover Darkness (adds to night darkness, creating overcast feeling)
        cloud_thickness = weather_system.cloud_cover * 0.4 # Max 40% darkness from clouds alone
        
        # 3. Combine darkness (Cap at 0.9 so it's never Pitch Black)
        total_darkness = min(0.9, night_darkness + cloud_thickness)
        
        # 4. Lightning Flash (subtracts from darkness, illuminating the world)
        flash = weather_system.lightning_flash
        final_alpha = max(0.0, total_darkness - flash)
        
        # Color mixing: blend night color and overcast cloud color based on weather
        # If it's pure lightning, force the remaining overlay to be bright white (though alpha might be 0 anyway)
        if flash > 0.5:
            current_color = COLOR_LIGHTNING
        else:
            # Simple lerp between night color and cloud color based on cloud cover
            r = int(COLOR_NIGHT_OVERLAY[0] * (1 - weather_system.cloud_cover) + COLOR_OVERCAST_OVERLAY[0] * weather_system.cloud_cover)
            g = int(COLOR_NIGHT_OVERLAY[1] * (1 - weather_system.cloud_cover) + COLOR_OVERCAST_OVERLAY[1] * weather_system.cloud_cover)
            b = int(COLOR_NIGHT_OVERLAY[2] * (1 - weather_system.cloud_cover) + COLOR_OVERCAST_OVERLAY[2] * weather_system.cloud_cover)
            current_color = (r, g, b)
        
        max_alpha = 255
        calculated_alpha = int(final_alpha * max_alpha)
        
        # Fill the overlay surface with current darkness color
        night_overlay.fill((current_color[0], current_color[1], current_color[2], calculated_alpha))
        
        # Apply the darkness overlay to the screen
        screen.blit(night_overlay, (0, 0))
        
        # --- [Layer 4] Particles & Emissive Effects ---
        # Clear the emissive surface completely (RGB and Alpha to 0)
        particle_surface.fill((0, 0, 0, 0))
        # Draw self-illuminating particles onto the particle surface
        weather_system.draw_emissive_particles(particle_surface, camera, darkness_factor=final_alpha)
        # Motorcycle dust / exhaust onto additive particle surface
        vehicle_effects.draw_dust(particle_surface, camera)

        # --- Lighting System: register all light sources & render ---
        lighting_system.clear()
        apply_held_item(player, lighting_system)   # item decides what light (if any) to register

        # Build extra occluder segments from character bodies (player + zombies).
        char_segs: list = _char_circle_segs(player.x, player.y, PLAYER_RADIUS)
        # Only include zombies within shadow-casting range (500px of player)
        for z in zombie_spawner.zombies:
            if _math.hypot(z.x - player.x, z.y - player.y) < 500.0:
                char_segs.extend(_char_circle_segs(z.x, z.y, PLAYER_RADIUS))

        lighting_system.render(
            particle_surface, world, camera,
            puddles=weather_system.puddles,
            global_wetness=weather_system.global_wetness,
            extra_segs=char_segs,
        )

        # Gun effects go onto the emissive particle surface so they are
        # composited additively when that surface is blitted to the screen.
        gun_effects.draw(particle_surface, camera)

        # Additively blend the emissive layer to punch through the darkness
        screen.blit(particle_surface, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # --- [Layer 4.5] Scope overlay (before HUD so UI draws on top) ---
        if scope_system.is_active:
            mouse_pos = pygame.mouse.get_pos()
            scope_system.draw_overlay(screen, player.angle, mouse_pos)

        # --- [Layer 5] UI Overlay ---
        debug_panel.draw(screen, time_system, weather_system, clock,
                         weapon_system=weapon_system, world=world)
        # Draw inventory (only visible when is_open)
        inventory_ui.draw(screen, player.inventory)
        hotbar_ui.draw(screen, player.inventory)
        # Draw mod UI (covers everything else when open)
        mod_ui.draw(screen, player.inventory)
        bow_system.draw_bowstring(screen, camera, player)

        # Update display
        pygame.display.flip()

    except Exception:
        import traceback
        with open('/tmp/game_crash.log', 'w') as f:
            traceback.print_exc(file=f)
        traceback.print_exc()
    finally:
        ambient_sound.shutdown()
        gun_sound.shutdown()
        vehicle_sound.shutdown()
        pygame.quit()
        sys.exit()

if __name__ == "__main__":
    main()
