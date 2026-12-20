"""The overlay's visual language in one place.

One theme, frozen: the palette is exactly the overlay's (and the mockups'
window background), the fonts are the overlay's faces and pixel sizes, and
the metrics are the overlay's padding, gap, row height and cut size.
"""

import dataclasses

RGB = tuple[int, int, int]

CYAN = (53, 224, 255)
AMBER = (255, 176, 0)
RED = (255, 59, 48)
GREEN = (60, 230, 138)
TEXT = (224, 238, 245)
DIM = (126, 152, 166)
DARK = (7, 11, 17)
BACKGROUND = (11, 17, 25)  # mockup C's solid window background


@dataclasses.dataclass(frozen=True)
class Theme:
    """Palette, fonts and metrics; every default is the overlay's."""

    background: tuple = BACKGROUND
    cyan: tuple = CYAN
    amber: tuple = AMBER
    red: tuple = RED
    green: tuple = GREEN
    text: tuple = TEXT
    dim: tuple = DIM
    dark: tuple = DARK
    font_face: str = "Segoe UI"
    size_label: float = 10      # section labels, weight 700, upper case
    size_small: float = 11
    size_body: float = 12
    size_name: float = 13.0     # whole pixels: wx cannot draw a fractional size
    pad: int = 10
    gap: int = 8
    row_h: int = 22
    cut: int = 12               # cut corners: top-right and bottom-left
    font_mono: str = "Consolas"          # the mockups' field text
    font_icons: str = "Segoe MDL2 Assets"  # the icon glyphs (icons.ICONS)
    size_tiny: float = 9                 # table headers, upper case


DEFAULT_THEME = Theme()


def with_alpha(color, alpha):
    """(r, g, b) and 0..1 into (r, g, b, 0..255)."""
    red, green, blue = color
    return (red, green, blue, round(alpha * 255))
