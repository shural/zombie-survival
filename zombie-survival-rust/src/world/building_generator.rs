#![allow(dead_code)]

use crate::core::constants::{WORLD_CHUNK_SIZE, WALL_THICKNESS, BUILDING_MIN_SIZE, BUILDING_MAX_SIZE};
use crate::world::chunk::Chunk;

#[derive(Clone)]
pub struct Wall { pub x1: f32, pub y1: f32, pub x2: f32, pub y2: f32 }
impl Wall {
    pub fn new(x1: f32, y1: f32, x2: f32, y2: f32) -> Self { Self { x1, y1, x2, y2 } }
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        use macroquad::prelude::*;
        let (sx1, sy1) = camera.apply(self.x1, self.y1);
        let (sx2, sy2) = camera.apply(self.x2, self.y2);
        let w = (WALL_THICKNESS * camera.scale).max(2.0);
        draw_line(sx1, sy1, sx2, sy2, w, Color::new(0.5, 0.4, 0.3, 1.0));
    }
}

pub struct Building { pub x: f32, pub y: f32, pub width: f32, pub height: f32, pub walls: Vec<Wall> }

impl Building {
    pub fn new(x: f32, y: f32, width: f32, height: f32) -> Self {
        let walls = vec![
            Wall::new(x, y, x + width, y),
            Wall::new(x + width, y, x + width, y + height),
            Wall::new(x + width, y + height, x, y + height),
            Wall::new(x, y + height, x, y),
        ];
        Self { x, y, width, height, walls }
    }
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        use macroquad::prelude::*;
        let (sx, sy) = camera.apply(self.x, self.y);
        let sw = (self.width * camera.scale).max(4.0);
        let sh = (self.height * camera.scale).max(4.0);
        draw_rectangle(sx, sy, sw, sh, Color::new(0.7, 0.65, 0.6, 1.0));
        for w in &self.walls { w.draw(camera); }
    }
}

pub struct BuildingGenerator { _seed: u64 }
impl BuildingGenerator {
    pub fn new() -> Self { Self { _seed: 42 } }
    
    pub fn generate_buildings(&mut self, chunk: &mut Chunk) {
        let count = macroquad::rand::gen_range(3, 8) as usize;
        let margin = 100.0;
        for _ in 0..count {
            let w = macroquad::rand::gen_range(BUILDING_MIN_SIZE, BUILDING_MAX_SIZE);
            let h = macroquad::rand::gen_range(BUILDING_MIN_SIZE, BUILDING_MAX_SIZE);
            let x = chunk.world_x() + macroquad::rand::gen_range(margin, WORLD_CHUNK_SIZE - margin - w);
            let y = chunk.world_y() + macroquad::rand::gen_range(margin, WORLD_CHUNK_SIZE - margin - h);
            chunk.buildings.push(Building::new(x, y, w, h));
        }
    }
}
impl Default for BuildingGenerator { fn default() -> Self { Self::new() } }
