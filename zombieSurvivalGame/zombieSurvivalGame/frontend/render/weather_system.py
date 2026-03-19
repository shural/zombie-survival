import random
import pygame
import pygame.gfxdraw
import math
from shared.constants import WeatherType, WINDOW_WIDTH, WINDOW_HEIGHT, COLOR_RAIN

class Puddle:
    """A collection of overlapping circles representing standing water."""
class Puddle:
    """A procedural smooth blob representing standing water."""
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.points = self._generate_smooth_blob()
        
        self.target_alpha = random.uniform(60, 110) # Max darkness of the puddle
        
        # Calculate bounding box for ripples
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        self.min_dx = min(xs)
        self.max_dx = max(xs)
        self.min_dy = min(ys)
        self.max_dy = max(ys)
        
    def _generate_smooth_blob(self):
        """Generates a random jagged polygon and smooths it using Chaikin's algorithm."""
        num_points = random.randint(6, 10)
        base_radius = random.uniform(30, 80)
        jagged_points = []
        
        # 1. Generate random jagged star polygon
        for i in range(num_points):
            angle = (i / num_points) * math.pi * 2
            # Add deep noise to the radius to make it highly irregular
            r = base_radius + random.uniform(-base_radius * 0.5, base_radius * 0.8)
            dx = math.cos(angle) * r
            dy = math.sin(angle) * r
            jagged_points.append((dx, dy))
            
        # 2. Apply Chaikin's corner-cutting algorithm
        iterations = 3
        smooth_points = jagged_points
        for _ in range(iterations):
            new_pts = []
            for i in range(len(smooth_points)):
                p1 = smooth_points[i]
                p2 = smooth_points[(i + 1) % len(smooth_points)] # Wrap around
                
                # Point at 25% along the line
                q1 = (0.75 * p1[0] + 0.25 * p2[0], 0.75 * p1[1] + 0.25 * p2[1])
                # Point at 75% along the line
                q2 = (0.25 * p1[0] + 0.75 * p2[0], 0.25 * p1[1] + 0.75 * p2[1])
                
                new_pts.extend([q1, q2])
            smooth_points = new_pts
            
        return smooth_points

    def draw_base_decal(self, surface, camera, alpha, darkness_factor=0.0):
        """[Layer 2] Draws the dark, wet absorption patch of the puddle."""
        if alpha < 1.0:
            return
            
        screen_x, screen_y = camera.apply(self.x, self.y)
        if not (-200 < screen_x < WINDOW_WIDTH + 200 and -200 < screen_y < WINDOW_HEIGHT + 200):
            return

        s = camera.scale  # zoom scale
        screen_points = [(int(screen_x + dx * s), int(screen_y + dy * s)) for dx, dy in self.points]
            
        # Puddles are dark wet patches that absorb light. 
        day_color = (5, 8, 12)  # Make day puddles extremely dark, like wet dense mud
        night_color = (0, 0, 5) # Pure dark ink at night, letting the reflection do the work
        
        # Interpolate RGB based on darkness
        r = int(day_color[0] + (night_color[0] - day_color[0]) * darkness_factor)
        g = int(day_color[1] + (night_color[1] - day_color[1]) * darkness_factor)
        b = int(day_color[2] + (night_color[2] - day_color[2]) * darkness_factor)
        
        # Ensure base alpha is grounded but not overly opaque
        base_alpha_multiplier = 0.5 - (0.3 * darkness_factor)
        base_alpha = int(alpha * base_alpha_multiplier)
        
        if base_alpha <= 0:
            return
            
        color = (r, g, b, base_alpha)
        
        # Soft Blur effect
        blur_passes = 12
        max_blur_scale = 1.25
        
        # Calculate true centroid by averaging all points
        if not self.points:
            return
            
        sum_dx = sum(p[0] for p in self.points)
        sum_dy = sum(p[1] for p in self.points)
        num_points = len(self.points)
        center_dx = sum_dx / num_points
        center_dy = sum_dy / num_points
        
        for pass_idx in range(blur_passes, 0, -1):
            ratio = pass_idx / blur_passes
            scale = 1.0 + (max_blur_scale - 1.0) * ratio
            
            halo_points = []
            for dx, dy in self.points:
                vx = dx - center_dx
                vy = dy - center_dy
                ex_x = center_dx + (vx * scale)
                ex_y = center_dy + (vy * scale)
                halo_points.append((int(screen_x + ex_x * s), int(screen_y + ex_y * s)))
                
            alpha_multiplier = (1.0 - ratio) ** 1.5
            halo_alpha = int(base_alpha * alpha_multiplier)
            
            if halo_alpha > 0:
                halo_color = (r, g, b, halo_alpha)
                pygame.gfxdraw.filled_polygon(surface, halo_points, halo_color)
            
        # Draw the solid core
        pygame.gfxdraw.filled_polygon(surface, screen_points, color)
        
    def draw_reflection_emissive(self, surface, camera, alpha, darkness_factor=0.0):
        """[Layer 4] Draws the faint silver moonlight reflection on the water."""
        if alpha < 1.0:
            return
            
        # Completely disable emissive reflections in broad daylight
        if darkness_factor < 0.05:
            return
            
        screen_x, screen_y = camera.apply(self.x, self.y)
        if not (-200 < screen_x < WINDOW_WIDTH + 200 and -200 < screen_y < WINDOW_HEIGHT + 200):
            return

        s = camera.scale
        screen_points = [(int(screen_x + dx * s), int(screen_y + dy * s)) for dx, dy in self.points]

        # 1. Background Reflection
        fade_ratio = min(1.0, alpha / 50.0)
        
        base_glare_alpha = int(alpha * darkness_factor * 0.8 * fade_ratio)
        base_glare_alpha = min(80, base_glare_alpha)
        
        if base_glare_alpha > 0:
            r, g, b = 70, 75, 80
            
            blur_passes = 12
            max_blur_scale = 1.25
            
            if self.points:
                sum_dx = sum(p[0] for p in self.points)
                sum_dy = sum(p[1] for p in self.points)
                num_points = len(self.points)
                center_dx = sum_dx / num_points
                center_dy = sum_dy / num_points
                
                for pass_idx in range(blur_passes, 0, -1):
                    ratio = pass_idx / blur_passes
                    scale = 1.0 + (max_blur_scale - 1.0) * ratio
                    
                    halo_points = []
                    for dx, dy in self.points:
                        vx = dx - center_dx
                        vy = dy - center_dy
                        ex_x = center_dx + (vx * scale)
                        ex_y = center_dy + (vy * scale)
                        halo_points.append((int(screen_x + ex_x * s), int(screen_y + ex_y * s)))
                        
                    alpha_multiplier = (1.0 - ratio) ** 1.5
                    halo_alpha = int(base_glare_alpha * alpha_multiplier)
                    
                    if halo_alpha > 0:
                        halo_color = (r, g, b, halo_alpha)
                        pygame.gfxdraw.filled_polygon(surface, halo_points, halo_color)
                        
            glare_color = (r, g, b, base_glare_alpha)
            pygame.gfxdraw.filled_polygon(surface, screen_points, glare_color)
            
        # 2. Specular Highlights
        hl_alpha = int(alpha * (0.1 + 0.8 * darkness_factor) * fade_ratio)
        hl_alpha = min(100, hl_alpha) 
        if hl_alpha <= 0:
            return
            
        hl_color = (130, 140, 150, hl_alpha)
        hx, hy = int(screen_x), int(screen_y + self.min_dy * 0.5 * s)
        line_w = max(1, int(15 * s))
        pygame.gfxdraw.hline(surface, hx - line_w, hx + int(10 * s), hy, hl_color)
        pygame.gfxdraw.hline(surface, hx - int(5 * s), hx + line_w, hy + max(1, int(3 * s)), hl_color)


