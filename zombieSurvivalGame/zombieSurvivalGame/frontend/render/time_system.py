import math
from shared.constants import DAY_LENGTH_SECONDS

class TimeSystem:
    def __init__(self):
        self.current_time = 0.0
        self.time_scale = 1.0  # Multiplier for time passage
        
    def update(self, dt):
        """Update the internal clock based on delta time."""
        self.current_time += dt * self.time_scale
        
        # Keep time wrapping around within the day length
        if self.current_time >= DAY_LENGTH_SECONDS:
            self.current_time -= DAY_LENGTH_SECONDS

    def set_time(self, t: float) -> None:
        """Directly set the current time, wrapping into [0, DAY_LENGTH_SECONDS)."""
        self.current_time = t % DAY_LENGTH_SECONDS

    def snap_to_day(self) -> None:
        """Jump to noon (maximum brightness)."""
        self.current_time = 0.0          # progress=0 → darkness=0

    def snap_to_night(self) -> None:
        """Jump to midnight (maximum darkness)."""
        self.current_time = DAY_LENGTH_SECONDS * 0.5   # progress=0.5 → darkness=1

    def get_darkness_factor(self):
        """
        Returns a float between 0.0 (high noon) and 1.0 (midnight).
        We use a simple cosine wave mapped to [0, 1] so that the transition
        is completely smooth.
        """
        # Calculate how far we are through the day [0.0 - 1.0]
        progress = self.current_time / DAY_LENGTH_SECONDS
        
        # We want: 0.0 progress = noon (darkness 0)
        # 0.5 progress = midnight (darkness 1)
        # 1.0 progress = noon (darkness 0)
        
        # A standard cosine wave goes from 1 to -1 to 1.
        # We shift and scale it so it goes 0 -> 1 -> 0 over the period.
        # math.cos(0) = 1 (we want 0), so we negate and add 1, then divide by 2.
        # -cos(x) + 1 / 2 gives:
        # 0 -> 0
        # pi -> 1
        # 2pi -> 0
        radians = progress * 2.0 * math.pi
        
        darkness = (-math.cos(radians) + 1.0) / 2.0
        return darkness
