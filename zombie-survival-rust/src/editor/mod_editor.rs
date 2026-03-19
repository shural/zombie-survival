use eframe::egui::{self, RichText};
use serde::{Deserialize, Serialize};
use std::cell::RefCell;

#[derive(Clone, Serialize, Deserialize, Default)]
pub struct ModBonuses { pub damage: Option<f32>, pub accuracy: Option<f32> }

#[derive(Clone, Serialize, Deserialize)]
pub struct AttachmentType {
    pub id: String, pub name: String, pub description: String, pub slots: Vec<String>, pub bonuses: ModBonuses,
}

pub struct ModEditor { attachment: AttachmentType, message: RefCell<String> }

impl ModEditor {
    pub fn new(_cc: &eframe::CreationContext<'_>) -> Self {
        Self {
            attachment: AttachmentType {
                id: "new_attachment".to_string(), name: "New Attachment".to_string(), description: String::new(),
                slots: vec![], bonuses: ModBonuses::default(),
            },
            message: RefCell::new(String::new()),
        }
    }
    
    fn save_to_file(&self, path: &str) {
        match serde_json::to_string_pretty(&self.attachment) {
            Ok(json) => match std::fs::write(path, json) {
                Ok(_) => *self.message.borrow_mut() = format!("Saved: {}", path),
                Err(e) => *self.message.borrow_mut() = format!("Error: {}", e),
            },
            Err(e) => *self.message.borrow_mut() = format!("Error: {}", e),
        }
    }
}

impl eframe::App for ModEditor {
    fn save(&mut self, _storage: &mut dyn eframe::Storage) {}
    
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        egui::TopBottomPanel::top("top_panel").show(ctx, |ui| {
            ui.heading(RichText::new("Mod Editor").size(20.0));
            ui.label(self.message.borrow().as_str());
        });
        
        egui::SidePanel::left("left_panel").show(ctx, |ui| {
            ui.heading("Properties");
            ui.horizontal(|ui| { ui.label("ID:"); ui.text_edit_singleline(&mut self.attachment.id); });
            ui.horizontal(|ui| { ui.label("Name:"); ui.text_edit_singleline(&mut self.attachment.name); });
            ui.label("Description:"); ui.text_edit_multiline(&mut self.attachment.description);
            
            ui.separator();
            ui.heading("Bonuses");
            if self.attachment.bonuses.damage.is_none() && ui.small_button("+ Damage").clicked() {
                self.attachment.bonuses.damage = Some(0.0);
            }
            if let Some(ref mut v) = self.attachment.bonuses.damage {
                ui.horizontal(|ui| { ui.label("Damage:"); ui.add(egui::DragValue::new(v)); });
            }
            if self.attachment.bonuses.accuracy.is_none() && ui.small_button("+ Accuracy").clicked() {
                self.attachment.bonuses.accuracy = Some(0.0);
            }
            if let Some(ref mut v) = self.attachment.bonuses.accuracy {
                ui.horizontal(|ui| { ui.label("Accuracy:"); ui.add(egui::DragValue::new(v)); });
            }
            
            ui.separator();
            if ui.button("Save").clicked() {
                self.save_to_file(&format!("config/attachments/{}.json", self.attachment.id));
            }
        });
        
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading(format!("Slots: {:?}", self.attachment.slots));
            ui.separator();
            ui.horizontal(|ui| {
                if ui.button("Add scope").clicked() && !self.attachment.slots.contains(&"scope".to_string()) {
                    self.attachment.slots.push("scope".to_string());
                }
                if ui.button("Add stock").clicked() && !self.attachment.slots.contains(&"stock".to_string()) {
                    self.attachment.slots.push("stock".to_string());
                }
            });
        });
    }
}
