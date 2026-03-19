//! Audio system - procedural and playback

use rodio::{Source, Sink};
use std::sync::{Arc, Mutex};

pub struct AudioSystem {
    sink: Option<Arc<Sink>>,
}

impl AudioSystem {
    pub fn new() -> Self { Self { sink: None } }
    
    pub fn play_sound(&self, path: &str) {
        // Placeholder - actual implementation would load and play
        log::info!("Playing sound: {}", path);
    }
    
    pub fn play_gunshot(&self, weapon_type: &str) {
        self.play_sound(&format!("audio/gun_{}.mp3", weapon_type));
    }
}

impl Default for AudioSystem { fn default() -> Self { Self::new() } }
