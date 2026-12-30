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


def compass(here, there) -> float:
    """The same as the compass of the game's own HUD says it, which does not count from the north
    but from the way to where the body's own y axis comes out, on its equator. Found on Fuego on
    2026-12-30: the HUD and the telemetry said 299 on a straight leg that went to 212, and this gives
    298. So it takes that the turn of the body is known. Not tried on a planet that turns."""
    return (heading(here, there) - heading(here, (0.0, 1.0, 0.0))) % 360.0
