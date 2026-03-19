#![allow(dead_code)]

use crate::core::item::ItemType;

#[derive(Clone, Copy, Debug, Default)]
pub struct Position { pub x: f32, pub y: f32 }
impl Position { pub fn new(x: f32, y: f32) -> Self { Self { x, y } } }

#[derive(Clone, Copy, Debug, Default)]
pub struct Velocity { pub vx: f32, pub vy: f32 }
impl Velocity { pub fn new(vx: f32, vy: f32) -> Self { Self { vx, vy } } }

#[derive(Clone, Copy, Debug, Default)]
pub struct Rotation { pub angle: f32 }
impl Rotation { pub fn new(angle: f32) -> Self { Self { angle } } }

#[derive(Clone, Debug)]
pub struct Sprite { pub path: String, pub width: f32, pub height: f32 }

#[derive(Clone, Copy, Debug)]
pub struct CircleShape { pub radius: f32, pub color: (f32, f32, f32, f32) }

#[derive(Clone, Copy, Debug)]
pub struct Health { pub current: i32, pub max: i32, pub dead: bool }
impl Health {
    pub fn new(max: i32) -> Self { Self { current: max, max, dead: false } }
    pub fn damage(&mut self, amount: i32) {
        self.current = (self.current - amount).max(0);
        if self.current <= 0 { self.dead = true; }
    }
}

#[derive(Clone, Debug)]
pub struct Player { pub speed: f32 }

#[derive(Clone, Debug)]
pub struct Zombie { pub speed: f32, pub path: Vec<(f32, f32)> }

#[derive(Clone, Debug)]
pub struct Weapon {
    pub item_type: ItemType, pub magazine: i32, pub max_magazine: i32,
    pub reloading: bool, pub fire_timer: f32,
}

#[derive(Clone, Debug)]
pub struct Inventory {
    pub slots: Vec<Option<crate::core::item::Item>>,
    pub held_slot: usize,
}
impl Inventory {
    pub fn new() -> Self { Self { slots: vec![None; 9], held_slot: 0 } }
    pub fn held_item(&self) -> Option<&crate::core::item::Item> {
        self.slots.get(self.held_slot).and_then(|s| s.as_ref())
    }
}
impl Default for Inventory { fn default() -> Self { Self::new() } }
