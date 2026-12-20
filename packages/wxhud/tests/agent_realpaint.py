r"""Edge cases of the real window's paint (review item 127) that the
reviewer's test leaves open — protocol "Before coding a task item", step 3.

The reviewer's test pins scale 1.0 and whole/label boxes. These checks cover
what it leaves out: a window at a fractional scale (125 % / 150 % monitors),
an empty update region (the whole client area), the offscreen bitmap being
the size of the update box rather than of the window, and a Direct2D partial
repaint of text (the grayscale-vs-ClearType concern the fix avoids by never
clipping).

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_realpaint.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

from wxhud.testing import differs, ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, Label  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
FRAMES = []
RECORDERS = []
SENTINEL = (255, 0, 255)  # never drawn by the theme: marks what no piece covered


class Swatch(Widget):
    """Fills its rect with the theme's CYAN."""

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.cyan)


class Board(Widget):
    """Places each (widget, x, y, w, h) at that rect."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)


def copy(bitmap, x=0, y=0, w=None, h=None):
    w = bitmap.GetWidth() - x if w is None else w
    h = bitmap.GetHeight() - y if h is None else h
    return bitmap.GetSubBitmap(wx.Rect(int(x), int(y), int(w), int(h)))


class RecorderDC:
    """Takes the paint DC's place; records the bitmaps drawn on it."""

    def __init__(self, window, *args):
        self.window = window
        self.pieces = []
        RECORDERS.append(self)

    def DrawBitmap(self, bitmap, x, y=None, useMask=False):
        if isinstance(x, wx.Point):
            x, y = x.x, x.y
        self.pieces.append((int(x), int(y), copy(bitmap)))

    def Blit(self, xdest, ydest, width=None, height=None, source=None, xsrc=0, ysrc=0, *rest, **kwargs):
        if isinstance(xdest, wx.Point):
            xdest, ydest, width, height, xsrc, ysrc = xdest.x, xdest.y, ydest.width, ydest.height, source.x, source.y
        self.pieces.append((int(xdest), int(ydest), copy(source.GetSelectedBitmap(), xsrc, ysrc, width, height)))
        return True

    def SetClippingRegion(self, *args):
        pass

    def DestroyClippingRegion(self):
        pass

    def Clear(self):
        pass

    def IsOk(self):
        return True

    def GetSize(self):
        return self.window.GetClientSize()


def window_for(root, size, renderer, scale):
    frame = wx.Frame(None)
    FRAMES.append(frame)
    window = SurfaceWindow(frame, root, renderer=renderer)
    window.SetSize(size)
    window.scale = scale
    return window


def send_paint(window, box):
    window.GetUpdateRegion = lambda: wx.Region(*box) if box else wx.Region()
    names = ("AutoBufferedPaintDC", "PaintDC", "BufferedPaintDC", "ClientDC")
    saved = {name: getattr(wx, name) for name in names}
    for name in names:
        setattr(wx, name, RecorderDC)
    before = len(RECORDERS)
    error_before = getattr(sys, "last_value", None)
    try:
        event = wx.PyEvent(window.GetId(), wx.wxEVT_PAINT)
        event.SetEventObject(window)
        window.GetEventHandler().ProcessEvent(event)
    finally:
        for name, value in saved.items():
            setattr(wx, name, value)
    raised = getattr(sys, "last_value", None) is not error_before
    recorders = RECORDERS[before:]
    return (recorders[0] if recorders else None), raised


def new_canvas(size):
    canvas = wx.Bitmap(size[0], size[1], 32)
    dc = wx.MemoryDC(canvas)
    dc.SetBackground(wx.Brush(wx.Colour(*SENTINEL)))
    dc.Clear()
    dc.SelectObject(wx.NullBitmap)
    return canvas


def lay(canvas, recorder):
    dc = wx.MemoryDC(canvas)
    for x, y, bitmap in recorder.pieces:
        dc.DrawBitmap(bitmap, x, y)
    dc.SelectObject(wx.NullBitmap)


SIZE = (240, 160)
for renderer in ("default", "direct2d"):
    for scale in (1.5, 1.25):
        label = Label("Off")
        scene = Board((Swatch(), 10, 10, 20, 20), (Button("APPLY"), 60, 10, 80, 22),
                      (label, 10, 60, 150, 22))
        window = window_for(scene, SIZE, renderer, scale)
        full = window.render_to_bitmap()

        # 1. a full paint at a fractional scale matches render_to_bitmap
        recorder, raised = send_paint(window, (0, 0) + SIZE)
        check(f"[{renderer} @ {scale}] a full paint raises nothing", not raised,
              getattr(sys, "last_value", None))
        canvas = new_canvas(SIZE)
        if recorder is not None:
            lay(canvas, recorder)
        check(f"[{renderer} @ {scale}] a full paint matches render_to_bitmap",
              not differs(canvas, full, (0, 0) + SIZE))

        # 2. the offscreen bitmap is the size of the box, not of the window
        if recorder is not None and recorder.pieces:
            px, py, piece = recorder.pieces[0]
            check(f"[{renderer} @ {scale}] the painted bitmap is the box's size",
                  piece.GetWidth() == SIZE[0] and piece.GetHeight() == SIZE[1],
                  (piece.GetWidth(), piece.GetHeight()))

        # 3. a partial paint of the text keeps the rest of the window intact
        label.set_text("Connected")
        lx, ly, lw, lh = (int(v) for v in label.rect)
        canvas = new_canvas(SIZE)
        # lay the full render first, then the partial piece on top of it
        full_dc = wx.MemoryDC(canvas)
        full_dc.DrawBitmap(full, 0, 0)
        full_dc.SelectObject(wx.NullBitmap)
        recorder, raised = send_paint(window, (lx, ly, lw, lh))
        if recorder is not None:
            lay(canvas, recorder)
        check(f"[{renderer} @ {scale}] a partial paint raises nothing", not raised)
        check(f"[{renderer} @ {scale}] a partial paint keeps the rest of the window",
              not differs(canvas, full, (0, 0) + SIZE))

# 4. an empty update region paints the whole client area
window = window_for(Board((Swatch(), 10, 10, 20, 20)), SIZE, "default", 1.0)
recorder, raised = send_paint(window, None)
check("[default] an empty update region raises nothing", not raised,
      getattr(sys, "last_value", None))
canvas = new_canvas(SIZE)
if recorder is not None:
    lay(canvas, recorder)
check("[default] an empty update region paints the whole client area",
      not differs(canvas, window.render_to_bitmap(), (0, 0) + SIZE))

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")