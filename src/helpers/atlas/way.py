"""The way over the ground from one spot of a planet to another (the saved spots' design, 2026-12-30)."""

import math


def heading(here, there) -> float:
    """The heading to begin with, in degrees from north by the east, along the shortest way
    over the ground: the spots are km from the planet's middle, on axes that turn with it. It
    changes on the way, and the more so the longer it is."""
    x, y, z = here
    towards_east = -y * there[0] + x * there[1]
    flat = math.hypot(x, y)
    towards_north = (-z * (x * there[0] + y * there[1]) + flat * flat * there[2]) / (math.hypot(x, y, z) or 1.0)
    return math.degrees(math.atan2(towards_east, towards_north)) % 360.0
