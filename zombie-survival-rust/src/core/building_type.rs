#![allow(dead_code)]

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DoorSpec { pub wall_idx: usize, pub offset: f32, pub width: f32 }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WallDef {
    pub x1: f32, pub y1: f32, pub x2: f32, pub y2: f32,
    pub color: Option<[f32; 3]>, pub texture: Option<String>,
    pub texture_mode: Option<String>, pub texture_uv: Option<Vec<f32>>, pub thickness: Option<f32>,
}

impl WallDef {
    pub fn translated(&self, dx: f32, dy: f32) -> Self {
        Self { x1: self.x1 + dx, y1: self.y1 + dy, x2: self.x2 + dx, y2: self.y2 + dy, ..self.clone() }
    }
    pub fn rotated_around(&self, ox: f32, oy: f32, cos_a: f32, sin_a: f32) -> Self {
        let rotate = |x: f32, y: f32| -> (f32, f32) {
            let dx = x - ox; let dy = y - oy;
            (ox + dx * cos_a - dy * sin_a, oy + dx * sin_a + dy * cos_a)
        };
        let (rx1, ry1) = rotate(self.x1, self.y1);
        let (rx2, ry2) = rotate(self.x2, self.y2);
        Self { x1: rx1, y1: ry1, x2: rx2, y2: ry2, ..self.clone() }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BuildingVariant {
    pub walls: Vec<WallDef>, pub doors: Vec<DoorSpec>,
    pub floor_polygons: Vec<Vec<[f32; 2]>>, pub bounding_box: [f32; 4],
}

impl BuildingVariant {
    pub fn floor_vertices(&self) -> &Vec<[f32; 2]> { self.floor_polygons.first().unwrap() }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BuildingType {
    pub id: String, pub label: String, pub weight: i32, pub landmark: bool,
    pub wall_thickness: f32, pub wall_color: [f32; 3], pub floor_color: [f32; 3],
    pub grid_color: [f32; 3], pub wall_texture: Option<String>, pub floor_texture: Option<String>,
    pub variants: Vec<BuildingVariant>,
}

pub struct BuildingRegistry {
    types: std::collections::HashMap<String, BuildingType>,
    pub building_pool: Vec<String>, pub landmark_pool: Vec<String>,
}

impl BuildingRegistry {
    pub fn load() -> Result<Self, Box<dyn std::error::Error>> {
        let config_dir = std::path::Path::new("config/buildings");
        let mut raw = Vec::new();
        if config_dir.exists() && config_dir.is_dir() {
            for entry in std::fs::read_dir(config_dir)? {
                let entry = entry?;
                let path = entry.path();
                if path.extension().and_then(|s| s.to_str()) == Some("json") {
                    let content = std::fs::read_to_string(&path)?;
                    let building: BuildingType = serde_json::from_str(&content)?;
                    raw.push(building);
                }
            }
        }
        let mut types = std::collections::HashMap::new();
        let mut building_pool = Vec::new();
        let mut landmark_pool = Vec::new();
        for building in raw {
            let id = building.id.clone();
            if building.weight > 0 && !building.landmark {
                for _ in 0..building.weight { building_pool.push(id.clone()); }
            }
            if building.landmark { landmark_pool.push(id.clone()); }
            types.insert(id, building);
        }
        Ok(Self { types, building_pool, landmark_pool })
    }
    pub fn get(&self, id: &str) -> Option<&BuildingType> { self.types.get(id) }
    pub fn get_random(&self) -> Option<&BuildingType> {
        if self.building_pool.is_empty() { return None; }
        let id = &self.building_pool[macroquad::rand::gen_range(0, self.building_pool.len())];
        self.types.get(id)
    }
    pub fn get_random_landmark(&self) -> Option<&BuildingType> {
        if self.landmark_pool.is_empty() { return None; }
        let id = &self.landmark_pool[macroquad::rand::gen_range(0, self.landmark_pool.len())];
        self.types.get(id)
    }
}

pub fn rgb_to_color(rgb: &[f32; 3]) -> crate::core::constants::Color {
    crate::core::constants::Color::new(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, 1.0)
}
