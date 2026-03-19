#![allow(dead_code)]

use macroquad::prelude::*;
use crate::core::constants::WeatherType;

pub struct Raindrop { pub x: f32, pub y: f32, pub speed: f32 }
pub struct Puddle { pub x: f32, pub y: f32, pub radius: f32, pub alpha: f32 }

pub struct WeatherSystem {
    pub weather: WeatherType, pub time_of_day: f32,
    rain: Vec<Raindrop>, puddles: Vec<Puddle>,
    lightning_timer: f32, lightning_alpha: f32,
}

impl WeatherSystem {
    pub fn new() -> Self {
        let mut rain = Vec::with_capacity(500);
        for _ in 0..500 {
            rain.push(Raindrop {
                x: macroquad::rand::gen_range(0.0, crate::core::constants::WINDOW_WIDTH as f32),
                y: macroquad::rand::gen_range(0.0, crate::core::constants::WINDOW_HEIGHT as f32),
                speed: macroquad::rand::gen_range(800.0, 1200.0),
            });
        }
        Self { weather: WeatherType::Clear, time_of_day: 0.5, rain, puddles: Vec::new(), lightning_timer: 0.0, lightning_alpha: 0.0 }
    }
    
    pub fn update(&mut self, dt: f32, _camera: &crate::rendering::Camera) {
        self.time_of_day = (self.time_of_day + dt / crate::core::constants::DAY_LENGTH_SECONDS) % 1.0;
        match self.weather {
            WeatherType::Rain | WeatherType::Thunderstorm => {
                for drop in &mut self.rain {
                    drop.y += drop.speed * dt;
                    if drop.y > crate::core::constants::WINDOW_HEIGHT as f32 {
                        drop.y = 0.0;
                        drop.x = macroquad::rand::gen_range(0.0, crate::core::constants::WINDOW_WIDTH as f32);
                    }
                }
                if self.weather == WeatherType::Thunderstorm {
                    self.lightning_timer -= dt;
                    if self.lightning_timer <= 0.0 {
                        self.lightning_alpha = 1.0;
                        self.lightning_timer = macroquad::rand::gen_range(5.0, 15.0);
                    }
                    self.lightning_alpha = (self.lightning_alpha - dt * 2.0).max(0.0);
                }
            }
            _ => {}
        }
    }
    
    pub fn draw(&self, _camera: &crate::rendering::Camera) {
        match self.weather {
            WeatherType::Rain | WeatherType::Thunderstorm => {
                for drop in &self.rain {
                    let len = 10.0 * _camera.scale;
                    draw_line(drop.x, drop.y, drop.x, drop.y + len, 1.0, Color::new(0.7, 0.7, 0.8, 0.5));
                }
                if self.lightning_alpha > 0.0 {
                    draw_rectangle(0.0, 0.0, crate::core::constants::WINDOW_WIDTH as f32, crate::core::constants::WINDOW_HEIGHT as f32,
                        Color::new(1.0, 1.0, 1.0, self.lightning_alpha * 0.3));
                }
            }
            _ => {}
        }
        let night_factor = if self.time_of_day < 0.25 || self.time_of_day > 0.75 {
            ((self.time_of_day - 0.5).abs() - 0.25) * 4.0
        } else { 0.0 };
        if night_factor > 0.0 {
            draw_rectangle(0.0, 0.0, crate::core::constants::WINDOW_WIDTH as f32, crate::core::constants::WINDOW_HEIGHT as f32,
                Color::new(0.02, 0.02, 0.1, night_factor * 0.5));
        }
    }
    
    pub fn set_weather(&mut self, weather: WeatherType) { self.weather = weather; }
}

impl Default for WeatherSystem { fn default() -> Self { Self::new() } }
