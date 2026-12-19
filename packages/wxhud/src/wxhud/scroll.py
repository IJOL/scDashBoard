"""A vertical scroll view: wheel, thumb drag and track click.

Rects stay in surface coordinates: the child is laid out at `y - offset`, so
hit-testing and events need no translation. The natural height of the view
is zero — the viewport decides the height, never the content — so a scroll
view in a column takes its flex share instead of swallowing the column.
"""

from .painter import measuring_painter
from .theme import DEFAULT_THEME
from .widget import Widget, contains


class ScrollView(Widget):
    """Scrolls one child vertically inside its own rect."""

    THUMB_W = 6.0
    THUMB_MIN = 20.0

    def __init__(self, child, step=None):
        super().__init__()
        self.add(child)
        self.step = step
        self.offset = 0.0
        self._grab = None  # grab offset inside the thumb, while dragging

    @property
    def child(self):
        return self.children[0]

    def measure(self, painter, width):
        w, _height = self.child.measure(painter, width)
        return (w, 0.0)

    @property
    def content_height(self):
        return self.child.measure(measuring_painter(), self.rect[2])[1]

    def max_offset(self):
        return max(0.0, self.content_height - self.rect[3])

    def _step_px(self):
        return self.step if self.step is not None else 3 * DEFAULT_THEME.row_h

    def _thumb_len(self):
        return max(self.THUMB_MIN, self.rect[3] * self.rect[3] / max(1.0, self.content_height))

    def _free_track(self):
        return self.rect[3] - self._thumb_len()

    def _thumb_top(self):
        if self.max_offset() <= 0:
            return 0.0
        return self.offset / self.max_offset() * self._free_track()

    def scroll_to(self, y):
        """Clamp to the range; only a real change relayouts and invalidates."""
        new = min(max(0.0, float(y)), self.max_offset())
        if new == self.offset:
            return
        self.offset = new
        self.relayout()
        self.invalidate()

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        self.child.layout(x, y - self.offset, w, max(h, self.content_height))

    def hit(self, x, y):
        if not contains(self.rect, x, y):
            return None  # whatever the child covers, nothing outside the rect
        if self.max_offset() > 0 and x >= self.rect[0] + self.rect[2] - self.THUMB_W:
            return self  # the gutter: the track and the thumb take the press
        return self.child.hit(x, y)

    def on_mouse(self, event):
        rx, ry, rw, rh = self.rect
        if event.kind == "wheel":
            self.scroll_to(self.offset + (self._step_px() if event.wheel < 0
                                          else -self._step_px()))
            return True
        if self._grab is not None:
            if event.kind == "move":
                self.scroll_to((event.y - self._grab) / self._free_track() * self.max_offset())
                return True
            if event.kind == "up":
                self._grab = None
                return True
        if (event.kind == "down" and self.max_offset() > 0
                and event.x >= rx + rw - self.THUMB_W):
            top = self._thumb_top()
            if top <= event.y < top + self._thumb_len():
                self._grab = event.y - top  # keep the grab offset while dragging
            elif event.y < top:
                self.scroll_to(self.offset - rh)  # page up
            else:
                self.scroll_to(self.offset + rh)  # page down
            return True
        return False

    def ensure_visible(self, rect):
        """Scroll as little as possible so `rect` (surface coordinates) is
        inside the viewport: a widget below ends at the bottom edge, one
        above at the top edge, a visible one never moves."""
        vy, vh = self.rect[1], self.rect[3]
        top, bottom = rect[1], rect[1] + rect[3]
        if top >= vy and bottom <= vy + vh:
            return
        if bottom < vy:
            self.scroll_to(self.offset + (top - vy))
        else:
            self.scroll_to(self.offset + (bottom - vy - vh))

    def paint(self, painter):
        with painter.clip(*self.rect):
            super().paint(painter)  # the child, region skipping keeps working
        if self.max_offset() > 0:
            rx, ry, rw, _rh = self.rect
            painter.rect(rx + rw - self.THUMB_W, ry + self._thumb_top(),
                         self.THUMB_W, self._thumb_len(), fill=DEFAULT_THEME.cyan)
