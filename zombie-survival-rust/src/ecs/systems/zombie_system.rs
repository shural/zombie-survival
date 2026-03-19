#![allow(dead_code)]

use crate::core::constants::{ZOMBIE_SPEED, WAYPOINT_TOLERANCE, ZOMBIE_MAX_HP, DEATH_ANIM_DUR, ZOMBIE_SPAWN_INTERVAL, ZOMBIE_MAX_COUNT, ZOMBIE_SPAWN_RADIUS_MIN, ZOMBIE_SPAWN_RADIUS_MAX};
use crate::ecs::components::{Position, Rotation, Health, CircleShape};
use macroquad::prelude::*;

pub struct Zombie {
    pub position: Position, pub rotation: Rotation, pub health: Health,
    pub shape: CircleShape, pub path: Vec<(f32, f32)>, pub speed: f32, death_timer: f32,
}

impl Zombie {
    pub fn new(x: f32, y: f32) -> Self {
        Self {
            position: Position::new(x, y), rotation: Rotation::new(0.0), health: Health::new(ZOMBIE_MAX_HP),
            shape: CircleShape { radius: 18.0, color: (150.0/255.0, 20.0/255.0, 20.0/255.0, 1.0) },
            path: Vec::new(), speed: ZOMBIE_SPEED, death_timer: 0.0,
        }
    }
    pub fn set_path(&mut self, path: Vec<(f32, f32)>) { self.path = path; }
    pub fn update(&mut self, dt: f32) {
        if self.health.dead { self.death_timer = (self.death_timer - dt).max(0.0); return; }
        self.follow_path(dt);
    }
    fn follow_path(&mut self, dt: f32) {
        if self.path.is_empty() { return; }
        let (tx, ty) = self.path[0];
        let dx = tx - self.position.x;
        let dy = ty - self.position.y;
        let dist: f32 = (dx * dx + dy * dy).sqrt();
        if dist < WAYPOINT_TOLERANCE { self.path.remove(0); return; }
        let (nx, ny) = (dx / dist, dy / dist);
        self.position.x += nx * self.speed * dt;
        self.position.y += ny * self.speed * dt;
        self.rotation.angle = dy.atan2(dx);
    }
    pub fn should_remove(&self) -> bool { self.health.dead && self.death_timer <= 0.0 }
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        let (sx, sy) = camera.apply(self.position.x, self.position.y);
        let s = camera.scale.max(0.1);
        let r = (18.0 * s).max(1.0);
        if self.health.dead {
            let t = 1.0 - (self.death_timer / DEATH_ANIM_DUR);
            let br = ((18.0 + 36.0 * t) * s).max(1.0);
            let a = ((255.0 * (1.0 - t)) as u8) as f32 / 255.0;
            if a > 0.0 { draw_circle(sx, sy, br, Color::new(0.86, 0.12, 0.12, a)); }
            return;
        }
        draw_circle_lines(sx, sy, r, 5.0 * s, Color::new(0.59, 0.08, 0.08, 1.0));
        let td = 27.0 * s; let bd = 19.8 * s; let hw = 7.2 * s;
        let tx = sx + self.rotation.angle.cos() * td;
        let ty = sy + self.rotation.angle.sin() * td;
        let b1x = sx + self.rotation.angle.cos() * bd + (self.rotation.angle - 1.57).cos() * hw;
        let b1y = sy + self.rotation.angle.sin() * bd + (self.rotation.angle - 1.57).sin() * hw;
        let b2x = sx + self.rotation.angle.cos() * bd + (self.rotation.angle + 1.57).cos() * hw;
        let b2y = sy + self.rotation.angle.sin() * bd + (self.rotation.angle + 1.57).sin() * hw;
        draw_triangle_lines(Vec2::new(tx, ty), Vec2::new(b1x, b1y), Vec2::new(b2x, b2y), 2.0, Color::new(0.59, 0.08, 0.08, 1.0));
    }
}

pub struct ZombieSpawner { spawn_timer: f32, max_zombies: usize, spawn_radius_min: f32, spawn_radius_max: f32, zombies: Vec<Zombie> }

impl ZombieSpawner {
    pub fn new() -> Self { Self { spawn_timer: 0.0, max_zombies: ZOMBIE_MAX_COUNT, spawn_radius_min: ZOMBIE_SPAWN_RADIUS_MIN, spawn_radius_max: ZOMBIE_SPAWN_RADIUS_MAX, zombies: Vec::new() } }
    pub fn update(&mut self, dt: f32, px: f32, py: f32, nav: Option<&crate::pathfinding::NavGrid>) {
        self.spawn_timer -= dt;
        if self.spawn_timer <= 0.0 && self.zombies.len() < self.max_zombies { self.spawn_zombie(px, py, nav); self.spawn_timer = ZOMBIE_SPAWN_INTERVAL; }
        for z in &mut self.zombies { z.update(dt); }
        self.zombies.retain(|z| !z.should_remove());
    }
    fn spawn_zombie(&mut self, px: f32, py: f32, nav: Option<&crate::pathfinding::NavGrid>) {
        let angle = macroquad::rand::gen_range(0.0, std::f32::consts::TAU);
        let radius = macroquad::rand::gen_range(self.spawn_radius_min, self.spawn_radius_max);
        let (sx, sy) = (px + angle.cos() * radius, py + angle.sin() * radius);
        let mut z = Zombie::new(sx, sy);
        if let Some(g) = nav { if let Some(p) = g.find_path((sx, sy), (px, py)) { z.set_path(p); } }
        self.zombies.push(z);
    }
    pub fn zombies(&self) -> &[Zombie] { &self.zombies }
    pub fn zombies_mut(&mut self) -> &mut [Zombie] { &mut self.zombies }
    pub fn draw(&mut self, c: &crate::rendering::Camera) { for z in &mut self.zombies { z.draw(c); } }
}
impl Default for ZombieSpawner { fn default() -> Self { Self::new() } }
