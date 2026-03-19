#![allow(dead_code)]

use serde::{Deserialize, Serialize};
use crate::core::item::ItemType;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WeaponStats {
    pub crit_chance: Option<f32>, pub crit_damage: Option<i32>,
    pub mag_size: Option<i32>, pub fire_delay: Option<f32>, pub cycle_delay: Option<f32>,
    pub max_range: Option<f32>, pub muzzle_flash_dur: Option<f32>, pub muzzle_flash_intensity: Option<f32>,
    pub bullet_speed: Option<f32>, pub muzzle_offset: Option<f32>, pub full_auto: Option<bool>,
    pub random_spread: Option<f32>, pub stability_buildup: Option<f32>, pub stability_decay: Option<f32>,
    pub stability_max_spread: Option<f32>, pub stability_decay_delay: Option<f32>,
    pub reload_time: Option<f32>, pub reload_mode: Option<ReloadMode>,
    pub has_scope: Option<bool>, pub scope_spread_multiplier: Option<f32>,
    pub charge_time: Option<f32>, pub min_speed: Option<f32>, pub max_speed: Option<f32>,
    pub min_damage: Option<f32>, pub max_damage: Option<f32>, pub hit_radius: Option<f32>,
    pub arrow_len: Option<f32>, pub gravity: Option<f32>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ReloadMode { Single, Mag }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WeaponConfig {
    pub item_type: String, pub stats: WeaponStats, pub pattern: Vec<f32>,
}

pub struct WeaponRegistry {
    weapons: std::collections::HashMap<ItemType, WeaponConfig>,
}

impl WeaponRegistry {
    pub fn load() -> Result<Self, Box<dyn std::error::Error>> {
        let content = std::fs::read_to_string("config/weapons.json")?;
        let json: serde_json::Value = serde_json::from_str(&content)?;
        let weapons_json = json.get("weapons").ok_or("Missing 'weapons'")?;
        let mut weapons = std::collections::HashMap::new();
        for (type_name, weapon_data) in weapons_json.as_object().unwrap() {
            let config: WeaponConfig = serde_json::from_value(weapon_data.clone())?;
            let item_type = parse_item_type(type_name)?;
            weapons.insert(item_type, config);
        }
        Ok(Self { weapons })
    }
    pub fn get(&self, item_type: ItemType) -> Option<&WeaponConfig> { self.weapons.get(&item_type) }
    pub fn is_weapon(&self, item_type: ItemType) -> bool { self.weapons.contains_key(&item_type) }
}

fn parse_item_type(name: &str) -> Result<ItemType, String> {
    match name {
        "mosin_nagant" => Ok(ItemType::MosinNagant),
        "ak47" => Ok(ItemType::Ak47),
        "mp5" => Ok(ItemType::Mp5),
        "compound_bow" => Ok(ItemType::CompoundBow),
        _ => Err(format!("Unknown weapon type: {}", name)),
    }
}

#[derive(Debug, Clone)]
pub struct Weapon {
    pub item_type: ItemType, pub magazine: i32, pub max_magazine: i32,
    pub reloading: bool, pub reload_timer: f32, pub fire_timer: f32,
    pub stability: f32, pub pattern_index: usize,
}

impl Weapon {
    pub fn new(item_type: ItemType, config: &WeaponConfig) -> Self {
        let mag_size = config.stats.mag_size.unwrap_or(30);
        Self { item_type, magazine: mag_size, max_magazine: mag_size, reloading: false, reload_timer: 0.0, fire_timer: 0.0, stability: 0.0, pattern_index: 0 }
    }
    pub fn can_fire(&self, config: &WeaponConfig) -> bool {
        !self.reloading && self.magazine > 0 && self.fire_timer <= 0.0 && config.stats.mag_size.is_some()
    }
    pub fn fire(&mut self, config: &WeaponConfig) -> Option<f32> {
        if !self.can_fire(config) { return None; }
        let base_spread = config.stats.random_spread.unwrap_or(0.02);
        let max_spread = config.stats.stability_max_spread.unwrap_or(0.2);
        let stability_spread = base_spread + (self.stability * max_spread);
        let pattern_angle = if !config.pattern.is_empty() { config.pattern[self.pattern_index % config.pattern.len()] } else { 0.0 };
        use rand::Rng;
        let spread_offset = rand::thread_rng().gen_range(-stability_spread..=stability_spread);
        self.magazine -= 1;
        self.fire_timer = config.stats.fire_delay.unwrap_or(0.1);
        self.pattern_index += 1;
        if config.stats.full_auto.unwrap_or(false) {
            self.stability = (self.stability + config.stats.stability_buildup.unwrap_or(0.05)).min(1.0);
        }
        Some(pattern_angle + spread_offset)
    }
    pub fn start_reload(&mut self, config: &WeaponConfig) {
        if !self.reloading && self.magazine < self.max_magazine {
            self.reloading = true;
            self.reload_timer = config.stats.reload_time.unwrap_or(2.0);
        }
    }
    pub fn update(&mut self, dt: f32, _config: &WeaponConfig) {
        if self.fire_timer > 0.0 { self.fire_timer -= dt; }
        if self.reloading {
            self.reload_timer -= dt;
            if self.reload_timer <= 0.0 { self.complete_reload(_config); }
        }
        if self.fire_timer <= 0.0 && self.stability > 0.0 {
            let decay = _config.stats.stability_decay.unwrap_or(0.5);
            self.stability = (self.stability - decay * dt).max(0.0);
        }
    }
    fn complete_reload(&mut self, config: &WeaponConfig) {
        self.reloading = false;
        match config.stats.reload_mode.unwrap_or(ReloadMode::Mag) {
            ReloadMode::Mag => self.magazine = self.max_magazine,
            ReloadMode::Single => self.magazine = (self.magazine + 1).min(self.max_magazine),
        }
    }
    pub fn get_spread(&self, config: &WeaponConfig, is_scoped: bool) -> f32 {
        let base_spread = config.stats.random_spread.unwrap_or(0.02);
        let max_spread = config.stats.stability_max_spread.unwrap_or(0.2);
        let stability_spread = base_spread + (self.stability * max_spread);
        if is_scoped && config.stats.has_scope.unwrap_or(false) {
            stability_spread * config.stats.scope_spread_multiplier.unwrap_or(0.2)
        } else {
            stability_spread
        }
    }
}

#[derive(Debug, Clone)]
pub struct Bow {
    pub charging: bool, pub charge_timer: f32, pub arrow_in_flight: bool,
}

impl Bow {
    pub fn new() -> Self { Self { charging: false, charge_timer: 0.0, arrow_in_flight: false } }
    pub fn start_charge(&mut self) { if !self.charging && !self.arrow_in_flight { self.charging = true; self.charge_timer = 0.0; } }
    pub fn update(&mut self, dt: f32, _config: &WeaponConfig) { if self.charging { self.charge_timer += dt; } }
    pub fn release(&mut self) -> f32 { self.charging = false; self.arrow_in_flight = true; (self.charge_timer / 0.9).min(1.0) }
    pub fn get_arrow_speed(&self, config: &WeaponConfig, charge: f32) -> f32 {
        let min_speed = config.stats.min_speed.unwrap_or(250.0);
        let max_speed = config.stats.max_speed.unwrap_or(750.0);
        min_speed + (max_speed - min_speed) * charge
    }
    pub fn get_arrow_damage(&self, config: &WeaponConfig, charge: f32) -> f32 {
        let min_damage = config.stats.min_damage.unwrap_or(15.0);
        let max_damage = config.stats.max_damage.unwrap_or(105.0);
        min_damage + (max_damage - min_damage) * charge
    }
}
