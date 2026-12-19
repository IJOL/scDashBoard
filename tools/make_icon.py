r"""Draw src/assets/scDashBoard.ico in the overlay's palette.

    .venv\Scripts\python.exe tools\make_icon.py

A cyan ring with an amber dot on the overlay's dark background, drawn with
wx (no extra dependency) and saved as a Windows icon. Run it again only to
change the icon; the .ico is committed.
"""

import sys
from pathlib import Path

import wx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "assets" / "scDashBoard.ico"

CYAN = (53, 224, 255)
AMBER = (255, 176, 0)
DARK = (7, 11, 17)


def draw(size: int) -> wx.Image:
    bitmap = wx.Bitmap(size, size, 32)
    dc = wx.MemoryDC(bitmap)
    dc.SetBackground(wx.Brush(wx.Colour(*DARK)))
    dc.Clear()
    gc = wx.GraphicsContext.Create(dc)
    ring = size * 0.09
    gc.SetPen(wx.Pen(wx.Colour(*CYAN), max(1, int(ring))))
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    margin = size * 0.16
    gc.DrawEllipse(margin, margin, size - 2 * margin, size - 2 * margin)
    gc.SetPen(wx.TRANSPARENT_PEN)
    gc.SetBrush(wx.Brush(wx.Colour(*AMBER)))
    dot = size * 0.22
    gc.DrawEllipse((size - dot) / 2, (size - dot) / 2, dot, dot)
    del gc
    dc.SelectObject(wx.NullBitmap)
    return bitmap.ConvertToImage()


def main() -> int:
    app = wx.App(False)  # noqa: F841 (wx needs an app object to draw)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for size in (256, 128, 64):
        if draw(size).SaveFile(str(OUT), wx.BITMAP_TYPE_ICO):
            print(f"wrote {OUT} ({size} px)")
            return 0
    print("could not save the icon", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
