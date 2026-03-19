#![allow(dead_code)]

use crate::world::chunk::Chunk;

pub struct Rock { pub x: f32, pub y: f32, pub radius: f32 }
impl Rock {
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        use macroquad::prelude::*;
        let (sx, sy) = camera.apply(self.x, self.y);
        let r = (self.radius * camera.scale).max(2.0);
        draw_circle(sx, sy, r, Color::new(0.4, 0.35, 0.3, 1.0));
    }
}

pub struct CoverGenerator { _seed: u64 }
impl CoverGenerator {
    pub fn new() -> Self { Self { _seed: 42 } }
    
    pub fn generate_covers(&mut self, chunk: &mut Chunk) {
        let count = macroquad::rand::gen_range(5, 15) as usize;
        for _ in 0..count {
            let x = chunk.world_x() + macroquad::rand::gen_range(50.0, crate::core::constants::WORLD_CHUNK_SIZE - 50.0);
            let y = chunk.world_y() + macroquad::rand::gen_range(50.0, crate::core::constants::WORLD_CHUNK_SIZE - 50.0);
            let r = macroquad::rand::gen_range(24.0, 50.0);
            chunk.rocks.push(Rock { x, y, radius: r });
        }
    }
}
impl Default for CoverGenerator { fn default() -> Self { Self::new() } }