class RainDrop:
    """A tiny impact splash for dry ground."""
    def __init__(self, camera):
        margin = 100
        self.x = camera.scroll_x - margin + random.uniform(0, WINDOW_WIDTH + margin*2)
        self.y = camera.scroll_y - margin + random.uniform(0, WINDOW_HEIGHT + margin*2)
        self.timer = random.uniform(0.05, 0.15)
        self.max_timer = self.timer
        
    def update(self, dt):
        self.timer -= dt
        return self.timer <= 0
        
    def draw(self, surface, camera, darkness_factor=0.0):
        screen_x, screen_y = camera.apply(self.x, self.y)
        if not (-10 < screen_x < WINDOW_WIDTH + 10 and -10 < screen_y < WINDOW_HEIGHT + 10):
            return
            
        # Draw a tiny white cross or dot
        # Scale by darkness so they aren't blinding white dots during the day
        base_alpha = max(0, int((self.timer / self.max_timer) * 150))
        alpha = int(base_alpha * (0.3 + 0.7 * darkness_factor))
        
        if alpha <= 0:
            return
            
        color = (255, 255, 255, alpha)
        # A tiny cross impact
        pygame.gfxdraw.line(surface, int(screen_x)-2, int(screen_y), int(screen_x)+2, int(screen_y), color)
        pygame.gfxdraw.line(surface, int(screen_x), int(screen_y)-2, int(screen_x), int(screen_y)+2, color)


