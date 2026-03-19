//! Core game constants

#![allow(dead_code)]

use serde::{Deserialize, Serialize};

pub const WINDOW_WIDTH: u32 = 1600;
pub const WINDOW_HEIGHT: u32 = 900;
pub const FPS: u32 = 60;
pub const PIXELS_PER_METER: f32 = 36.0;

pub const COLOR_BG: Color = Color::new(245.0 / 255.0, 245.0 / 255.0, 245.0 / 255.0, 1.0);
pub const COLOR_PLAYER: Color = Color::new(20.0 / 255.0, 20.0 / 255.0, 20.0 / 255.0, 1.0);
pub const COLOR_ZOMBIE: Color = Color::new(150.0 / 255.0, 20.0 / 255.0, 20.0 / 255.0, 1.0);
pub const COLOR_ITEM: Color = Color::new(50.0 / 255.0, 200.0 / 255.0, 50.0 / 255.0, 1.0);
pub const COLOR_NIGHT_OVERLAY: Color = Color::new(5.0 / 255.0, 5.0 / 255.0, 25.0 / 255.0, 1.0);
pub const COLOR_OVERCAST_OVERLAY: Color = Color::new(20.0 / 255.0, 25.0 / 255.0, 30.0 / 255.0, 1.0);
pub const COLOR_LIGHTNING: Color = Color::new(1.0, 1.0, 1.0, 1.0);

pub const PLAYER_RADIUS: f32 = 18.0;
pub const PLAYER_SPEED: f32 = 300.0;

pub const DAY_LENGTH_SECONDS: f32 = 100.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum WeatherType {
    Clear = 1,
    Overcast = 2,
    Rain = 3,
    Thunderstorm = 4,
}

impl Default for WeatherType {
    fn default() -> Self { Self::Clear }
}

pub const WORLD_CHUNK_SIZE: f32 = 1440.0;
pub const LOAD_RADIUS: i32 = 10;
pub const UNLOAD_RADIUS: i32 = 12;
pub const CITY_BLOCK_CHUNKS: i32 = 4;

pub const WALL_THICKNESS: f32 = 16.0;
pub const BUILDING_SPAWN_CHANCE: f32 = 0.5;
pub const BUILDING_MIN_SIZE: f32 = 180.0;
pub const BUILDING_MAX_SIZE: f32 = 360.0;

pub const TREE_SPAWN_CHANCE: f32 = 0.35;
pub const TREE_RADIUS: f32 = 20.0;
pub const ROCK_SPAWN_CHANCE: f32 = 0.25;
pub const ROCK_MIN_SIZE: f32 = 24.0;
pub const ROCK_MAX_SIZE: f32 = 50.0;

pub const MOTORCYCLE_RADIUS: f32 = 26.0;
pub const MOTORCYCLE_MAX_SPEED: f32 = 1500.0;
pub const MOTORCYCLE_REV_SPEED: f32 = 240.0;
pub const MOTORCYCLE_ACCEL: f32 = 800.0;
pub const MOTORCYCLE_BRAKE: f32 = 1200.0;
pub const MOTORCYCLE_TURN_SPEED: f32 = 2.5;
pub const MOTORCYCLE_DRAG: f32 = 0.985;
pub const MOTORCYCLE_INTERACT_DIST: f32 = 90.0;

pub const ZOMBIE_SPEED: f32 = 120.0;
pub const ZOMBIE_SPAWN_INTERVAL: f32 = 3.0;
pub const ZOMBIE_MAX_COUNT: usize = 20;
pub const ZOMBIE_SPAWN_RADIUS_MIN: f32 = 400.0;
pub const ZOMBIE_SPAWN_RADIUS_MAX: f32 = 700.0;
pub const ZOMBIE_MAX_HP: i32 = 100;
pub const WAYPOINT_TOLERANCE: f32 = 20.0;
pub const DEATH_ANIM_DUR: f32 = 0.35;

pub const MAX_INVENTORY_SLOTS: usize = 9;
pub const HOTBAR_SLOTS: usize = 2;

pub const COLLISION_ITERATIONS: usize = 3;

pub const NAV_GRID_CELL_SIZE: f32 = 40.0;
pub const NAV_GRID_MARGIN: f32 = 22.0;

pub type Color = macroquad::color::Color;
pub type Vec2 = macroquad::math::Vec2;
