r"""Acceptance tests for wxhud plan 2, task 1: fonts, icons and small buttons
(review item 128).

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). The plan's task 1 Interfaces block is
binding: docs/superpowers/plans/2026-12-20-wxhud-input-window.md.

Rules these checks pin:
- Theme gains font_mono "Consolas", font_icons "Segoe MDL2 Assets" and
  size_tiny 9, after its existing fields (their positional order stays).
- Painter.text, text_width and fit take a keyword `face` (None = the
  theme's face); Painter.icon(cx, cy, name, size, color) draws the named
  glyph of the icon font centred on (cx, cy); an unknown name raises
  KeyError. icons.ICONS holds exactly the plan's names and code points.
- Button(text, on_click=None, kind="normal", small=False): small is the
  mockups' `.mini`, 10 px bold with 6 px of padding each side.
- IconButton(icon, on_click=None, kind="plain"): focusable; "plain" is a
  DIM glyph turning CYAN on hover, "close" turns RED on hover, "normal" has
  the `.mini` border; plain and close are 22 x 22; click, Space and Enter
  call back once; a disabled one calls nothing.
- testing.type_text(surface, text) and testing.shortcut(surface, char,
  *mods) send "char" key events.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_icons_buttons.py
"""

import contextlib
import dataclasses
import inspect
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud import testing  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, move, paint, press, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T, Theme  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()
MP = measuring_painter()

EXPECTED_ICONS = {
    "close": 0xE8BB, "minimize": 0xE921, "open-folder": 0xED25, "play": 0xE768, "pause": 0xE769,
    "stop": 0xE71A, "record": 0xE7C8, "rename": 0xE8AC, "delete": 0xE74D, "star": 0xE734,
    "star-filled": 0xE735, "eye": 0xE890, "eye-off": 0xED1A, "paste": 0xE77F, "refresh": 0xE72C, "share": 0xE72D,
    "check": 0xE73E, "chevron-right": 0xE76C, "chevron-down": 0xE70D, "lock": 0xE72E, "search": 0xE721,
}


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


class Rec(Widget):
    focusable = True

    def __init__(self):
        super().__init__()
        self.log = []

    def on_key(self, event):
        self.log.append((event.key, event.mods, event.char))
        return True


def surface_for(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def ink(bmp, rect, background=T.background):
    """Pixels inside `rect` that differ from the background."""
    x, y, w, h = rect
    image = bmp.ConvertToImage()
    total = 0
    for py in range(y, y + h):
        for px in range(x, x + w):
            if (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py)) != background:
                total += 1
    return total


def tint(bmp, rect, background=T.background):
    """Which of DIM, CYAN, RED the ink inside `rect` leans to: the summed
    difference from the background, compared by direction (cosine)."""
    x, y, w, h = rect
    image = bmp.ConvertToImage()
    sums = [0, 0, 0]
    for py in range(y, y + h):
        for px in range(x, x + w):
            rgb = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            for i in range(3):
                sums[i] += rgb[i] - background[i]
    norm = math.sqrt(sum(v * v for v in sums)) or 1.0
    best, best_score = None, -2.0
    for name, colour in (("dim", T.dim), ("cyan", T.cyan), ("red", T.red)):
        direction = [colour[i] - background[i] for i in range(3)]
        dnorm = math.sqrt(sum(v * v for v in direction))
        score = sum(sums[i] * direction[i] for i in range(3)) / (norm * dnorm)
        if score > best_score:
            best, best_score = name, score
    return best


