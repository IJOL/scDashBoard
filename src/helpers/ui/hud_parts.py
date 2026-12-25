"""Small wxhud pieces the window's pages share.

FixedLabel lines a column of names up (a Label measured at a fixed width);
LockGlyph is the lock icon a setting the group decides is shown with;
set_caption changes a Button's caption. run_in_thread is how a page makes a
call that waits (the network, the game) without stopping the window.
"""

import threading

import wx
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
