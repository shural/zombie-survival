#[path = "src/editor/mod_editor.rs"]
mod mod_editor;

use mod_editor::ModEditor;

fn main() -> eframe::Result<()> {
    let native_options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([800.0, 600.0])
            .with_min_inner_size([600.0, 400.0]),
        ..Default::default()
    };
    
    eframe::run_native(
        "Mod Editor",
        native_options,
        Box::new(|cc| Ok(Box::new(ModEditor::new(cc)))),
    )
}