class SplashRipple:
    def __init__(self, x, y, is_storm, puddle_alpha_ratio=1.0):
        self.x = x
        self.y = y
        
        self.radius = 1.0
        # Reduced max radius drastically so ripples stay small and look more realistic/contained
        self.max_radius = random.uniform(8, 18) if not is_storm else random.uniform(12, 25)
        self.expansion_speed = random.uniform(40, 80) if not is_storm else random.uniform(70, 120)
        
        # Scale the full alpha by the puddle's current alpha ratio.
        # Max brightness is now heavily lowered (80 day, 120 storm) so ripples aren't glowing orbs.
        base_alpha = 120 if is_storm else 80
        self.alpha_full = int(base_alpha * puddle_alpha_ratio)
        self.alpha = self.alpha_full
        
    def update(self, dt):
        """Expand the ripple and fade it out."""
        self.radius += self.expansion_speed * dt
        
        # Calculate fade out based on how close to max radius it is
        progress = self.radius / self.max_radius
        self.alpha = max(0, int(self.alpha_full * (1.0 - progress)))
        
        # Dead if faded out or reached max radius
        return self.radius >= self.max_radius or self.alpha <= 0
        
    def draw(self, surface, camera, darkness_factor=0.0):
        if self.alpha <= 0 or self.radius < 1:
            return
            
        screen_x, screen_y = camera.apply(self.x, self.y)
        
        if not (-50 < screen_x < WINDOW_WIDTH + 50 and -50 < screen_y < WINDOW_HEIGHT + 50):
            return
        
        final_alpha = int(self.alpha * (0.2 + 0.8 * darkness_factor))
        if final_alpha <= 0:
            return
            
        color = (COLOR_RAIN[0], COLOR_RAIN[1], COLOR_RAIN[2], final_alpha)
        s = camera.scale
        thickness = 3
        for i in range(thickness):
            r = max(1, int(self.radius * s) - i)
            pygame.gfxdraw.aacircle(surface, int(screen_x), int(screen_y), r, color)


class WindTrail:
    """A fast-moving horizontal line to represent storm wind."""
    def __init__(self, camera):
        self.x = camera.scroll_x + random.uniform(WINDOW_WIDTH, WINDOW_WIDTH + 500)
        self.y = camera.scroll_y + random.uniform(0, WINDOW_HEIGHT)
        self.length = random.uniform(200, 600)
        self.speed = random.uniform(1500, 3000)
        self.alpha = random.randint(30, 80)
        
    def update(self, dt):
        self.x -= self.speed * dt
        return self.x + self.length < 0
        
    def draw(self, surface, camera, darkness_factor=0.0):
        screen_x, screen_y = camera.apply(self.x, self.y)
        
        # Scale wind trail visibility
        final_alpha = int(self.alpha * (0.4 + 0.6 * darkness_factor))
        if final_alpha <= 0:
            return
            
        color = (255, 255, 255, final_alpha)
        pygame.draw.line(surface, color, (int(screen_x), int(screen_y)), (int(screen_x + self.length), int(screen_y)), 1)


