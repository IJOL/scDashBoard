"""How large the overlay is and where it goes: the pure rules, with no window here.

The player chooses the zoom by steps (2026-12-25, user: "escalar el overlay completo
todo, 1,5x 2x 3x"). It multiplies Windows' own scale, and on a monitor where it does
not fit the overlay is as large as it does.
"""

import math

STEPS = (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4)


def zoom_of(value) -> float:
    """The step that the config says: the largest that is not above it, and 1 for
    what is no number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1
    if isinstance(value, float) and not math.isfinite(value):
        return 1
    return max((zoom for zoom in STEPS if zoom <= value), default=1)


def step(zoom, up: bool) -> float:
    """The next step up or down; the same one at the ends."""
    index = STEPS.index(zoom_of(zoom)) + (1 if up else -1)
    return STEPS[max(0, min(len(STEPS) - 1, index))]


def fitting(zoom, size, monitor) -> float:
    """The largest step up to `zoom` with which `size` (width, height), already at
    Windows' own scale, is inside `monitor` (x, y, w, h); 1 at least."""
    width, height = size
    _x, _y, room_w, room_h = monitor
    return max((one for one in STEPS if one <= zoom and width * one <= room_w and height * one <= room_h), default=1)
