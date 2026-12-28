"""Small wxhud pieces the window's pages share.

FixedLabel lines a column of names up (a Label measured at a fixed width);
WrappedLabel goes on in as many lines as its text needs;
LinkLabel is a text that is clicked, underlined;
LockGlyph is the lock icon a setting the group decides is shown with;
set_caption changes a Button's caption. run_in_thread is how a page makes a
call that waits (the network, the game) without stopping the window.
"""

import math
import threading

import wx
from wxhud import Button, Label
from wxhud.widget import Widget


class FixedLabel(Label):
    """A Label measured at a fixed width, so a column of them lines up; a
    longer text ends in an ellipsis, as any Label does."""

    def __init__(self, text, width, **kwargs):
        super().__init__(text, **kwargs)
        self._width = float(width)

    def measure(self, painter, width):
        return (self._width, super().measure(painter, width)[1])


class WrappedLabel(Label):
    """A Label that goes on in more lines instead of ending in an ellipsis. `beside` is the
    width of what is beside it in its Row, gaps and all: a Row tells how wide it is itself."""

    LINE_H = 16.0  # from the second line on

    def __init__(self, text, beside=0, **kwargs):
        super().__init__(text, **kwargs)
        self._beside = float(beside)

    def lines(self, painter, width) -> list:
        return painter.wrap(self.text, self._size(painter.theme), max(1.0, width), self.weight)

    def measure(self, painter, width):
        room = width - self._beside
        lines = self.lines(painter, room)
        widest = max(painter.text_width(line, self._size(painter.theme), self.weight) for line in lines)
        return (min(room, widest + 1) if len(lines) > 1 else widest + 1, painter.theme.row_h + self.LINE_H * (len(lines) - 1))

    def paint(self, painter):
        theme, (x, y, w, _h) = painter.theme, self.rect
        size = self._size(theme)
        for n, line in enumerate(self.lines(painter, w + 1)):
            painter.text(x, y + theme.row_h / 2 + size * 0.35 + self.LINE_H * n, line, size, self._colour(self.color or theme.text), self.weight)


class LinkLabel(Button):
    """An address to click: a button that looks like a link."""

    SIZE = 13

    def measure(self, painter, width):
        return (math.ceil(painter.text_width(self.text, self.SIZE, 700)) + 1, painter.theme.row_h)

    def paint(self, painter):
        theme, (x, y, w, h) = painter.theme, self.rect
        colour = self._colour(theme.text if self.hovered or self.focused else theme.cyan)
        text = painter.fit(self.text, self.SIZE, w, 700)
        self._draw_text(painter, text, self.SIZE, colour, 700)
        painter.rect(x, round(y + h / 2 + self.SIZE * 0.35) + 2, painter.text_width(text, self.SIZE, 700), 1, fill=colour)


class LockGlyph(Widget):
    """The lock icon in DIM, one row tall: a value the group sets."""

    SIZE = 11.0

    def measure(self, painter, width):
        return (14.0, float(painter.theme.row_h))

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.icon(x + w / 2, y + h / 2, "lock", self.SIZE, painter.theme.dim)


def set_caption(button, text):
    """Change a wxhud Button's caption. Button has no setter; this takes the
    path Label.set_text takes (_replace_text), which lays the tree out again
    only when the caption's natural size changes."""
    if button.text != text:
        button._replace_text(text)


def run_in_thread(work, done):
    """Run `work` in a daemon thread; `done(value)` back on the wx thread."""
    def run():
        value = work()
        wx.CallAfter(done, value)
    threading.Thread(target=run, name="page-call", daemon=True).start()