@contextlib.contextmanager
def recording_text():
    """Record (string, size, weight) of every Painter.text call."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", **kwargs):
        calls.append((s, size, weight))
        return original(self, x, y, s, size, color, weight, align, **kwargs)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


# 1. The theme's new fields ----------------------------------------------------------------------
names = [field.name for field in dataclasses.fields(Theme)]
old = ["background", "cyan", "amber", "red", "green", "text", "dim", "dark", "font_face", "size_label",
       "size_small", "size_body", "size_name", "pad", "gap", "row_h", "cut"]
check("the theme keeps its fields in order and adds font_mono, font_icons, size_tiny after them",
      names[:len(old)] == old and names[len(old):len(old) + 3] == ["font_mono", "font_icons", "size_tiny"], names)
new_values = (getattr(T, "font_mono", None), getattr(T, "font_icons", None), getattr(T, "size_tiny", None))
check("... with the plan's values", new_values == ("Consolas", "Segoe MDL2 Assets", 9), new_values)

# 2. A face per call -----------------------------------------------------------------------------
try:
    narrow = MP.text_width("iiii", 11, face="Consolas")
    wide = MP.text_width("WWWW", 11, face="Consolas")
    check("Consolas is monospace through text_width(face=...)", abs(narrow - wide) < 0.01, (narrow, wide))
    check("... while the default face is not", MP.text_width("WWWW", 11) - MP.text_width("iiii", 11) > 5)
    fitted = MP.fit("a" * 100, 11, 60, face="Consolas")
    check("fit(face=...) cuts with an ellipsis inside the width measured in that face",
          fitted.endswith("…") and MP.text_width(fitted, 11, face="Consolas") <= 60, fitted)
    mono = render(lambda p: p.text(4, 20, "Consolas 0O", 11, T.text, face="Consolas"), (120, 30))
    sans = render(lambda p: p.text(4, 20, "Consolas 0O", 11, T.text), (120, 30))
    check("text(face=...) draws in that face", testing.differs(mono, sans, (0, 0, 120, 30)))
except TypeError as error:
    check("the painter takes a face keyword", False, error)

# 3. Icons -----------------------------------------------------------------------------------------
try:
    from wxhud.icons import ICONS
    check("ICONS holds exactly the plan's names and code points",
          {name: ord(glyph) for name, glyph in ICONS.items()} == EXPECTED_ICONS,
          sorted(set(ICONS) ^ set(EXPECTED_ICONS)))
except ImportError as error:
    ICONS = {}
    check("wxhud.icons exists", False, error)

for renderer in ("default", "direct2d"):
    outside, empty = [], []
    for name in EXPECTED_ICONS:
        try:
            bmp = render(lambda p, n=name: p.icon(20, 20, n, 12, T.cyan), (40, 40), renderer=renderer)
        except Exception as error:  # noqa: BLE001 - reported as a failure
            empty.append((name, type(error).__name__))
            continue
        inside = ink(bmp, (12, 12, 16, 16))
        if inside == 0:
            empty.append(name)
        if ink(bmp, (0, 0, 40, 40)) != inside:
            outside.append(name)
    check(f"[{renderer}] every icon draws ink centred on its point", empty == [], empty)
    check(f"[{renderer}] ... and none outside a 16 x 16 box around it", outside == [], outside)

try:
    render(lambda p: p.icon(20, 20, "nope", 12, T.cyan), (40, 40))
    check("an unknown icon name raises KeyError", False, "no error")
except KeyError:
    check("an unknown icon name raises KeyError", True)
except Exception as error:  # noqa: BLE001
    check("an unknown icon name raises KeyError", False, type(error).__name__)

# 4. Small buttons ---------------------------------------------------------------------------------
parameters = list(inspect.signature(Button).parameters)
check("Button(text, on_click, kind, small): small is the fourth parameter", parameters[:4] == ["text", "on_click", "kind", "small"],
      parameters)
try:
    small = Button("APPLY", None, "normal", True)
    normal = Button("APPLY")
    small_w = small.measure(MP, 1e9)[0]
    check("a small Button is narrower than a normal one", small_w < normal.measure(MP, 1e9)[0],
          (small_w, normal.measure(MP, 1e9)[0]))
    expected = MP.text_width("APPLY", 10, 700) + 12
    check("... its natural width is the 10 px bold caption plus 6 px each side", abs(small_w - expected) <= 1,
          (small_w, expected))
    surface = surface_for(Board((small, 10, 10, small_w, T.row_h)), (200, 40))
    with recording_text() as calls:
        paint(surface)
    sizes = [(size, weight) for s, size, weight in calls if s == "APPLY"]
    check("... and draws its caption at 10 px bold", sizes == [(10, 700)], sizes)
except TypeError as error:
    check("Button takes small=True", False, error)

# 5. Icon buttons ------------------------------------------------------------------------------------
IconButton = getattr(wxhud, "IconButton", None)
check("wxhud exports IconButton", IconButton is not None)
if IconButton is not None:
    check("IconButton(icon, on_click, kind)",
          list(inspect.signature(IconButton).parameters)[:3] == ["icon", "on_click", "kind"],
          list(inspect.signature(IconButton).parameters))
    check("an IconButton is focusable", IconButton("close").focusable is True)
    check("plain and close icon buttons are 22 x 22",
          IconButton("minimize").measure(MP, 1e9) == (22, 22) and IconButton("close", kind="close").measure(MP, 1e9) == (22, 22),
          (IconButton("minimize").measure(MP, 1e9), IconButton("close", kind="close").measure(MP, 1e9)))
    normal_size = IconButton("open-folder", kind="normal").measure(MP, 1e9)
    check("a normal icon button is row_h tall and wider than its glyph",
          normal_size[1] == T.row_h and normal_size[0] > 12, normal_size)

    for kind, hovered in (("plain", "cyan"), ("close", "red")):
        button = IconButton("close", kind=kind)
        surface = surface_for(Board((button, 10, 10, 22, 22)), (60, 40))
        resting = tint(paint(surface), (10, 10, 22, 22))
        move(surface, 21, 21)
        hot = tint(paint(surface), (10, 10, 22, 22))
        check(f"a {kind} icon button is DIM at rest and {hovered.upper()} when hovered",
              (resting, hot) == ("dim", hovered), (resting, hot))

    framed = IconButton("open-folder", kind="normal")
    w, h = framed.measure(MP, 1e9)
    surface = surface_for(Board((framed, 10, 10, w, h)), (80, 40))
    bmp = paint(surface)
    edge = testing.pixel(bmp, 10, 10 + int(h) // 2)
    border = tuple(round(T.cyan[i] * 0.6 + T.background[i] * 0.4) for i in range(3))
    check("a normal icon button has the `.mini` border: CYAN at 60 % on its edge",
          all(abs(edge[i] - border[i]) <= 12 for i in range(3)), (edge, border))
    check("... around a CYAN glyph", tint(bmp, (12, 12, int(w) - 4, int(h) - 4)) == "cyan")

    calls = []
    button = IconButton("play", on_click=lambda: calls.append(1))
    surface = surface_for(Board((button, 10, 10, 22, 22)), (60, 40))
    click(surface, 21, 21)
    check("a click calls back once", calls == [1], calls)
    press(surface, "space")
    press(surface, "enter")
    check("... and Space and Enter once each while focused", calls == [1, 1, 1], calls)
    calls.clear()
    button.set_enabled(False)
    click(surface, 21, 21)
    press(surface, "enter")
    check("a disabled icon button calls nothing", calls == [], calls)

# 6. Typing helpers ------------------------------------------------------------------------------------
recorder = Rec()
surface = surface_for(Board((recorder, 0, 0, 20, 20)), (40, 40))
surface.focus(recorder)
type_text = getattr(testing, "type_text", None)
shortcut = getattr(testing, "shortcut", None)
check("testing has type_text and shortcut", type_text is not None and shortcut is not None)
if type_text is not None and shortcut is not None:
    type_text(surface, "a€")
    shortcut(surface, "c", "ctrl")
    check("type_text sends one char event per character, shortcut a char with its modifiers",
          recorder.log == [("char", frozenset(), "a"), ("char", frozenset(), "€"), ("char", frozenset({"ctrl"}), "c")],
          recorder.log)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
