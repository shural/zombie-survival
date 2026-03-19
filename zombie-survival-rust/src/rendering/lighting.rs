#![allow(dead_code)]

use macroquad::prelude::*;

pub struct LightSource { pub x: f32, pub y: f32, pub radius: f32, pub color: Color, pub intensity: f32 }
impl LightSource {
    pub fn new(x: f32, y: f32, radius: f32, color: Color, intensity: f32) -> Self {
        Self { x, y, radius, color, intensity }
    }
}

pub struct LightingSystem { lights: Vec<LightSource>, occluders: Vec<(f32, f32, f32, f32)> }

impl LightingSystem {
    pub fn new() -> Self { Self { lights: Vec::new(), occluders: Vec::new() } }
    pub fn clear(&mut self) { self.lights.clear(); }
    pub fn add_light(&mut self, light: LightSource) { self.lights.push(light); }
    pub fn add_occluder(&mut self, x1: f32, y1: f32, x2: f32, y2: f32) {
        self.occluders.push((x1, y1, x2, y2));
    }
    pub fn draw(&self, camera: &crate::rendering::Camera, _target: &mut RenderTarget) {
        for light in &self.lights {
            let (sx, sy) = camera.apply(light.x, light.y);
            let r = (light.radius * camera.scale).max(10.0);
            for i in (0..10).rev() {
                let alpha = (light.intensity * (1.0 - i as f32 / 10.0)) as f32;
                let ri = r * (i as f32 / 10.0);
                draw_circle(sx, sy, ri, Color::new(light.color.r, light.color.g, light.color.b, alpha * 0.3));
            }
        }
    }
}

impl Default for LightingSystem { fn default() -> Self { Self::new() } }
