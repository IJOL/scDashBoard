"""Two small wxhud widgets the window's pages share.

FixedLabel lines a column of names up (a Label measured at a fixed width);
LockGlyph is the lock icon a setting the group decides is shown with.
"""

from wxhud import Label
from wxhud.widget import Widget


class FixedLabel(Label):
    """A Label measured at a fixed width, so a column of them lines up; a
    longer text ends in an ellipsis, as any Label does."""

    def __init__(self, text, width, **kwargs):
        super().__init__(text, **kwargs)
        self._width = float(width)

    def measure(self, painter, width):
        return (self._width, super().measure(painter, width)[1])


class LockGlyph(Widget):
    """The lock icon in DIM, one row tall: a value the group sets."""

    SIZE = 11.0

    def measure(self, painter, width):
        return (14.0, float(painter.theme.row_h))

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.icon(x + w / 2, y + h / 2, "lock", self.SIZE, painter.theme.dim)
