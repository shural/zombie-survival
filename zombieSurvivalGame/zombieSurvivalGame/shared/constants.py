# Screen settings
WINDOW_WIDTH = 1600
WINDOW_HEIGHT = 900
FPS = 60

# Scale: player diameter = 1 m = 36 px  (PLAYER_RADIUS = 18 px)
PIXELS_PER_METER = 36

# Colors (Minimalist Style)
COLOR_BG     = (245, 245, 245)   # Off-white background
COLOR_PLAYER = (20, 20, 20)      # Nearly black player
COLOR_ZOMBIE = (150, 20, 20)     # Red for zombies
COLOR_ITEM   = (50, 200, 50)     # Green for items

# Entity settings
# A balanced radius for 1600x900
PLAYER_RADIUS = 18
PLAYER_SPEED = 300 # pixels per second

# Environment/Time settings
DAY_LENGTH_SECONDS = 100.0        # How long a full day-night cycle takes in real seconds
COLOR_NIGHT_OVERLAY = (5, 5, 25) # Deep dark blue for midnight

# Weather settings
import enum
class WeatherType(enum.Enum):
    CLEAR = 1
    OVERCAST = 2
    RAIN = 3
    THUNDERSTORM = 4

COLOR_OVERCAST_OVERLAY = (20, 25, 30) # Dark hazy grey for clouds
COLOR_RAIN = (150, 180, 200, 150)     # Semi-transparent blue/grey for rain drops
COLOR_LIGHTNING = (255, 255, 255)     # Pure white for lightning flashes

# World / Environment settings
# Chunk size: 40m × 36px/m = 1440px. Large enough for buildings (max 10m),
# perfectly divisible into 160m city blocks (4 chunks per side).
WORLD_CHUNK_SIZE      = 1440  # pixels per chunk edge (= 40 m)
# WORLD_CHUNKS removed — world is infinite, chunks are generated on demand.

# Chunk streaming radii (in chunk units)
LOAD_RADIUS           = 10   # load chunks within this radius of the player
UNLOAD_RADIUS         = 12   # unload chunks farther than this

# City block = 4×4 chunks = 160m × 160m
CITY_BLOCK_CHUNKS     = 4

WALL_THICKNESS        = 16    # Default building wall thickness (pixels ~0.44 m)
BUILDING_SPAWN_CHANCE = 0.5   # Probability of a building per chunk
BUILDING_MIN_SIZE     = 180   # Min building bounding dimension (pixels = ~5 m)
BUILDING_MAX_SIZE     = 360   # Max building bounding dimension (pixels = ~10 m)
TREE_SPAWN_CHANCE     = 0.35  # Probability of a tree attempt per chunk
TREE_RADIUS           = 20    # Base tree trunk collision radius
ROCK_SPAWN_CHANCE     = 0.25  # Probability of a rock per chunk
ROCK_MIN_SIZE         = 24    # Min rock width/height
ROCK_MAX_SIZE         = 50    # Max rock width/height

# ---------------------------------------------------------------------------
# Motorcycle vehicle constants
# ---------------------------------------------------------------------------
MOTORCYCLE_RADIUS     = 26    # collision radius (px ≈ 0.72 m)
MOTORCYCLE_MAX_SPEED  = 1500  # px/s forward (≈ 5× PLAYER_SPEED)
MOTORCYCLE_REV_SPEED  = 240   # px/s reverse
MOTORCYCLE_ACCEL      = 800   # px/s² – throttle acceleration
MOTORCYCLE_BRAKE      = 1200  # px/s² – brake deceleration
MOTORCYCLE_TURN_SPEED = 2.5   # rad/s – max steering angular velocity
MOTORCYCLE_DRAG       = 0.985 # velocity retention per second (exponential decay)
MOTORCYCLE_INTERACT_DIST = 90  # max px distance to mount the bike
