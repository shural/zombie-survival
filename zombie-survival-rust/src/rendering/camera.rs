#![allow(dead_code)]

use crate::core::constants::{WINDOW_WIDTH, WINDOW_HEIGHT};

#[derive(Debug, Clone)]
pub struct Camera { pub scroll_x: f32, pub scroll_y: f32, pub scale: f32 }

impl Camera {
    pub fn new(scroll_x: f32, scroll_y: f32) -> Self { Self { scroll_x, scroll_y, scale: 1.0 } }
    pub fn update(&mut self, target_x: f32, target_y: f32) {
        self.scroll_x = target_x;
        self.scroll_y = target_y;
    }
    pub fn apply(&self, world_x: f32, world_y: f32) -> (f32, f32) {
        let s = self.scale;
        let screen_x = (world_x - self.scroll_x) * s + WINDOW_WIDTH as f32 / 2.0 * (1.0 - s);
        let screen_y = (world_y - self.scroll_y) * s + WINDOW_HEIGHT as f32 / 2.0 * (1.0 - s);
        (screen_x, screen_y)
    }
    pub fn unapply(&self, screen_x: f32, screen_y: f32) -> (f32, f32) {
        let s = self.scale;
        let world_x = (screen_x - WINDOW_WIDTH as f32 / 2.0 * (1.0 - s)) / s + self.scroll_x;
        let world_y = (screen_y - WINDOW_HEIGHT as f32 / 2.0 * (1.0 - s)) / s + self.scroll_y;
        (world_x, world_y)
    }
    pub fn set_scale(&mut self, scale: f32) { self.scale = scale.clamp(0.1, 1.0); }
}

impl Default for Camera { fn default() -> Self { Self::new(0.0, 0.0) } }
