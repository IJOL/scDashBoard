r"""Edge cases of wxhud plan 2 task 1 (fonts, icons, small buttons, review
item 128) that the reviewer's test leaves open — protocol "Before coding a
task item", step 3.

The reviewer's test pins the interfaces and the happy paths. These checks
cover what it leaves out, as its hints ask: the disabled look and the focus
ring of an IconButton, `fit` passed a `face` on a string that needs cutting,
and a few icon geometry edge cases.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_icons_buttons.py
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


from wxhud import testing  # noqa: E402
from wxhud.icons import ICONS  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, IconButton  # noqa: E402

ensure_app()
MP = measuring_painter()
FRAMES = []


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


def surface_for(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def ink_strength(bmp, rect, background=T.background):
    """The summed per-channel difference from the background inside `rect`:
    how much ink is there, faintly counted."""
    x, y, w, h = rect
    image = bmp.ConvertToImage()
    total = 0
    for py in range(y, y + h):
        for px in range(x, x + w):
            rgb = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            total += sum(abs(rgb[i] - background[i]) for i in range(3))
    return total


# 1. fit with a face on a string that needs cutting --------------------------------
# Segoe UI's M is wider than Consolas's, so the two faces cut this string at
# different points: the comparison below proves the face is really used.
long_mixed = "MMMMMMMMMMMMMMMM"
cut = MP.fit(long_mixed, 11, 35, face="Consolas")
check("fit(face=...) on a string that needs cutting ends in an ellipsis",
      cut.endswith("…"), cut)
check("... and the cut fits the width measured in that face",
      MP.text_width(cut, 11, face="Consolas") <= 35, MP.text_width(cut, 11, face="Consolas"))
# the same string in the default face cuts at a different point: the face is used
cut_default = MP.fit(long_mixed, 11, 35)
check("... and the default face cuts it differently (the face is really used)",
      cut != cut_default, (cut, cut_default))
# a string that fits is returned untouched, in the face
check("fit(face=...) returns a fitting string untouched",
      MP.fit("ii", 11, 24, face="Consolas") == "ii")

# 2. icon geometry edge cases ------------------------------------------------------------
for renderer in ("default", "direct2d"):
    # a fractional centre still centres the glyph's ink on it
    bmp = render(lambda p: p.icon(20.5, 20.5, "play", 12, T.cyan), (41, 41), renderer=renderer)
    image = bmp.ConvertToImage()
    xs = [x for x in range(41) if any(
        (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y)) != T.background
        for y in range(41))]
    ys = [y for y in range(41) if any(
        (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y)) != T.background
        for x in range(41))]
    centre_x = (min(xs) + max(xs)) / 2 if xs else None
    centre_y = (min(ys) + max(ys)) / 2 if ys else None
    check(f"[{renderer}] an icon at a fractional centre is centred on it",
          centre_x is not None and abs(centre_x - 20.5) <= 1.5 and abs(centre_y - 20.5) <= 1.5,
          (centre_x, centre_y))
    # a smaller glyph stays inside a proportionally smaller box
    small = render(lambda p: p.icon(16, 16, "check", 8, T.cyan), (32, 32), renderer=renderer)
    image = small.ConvertToImage()
    outside = sum(
        1 for x in range(32) for y in range(32)
        if (x < 8 or x >= 24 or y < 8 or y >= 24)
        and (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y)) != T.background)
    check(f"[{renderer}] a size-8 icon stays inside its 16 x 16 box", outside == 0, outside)

# 3. the small Button ---------------------------------------------------------------------
small = Button("APPLY", None, "normal", True)
normal = Button("APPLY")
check("a small Button is narrower than a normal one",
      small.measure(MP, 1e9)[0] < normal.measure(MP, 1e9)[0],
      (small.measure(MP, 1e9), normal.measure(MP, 1e9)))
check("... and its natural width is the 10 px bold caption plus 6 px each side",
      abs(small.measure(MP, 1e9)[0] - (MP.text_width("APPLY", 10, 700) + 12)) <= 1,
      small.measure(MP, 1e9))
# a small Button still calls back and respects disabled
calls = []
small_cb = Button("GO", on_click=lambda: calls.append(1), small=True)
surface = surface_for(Board((small_cb, 0, 0, small_cb.measure(MP, 1e9)[0], T.row_h)), (60, 30))
testing.click(surface, 10, 10)
check("a small Button calls back on click", calls == [1], calls)
small_cb.set_enabled(False)
testing.click(surface, 10, 10)
check("... and nothing when disabled", calls == [1], calls)

# 4. the IconButton's disabled look -------------------------------------------------------
enabled = IconButton("close", kind="plain")
disabled = IconButton("close", kind="plain")
disabled.set_enabled(False)
surface_e = surface_for(Board((enabled, 10, 10, 22, 22)), (60, 40))
surface_d = surface_for(Board((disabled, 10, 10, 22, 22)), (60, 40))
bmp_e = paint(surface_e)
bmp_d = paint(surface_d)
strength_e = ink_strength(bmp_e, (10, 10, 22, 22))
strength_d = ink_strength(bmp_d, (10, 10, 22, 22))
check("a disabled IconButton still draws its glyph", strength_d > 0, strength_d)
check("... at half alpha: clearly fainter than the enabled one",
      strength_d < strength_e * 0.8, (strength_e, strength_d))
check("... and visibly different from it", testing.differs(bmp_e, bmp_d, (10, 10, 22, 22)))
# a disabled IconButton calls nothing
calls = []
dead = IconButton("play", on_click=lambda: calls.append(1))
surface = surface_for(Board((dead, 10, 10, 22, 22)), (60, 40))
dead.set_enabled(False)
surface.focus(dead)
testing.click(surface, 21, 21)
testing.press(surface, "space")
testing.press(surface, "enter")
check("a disabled IconButton calls nothing on click, Space or Enter", calls == [], calls)

# 5. the IconButton's focus ring ----------------------------------------------------------
button = IconButton("minimize", kind="plain")
surface = surface_for(Board((button, 10, 10, 22, 22)), (60, 40))
resting = paint(surface)
surface.focus(button)
focused = paint(surface)
check("a focused IconButton draws its focus ring (pixels change)",
      testing.differs(resting, focused, (10, 10, 22, 22)))
check("... and nothing is drawn outside its rect",
      ink_strength(focused, (0, 0, 10, 40)) == 0 and ink_strength(focused, (32, 0, 28, 40)) == 0)
# the ring is inside the rect on every side
image = focused.ConvertToImage()
outside = sum(
    1 for x in range(60) for y in range(40)
    if (x < 10 or x >= 32 or y < 10 or y >= 32)
    and (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y)) != T.background)
check("... the focus ring stays inside the rect", outside == 0, outside)

# 6. the typing helpers' edges --------------------------------------------------------------
from wxhud.events import KeyEvent  # noqa: E402


class Rec(Widget):
    focusable = True

    def __init__(self):
        super().__init__()
        self.log = []

    def on_key(self, event):
        self.log.append((event.key, event.mods, event.char))
        return True


rec = Rec()
surface = surface_for(Board((rec, 0, 0, 20, 20)), (40, 40))
surface.focus(rec)
testing.type_text(surface, "")
check("type_text with an empty string sends nothing", rec.log == [], rec.log)
testing.shortcut(surface, "a")
check("shortcut without modifiers is a plain char",
      rec.log == [("char", frozenset(), "a")], rec.log)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")