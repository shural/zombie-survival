# Four-Layer Rendering Architecture

- [ ] Split `WeatherSystem` rendering
  - [ ] Implement `draw_decals` (Puddle base)
  - [ ] Implement `draw_emissive_particles` (Raindrops, splashes, wind, puddle reflections)
- [ ] Refactor `main.py` main game loop
  - [ ] Layer 1: Base Environment (Grid/BG)
  - [ ] Layer 2: Decals & Entities (Puddles, Player)
  - [ ] Layer 3: Global Lighting / Sky (Night/Cloud Overlay)
  - [ ] Layer 4: Particles & Emissive Effects (Rain, Splashes, Wind)
- [ ] Validate Pygame blending modes for each layer
