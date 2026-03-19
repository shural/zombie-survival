#[path = "src/editor/building_editor.rs"]
mod building_editor;

use building_editor::BuildingEditor;

fn main() -> eframe::Result<()> {
    let native_options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1024.0, 768.0])
            .with_min_inner_size([800.0, 600.0]),
        ..Default::default()
    };
    
    eframe::run_native(
        "Building Editor",
        native_options,
        Box::new(|cc| Ok(Box::new(BuildingEditor::new(cc)))),
    )
}
