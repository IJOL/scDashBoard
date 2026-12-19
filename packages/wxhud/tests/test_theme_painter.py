r"""Acceptance tests for the wxhud package, theme, painter and offscreen
rendering — plan docs/superpowers/plans/2026-12-19-wxhud-core.md, task 1.

Written by the reviewer before the code: implement until this prints
"FAILURES: none"; do not edit these checks (say so in revision.md if one looks
wrong).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_theme_painter.py
"""

import dataclasses
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


# 1. the package ------------------------------------------------------------------
pyproject = ROOT / "pyproject.toml"
project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}) if pyproject.is_file() else {}
check("pyproject names the package wxhud 0.1.0",
      project.get("name") == "wxhud" and project.get("version") == "0.1.0", project)
check("pyproject asks for Python 3.12+ and only wxPython",
      project.get("requires-python") == ">=3.12" and project.get("dependencies") == ["wxPython>=4.2"], project)
check("the README exists", (ROOT / "README.md").is_file())

from wxhud.painter import Painter, measuring_painter  # noqa: E402
from wxhud.testing import count, differs, ensure_app, pixel, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME, Theme, with_alpha  # noqa: E402

check("wxhud never imports scDashBoard code", "helpers" not in sys.modules and "version" not in sys.modules)

app = ensure_app()
check("ensure_app returns the same app twice", ensure_app() is app)
T = DEFAULT_THEME

# 2. the theme --------------------------------------------------------------------
check("the palette is the overlay's",
      (T.cyan, T.amber, T.red, T.green, T.text, T.dim, T.dark)
      == ((53, 224, 255), (255, 176, 0), (255, 59, 48), (60, 230, 138), (224, 238, 245), (126, 152, 166), (7, 11, 17)))
check("the window background is mockup C's", T.background == (11, 17, 25))
check("font face and sizes", T.font_face == "Segoe UI"
      and (T.size_label, T.size_small, T.size_body, T.size_name) == (10, 11, 12, 12.5))
check("metrics", (T.pad, T.gap, T.row_h, T.cut) == (10, 8, 22, 12))
check("with_alpha turns 0..1 into 0..255",
      with_alpha((53, 224, 255), 0.5) == (53, 224, 255, 128)
      and with_alpha(T.red, 1.0) == (255, 59, 48, 255) and with_alpha(T.red, 0.0) == (255, 59, 48, 0))
try:
    T.cyan = (0, 0, 0)
    check("the theme is frozen", False, "assignment worked")
except dataclasses.FrozenInstanceError:
    check("the theme is frozen", True)
check("Theme() is the default theme", Theme() == T)

# 3. shapes on both renderers ------------------------------------------------------
for renderer in ("default", "direct2d"):
    bmp = render(lambda p: p.rect(10, 10, 20, 20, fill=T.cyan), (60, 40), renderer=renderer)
    check(f"[{renderer}] a filled rect lands where it was drawn, on the theme background",
          pixel(bmp, 15, 15) == T.cyan and pixel(bmp, 5, 5) == T.background, (pixel(bmp, 15, 15), pixel(bmp, 5, 5)))
try:
    render(lambda p: None, (10, 10), renderer="opengl")
    check("an unknown renderer is refused", False, "no error")
except ValueError:
    check("an unknown renderer is refused", True)

bmp = render(lambda p: p.cut_frame(0, 0, 40, 40, 12, fill=T.cyan), (40, 40))
check("cut_frame cuts the top-right and bottom-left corners",
      pixel(bmp, 38, 1) == T.background and pixel(bmp, 1, 38) == T.background
      and pixel(bmp, 1, 1) == T.cyan and pixel(bmp, 38, 38) == T.cyan,
      [pixel(bmp, *xy) for xy in ((38, 1), (1, 38), (1, 1), (38, 38))])
bmp = render(lambda p: p.cut_frame(0, 0, 40, 40, 12, stroke=T.cyan), (40, 40))
check("a stroked cut frame draws its edge and leaves its inside empty",
      pixel(bmp, 20, 20) == T.background and count(bmp, (0, 0, 40, 40), T.background) <= 1600 - 40)

bmp = render(lambda p: p.circle(20, 20, 8, fill=T.green), (40, 40))
check("circle", pixel(bmp, 20, 20) == T.green and pixel(bmp, 20, 5) == T.background)
bmp = render(lambda p: p.line(0, 10.5, 40, 10.5, T.red, 1), (40, 20))
check("line: ink in rows 9-11, none in rows 0-7 or 14-19",
      count(bmp, (0, 9, 40, 3), T.background) < 120
      and count(bmp, (0, 0, 40, 8), T.background) == 320 and count(bmp, (0, 14, 40, 6), T.background) == 240)
bmp = render(lambda p: p.poly([(0, 0), (20, 0), (0, 20)], fill=T.amber), (24, 24))
check("poly", pixel(bmp, 2, 2) == T.amber and pixel(bmp, 18, 18) == T.background)
bmp = render(lambda p: p.rect(0, 0, 20, 20, fill=with_alpha(T.cyan, 0.5)), (20, 20))
blend = pixel(bmp, 10, 10)
check("a half-transparent fill blends with the background",
      blend not in (T.cyan, T.background) and T.background[1] < blend[1] < T.cyan[1], blend)

