#![allow(dead_code)]

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct CircleCollider { pub x: f32, pub y: f32, pub radius: f32 }

impl CircleCollider {
    pub fn new(x: f32, y: f32, radius: f32) -> Self { Self { x, y, radius } }
    pub fn contains_point(&self, px: f32, py: f32) -> bool {
        let dx = px - self.x; let dy = py - self.y;
        dx * dx + dy * dy <= self.radius * self.radius
    }
    pub fn intersects_circle(&self, other: &CircleCollider) -> bool {
        let dx = self.x - other.x; let dy = self.y - other.y;
        let dist_sq = dx * dx + dy * dy;
        let min_dist = self.radius + other.radius;
        dist_sq <= min_dist * min_dist
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct SegmentCollider {
    pub x1: f32, pub y1: f32, pub x2: f32, pub y2: f32, pub thickness: f32,
}

impl SegmentCollider {
    pub fn new(x1: f32, y1: f32, x2: f32, y2: f32, thickness: f32) -> Self {
        Self { x1, y1, x2, y2, thickness }
    }
    pub fn closest_point(&self, px: f32, py: f32) -> (f32, f32) {
        let dx = self.x2 - self.x1; let dy = self.y2 - self.y1;
        let len_sq = dx * dx + dy * dy;
        if len_sq == 0.0 { return (self.x1, self.y1); }
        let t = ((px - self.x1) * dx + (py - self.y1) * dy / len_sq).max(0.0).min(1.0);
        (self.x1 + t * dx, self.y1 + t * dy)
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct RectCollider { pub x: f32, pub y: f32, pub width: f32, pub height: f32 }

impl RectCollider {
    pub fn new(x: f32, y: f32, width: f32, height: f32) -> Self { Self { x, y, width, height } }
    pub fn left(&self) -> f32 { self.x }
    pub fn right(&self) -> f32 { self.x + self.width }
    pub fn top(&self) -> f32 { self.y }
    pub fn bottom(&self) -> f32 { self.y + self.height }
    pub fn center(&self) -> (f32, f32) { (self.x + self.width / 2.0, self.y + self.height / 2.0) }
    pub fn contains_point(&self, px: f32, py: f32) -> bool {
        px >= self.left() && px <= self.right() && py >= self.top() && py <= self.bottom()
    }
    pub fn intersects_rect(&self, other: &RectCollider) -> bool {
        self.left() < other.right() && self.right() > other.left() &&
        self.top() < other.bottom() && self.bottom() > other.top()
    }
    pub fn closest_point(&self, px: f32, py: f32) -> (f32, f32) {
        let cx = px.max(self.left()).min(self.right());
        let cy = py.max(self.top()).min(self.bottom());
        (cx, cy)
    }
}

#[derive(Debug, Clone, Copy)]
pub struct CollisionResult {
    pub collided: bool, pub new_x: f32, pub new_y: f32,
    pub normal_x: f32, pub normal_y: f32, pub penetration: f32,
}

impl CollisionResult {
    pub fn none() -> Self {
        Self { collided: false, new_x: 0.0, new_y: 0.0, normal_x: 0.0, normal_y: 0.0, penetration: 0.0 }
    }
    pub fn resolved(x: f32, y: f32) -> Self {
        Self { collided: true, new_x: x, new_y: y, normal_x: 0.0, normal_y: 0.0, penetration: 0.0 }
    }
}

#[derive(Debug, Clone)]
pub enum Collider {
    Segment(SegmentCollider),
    Circle(CircleCollider),
    Rect(RectCollider),
}

impl Collider {
    pub fn get_bounding_box(&self) -> (f32, f32, f32, f32) {
        match self {
            Collider::Segment(seg) => {
                let (min_x, min_y) = (seg.x1.min(seg.x2), seg.y1.min(seg.y2));
                let (max_x, max_y) = (seg.x1.max(seg.x2), seg.y1.max(seg.y2));
                let h = seg.thickness / 2.0;
                (min_x - h, min_y - h, max_x - min_x + seg.thickness, max_y - min_y + seg.thickness)
            }
            Collider::Circle(c) => (c.x - c.radius, c.y - c.radius, c.radius * 2.0, c.radius * 2.0),
            Collider::Rect(r) => (r.x, r.y, r.width, r.height),
        }
    }
}
