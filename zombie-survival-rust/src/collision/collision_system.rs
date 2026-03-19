use crate::collision::collider::{Collider, RectCollider, SegmentCollider};

pub struct CollisionSystem;

impl CollisionSystem {
    pub fn new() -> Self { Self }
    
    pub fn resolve_circle_vs_segment(cx: f32, cy: f32, radius: f32, segment: &SegmentCollider) -> (f32, f32, bool) {
        let (cpx, cpy) = segment.closest_point(cx, cy);
        let nx = cx - cpx;
        let ny = cy - cpy;
        let dist_sq = nx * nx + ny * ny;
        let push = radius + segment.thickness / 2.0;
        if dist_sq >= push * push { return (cx, cy, false); }
        if dist_sq == 0.0 {
            let dx = segment.x2 - segment.x1;
            let dy = segment.y2 - segment.y1;
            let len: f32 = (dx * dx + dy * dy).sqrt();
            let (nnx, nny) = if len == 0.0 { (1.0, 0.0) } else { (-dy / len, dx / len) };
            return (cx + nnx * push, cy + nny * push, true);
        }
        let dist: f32 = dist_sq.sqrt();
        let overlap = push - dist;
        (cx + nx / dist * overlap, cy + ny / dist * overlap, true)
    }
    
    pub fn resolve_circle_vs_circle(ax: f32, ay: f32, ra: f32, bx: f32, by: f32, rb: f32, a_pushable: bool, b_pushable: bool) -> (f32, f32, f32, f32, bool) {
        let dx = ax - bx;
        let dy = ay - by;
        let dist_sq = dx * dx + dy * dy;
        let min_dist = ra + rb;
        if dist_sq >= min_dist * min_dist { return (ax, ay, bx, by, false); }
        let (ndx, ndy, dist): (f32, f32, f32) = if dist_sq == 0.0 {
            (1.0, 0.0, 0.0)
        } else {
            let d: f32 = dist_sq.sqrt();
            (dx / d, dy / d, d)
        };
        let overlap = min_dist - dist;
        if a_pushable && b_pushable {
            let half = overlap / 2.0;
            (ax + ndx * half, ay + ndy * half, bx - ndx * half, by - ndy * half, true)
        } else if a_pushable {
            (ax + ndx * overlap, ay + ndy * overlap, bx, by, true)
        } else if b_pushable {
            (ax, ay, bx - ndx * overlap, by - ndy * overlap, true)
        } else {
            (ax, ay, bx, by, true)
        }
    }
    
    pub fn resolve_circle_vs_rect(cx: f32, cy: f32, radius: f32, rect: &RectCollider) -> (f32, f32, bool) {
        let closest_x = cx.max(rect.x).min(rect.x + rect.width);
        let closest_y = cy.max(rect.y).min(rect.y + rect.height);
        let dx = cx - closest_x;
        let dy = cy - closest_y;
        let dist_sq = dx * dx + dy * dy;
        if dist_sq >= radius * radius { return (cx, cy, false); }
        if dist_sq == 0.0 {
            let pl = cx - rect.x + radius;
            let pr = rect.x + rect.width - cx + radius;
            let pt = cy - rect.y + radius;
            let pb = rect.y + rect.height - cy + radius;
            let min_pen = pl.min(pr).min(pt).min(pb);
            if min_pen == pl { return (rect.x - radius, cy, true); }
            else if min_pen == pr { return (rect.x + rect.width + radius, cy, true); }
            else if min_pen == pt { return (cx, rect.y - radius, true); }
            else { return (cx, rect.y + rect.height + radius, true); }
        }
        let dist: f32 = dist_sq.sqrt();
        let overlap = radius - dist;
        (cx + dx / dist * overlap, cy + dy / dist * overlap, true)
    }
    
    pub fn resolve_entity(&self, entity_x: f32, entity_y: f32, entity_radius: f32, colliders: &[Collider], _iterations: usize) -> (f32, f32) {
        let mut cx = entity_x;
        let mut cy = entity_y;
        for collider in colliders {
            match collider {
                Collider::Segment(seg) => { let (nx, ny, _) = Self::resolve_circle_vs_segment(cx, cy, entity_radius, seg); cx = nx; cy = ny; }
                Collider::Circle(c) => { let (nx, ny, _, _, _) = Self::resolve_circle_vs_circle(cx, cy, entity_radius, c.x, c.y, c.radius, true, false); cx = nx; cy = ny; }
                Collider::Rect(r) => { let (nx, ny, _) = Self::resolve_circle_vs_rect(cx, cy, entity_radius, r); cx = nx; cy = ny; }
            }
        }
        (cx, cy)
    }
}
impl Default for CollisionSystem { fn default() -> Self { Self::new() } }
