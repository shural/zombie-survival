#![allow(dead_code)]

use macroquad::prelude::*;
use crate::core::constants::PLAYER_SPEED;
use crate::ecs::components::{Position, Rotation, Inventory};

pub struct Player {
    pub position: Position, pub rotation: Rotation, pub inventory: Inventory, pub speed: f32,
}

impl Player {
    pub fn new(x: f32, y: f32) -> Self {
        Self { position: Position::new(x, y), rotation: Rotation::new(0.0), inventory: Inventory::new(), speed: PLAYER_SPEED }
    }
    
    pub fn update(&mut self, dt: f32, camera: &crate::rendering::Camera) {
        self.handle_input(dt, camera);
    }
    
    fn handle_input(&mut self, dt: f32, camera: &crate::rendering::Camera) {
        let mouse_pos = mouse_position();
        self.point_towards(mouse_pos.0, mouse_pos.1, camera);
        let mut local_dx = 0.0;
        let mut local_dy = 0.0;
        if is_key_down(KeyCode::W) || is_key_down(KeyCode::Up) { local_dx += 1.0; }
        if is_key_down(KeyCode::S) || is_key_down(KeyCode::Down) { local_dx -= 1.0; }
        if is_key_down(KeyCode::A) || is_key_down(KeyCode::Left) { local_dy -= 1.0; }
        if is_key_down(KeyCode::D) || is_key_down(KeyCode::Right) { local_dy += 1.0; }
        if local_dx != 0.0 || local_dy != 0.0 {
            let length = ((local_dx * local_dx + local_dy * local_dy) as f32).sqrt();
            local_dx /= length;
            local_dy /= length;
            let world_dx = local_dx * self.rotation.angle.cos() - local_dy * self.rotation.angle.sin();
            let world_dy = local_dx * self.rotation.angle.sin() + local_dy * self.rotation.angle.cos();
            self.position.x += world_dx * self.speed * dt;
            self.position.y += world_dy * self.speed * dt;
        }
    }
    
    pub fn point_towards(&mut self, mouse_x: f32, mouse_y: f32, camera: &crate::rendering::Camera) {
        let (screen_x, screen_y) = camera.apply(self.position.x, self.position.y);
        let dx = mouse_x - screen_x;
        let dy = mouse_y - screen_y;
        self.rotation.angle = dy.atan2(dx);
    }
    
    pub fn right_hand_pos(&self) -> (f32, f32) {
        const FORWARD: f32 = 18.0 * 1.4;
        const SIDE: f32 = 18.0 * 0.8;
        let right_angle = self.rotation.angle + std::f32::consts::FRAC_PI_2;
        let hx = self.position.x + self.rotation.angle.cos() * FORWARD + right_angle.cos() * SIDE;
        let hy = self.position.y + self.rotation.angle.sin() * FORWARD + right_angle.sin() * SIDE;
        (hx, hy)
    }
    
    pub fn draw(&self, camera: &crate::rendering::Camera) {
        use crate::core::constants::COLOR_PLAYER;
        let (screen_x, screen_y) = camera.apply(self.position.x, self.position.y);
        let s = camera.scale;
        let scaled_r = (18.0 * s).max(1.0);
        if let Some(item) = self.inventory.held_item() {
            let base_size = 28.0;
            let item_size = (base_size * s).max(4.0);
            let (item_cx, item_cy) = if item.item_type == crate::core::item::ItemType::CompoundBow {
                let forward = 18.0 * 1.8 * s;
                (screen_x + self.rotation.angle.cos() * forward, screen_y + self.rotation.angle.sin() * forward)
            } else {
                let forward = 18.0 * 1.4 * s;
                let side = 18.0 * 0.8 * s;
                let right_angle = self.rotation.angle + std::f32::consts::FRAC_PI_2;
                (screen_x + self.rotation.angle.cos() * forward + right_angle.cos() * side,
                 screen_y + self.rotation.angle.sin() * forward + right_angle.sin() * side)
            };
            draw_circle(item_cx, item_cy, item_size / 2.0, item.color());
        }
        draw_circle_lines(screen_x, screen_y, scaled_r, (5.0 * s).max(1.0), COLOR_PLAYER);
        let tip_dist = (18.0 + 18.0 * 0.5) * s;
        let base_dist = (18.0 + 18.0 * 0.1) * s;
        let half_width = 18.0 * 0.4 * s;
        let tip_x = screen_x + self.rotation.angle.cos() * tip_dist;
        let tip_y = screen_y + self.rotation.angle.sin() * tip_dist;
        let b1_x = screen_x + self.rotation.angle.cos() * base_dist + (self.rotation.angle - 1.57).cos() * half_width;
        let b1_y = screen_y + self.rotation.angle.sin() * base_dist + (self.rotation.angle - 1.57).sin() * half_width;
        let b2_x = screen_x + self.rotation.angle.cos() * base_dist + (self.rotation.angle + 1.57).cos() * half_width;
        let b2_y = screen_y + self.rotation.angle.sin() * base_dist + (self.rotation.angle + 1.57).sin() * half_width;
        draw_triangle_lines(Vec2::new(tip_x, tip_y), Vec2::new(b1_x, b1_y), Vec2::new(b2_x, b2_y), 2.0, COLOR_PLAYER);
    }
}
