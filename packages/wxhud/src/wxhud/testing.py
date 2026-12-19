"""Headless testing helpers: offscreen rendering and pixel reads.

Rendering a tree offscreen into a wx.Bitmap is how the suite stays headless:
no window is ever shown. Simulated input (clicks, drags, wheel, typing,
focus and hover queries) comes with the widget tasks.
"""

import wx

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
    width, height = size
    bitmap = wx.Bitmap(width, height, 32)
    bitmap.UseAlpha(True)
    dc = wx.MemoryDC(bitmap)
    dc.SetBackground(wx.Brush(wx.Colour(*theme.background)))
    dc.Clear()
    gc = context_for(dc, renderer)  # ValueError on an unknown renderer
    painter = Painter(gc, theme)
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


def pixel(bitmap, x, y):
    """The RGB of one pixel; alpha is unreliable after dc.Clear()."""
    image = bitmap.ConvertToImage()
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


def count(bitmap, rect, colour, tol=24):
    """Pixels inside `rect` whose colour is within `tol` per channel."""
    x, y, w, h = rect
    red, green, blue = colour
    image = bitmap.ConvertToImage()
    total = 0
    for py in range(y, y + h):
        for px in range(x, x + w):
            if (abs(image.GetRed(px, py) - red) <= tol
                    and abs(image.GetGreen(px, py) - green) <= tol
                    and abs(image.GetBlue(px, py) - blue) <= tol):
                total += 1
    return total


def differs(first, second, rect):
    """Whether any pixel inside `rect` differs between the two bitmaps."""
    x, y, w, h = rect
    one = first.ConvertToImage()
    two = second.ConvertToImage()
    for py in range(y, y + h):
        for px in range(x, x + w):
            if ((one.GetRed(px, py), one.GetGreen(px, py), one.GetBlue(px, py))
                    != (two.GetRed(px, py), two.GetGreen(px, py), two.GetBlue(px, py))):
                return True
    return False
