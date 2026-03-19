//! Inventory system

use crate::core::item::Item;

pub struct Inventory {
    slots: [Option<Item>; 9],
    hotbar: [usize; 2],
    selected: usize,
}

impl Inventory {
    pub fn new() -> Self {
        Self {
            slots: [None, None, None, None, None, None, None, None, None],
            hotbar: [0, 1],
            selected: 0,
        }
    }
    
    pub fn add(&mut self, item: Item) -> bool {
        for slot in &mut self.slots {
            if slot.is_none() {
                *slot = Some(item);
                return true;
            }
        }
        false
    }
    
    pub fn get(&self, slot: usize) -> Option<&Item> {
        if slot < 9 { self.slots[slot].as_ref() } else { None }
    }
    
    pub fn get_selected(&self) -> Option<&Item> {
        self.slots[self.selected].as_ref()
    }
    
    pub fn select(&mut self, slot: usize) {
        if slot < 9 { self.selected = slot; }
    }
}

impl Default for Inventory { fn default() -> Self { Self::new() } }
