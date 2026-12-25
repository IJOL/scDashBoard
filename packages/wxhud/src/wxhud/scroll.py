"""A vertical scroll view: wheel, thumb drag and track click.

Rects stay in surface coordinates: the child is laid out at `y - offset`, so
hit-testing and events need no translation. The natural height of the view
is zero — the viewport decides the height, never the content — so a scroll
view in a column takes its flex share instead of swallowing the column.
The content height is measured once per layout and kept: hit-testing and
painting must not measure the content again (the least-CPU goal). A scroll
step does not measure or lay the child out again either: it shifts the
rects the layout already made by the delta. The thumb lives in viewport
coordinates, so a press compares its own local y.

The wheel belongs to the view that moves: a notch that shifts the content —
even only part of the way to its end — is the view's alone, and one that
moves nothing (the content is already at its end that way) goes on to the
parent, so a list inside a page that scrolls too lets the page take the
wheel once the list is spent (item 308).
"""

import contextlib
import math

from .painter import measuring_painter
from .theme import DEFAULT_THEME, with_alpha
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
        self._grab = None    # grab offset inside the thumb, while dragging
        self._content = 0.0  # the content height, kept from the layout

    @property
    def child(self):
        return self.children[0]

    def measure(self, painter, width):
        w, _height = self.child.measure(painter, width)
        return (w, 0.0)

    @property
    def content_height(self):
        return self._content

    def _theme(self):
        """The surface's theme, or the default when not attached."""
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def max_offset(self):
        return max(0.0, self._content - self.rect[3])

    def _step_px(self):
        return self.step if self.step is not None else 3 * self._theme().row_h

    def _thumb_len(self):
        return max(self.THUMB_MIN, self.rect[3] * self.rect[3] / max(1.0, self._content))

    def _free_track(self):
        return self.rect[3] - self._thumb_len()

    def _thumb_top(self):
        """Viewport-relative, like the paint and the press test."""
        if self.max_offset() <= 0:
            return 0.0
        return self.offset / self.max_offset() * self._free_track()

    def _shift(self, dy):
        """Move the laid-out content by `dy` pixels: a scroll step shifts
        the rects the layout already made instead of measuring and laying
        the whole child out again."""
        stack = [self.child]
        while stack:
            widget = stack.pop()
            x, y, w, h = widget.rect
            widget.rect = (x, y + dy, w, h)
            stack.extend(widget.children)

    def scroll_to(self, y):
        """Clamp to the range on whole pixels; only a real change shifts
        the content and invalidates the viewport (a scroll step measures
        nothing). The offset is a count of whole pixels: it snaps to the
        nearest pixel, like the layout snaps every rect, and never passes
        the whole part of max_offset(), so the rects _shift moves stay on
        whole pixels and their 1 px borders stay crisp at any window
        scale."""
        top = self.max_offset()
        target = min(max(0.0, float(y)), top)
        new = min(math.floor(target + 0.5), math.floor(top))
        if new == self.offset:
            return
        delta = new - self.offset
        self.offset = new
        with self.surface.rearranging() if self.surface is not None else contextlib.nullcontext():
            self._shift(-delta)
        self.invalidate()

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        # The content height is measured once here and kept; content that
        # shrank, or a viewport that grew, clamps the offset (no blank view).
        self._content = self.child.measure(measuring_painter(self._theme()), w)[1]
        # The clamp keeps the offset a whole pixel count too — the whole
        # part of the new range — so a relayout under a fractional content
        # height cannot leave the next shift off whole pixels.
        self.offset = min(self.offset, math.floor(self.max_offset()))
        self.child.layout(x, y - self.offset, w, max(h, self._content))

    def hit(self, x, y):
        if not contains(self.rect, x, y):
            return None  # whatever the child covers, nothing outside the rect
        if self.max_offset() > 0 and x >= self.rect[0] + self.rect[2] - self.THUMB_W:
            return self  # the gutter: the track and the thumb take the press
        return self.child.hit(x, y)

    def on_mouse(self, event):
        rx, ry, rw, rh = self.rect
        if event.kind == "wheel":
            if self.max_offset() <= 0:
                return False  # the content fits: the wheel goes on to the parent
            # One event may carry several notches (a fast spin on Windows).
            before = self.offset
            self.scroll_to(self.offset - event.wheel * self._step_px())
            # A notch that moves the content — even only part of the way to
            # its end — is this view's alone; one that moves nothing (it is
            # already at its end that way) goes on to the parent, so the
            # page can scroll once the list is spent (item 308).
            return self.offset != before
        if self._grab is not None:
            if event.kind == "move":
                free = self._free_track()
                if free > 0:  # a viewport exactly THUMB_MIN tall has no track
                    self.scroll_to((event.y - ry - self._grab) / free * self.max_offset())
                return True
            if event.kind == "up":
                self._grab = None
                return True
        if (event.kind == "down" and self.max_offset() > 0
                and event.x >= rx + rw - self.THUMB_W):
            top = self._thumb_top()
            local_y = event.y - ry  # the thumb lives in viewport coordinates
            if top <= local_y < top + self._thumb_len():
                self._grab = local_y - top  # keep the grab offset while dragging
            elif local_y < top:
                self.scroll_to(self.offset - rh)  # page up
            else:
                self.scroll_to(self.offset + rh)  # page down
            return True
        return False

    def capture_lost(self):
        """The surface dropped our capture — the view hidden mid thumb-drag:
        the grab must not outlive it, or the next plain move over the
        gutter would scroll the view."""
        self._grab = None

    def ensure_visible(self, rect):
        """Scroll as little as possible so `rect` (surface coordinates) is
        inside the viewport: partly above goes to the top edge, partly
        below to the bottom edge, a visible one never moves."""
        vy, vh = self.rect[1], self.rect[3]
        top, bottom = rect[1], rect[1] + rect[3]
        if top >= vy and bottom <= vy + vh:
            return
        if top < vy:
            self.scroll_to(self.offset + (top - vy))
        else:
            self.scroll_to(self.offset + (bottom - vy - vh))

    def paint(self, painter):
        with painter.clip(*self.rect):
            super().paint(painter)  # the child, region skipping keeps working
        if self.max_offset() > 0:
            rx, ry, rw, _rh = self.rect
            colour = painter.theme.cyan
            if not self.is_active():
                # the disabled look: half alpha, like the simple widgets
                if len(colour) == 4:
                    colour = (*colour[:3], colour[3] // 2)
                else:
                    colour = with_alpha(colour, 0.5)
            painter.rect(rx + rw - self.THUMB_W, ry + self._thumb_top(),
                         self.THUMB_W, self._thumb_len(), fill=colour)
