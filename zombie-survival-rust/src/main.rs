use macroquad::prelude::*;
mod core; mod ecs; mod world; mod rendering; mod collision; mod pathfinding;
use core::constants;
use ecs::systems::{Player, ZombieSpawner};
use rendering::Camera;
use collision::CollisionSystem;
use pathfinding::NavGrid;
use world::World;

fn window_conf() -> Conf {
    Conf {
        window_title: "Zombie Survival".to_string(),
        window_width: constants::WINDOW_WIDTH as i32,
        window_height: constants::WINDOW_HEIGHT as i32,
        window_resizable: false,
        ..Default::default()
    }
}

#[macroquad::main(window_conf)]
async fn main() {
    let mut player = Player::new(0.0, 0.0);
    let mut camera = Camera::new(0.0, 0.0);
    let mut zombie_spawner = ZombieSpawner::new();
    let collision_system = CollisionSystem::new();
    let mut nav_grid = NavGrid::new(756, 756);
    let mut world = World::new();
    
    let mut last_time = get_time();
    
    loop {
        let current_time = get_time();
        let dt = ((current_time - last_time) as f32).min(0.1);
        last_time = current_time;
        
        clear_background(constants::COLOR_BG);
        
        if is_key_down(KeyCode::Escape) { break; }
        
        player.update(dt, &camera);
        camera.update(player.position.x, player.position.y);
        world.update(player.position.x, player.position.y);
        
        let colliders = world.get_colliders(player.position.x, player.position.y);
        let (new_x, new_y) = collision_system.resolve_entity(
            player.position.x, player.position.y, 18.0, &colliders, 3
        );
        player.position.x = new_x;
        player.position.y = new_y;
        
        nav_grid.rebuild(&colliders, player.position.x - 15000.0, player.position.y - 15000.0);
        zombie_spawner.update(dt, player.position.x, player.position.y, Some(&nav_grid));
        
        for zombie in zombie_spawner.zombies_mut() {
            let (nx, ny) = collision_system.resolve_entity(zombie.position.x, zombie.position.y, 18.0, &colliders, 3);
            zombie.position.x = nx;
            zombie.position.y = ny;
        }
        
        world.draw(&camera);
        zombie_spawner.draw(&camera);
        player.draw(&camera);
        
        draw_text(&format!("FPS: {:.0}", get_fps()), 10.0, 20.0, 20.0, BLACK);
        draw_text(&format!("Pos: ({:.0}, {:.0})", player.position.x, player.position.y), 10.0, 40.0, 20.0, BLACK);
        draw_text(&format!("Zombies: {}", zombie_spawner.zombies().len()), 10.0, 60.0, 20.0, BLACK);
        draw_text(&format!("Chunks: {}", world.chunks.len()), 10.0, 80.0, 20.0, BLACK);
        
        next_frame().await;
    }
}
