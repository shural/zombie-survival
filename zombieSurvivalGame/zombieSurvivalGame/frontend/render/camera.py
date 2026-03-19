from shared.constants import WINDOW_WIDTH, WINDOW_HEIGHT

_W2 = WINDOW_WIDTH  / 2.0
_H2 = WINDOW_HEIGHT / 2.0


class Camera:
    def __init__(self, init_x, init_y):
        self.scroll_x = float(init_x)
        self.scroll_y = float(init_y)
        # Zoom scale: 1.0 = normal, < 1.0 = zoom-out (wider viewport).
        # Set each frame by ScopeSystem via  camera.scale = scope.get_world_scale()
        self.scale: float = 1.0

    def update(self, target_x, target_y):
        """Update the camera to center on the target's (x, y) coordinates."""
        self.scroll_x = target_x - _W2
        self.scroll_y = target_y - _H2

    def apply(self, entity_x, entity_y):
        """
        World → screen coordinates, honouring the current zoom scale.

        When scale == 1.0 the result is identical to the original formula.
        When scale < 1.0 the world is shrunk around the screen centre so the
        player sees a wider area (sniper zoom-out).
        """
        base_x = entity_x - self.scroll_x   # unscaled screen x (= old result)
        base_y = entity_y - self.scroll_y
        if self.scale == 1.0:
            return base_x, base_y
        # Scale around screen centre
        sx = (base_x - _W2) * self.scale + _W2
        sy = (base_y - _H2) * self.scale + _H2
        return sx, sy
