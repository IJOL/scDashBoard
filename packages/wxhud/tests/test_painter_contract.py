r"""Acceptance tests for the review of wxhud core task 1 (items 74-76 and
88) — the painter's lifetime and its interface as the plan fixes it
(docs/superpowers/plans/2026-12-19-wxhud-core.md, Task 1 "Interfaces"), and
shapes drawn with a stroke and no fill.

Written by the reviewer before the fix: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_painter_contract.py
"""

import gc as pygc
import inspect
import subprocess
import sys
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

from wxhud import theme as theme_module  # noqa: E402
from wxhud.painter import Painter, measuring_painter  # noqa: E402
from wxhud.testing import count, ensure_app, pixel, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME, Theme  # noqa: E402

ensure_app()
T = DEFAULT_THEME

# 1. item 74: the toolkit keeps no strong reference to a painter --------------------
# A paint handler makes a painter per paint and never calls release(); the
# toolkit must not keep those painters (and their graphics contexts) alive.
bitmap = wx.Bitmap(20, 20, 32)
dc = wx.MemoryDC(bitmap)
context = wx.GraphicsRenderer.GetDefaultRenderer().CreateContext(dc)
painter = Painter(context, T)
painter.rect(0, 0, 5, 5, fill=T.cyan)
ref = weakref.ref(painter)
del painter, context
dc.SelectObject(wx.NullBitmap)
del dc
pygc.collect()
check("a painter nobody holds is freed (no strong reference in the toolkit)", ref() is None)

keeper = (
    f"import sys; sys.path.insert(0, {str(ROOT / 'src')!r})\n"
    "import wx\n"
    "from wxhud.testing import ensure_app\n"
    "from wxhud.painter import Painter\n"
    "app = ensure_app()\n"
    "bitmap = wx.Bitmap(20, 20, 32)\n"
    "dc = wx.MemoryDC(bitmap)\n"
    "held = Painter(wx.GraphicsRenderer.GetDefaultRenderer().CreateContext(dc))\n"
    "held.text(2, 12, 'AB', 12, (255, 255, 255))\n"
)
exit_code = subprocess.run([sys.executable, "-B", "-c", keeper], capture_output=True).returncode
check("a script that still holds a painter at exit exits cleanly", exit_code == 0, exit_code)

# 2. item 75: the interface the plan fixes ---------------------------------------------


def params(function):
    return [name for name in inspect.signature(function).parameters if name != "self"]


check("rect(x, y, w, h, fill, stroke, sw, radius)",
      params(Painter.rect) == ["x", "y", "w", "h", "fill", "stroke", "sw", "radius"], params(Painter.rect))
check("line(x1, y1, x2, y2, color, sw)",
      params(Painter.line) == ["x1", "y1", "x2", "y2", "color", "sw"], params(Painter.line))
check("circle(cx, cy, r, fill, stroke, sw)",
      params(Painter.circle) == ["cx", "cy", "r", "fill", "stroke", "sw"], params(Painter.circle))
check("poly(points, fill, stroke, sw, closed)",
      params(Painter.poly) == ["points", "fill", "stroke", "sw", "closed"], params(Painter.poly))
check("cut_frame(x, y, w, h, cut, fill, stroke, sw)",
      params(Painter.cut_frame) == ["x", "y", "w", "h", "cut", "fill", "stroke", "sw"], params(Painter.cut_frame))
check("text(x, y, s, size, color, weight, align, face) (plan 2 adds face)",
      params(Painter.text) == ["x", "y", "s", "size", "color", "weight", "align", "face"], params(Painter.text))
check("count's default tolerance is 24", inspect.signature(count).parameters["tol"].default == 24)
check("render(draw, size, theme, renderer)", params(render) == ["draw", "size", "theme", "renderer"], params(render))
check("measuring_painter(theme)", params(measuring_painter) == ["theme"], params(measuring_painter))
check("the theme module exports RGB", getattr(theme_module, "RGB", None) == tuple[int, int, int])

def attempt(name, probe):
    """check(name, probe()) that turns a TypeError (a missing keyword) into a FAIL."""
    try:
        result = probe()
    except TypeError as exc:
        check(name, False, exc)
        return
    check(name, result[0], result[1] if len(result) > 1 else "")


def rounded():
    bmp = render(lambda p: p.rect(0, 0, 30, 30, fill=T.cyan, radius=10), (30, 30))
    return pixel(bmp, 0, 0) == T.background and pixel(bmp, 15, 15) == T.cyan, (pixel(bmp, 0, 0), pixel(bmp, 15, 15))


def themed_background():
    bmp = render(lambda p: None, (10, 10), theme=Theme(background=(1, 2, 3)))
    return pixel(bmp, 5, 5) == (1, 2, 3), pixel(bmp, 5, 5)


MONO = Theme(font_face="Consolas")


def measured_with_theme():
    return (measuring_painter(MONO).text_width("iiii", 12) > measuring_painter().text_width("iiii", 12) + 4,)


def cached_per_theme():
    return (measuring_painter(MONO) is measuring_painter(MONO) and measuring_painter(MONO) is not measuring_painter(),)


def keywords():
    bmp = render(lambda p: (p.text(2, 15, "AB", 12, color=T.cyan), p.line(0, 18.5, 30, 18.5, color=T.red, sw=2)),
                 (30, 24))
    return (count(bmp, (0, 0, 30, 24), T.background, tol=0) < 30 * 24,)


attempt("radius rounds the corners", rounded)
attempt("render clears to the given theme's background", themed_background)
attempt("measuring_painter measures with the given theme's font", measured_with_theme)
attempt("measuring_painter is cached per theme", cached_per_theme)
attempt("color= and sw= work as keywords", keywords)

# 3. item 76: the small leftovers ------------------------------------------------------
readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("the README points at plan 4 (not task 4) for the install and CI",
      "task 4" not in readme and "plan 4" in readme)
sources = [ROOT / "README.md", ROOT / "pyproject.toml", *sorted((ROOT / "src" / "wxhud").glob("*.py"))]
missing = [path.name for path in sources if not path.read_text(encoding="utf-8").endswith("\n")]
check("every package file ends with a newline", not missing, missing)

# 4. item 88: shapes with a stroke and no fill ------------------------------------------
def outline_only(renderer):
    """A stroke-only rect and circle: their edge pixels are drawn, their insides are not."""
    try:
        bmp = render(lambda p: (p.rect(10, 10, 20, 20, stroke=T.cyan), p.circle(60, 20, 10, stroke=T.cyan)),
                     (80, 40), renderer=renderer)
    except Exception as exc:  # a wx name that does not exist, for instance
        return False, f"{type(exc).__name__}: {exc}"
    rect_ok = pixel(bmp, 20, 10) == T.cyan and pixel(bmp, 20, 20) == T.background
    circle_ok = pixel(bmp, 60, 20) == T.background and count(bmp, (49, 9, 23, 23), T.background, tol=0) < 23 * 23
    return rect_ok and circle_ok, (pixel(bmp, 20, 10), pixel(bmp, 20, 20), pixel(bmp, 60, 20))


for renderer in ("default", "direct2d"):
    ok, detail = outline_only(renderer)
    check(f"rect and circle draw a stroke with no fill ({renderer} renderer)", ok, detail)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