class WeatherSystem:
    def __init__(self):
        self.current_weather = WeatherType.CLEAR
        self.target_weather = WeatherType.CLEAR
        
        self.timer = 0.0
        self.duration = random.uniform(10, 20) # Duration of initial clear weather
        
        # Dev Overrides
        self.is_manual_override = False
        self.rain_intensity_multiplier = 1.0  # Can be scaled in dev mode
        
        # Transition variables
        self.cloud_cover = 0.0        # 0.0 (clear) to 1.0 (fully overcast)
        self.target_cloud_cover = 0.0
        
        self.lightning_flash = 0.0    # current brightness multiplier (0.0-1.0)
        self.lightning_timer = random.uniform(5.0, 20.0)  # longer, rarer intervals
        
        # Multi-flicker sequence: list of (target_brightness, duration_secs) tuples
        self.lightning_sequence = []
        self.lightning_seq_idx = 0
        self.lightning_seq_timer = 0.0
        
        # Global accumulation state for water on the ground (0.0 to 1.0)
        self.global_wetness = 0.0
        
        # World elements
        self.puddles = []       # Holds Puddle objects
        self.raindrops = []     # Holds RainDrop objects (dry ground)
        
        # Particle properties
        self.particles = []     # Holds SplashRipples (water impacts)
        self.wind_trails = []   # Holds WindTrails
        
    def update(self, dt):
        self.timer += dt
        
        # 1. State Machine transitions (Disabled if manual override is active)
        if not self.is_manual_override and self.timer >= self.duration:
            self._pick_next_weather()
            
        # 2. Smoothly transition cloud cover
        if self.cloud_cover < self.target_cloud_cover:
            self.cloud_cover = min(self.target_cloud_cover, self.cloud_cover + dt * 0.2)
        elif self.cloud_cover > self.target_cloud_cover:
            self.cloud_cover = max(self.target_cloud_cover, self.cloud_cover - dt * 0.2)
            
        # 3. Update global wetness (accumulate water globally when raining)
        is_raining = self.current_weather in [WeatherType.RAIN, WeatherType.THUNDERSTORM]
        if is_raining:
            self.global_wetness = min(1.0, self.global_wetness + dt * 0.02) # Fills up over ~50 seconds
        else:
            self.global_wetness = max(0.0, self.global_wetness - dt * 0.05) # Evaporates over ~20 seconds
            
    def generate_particles(self, dt, camera, excluded_rects=None):
        """Called every frame to spawn new weather particles relative to the camera."""
        is_raining = self.current_weather in [WeatherType.RAIN, WeatherType.THUNDERSTORM]
        is_storm = self.current_weather == WeatherType.THUNDERSTORM
        
        # 1. Update puddles (Remove if too far off-screen to save memory)
        margin = 600
        for i in range(len(self.puddles) - 1, -1, -1):
            p = self.puddles[i]
            # Simple distance cull instead of alpha cull
            if math.hypot(p.x - camera.scroll_x - WINDOW_WIDTH/2, p.y - camera.scroll_y - WINDOW_HEIGHT/2) > 1500:
                self.puddles.pop(i)
        
        # Generate rain particles (ripples on puddles, droplets on ground)
        if is_raining or self.global_wetness > 0:
            # Spawn new puddles slowly over time up to a cap.
            # If global_wetness is low (rain just started), puddles can spawn anywhere —
            # they'll fade in naturally alongside the rising wetness.
            # If wetness is already high, only spawn off-screen to avoid a sudden pop.
            if len(self.puddles) < 20 and random.random() < 0.1 * self.rain_intensity_multiplier:
                if self.global_wetness < 0.15:
                    # Rain just started: spawn anywhere in the extended area, global fade hides it
                    px = camera.scroll_x - margin + random.uniform(0, WINDOW_WIDTH + margin*2)
                    py = camera.scroll_y - margin + random.uniform(0, WINDOW_HEIGHT + margin*2)
                else:
                    # Rain ongoing: spawn in off-screen border strips only
                    side = random.randint(0, 3)
                    inner = 20
                    if side == 0:   # Left strip
                        px = camera.scroll_x - margin + random.uniform(0, margin - inner)
                        py = camera.scroll_y - margin + random.uniform(0, WINDOW_HEIGHT + margin*2)
                    elif side == 1: # Right strip
                        px = camera.scroll_x + WINDOW_WIDTH + inner + random.uniform(0, margin - inner)
                        py = camera.scroll_y - margin + random.uniform(0, WINDOW_HEIGHT + margin*2)
                    elif side == 2: # Top strip
                        px = camera.scroll_x - margin + random.uniform(0, WINDOW_WIDTH + margin*2)
                        py = camera.scroll_y - margin + random.uniform(0, margin - inner)
                    else:           # Bottom strip
                        px = camera.scroll_x - margin + random.uniform(0, WINDOW_WIDTH + margin*2)
                        py = camera.scroll_y + WINDOW_HEIGHT + inner + random.uniform(0, margin - inner)
                
                # Check for simple overlap with other puddles (approximate safety distance of 150px)
                too_close = any(math.hypot(p.x - px, p.y - py) < 150 for p in self.puddles)
                
                # Check if the candidate position falls inside any excluded area (e.g. buildings)
                inside_obstacle = False
                if excluded_rects:
                    pt = pygame.Rect(int(px), int(py), 1, 1)
                    inside_obstacle = any(r.colliderect(pt) for r in excluded_rects)
                
                if not too_close and not inside_obstacle:
                    self.puddles.append(Puddle(px, py))

                    
        if is_raining:
            base_particles = 12 if is_storm else 5
            target_particles = int(base_particles * self.rain_intensity_multiplier)
            
            for _ in range(target_particles):
                # 30% chance to be a splash inside a random puddle (if any exist)
                # Ensure the global wetness is high enough to show ripples
                if len(self.puddles) > 0 and self.global_wetness > 0.1 and random.random() < 0.3:
                    puddle = random.choice(self.puddles)
                    
                    # Instead of puddle.alpha/target_alpha, use global_wetness
                    p_ratio = self.global_wetness
                    dx = random.uniform(puddle.min_dx * 0.8, puddle.max_dx * 0.8)
                    dy = random.uniform(puddle.min_dy * 0.8, puddle.max_dy * 0.8)
                    px, py = puddle.x + dx, puddle.y + dy
                    
                    self.particles.append(SplashRipple(px, py, is_storm, puddle_alpha_ratio=p_ratio))
                else:
                    self.raindrops.append(RainDrop(camera))
                
            # Generate wind trails during storm
            if is_storm and random.random() < 0.2:
                self.wind_trails.append(WindTrail(camera))
                
        # Handle lightning (multi-flicker sequence)
        if is_storm:
            # Step through an active flicker sequence
            if self.lightning_sequence:
                self.lightning_seq_timer -= dt
                if self.lightning_seq_timer <= 0:
                    self.lightning_seq_idx += 1
                    if self.lightning_seq_idx < len(self.lightning_sequence):
                        brightness, duration = self.lightning_sequence[self.lightning_seq_idx]
                        self.lightning_flash = brightness
                        self.lightning_seq_timer = duration
                    else:
                        # Sequence done — fade out and clear
                        self.lightning_flash = 0.0
                        self.lightning_sequence = []
                        self.lightning_seq_idx = 0
                        
            # Countdown to next strike
            if not self.lightning_sequence:
                self.lightning_timer -= dt
                if self.lightning_timer <= 0:
                    # Build a new flicker sequence: 2–5 flashes with gaps
                    num_flickers = random.randint(2, 5)
                    seq = []
                    for i in range(num_flickers):
                        brightness = random.uniform(0.4, 1.0)
                        flash_dur = random.uniform(0.04, 0.12)  # flash on-time
                        gap_dur   = random.uniform(0.05, 0.25)  # dark gap after
                        seq.append((brightness, flash_dur))     # flash
                        seq.append((0.0,        gap_dur))       # gap
                    seq.append((0.0, 0.0))  # sentinel to end cleanly
                    
                    self.lightning_sequence = seq
                    self.lightning_seq_idx = 0
                    self.lightning_flash = seq[0][0]
                    self.lightning_seq_timer = seq[0][1]
                    
                    # Randomise next inter-strike interval (5–20 s)
                    self.lightning_timer = random.uniform(5.0, 20.0)
        else:
            # Not a storm — ensure any lingering flash is cleared
            self.lightning_flash = 0.0
            self.lightning_sequence = []
                
        # 4. Update particles
        # Iterate backwards to safely remove dead particles
        for i in range(len(self.raindrops) - 1, -1, -1):
            if self.raindrops[i].update(dt):
                self.raindrops.pop(i)
                
        for i in range(len(self.particles) - 1, -1, -1):
            if self.particles[i].update(dt):
                self.particles.pop(i)
                
        for i in range(len(self.wind_trails) - 1, -1, -1):
            if self.wind_trails[i].update(dt):
                self.wind_trails.pop(i)
                
    def get_puddles_for_mask(self):
        """Return the list of puddles to be used as a mask in main.py."""
        return self.puddles
        
    def draw_decals(self, surface, camera):
        """[Layer 2] Draw ground decals like dark puddle bases."""
        if self.global_wetness <= 0:
            return
            
        for p in self.puddles:
            # Puddle calculates its own exact alpha internally using its target_alpha * global_wetness
            p_alpha = p.target_alpha * self.global_wetness
            p.draw_base_decal(surface, camera, p_alpha, darkness_factor=0.0)

    def draw_emissive_particles(self, surface, camera, darkness_factor=0.0):
        """[Layer 4] Draw self-illuminating particles."""
        if self.global_wetness > 0:
            for p in self.puddles:
                p_alpha = p.target_alpha * self.global_wetness
                p.draw_reflection_emissive(surface, camera, p_alpha, darkness_factor=darkness_factor)
                
        # Draw secondary layer: Tiny raindrops on dry land
        for rd in self.raindrops:
            rd.draw(surface, camera, darkness_factor=darkness_factor)
        
        # Draw top layer: Deep water ripples
        for p in self.particles:
            p.draw(surface, camera, darkness_factor=darkness_factor)
            
        # Draw wind trails
        for w in self.wind_trails:
            w.draw(surface, camera, darkness_factor=darkness_factor)

    def force_weather(self, weather_type):
        """Developer tool to instantly switch weather and lock it."""
        self.is_manual_override = True
        self.current_weather = weather_type
        
        if weather_type == WeatherType.CLEAR:
            self.target_cloud_cover = 0.0
        elif weather_type == WeatherType.OVERCAST:
            self.target_cloud_cover = 0.7
        elif weather_type == WeatherType.RAIN:
            self.target_cloud_cover = 0.8
        elif weather_type == WeatherType.THUNDERSTORM:
            self.target_cloud_cover = 1.0
            self.lightning_timer = random.uniform(0.5, 1.5)
            
        print(f"[DEV] Forced weather to: {self.current_weather.name}")

    def _pick_next_weather(self):
        """Randomly transitions to a new weather state based on pseudo-probabilities."""
        self.timer = 0.0
        # Weights: Clear(40%), Overcast(30%), Rain(20%), Storm(10%)
        rand = random.random()
        
        if rand < 0.4:
            self.current_weather = WeatherType.CLEAR
            self.target_cloud_cover = 0.0
            self.duration = random.uniform(15, 30)
        elif rand < 0.7:
            self.current_weather = WeatherType.OVERCAST
            self.target_cloud_cover = 0.7 # Dark, but not fully black
            self.duration = random.uniform(10, 20)
        elif rand < 0.9:
            self.current_weather = WeatherType.RAIN
            self.target_cloud_cover = 0.8
            self.duration = random.uniform(15, 25)
        else:
            self.current_weather = WeatherType.THUNDERSTORM
            self.target_cloud_cover = 1.0 # Pitch black clouds
            self.duration = random.uniform(10, 15)
            self.lightning_timer = random.uniform(0.5, 2.0)
            
        print(f"Weather changed to: {self.current_weather.name}")