# 4. text --------------------------------------------------------------------------
bmp = render(lambda p: p.text(4, 20, "STATUS", 12, T.text, weight=700), (100, 40))
check("text sits on its baseline: ink in rows 8-20, none in rows 0-5 or 24-39",
      count(bmp, (0, 8, 100, 13), T.background) < 100 * 13
      and count(bmp, (0, 0, 100, 6), T.background) == 600
      and count(bmp, (0, 24, 100, 16), T.background) == 1600)
bmp = render(lambda p: p.text(96, 20, "STATUS", 12, T.text, weight=700, align="r"), (100, 40))
check("right-aligned text ends at x", count(bmp, (98, 0, 2, 40), T.background) == 80
      and count(bmp, (40, 8, 56, 13), T.background) < 56 * 13)
bmp = render(lambda p: p.text(50, 20, "STATUS", 12, T.text, weight=700, align="c"), (100, 40))
left_ink = 50 * 13 - count(bmp, (0, 8, 50, 13), T.background)
right_ink = 50 * 13 - count(bmp, (50, 8, 50, 13), T.background)
check("centred text spreads on both sides of x", left_ink > 0 and right_ink > 0, (left_ink, right_ink))

mp = measuring_painter()
check("measuring_painter is cached", measuring_painter() is mp)
check("text_width grows with the text", mp.text_width("STATUS", 12, 700) > mp.text_width("STA", 12, 700) > 0)
check("bold text is wider than regular", mp.text_width("STATUS", 12, 700) > mp.text_width("STATUS", 12, 400))
long_name = "A long tab name that does not fit"
fitted = mp.fit(long_name, 12, 60)
check("fit cuts with an ellipsis inside the width",
      fitted.endswith("\u2026") and mp.text_width(fitted, 12) <= 60 and len(fitted) < len(long_name), fitted)
check("fit leaves short text alone", mp.fit("OK", 12, 60) == "OK")
check("fit returns nothing when not even the ellipsis fits", mp.fit("ABC", 12, 2) == "")

# 5. clipping and translation --------------------------------------------------------
def clipped(p):
    with p.clip(0, 0, 10, 10):
        p.rect(0, 0, 40, 40, fill=T.cyan)


bmp = render(clipped, (40, 40))
check("clip keeps drawing inside it", pixel(bmp, 5, 5) == T.cyan and pixel(bmp, 20, 20) == T.background)


def moved(p):
    with p.translate(5, 5):
        p.rect(0, 0, 1, 1, fill=T.cyan)


bmp = render(moved, (20, 20))
check("translate moves the origin", pixel(bmp, 5, 5) == T.cyan and pixel(bmp, 0, 0) == T.background)


def nested(p):
    with p.clip(10, 10, 10, 10):
        with p.translate(10, 10):
            p.rect(0, 0, 30, 30, fill=T.cyan)
    p.rect(30, 30, 2, 2, fill=T.red)  # after both blocks: no clip, no offset left


bmp = render(nested, (40, 40))
check("clip and translate nest and are undone on exit",
      pixel(bmp, 12, 12) == T.cyan and pixel(bmp, 25, 25) == T.background and pixel(bmp, 30, 30) == T.red,
      [pixel(bmp, *xy) for xy in ((12, 12), (25, 25), (30, 30))])

# 6. the testing helpers themselves ---------------------------------------------------
a = render(lambda p: p.rect(0, 0, 10, 10, fill=T.cyan), (40, 40))
b = render(lambda p: p.rect(0, 0, 10, 10, fill=T.red), (40, 40))
check("differs sees a change inside the rect and none outside it",
      differs(a, b, (0, 0, 10, 10)) and not differs(a, b, (20, 20, 10, 10)))
check("count with a tolerance", count(a, (0, 0, 10, 10), (60, 230, 250), tol=24) == 100
      and count(a, (0, 0, 10, 10), (60, 230, 250), tol=0) == 0)

# 7. a clean exit ---------------------------------------------------------------------
# A wx graphics context (or a font made from it) still alive when Python shuts
# down crashes the interpreter after everything printed fine (exit 139 /
# 0xC0000005). A script that keeps a measuring painter in a global must still
# exit cleanly.
import subprocess  # noqa: E402

keeper = (
    f"import sys; sys.path.insert(0, {str(ROOT / 'src')!r})\n"
    "from wxhud.testing import ensure_app, render\n"
    "from wxhud.painter import measuring_painter\n"
    "app = ensure_app()\n"
    "mp = measuring_painter(); mp.text_width('STATUS', 12, 700); mp.fit('A long tab name', 12, 40)\n"
    "bmp = render(lambda p: p.text(2, 12, 'AB', 12, (255, 255, 255)), (40, 20), renderer='direct2d')\n"
)
exit_code = subprocess.run([sys.executable, "-B", "-c", keeper], capture_output=True).returncode
check("a script that keeps a measuring painter and a bitmap exits cleanly", exit_code == 0, exit_code)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
