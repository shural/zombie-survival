#![allow(dead_code)]

use serde::{Deserialize, Serialize};
use crate::core::constants::Color;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ItemType {
    Medkit, Ammo, Food, Key,
    Flashlight, Scope, SniperScope, Gunstock,
    MosinNagant, Ak47, Mp5, CompoundBow,
}

impl ItemType {
    pub fn is_weapon(&self) -> bool {
        matches!(self, Self::MosinNagant | Self::Ak47 | Self::Mp5 | Self::CompoundBow)
    }
    pub fn is_attachment(&self) -> bool {
        matches!(self, Self::Flashlight | Self::Scope | Self::SniperScope | Self::Gunstock)
    }
    pub fn is_general(&self) -> bool {
        matches!(self, Self::Medkit | Self::Ammo | Self::Food | Self::Key)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Item {
    pub item_type: ItemType,
    pub quantity: i32,
    pub attachments: std::collections::HashMap<String, String>,
}

impl Item {
    pub fn new(item_type: ItemType, quantity: i32) -> Self {
        Self { item_type, quantity, attachments: std::collections::HashMap::new() }
    }
    pub fn name(&self) -> String { item_name(self.item_type).to_string() }
    pub fn description(&self) -> &str { item_description(self.item_type) }
    pub fn color(&self) -> Color { item_color(self.item_type) }
    pub fn stackable(&self) -> bool { item_stackable(self.item_type) }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ItemConfig {
    pub item_type: String, pub name: String, pub label: String,
    pub color: [f32; 3], pub stackable: bool, pub description: String,
    pub attachment_tag: Option<String>, pub sprite_file: String, pub display_size: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Transform {
    pub rotate: Option<f32>, pub flip_x: Option<bool>,
}

pub struct ItemRegistry {
    items: std::collections::HashMap<ItemType, ItemConfig>,
}

impl ItemRegistry {
    pub fn load() -> Result<Self, Box<dyn std::error::Error>> {
        let content = std::fs::read_to_string("config/items.json")?;
        let json: serde_json::Value = serde_json::from_str(&content)?;
        let items_json = json.get("items").ok_or("Missing 'items'")?;
        let mut items = std::collections::HashMap::new();
        for (type_name, item_data) in items_json.as_object().unwrap() {
            let config: ItemConfig = serde_json::from_value(item_data.clone())?;
            let item_type = parse_item_type(type_name)?;
            items.insert(item_type, config);
        }
        Ok(Self { items })
    }
    pub fn get(&self, item_type: ItemType) -> Option<&ItemConfig> {
        self.items.get(&item_type)
    }
}

fn parse_item_type(name: &str) -> Result<ItemType, String> {
    match name {
        "medkit" => Ok(ItemType::Medkit),
        "ammo" => Ok(ItemType::Ammo),
        "food" => Ok(ItemType::Food),
        "key" => Ok(ItemType::Key),
        "flashlight" => Ok(ItemType::Flashlight),
        "scope" => Ok(ItemType::Scope),
        "sniper_scope" => Ok(ItemType::SniperScope),
        "gunstock" => Ok(ItemType::Gunstock),
        "mosin_nagant" => Ok(ItemType::MosinNagant),
        "ak47" => Ok(ItemType::Ak47),
        "mp5" => Ok(ItemType::Mp5),
        "compound_bow" => Ok(ItemType::CompoundBow),
        _ => Err(format!("Unknown item type: {}", name)),
    }
}

pub fn item_name(item_type: ItemType) -> &'static str {
    match item_type {
        ItemType::Medkit => "Med Kit",
        ItemType::Ammo => "Ammo Box",
        ItemType::Food => "Canned Food",
        ItemType::Key => "Key",
        ItemType::Flashlight => "Flashlight",
        ItemType::Scope => "Rifle Scope",
        ItemType::SniperScope => "16× Sniper Scope",
        ItemType::Gunstock => "Rifle Stock",
        ItemType::MosinNagant => "Mosin-Nagant M91/30",
        ItemType::Ak47 => "AK-47",
        ItemType::Mp5 => "MP5 SMG",
        ItemType::CompoundBow => "Compound Bow",
    }
}

pub fn item_description(item_type: ItemType) -> &'static str {
    match item_type {
        ItemType::Medkit => "Restores health.",
        ItemType::Ammo => "Refills your magazine.",
        ItemType::Food => "Reduces hunger.",
        ItemType::Key => "Opens a locked door.",
        ItemType::Flashlight => "Illuminates the dark.",
        ItemType::Scope => "4× telescopic sight.",
        ItemType::SniperScope => "16× long-range scope.",
        ItemType::Gunstock => "Reduces spread and recoil.",
        ItemType::MosinNagant => "7.62×54mmR. Five rounds.",
        ItemType::Ak47 => "7.62×39mm. Thirty rounds.",
        ItemType::Mp5 => "9mm. Thirty rounds.",
        ItemType::CompoundBow => "Hold to draw, release to fire.",
    }
}

pub fn item_color(item_type: ItemType) -> Color {
    match item_type {
        ItemType::Medkit => Color::new(220.0/255.0, 60.0/255.0, 60.0/255.0, 1.0),
        ItemType::Ammo => Color::new(220.0/255.0, 180.0/255.0, 50.0/255.0, 1.0),
        ItemType::Food => Color::new(60.0/255.0, 200.0/255.0, 90.0/255.0, 1.0),
        ItemType::Key => Color::new(100.0/255.0, 160.0/255.0, 255.0/255.0, 1.0),
        ItemType::Flashlight => Color::new(200.0/255.0, 200.0/255.0, 180.0/255.0, 1.0),
        ItemType::Scope => Color::new(60.0/255.0, 80.0/255.0, 55.0/255.0, 1.0),
        ItemType::SniperScope => Color::new(30.0/255.0, 50.0/255.0, 30.0/255.0, 1.0),
        ItemType::Gunstock => Color::new(120.0/255.0, 80.0/255.0, 45.0/255.0, 1.0),
        ItemType::MosinNagant => Color::new(140.0/255.0, 100.0/255.0, 60.0/255.0, 1.0),
        ItemType::Ak47 => Color::new(80.0/255.0, 90.0/255.0, 70.0/255.0, 1.0),
        ItemType::Mp5 => Color::new(60.0/255.0, 80.0/255.0, 100.0/255.0, 1.0),
        ItemType::CompoundBow => Color::new(40.0/255.0, 80.0/255.0, 40.0/255.0, 1.0),
    }
}

pub fn item_stackable(item_type: ItemType) -> bool {
    matches!(item_type, ItemType::Medkit | ItemType::Ammo | ItemType::Food)
}

pub fn item_attachment_tag(item_type: ItemType) -> Option<&'static str> {
    match item_type {
        ItemType::Scope => Some("4×"),
        ItemType::SniperScope => Some("16×"),
        ItemType::Gunstock => Some("托"),
        _ => None,
    }
}
