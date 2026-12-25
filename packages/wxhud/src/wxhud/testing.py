"""Headless testing helpers: offscreen rendering and pixel reads.

Rendering a tree offscreen into a wx.Bitmap is how the suite stays headless:
no window is ever shown. Simulated input (clicks, drags, wheel, typing,
focus and hover queries) comes with the widget tasks.
"""

import wx

from .events import KeyEvent, MouseEvent
from .painter import Painter, context_for
from .theme import DEFAULT_THEME

_APP = None


def ensure_app():
    """The one wx.App of the process, created on first use."""
    global _APP
    if _APP is None:
        _APP = wx.App(False)
    return _APP


def render(draw, size, theme=DEFAULT_THEME, renderer="default"):
    """Render `draw(painter)` offscreen into a bitmap on the theme background.

    The graphics context and the painter are released in a `finally`: a wx
    graphics context still alive at Python shutdown crashes the
    interpreter after everything printed fine.
    """
    ensure_app()
    width, height = int(size[0]), int(size[1])  # wx.Bitmap takes ints
    bitmap = wx.Bitmap(width, height, 32)
    bitmap.UseAlpha(True)
    dc = wx.MemoryDC(bitmap)
    dc.SetBackground(wx.Brush(wx.Colour(*theme.background)))
    dc.Clear()
    gc = context_for(dc, renderer)  # ValueError on an unknown renderer
    painter = Painter(gc, theme, renderer)
    try:
        # An opaque background through the context: dc.Clear() leaves the
        # alpha channel at 0, and a half-transparent fill would then
        # composite against nothing.
        painter.rect(0, 0, width, height, fill=theme.background)
        draw(painter)
    finally:
        painter.release()
        # The context must die while the DC is still selected: a Direct2D
        # context flushes into its DC on destruction, and after the bitmap
        # is detached the drawing is lost.
        del gc
        dc.SelectObject(wx.NullBitmap)
    return bitmap


def pixel(bmp, x, y):
    """The RGB of one pixel; alpha is unreliable after dc.Clear()."""
    image = bmp.ConvertToImage()
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


def count(bmp, rect, color, tol=24):
    """Pixels inside `rect` whose colour is within `tol` per channel."""
    x, y, w, h = rect
    red, green, blue = color
    image = bmp.ConvertToImage()
    total = 0
    for py in range(y, y + h):
        for px in range(x, x + w):
            if (abs(image.GetRed(px, py) - red) <= tol
                    and abs(image.GetGreen(px, py) - green) <= tol
                    and abs(image.GetBlue(px, py) - blue) <= tol):
                total += 1
    return total


def differs(a, b, rect):
    """Whether any pixel inside `rect` differs between the two bitmaps."""
    x, y, w, h = rect
    one = a.ConvertToImage()
    two = b.ConvertToImage()
    for py in range(y, y + h):
        for px in range(x, x + w):
            if ((one.GetRed(px, py), one.GetGreen(px, py), one.GetBlue(px, py))
                    != (two.GetRed(px, py), two.GetGreen(px, py), two.GetBlue(px, py))):
                return True
    return False


# -- synthetic input ------------------------------------------------------------------

def move(surface, x, y):
    """A pointer move in surface coordinates: the hover follows it."""
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def click(surface, x, y):
    """A down and an up on the same spot: a click when the widget is there."""
    move(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def double_click(surface, x, y):
    """Two presses in a row on the same spot, the second said to be a double
    click's, as Windows sends them."""
    click(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y), double=True))
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def drag(surface, start, end):
    """Press at `start`, move to `end`, release there."""
    move(surface, *start)
    surface.dispatch_mouse(MouseEvent("down", float(start[0]), float(start[1])))
    move(surface, *end)
    surface.dispatch_mouse(MouseEvent("up", float(end[0]), float(end[1])))


def wheel(surface, x, y, notches):
    """One wheel event per notch, negative downwards."""
    for _ in range(abs(int(notches))):
        surface.dispatch_mouse(MouseEvent("wheel", float(x), float(y),
                                          wheel=1 if notches > 0 else -1))


def press(surface, key, *mods):
    """A key event with the given modifiers ("ctrl", "shift", "alt")."""
    surface.dispatch_key(KeyEvent(key, mods=frozenset(mods)))


def type_text(surface, text):
    """Type `text`: one "char" key event per character, no modifiers."""
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


def shortcut(surface, char, *mods):
    """A "char" key event for `char` with the given modifiers."""
    surface.dispatch_key(KeyEvent("char", frozenset(mods), char))


def paint(surface):
    """Render the surface at its size on its own theme's background."""
    return render(lambda painter: surface.paint(painter), surface.size, theme=surface.theme)
