import math
import pygame
from shared.constants import WeatherType, DAY_LENGTH_SECONDS

class DebugPanel:
    def __init__(self):
        # Use a default system font for the debug overlay
        self.font = pygame.font.SysFont("Courier", 16, bold=True)
        self.text_color = (0, 255, 0) # Retro terminal green
        self.bg_color = (0, 0, 0, 180) # Semi-transparent black background
        self.is_active = False
        self._teleport_msg: str = ""   # shown briefly after teleport

    def toggle(self):
        self.is_active = not self.is_active

    def handle_input(self, event, time_system, weather_system,
                     weapon_system=None, player=None, world=None):
        """Process keyboard inputs for debug commands."""
        if not self.is_active:
            return

        if event.type == pygame.KEYDOWN:
            # Time speed controls
            if event.key == pygame.K_RIGHTBRACKET: # ]
                time_system.time_scale = min(10.0, time_system.time_scale + 0.5)
            elif event.key == pygame.K_LEFTBRACKET: # [
                time_system.time_scale = max(0.0, time_system.time_scale - 0.5)

            # Time of day controls (advance or rewind 1.0 seconds)
            elif event.key == pygame.K_PERIOD: # >
                time_system.set_time(time_system.current_time + 1.0)
            elif event.key == pygame.K_COMMA: # <
                time_system.set_time(time_system.current_time - 1.0)

            # Weather overrides
            elif event.key == pygame.K_1:
                weather_system.force_weather(WeatherType.CLEAR)
            elif event.key == pygame.K_2:
                weather_system.force_weather(WeatherType.OVERCAST)
            elif event.key == pygame.K_3:
                weather_system.force_weather(WeatherType.RAIN)
            elif event.key == pygame.K_4:
                weather_system.force_weather(WeatherType.THUNDERSTORM)
            # Reset weather to automatic (0)
            elif event.key == pygame.K_0:
                weather_system.is_manual_override = False
                print("[DEV] Weather returned to automatic cycle.")
            # Day / Night instant toggle
            elif event.key == pygame.K_n:
                if time_system.get_darkness_factor() < 0.5:
                    time_system.snap_to_night()
                else:
                    time_system.snap_to_day()
            # Infinite ammo toggle
            elif event.key == pygame.K_i and weapon_system is not None:
                weapon_system.infinite_ammo = not weapon_system.infinite_ammo

            # [T] Teleport to nearest city
            elif event.key == pygame.K_t and player is not None and world is not None:
                self._teleport_to_nearest_city(player, world)

    def _teleport_to_nearest_city(self, player, world) -> None:
        """Teleport the player to the nearest city center (CBD or sub-center)."""
        positions = getattr(world, 'city_positions', [])
        if not positions:
            self._teleport_msg = "No city positions found!"
            print("[DEV] No city_positions in world — city may not have generated.")
            return

        px, py = player.x, player.y
        nearest = min(positions, key=lambda c: math.hypot(c[0] - px, c[1] - py))
        dist = math.hypot(nearest[0] - px, nearest[1] - py)

        # Offset 80px north of the exact center so player isn't inside a building
        player.x = nearest[0]
        player.y = nearest[1] - 80.0

        label = "CBD" if nearest == positions[0] else "Sub-center"
        self._teleport_msg = f"Teleported to {label} ({nearest[0]:.0f}, {nearest[1]:.0f})  dist was {dist:.0f}px"
        print(f"[DEV] {self._teleport_msg}")

    def draw(self, surface, time_system, weather_system, clock,
             weapon_system=None, world=None):
        if not self.is_active:
            return

        inf_ammo_label = "ON " if (weapon_system and weapon_system.infinite_ammo) else "OFF"

        # City info
        city_line = "    No city generated"
        if world is not None and getattr(world, 'city_positions', []):
            cbd = world.city_positions[0]
            nsubs = len(world.city_positions) - 1
            city_line = f"    CBD ({cbd[0]:.0f}, {cbd[1]:.0f})  +{nsubs} sub-centers"

        lines = [
            "--- DEV DEBUG PANEL (ESC to toggle) ---",
            f"FPS: {clock.get_fps():.1f}",
            "",
            f"[ ] TIME SCALE: {time_system.time_scale:.1f}x",
            f"< > CURRENT TIME: {time_system.current_time:.1f} / {DAY_LENGTH_SECONDS:.1f}s",
            f"    Darkness Factor: {time_system.get_darkness_factor():.2f}  [N] Toggle Day/Night",
            "",
            f"    WEATHER: {weather_system.current_weather.name}  (Manual Override: {weather_system.is_manual_override})",
            "    [1] Clear  [2] Overcast  [3] Rain  [4] Storm  [0] Auto",
            f"    Cloud Cover: {weather_system.cloud_cover:.2f} / {weather_system.target_cloud_cover:.2f}",
            f"    Active Particles: {len(weather_system.particles)}",
            "",
            f"[I] INFINITE AMMO: {inf_ammo_label}",
            "",
            "[T] TELEPORT TO NEAREST CITY",
            city_line,
        ]

        if self._teleport_msg:
            lines.append(f"    >> {self._teleport_msg}")

        # Calculate panel height
        line_height = self.font.get_linesize()
        panel_rect = pygame.Rect(10, 10, 500, len(lines) * line_height + 20)

        # Draw semi-transparent background
        panel_surf = pygame.Surface((panel_rect.width, panel_rect.height), pygame.SRCALPHA)
        panel_surf.fill(self.bg_color)
        surface.blit(panel_surf, panel_rect.topleft)

        # Render text lines — highlight the teleport lines in yellow
        for i, text in enumerate(lines):
            color = (255, 220, 50) if text.strip().startswith("[T]") or text.strip().startswith(">>") else self.text_color
            text_surf = self.font.render(text, True, color)
            surface.blit(text_surf, (20, 20 + i * line_height))
