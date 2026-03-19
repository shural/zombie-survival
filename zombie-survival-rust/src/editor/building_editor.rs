use eframe::egui::{self, Color32, RichText};
use serde::{Deserialize, Serialize};
use std::cell::RefCell;

#[derive(Clone, Serialize, Deserialize)]
pub struct WallDef { pub x1: f32, pub y1: f32, pub x2: f32, pub y2: f32 }
#[derive(Clone, Serialize, Deserialize)]
pub struct BuildingVariant { pub walls: Vec<WallDef>, pub bounding_box: [f32; 4] }
#[derive(Clone, Serialize, Deserialize)]
pub struct BuildingType {
    pub id: String, pub label: String, pub weight: i32, pub landmark: bool,
    pub wall_thickness: f32, pub variants: Vec<BuildingVariant>,
}

pub struct BuildingEditor {
    building: BuildingType,
    message: RefCell<String>,
}

impl BuildingEditor {
    pub fn new(_cc: &eframe::CreationContext<'_>) -> Self {
        Self {
            building: BuildingType {
                id: "new_building".to_string(), label: "New Building".to_string(), weight: 1, landmark: false,
                wall_thickness: 16.0,
                variants: vec![BuildingVariant { walls: vec![], bounding_box: [0.0, 0.0, 100.0, 100.0] }],
            },
            message: RefCell::new(String::new()),
        }
    }
    
    fn save_to_file(&self, path: &str) {
        match serde_json::to_string_pretty(&self.building) {
            Ok(json) => match std::fs::write(path, json) {
                Ok(_) => *self.message.borrow_mut() = format!("Saved: {}", path),
                Err(e) => *self.message.borrow_mut() = format!("Error: {}", e),
            },
            Err(e) => *self.message.borrow_mut() = format!("Error: {}", e),
        }
    }
}

impl eframe::App for BuildingEditor {
    fn save(&mut self, _storage: &mut dyn eframe::Storage) {}
    
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        egui::TopBottomPanel::top("top_panel").show(ctx, |ui| {
            ui.heading(RichText::new("Building Editor").size(20.0));
            ui.label(self.message.borrow().as_str());
        });
        
        egui::SidePanel::left("left_panel").show(ctx, |ui| {
            ui.heading("Properties");
            ui.horizontal(|ui| { ui.label("ID:"); ui.text_edit_singleline(&mut self.building.id); });
            ui.horizontal(|ui| { ui.label("Label:"); ui.text_edit_singleline(&mut self.building.label); });
            ui.horizontal(|ui| { ui.label("Weight:"); ui.add(egui::Slider::new(&mut self.building.weight, 0..=10)); });
            ui.checkbox(&mut self.building.landmark, "Landmark");
            
            ui.separator();
            if ui.button("Add Wall").clicked() {
                if let Some(v) = self.building.variants.first_mut() {
                    v.walls.push(WallDef { x1: 0.0, y1: 0.0, x2: 100.0, y2: 0.0 });
                }
            }
            if ui.button("Save").clicked() {
                self.save_to_file(&format!("config/buildings/{}.json", self.building.id));
            }
        });
        
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("Walls");
            if !self.building.variants.is_empty() {
                let variant = &mut self.building.variants[0];
                let mut remove: Option<usize> = None;
                for (i, wall) in variant.walls.iter_mut().enumerate() {
                    ui.collapsing(format!("Wall {}", i), |ui| {
                        ui.horizontal(|ui| {
                            ui.label("X1:"); ui.add(egui::DragValue::new(&mut wall.x1));
                            ui.label("Y1:"); ui.add(egui::DragValue::new(&mut wall.y1));
                            ui.label("X2:"); ui.add(egui::DragValue::new(&mut wall.x2));
                            ui.label("Y2:"); ui.add(egui::DragValue::new(&mut wall.y2));
                        });
                        if ui.button("Remove").clicked() { remove = Some(i); }
                    });
                }
                if let Some(idx) = remove { variant.walls.remove(idx); }
                
                ui.separator();
                ui.heading(format!("Preview ({} walls)", variant.walls.len()));
                let (resp, painter) = ui.allocate_painter(egui::vec2(400.0, 400.0), egui::Sense::hover());
                let c = resp.rect.center();
                for w in &variant.walls {
                    painter.line_segment([egui::pos2(c.x + w.x1 * 2.0, c.y + w.y1 * 2.0), egui::pos2(c.x + w.x2 * 2.0, c.y + w.y2 * 2.0)],
                        egui::Stroke::new(3.0, Color32::BROWN));
                }
            }
        });
    }
}
