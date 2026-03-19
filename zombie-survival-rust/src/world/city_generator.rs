#![allow(dead_code)]

use crate::core::constants::WORLD_CHUNK_SIZE;
use crate::world::chunk::Chunk;

pub struct Street { pub x1: f32, pub y1: f32, pub x2: f32, pub y2: f32, pub width: f32 }

impl Street {
    pub fn new(x1: f32, y1: f32, x2: f32, y2: f32, width: f32) -> Self { Self { x1, y1, x2, y2, width } }
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        use macroquad::prelude::*;
        let (sx1, sy1) = camera.apply(self.x1, self.y1);
        let (sx2, sy2) = camera.apply(self.x2, self.y2);
        let w = (self.width * camera.scale).max(2.0);
        draw_line(sx1, sy1, sx2, sy2, w, Color::new(0.4, 0.4, 0.4, 1.0));
    }
}

pub struct CityGenerator { _seed: u64 }

impl CityGenerator {
    pub fn new() -> Self { Self { _seed: 42 } }
    
    pub fn generate_chunk(&mut self, chunk: &mut Chunk) {
        let chunk_x = chunk.world_x();
        let chunk_y = chunk.world_y();
        let street_spacing = WORLD_CHUNK_SIZE * 0.25;
        let street_width = 80.0;
        for i in 0..5 {
            let y = chunk_y + (i as f32) * street_spacing;
            chunk.streets.push(Street::new(chunk_x, y, chunk_x + WORLD_CHUNK_SIZE, y, street_width));
        }
        for i in 0..5 {
            let x = chunk_x + (i as f32) * street_spacing;
            chunk.streets.push(Street::new(x, chunk_y, x, chunk_y + WORLD_CHUNK_SIZE, street_width));
        }
    }
}

impl Default for CityGenerator { fn default() -> Self { Self::new() } }
