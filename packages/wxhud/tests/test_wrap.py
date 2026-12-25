r"""Painter.wrap: a text cut in as many lines as it needs. And TextField's on_enter and
on_escape, for a field that does something with Enter besides committing.

Run from the project root:  .venv\Scripts\python.exe packages\wxhud\tests\test_wrap.py
"""

import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud import Button, TextField  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, press, type_text  # noqa: E402

SIZE = 12
painter = measuring_painter()


def wrapping():
    text = "two on me at Everus Harbor, need help before they get to the station"
    check("what fits is one line", painter.wrap("on my way", SIZE, 400) == ["on my way"])
    check("nothing is one empty line", painter.wrap("", SIZE, 400) == [""])
    for width in (60, 100, 180, 260):
        lines = painter.wrap(text, SIZE, width)
        check(f"in {width} px: several lines, none wider, and all of it", len(lines) > 1 and " ".join(lines) == text
              and max(painter.text_width(line, SIZE) for line in lines) <= width, lines)
        full = all(painter.text_width(line + " " + after.split(" ")[0], SIZE) > width for line, after in zip(lines, lines[1:]))
        check(f"... and each takes all the words it can ({width})", full, lines)
    lines = painter.wrap("see " + "W" * 300 + " there", SIZE, 200)
    check("a word longer than the line is cut inside", "".join(lines).replace(" ", "") == "see" + "W" * 300 + "there"
          and max(painter.text_width(line, SIZE) for line in lines) <= 200, lines)
    check("... and the words after it go on in its last line", lines[-1].endswith("there") and len(lines[-1]) > len("there"), lines[-1])
    check("weight counts", len(painter.wrap(text, SIZE, 180, 700)) >= len(painter.wrap(text, SIZE, 180)))
    check("a room narrower than a letter ends too, a letter a line", painter.wrap("abc", SIZE, 1) == ["a", "b", "c"], painter.wrap("abc", SIZE, 1))
    began = time.perf_counter()
    painter.wrap("word " * 400, SIZE, 300)
    check("two thousand letters take a blink", time.perf_counter() - began < 0.2, time.perf_counter() - began)


def entering():
    said, left, committed = [], [], []
    field = TextField("", on_commit=committed.append, on_enter=said.append, on_escape=left.append)
    other = Button("OTHER")
    surface = Surface(Column(field, other))
    surface.resize(300, 100)
    click(surface, field.rect[0] + 5, field.rect[1] + 5)
    type_text(surface, "hello")
    press(surface, "enter")
    check("Enter says what is written, after committing it", said == ["hello"] and committed == ["hello"], (said, committed))
    press(surface, "enter")
    check("again too, though nothing has changed", said == ["hello", "hello"] and committed == ["hello"], (said, committed))
    type_text(surface, " there")
    click(surface, other.rect[0] + 5, other.rect[1] + 5)
    check("losing the focus says nothing", said == ["hello", "hello"] and left == [], said)
    click(surface, field.rect[0] + 5, field.rect[1] + 5)
    type_text(surface, "x")
    press(surface, "escape")
    check("Escape says what it went back to", left == ["hello there"] and field.text == "hello there", (left, field.text))

    def clear(_text):
        field.set_text("")

    field.on_enter = clear
    press(surface, "enter")
    type_text(surface, "next")
    check("a field that empties itself on Enter goes on taking letters", field.text == "next", field.text)
    plain = TextField("a")
    surface = Surface(plain)
    surface.resize(200, 30)
    surface.focus(plain)
    press(surface, "enter")
    press(surface, "escape")
    check("without them everything is as it was", plain.text == "a")


section("wrapping", wrapping)
section("entering", entering)
print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
