#![allow(dead_code)]

use std::collections::{BinaryHeap, HashMap};
use std::cmp::Ordering;

pub struct NavGrid {
    walkable: Vec<bool>,
    origin_x: f32, origin_y: f32,
    cols: usize, rows: usize,
    cell_size: f32,
}

impl NavGrid {
    pub const CELL_SIZE: f32 = 40.0;
    pub const GRID_MARGIN: f32 = 22.0;
    
    pub fn new(cols: usize, rows: usize) -> Self {
        Self { walkable: vec![true; cols * rows], origin_x: 0.0, origin_y: 0.0, cols, rows, cell_size: Self::CELL_SIZE }
    }
    
    pub fn is_walkable(&self, col: usize, row: usize) -> bool {
        if col >= self.cols || row >= self.rows { return false; }
        self.walkable[row * self.cols + col]
    }
    
    pub fn set_walkable(&mut self, col: usize, row: usize, walkable: bool) {
        if col < self.cols && row < self.rows { self.walkable[row * self.cols + col] = walkable; }
    }
    
    pub fn world_to_cell(&self, wx: f32, wy: f32) -> (isize, isize) {
        let lx = wx - self.origin_x;
        let ly = wy - self.origin_y;
        ((lx / self.cell_size) as isize, (ly / self.cell_size) as isize)
    }
    
    pub fn cell_to_world_center(&self, col: usize, row: usize) -> (f32, f32) {
        let wx = self.origin_x + col as f32 * self.cell_size + self.cell_size / 2.0;
        let wy = self.origin_y + row as f32 * self.cell_size + self.cell_size / 2.0;
        (wx, wy)
    }
    
    pub fn rebuild(&mut self, obstacles: &[crate::collision::Collider], origin_x: f32, origin_y: f32) {
        self.origin_x = origin_x;
        self.origin_y = origin_y;
        self.walkable.fill(true);
        for collider in obstacles { self.block_collider(collider); }
    }
    
    fn block_collider(&mut self, collider: &crate::collision::Collider) {
        let (min_x, min_y, width, height) = collider.get_bounding_box();
        let start_col: usize = (((min_x - self.origin_x) / self.cell_size) as usize).max(0).min(self.cols - 1);
        let start_row: usize = (((min_y - self.origin_y) / self.cell_size) as usize).max(0).min(self.rows - 1);
        let end_col: usize = ((((min_x + width) - self.origin_x) / self.cell_size) as usize).max(0).min(self.cols - 1);
        let end_row: usize = ((((min_y + height) - self.origin_y) / self.cell_size) as usize).max(0).min(self.rows - 1);
        for row in start_row..=end_row {
            for col in start_col..=end_col { self.set_walkable(col, row, false); }
        }
    }
    
    pub fn find_path(&self, start: (f32, f32), goal: (f32, f32)) -> Option<Vec<(f32, f32)>> {
        let (start_col, start_row) = self.world_to_cell(start.0, start.1);
        let (goal_col, goal_row) = self.world_to_cell(goal.0, goal.1);
        if start_col < 0 || start_row < 0 || goal_col < 0 || goal_row < 0 { return None; }
        if !self.is_walkable(start_col as usize, start_row as usize) ||
           !self.is_walkable(goal_col as usize, goal_row as usize) { return None; }
        let start = (start_col as usize, start_row as usize);
        let goal = (goal_col as usize, goal_row as usize);
        self.astar(start, goal)
    }
    
    fn astar(&self, start: (usize, usize), goal: (usize, usize)) -> Option<Vec<(f32, f32)>> {
        let mut open_set = BinaryHeap::new();
        let mut came_from: HashMap<(usize, usize), (usize, usize)> = HashMap::new();
        let mut g_score: HashMap<(usize, usize), f32> = HashMap::new();
        g_score.insert(start, 0.0);
        open_set.push(Node { position: start, f_score: self.heuristic(start, goal) });
        while let Some(Node { position: current, .. }) = open_set.pop() {
            if current == goal { return Some(self.reconstruct_path(&came_from, current)); }
            for neighbor in self.get_neighbors(current) {
                let tentative_g = g_score.get(&current).unwrap_or(&f32::MAX) + 1.0;
                if tentative_g < *g_score.get(&neighbor).unwrap_or(&f32::MAX) {
                    came_from.insert(neighbor, current);
                    g_score.insert(neighbor, tentative_g);
                    open_set.push(Node { position: neighbor, f_score: tentative_g + self.heuristic(neighbor, goal) });
                }
            }
        }
        None
    }
    
    fn heuristic(&self, a: (usize, usize), b: (usize, usize)) -> f32 {
        let dx = (a.0 as i32 - b.0 as i32).abs() as f32;
        let dy = (a.1 as i32 - b.1 as i32).abs() as f32;
        (dx + dy).sqrt()
    }
    
    fn get_neighbors(&self, pos: (usize, usize)) -> Vec<(usize, usize)> {
        let mut neighbors = Vec::new();
        let (col, row) = pos;
        let directions = [(0isize, -1isize), (0, 1), (-1, 0), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)];
        for (dc, dr) in directions.iter() {
            let nc = col as isize + dc;
            let nr = row as isize + dr;
            if nc >= 0 && nr >= 0 && (nc as usize) < self.cols && (nr as usize) < self.rows {
                if self.is_walkable(nc as usize, nr as usize) { neighbors.push((nc as usize, nr as usize)); }
            }
        }
        neighbors
    }
    
    fn reconstruct_path(&self, came_from: &HashMap<(usize, usize), (usize, usize)>, mut current: (usize, usize)) -> Vec<(f32, f32)> {
        let mut path = vec![self.cell_to_world_center(current.0, current.1)];
        while let Some(&prev) = came_from.get(&current) {
            path.push(self.cell_to_world_center(prev.0, prev.1));
            current = prev;
        }
        path.reverse();
        path
    }
}

#[derive(PartialEq)]
struct Node { position: (usize, usize), f_score: f32 }

impl Ord for Node {
    fn cmp(&self, other: &Self) -> Ordering {
        other.f_score.partial_cmp(&self.f_score).unwrap_or(Ordering::Equal)
    }
}

impl Eq for Node {}

impl PartialOrd for Node {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> { Some(self.cmp(other)) }
}
