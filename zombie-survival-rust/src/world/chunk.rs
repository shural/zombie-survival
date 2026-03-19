//! Chunk system for world streaming

use crate::core::constants::{WORLD_CHUNK_SIZE, LOAD_RADIUS, UNLOAD_RADIUS};
use crate::world::city_generator::CityGenerator;
use crate::world::building_generator::BuildingGenerator;

pub struct Chunk {
    pub cx: i32,
    pub cy: i32,
    pub loaded: bool,
    pub buildings: Vec<crate::world::building_generator::Building>,
    pub streets: Vec<crate::world::city_generator::Street>,
    pub rocks: Vec<crate::world::cover_generator::Rock>,
}

impl Chunk {
    pub fn new(cx: i32, cy: i32) -> Self {
        Self { cx, cy, loaded: false, buildings: Vec::new(), streets: Vec::new(), rocks: Vec::new() }
    }
    
    pub fn world_x(&self) -> f32 { self.cx as f32 * WORLD_CHUNK_SIZE }
    pub fn world_y(&self) -> f32 { self.cy as f32 * WORLD_CHUNK_SIZE }
    
    pub fn is_in_range(&self, player_x: f32, player_y: f32, radius: i32) -> bool {
        let cx = self.cx as f32;
        let cy = self.cy as f32;
        let px = player_x / WORLD_CHUNK_SIZE;
        let py = player_y / WORLD_CHUNK_SIZE;
        let dx = (cx - px).abs() as i32;
        let dy = (cy - py).abs() as i32;
        dx <= radius && dy <= radius
    }
}

pub struct World {
    pub chunks: std::collections::HashMap<(i32, i32), Chunk>,
    pub load_radius: i32,
    pub unload_radius: i32,
    city_gen: CityGenerator,
    building_gen: BuildingGenerator,
    rock_gen: crate::world::cover_generator::CoverGenerator,
}

impl World {
    pub fn new() -> Self {
        Self {
            chunks: std::collections::HashMap::new(),
            load_radius: LOAD_RADIUS,
            unload_radius: UNLOAD_RADIUS,
            city_gen: CityGenerator::new(),
            building_gen: BuildingGenerator::new(),
            rock_gen: crate::world::cover_generator::CoverGenerator::new(),
        }
    }
    
    pub fn update(&mut self, player_x: f32, player_y: f32) {
        let player_cx = (player_x / WORLD_CHUNK_SIZE) as i32;
        let player_cy = (player_y / WORLD_CHUNK_SIZE) as i32;
        
        // Load chunks in range
        for cx in (player_cx - self.load_radius)..=(player_cx + self.load_radius) {
            for cy in (player_cy - self.load_radius)..=(player_cy + self.load_radius) {
                if !self.chunks.contains_key(&(cx, cy)) {
                    let mut chunk = Chunk::new(cx, cy);
                    self.city_gen.generate_chunk(&mut chunk);
                    self.building_gen.generate_buildings(&mut chunk);
                    self.rock_gen.generate_covers(&mut chunk);
                    chunk.loaded = true;
                    self.chunks.insert((cx, cy), chunk);
                }
            }
        }
        
        // Unload far chunks
        self.chunks.retain(|&(cx, cy), _chunk| {
            let dx = (cx - player_cx).abs();
            let dy = (cy - player_cy).abs();
            dx <= self.unload_radius && dy <= self.unload_radius
        });
    }
    
    pub fn get_colliders(&self, player_x: f32, player_y: f32) -> Vec<crate::collision::Collider> {
        let mut colliders = Vec::new();
        for chunk in self.chunks.values() {
            if chunk.is_in_range(player_x, player_y, self.load_radius + 1) {
                for b in &chunk.buildings {
                    for wall in &b.walls {
                        colliders.push(crate::collision::Collider::Segment(
                            crate::collision::collider::SegmentCollider::new(
                                wall.x1, wall.y1, wall.x2, wall.y2, crate::core::constants::WALL_THICKNESS,
                            )
                        ));
                    }
                }
                for rock in &chunk.rocks {
                    colliders.push(crate::collision::Collider::Circle(
                        crate::collision::collider::CircleCollider::new(rock.x, rock.y, rock.radius)
                    ));
                }
            }
        }
        colliders
    }
    
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        for chunk in self.chunks.values() {
            if chunk.is_in_range(camera.scroll_x, camera.scroll_y, self.load_radius + 1) {
                for b in &chunk.buildings { b.draw(camera); }
                for r in &chunk.rocks { r.draw(camera); }
            }
        }
    }
}

impl Default for World { fn default() -> Self { Self::new() } }
