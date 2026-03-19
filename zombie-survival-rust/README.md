# Zombie Survival - Rust Port

A top-down zombie survival game with infinite world generation, written in Rust.

## Features

- **Infinite World**: Chunk-based streaming world generation
- **Zombie AI**: Pathfinding with A* algorithm
- **Combat**: Multiple weapons (AK-47, MP5, Mosin-Nagant, Compound Bow)
- **Dynamic Lighting**: Real-time shadows and light sources
- **Weather System**: Rain, thunderstorms, day/night cycle
- **Building System**: Procedurally generated buildings

## Building

```bash
# Development build
cargo build

# Release build (optimized)
cargo build --release

# Run the game
cargo run
```

## Controls

- **WASD** - Move
- **Mouse** - Aim
- **Left Click** - Fire weapon
- **R** - Reload
- **1-9** - Select inventory slot
- **ESC** - Exit

## Requirements

- Rust 1.70+
- macOS, Linux, or Windows

## Architecture

```
src/
├── main.rs          # Game loop
├── core/            # Shared types (constants, items, weapons)
├── ecs/             # Entity systems (player, zombie)
├── world/           # World generation (chunks, cities, buildings)
├── rendering/       # Graphics (camera, lighting, weather)
├── collision/       # Collision detection
├── pathfinding/     # A* pathfinding
├── audio/           # Sound system
└── inventory/       # Inventory management
```

## License

MIT

## Tools

The project includes two standalone editor tools:

### Building Editor

Create and edit building JSON configurations with a visual interface.

```bash
cargo run --bin building_editor
```

Features:
- Visual wall placement editor
- Building properties (weight, landmark flag, wall thickness)
- Live preview
- Export to `config/buildings/`

### Mod Editor

Create weapon attachment/mod configurations.

```bash
cargo run --bin mod_editor
```

Features:
- Attachment property editing
- Bonus configuration (damage, accuracy, recoil)
- Slot assignment
- Export to `config/attachments/`

## Project Statistics

- **Total Rust LOC:** ~2,500
- **Binaries:** 3 (game, building_editor, mod_editor)
- **Dependencies:** 15 crates
- **Build Time:** ~2 minutes (debug), ~5 minutes (release)
