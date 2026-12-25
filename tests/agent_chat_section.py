r"""Edge cases the arbiter tests leave out for the CHAT section of the GROUPS
tab (helpers.ui.chat_section): a message of a hundred thousand characters,
line breaks, bidi and turning characters, and the scroll-offset boundaries of
the list that keeps 200 lines.

Run from the project root:  .venv\Scripts\python.exe tests\agent_chat_section.py

Headless: the section lives on a wxhud Surface and is never shown. The bus is
a fake that calls its listeners at once, the services answer what the test
says, and the clock is the test's.
"""

import contextlib
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud.layout import Column  # noqa: E402
from wxhud.painter import Painter, measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, paint, press, shortcut, type_text  # noqa: E402

from helpers.core.channels import CHAT_CHANNEL, REALTIME_STATUS_CHANNEL  # noqa: E402

try:
    from helpers.ui.chat_section import KEPT, ChatSection  # noqa: E402
except ImportError as exc:
    check("helpers.ui.chat_section imports", False, f"{type(exc).__name__}: {exc}")
    finish()

LONG_WORD = "W" * 100000
ARABIC = "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645"
TURNING = "abc\u202eddd \u200fefg \u05d0\u05d1\u05d2 \u0645\u0631\u062d\u0628\u0627"
ARABIC_NAME = "\u0623\u0646\u0627"


class Bus:
    def __init__(self):
        self.listeners = {}

    def subscribe(self, channel, callback):
        self.listeners[(channel, id(callback))] = callback
        return channel, id(callback)

    def unsubscribe(self, subscription):
        self.listeners.pop(subscription, None)

    def publish(self, channel, content):
        import types
        message = types.SimpleNamespace(channel=channel, content=content)
        for (name, _), callback in list(self.listeners.items()):
            if name == channel:
                callback(message)


class Services:
    def __init__(self):
        self.said, self.answer = [], ""

    def say(self, text, group=None):
        self.said.append(text)
        return self.answer


class FakeClipboard:
    def __init__(self, text=""):
        self.text = text

    def get_text(self):
        return self.text

    def set_text(self, s):
        self.text = s


class Env:
    """The section on a surface as wide as the window's page."""

    def __init__(self, width=790, height=420):
        self.bus, self.services = Bus(), Services()
        self.time = datetime(2026, 12, 25, 21, 4, 30)
        self.section = ChatSection(self.bus, self.services, now=lambda: self.time)
        self.surface = Surface(ScrollView(Column(self.section.widget, padding=12)))
        self.surface.resize(width, height)

    def hear(self, text, who="Ana", own=False, lost=False):
        self.bus.publish(CHAT_CHANNEL, {"handle": who, "text": text, "own": own, "lost": lost})

    def connect(self, group):
        self.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected", "group": group, "handle": "Me"})

    def words(self):
        """What is drawn: (x, y, words, colour), from top to bottom."""
        drawn, real = [], Painter.text

        def text(painter, x, y, s, size, color, weight=400, align="l", face=None):
            drawn.append((round(x), round(y), s, tuple(color[:3])))
            return real(painter, x, y, s, size, color, weight, align, face)

        Painter.text = text
        try:
            paint(self.surface)
        finally:
            Painter.text = real
        return drawn

    def seen(self):
        """The words inside the list's own rect."""
        _x, top, _w, tall = self.section.list.rect
        return [word for word in self.words() if top <= word[1] <= top + tall]

    def write(self, text):
        field = self.section.field
        click(self.surface, field.rect[0] + 8, field.rect[1] + field.rect[3] / 2)
        type_text(self.surface, text)


wx.CallAfter, _real_call_after = (lambda call, *args: call(*args)), wx.CallAfter


# 1. A hundred thousand characters ---------------------------------------------------------------

def huge():
    env = Env()
    began = time.perf_counter()
    env.hear(LONG_WORD)
    env.words()  # a paint of it
    took = time.perf_counter() - began
    check("a hundred thousand letters in one word take a moment", took < 5.0, took)
    check("... one line of the list, as tall as its words need",
          len(env.section.lines) == 1 and env.section.lines[0].rect[3] > 1000,
          (len(env.section.lines), env.section.lines[0].rect[3]))
    view = env.section.list
    fragments = [word[2] for word in env.seen() if word[2] not in ("21:04", "Ana")]
    check("... the view at its end shows the cut pieces, letters only",
          bool(fragments) and all(set(frag) == {"W"} for frag in fragments)
          and view.offset == int(view.max_offset()) > 0,
          (view.offset, view.max_offset(), fragments[:2]))
    env.hear("after")
    check("... and the next message still arrives", len(env.section.lines) == 2,
          len(env.section.lines))

    env = Env()
    began = time.perf_counter()
    env.hear("word " * 20000)
    env.words()
    took = time.perf_counter() - began
    check("a hundred thousand letters in words too: one line, a moment",
          len(env.section.lines) == 1 and took < 5.0, (len(env.section.lines), took))


# 2. Line breaks -----------------------------------------------------------------------------------

def breaks():
    env = Env()
    env.hear("line one\r\nline two\nline\tthree")
    words = [word[2] for word in env.seen() if word[2] not in ("21:04", "Ana")]
    check("line breaks split the words: the text survives, joined with spaces",
          " ".join(words) == "line one line two line three", words)
    env.hear("\r\n")
    check("a message of nothing but line breaks does not crash",
          len(env.section.lines) == 2, len(env.section.lines))


# 3. Bidi and turning characters ---------------------------------------------------------------------

def turning():
    painter = measuring_painter()
    lines = painter.wrap(ARABIC, 12, 100)
    check("arabic wraps and joins back to the text", bool(lines) and " ".join(lines) == ARABIC, lines)
    env = Env()
    env.hear(TURNING, who=ARABIC_NAME)
    check("turning characters, rtl and ltr marks draw without a crash",
          len(env.section.lines) == 1, len(env.section.lines))
    drawn = [word[2] for word in env.seen()]
    text_words = [word for word in drawn if word not in ("21:04", ARABIC_NAME)]
    check("... and every word of it is there, in order",
          " ".join(text_words) == TURNING, text_words)


# 4. The scroll-offset boundaries --------------------------------------------------------------------

def scroll_bounds():
    env = Env()
    for number in range(KEPT):
        env.hear(f"message {number}")
    view = env.section.list
    check("the 200th message stays: the cap evicts nothing yet",
          len(env.section.lines) == KEPT, len(env.section.lines))
    check("... and the view is at the end", view.offset == int(view.max_offset()) > 0,
          (view.offset, view.max_offset()))
    env.hear("one too many")
    seen = [word[2] for word in env.seen()]
    check("the 201st at the end: the first goes and the view still follows",
          len(env.section.lines) == KEPT and view.offset == int(view.max_offset())
          and "one too many" in seen and "message 0" not in seen,
          (len(env.section.lines), view.offset, seen[:2]))

    env = Env()
    for number in range(KEPT):
        env.hear(f"message {number}")
    view = env.section.list
    view.scroll_to(0)
    env.hear("one too many")
    seen = [word[2] for word in env.seen()]
    check("the 201st at the top: the view stays at the top, message 1 is the first",
          view.offset == 0 and "message 1" in seen and "message 0" not in seen,
          (view.offset, seen[:3]))

    env = Env()
    for number in range(10):
        env.hear(f"message {number}")
    view = env.section.list
    view.scroll_to(view.max_offset() - 1)
    check("one pixel below the end is not the end",
          view.offset == int(view.max_offset()) - 1, (view.offset, view.max_offset()))
    before = [(word[1], word[2]) for word in env.seen()]
    env.hear("a new one")
    check("... a new message there moves nothing under the eyes",
          [(word[1], word[2]) for word in env.seen()] == before, before)

    env = Env()
    for number in range(KEPT + 5):
        env.hear(f"message {number}")
    view = env.section.list
    view.scroll_to(view.max_offset() / 2)
    before = [(word[1], word[2]) for word in env.seen()]
    env.hear("one too many")
    env.hear("two too many")
    check("two evictions mid-list: the first two go and the view stays put",
          len(env.section.lines) == KEPT
          and [(word[1], word[2]) for word in env.seen()] == before,
          (len(env.section.lines), before[:2], env.seen()[:2]))


# 5. The cap, pasted and with a selection ---------------------------------------------------------------

def capping():
    env = Env()
    field = env.section.field
    field._clipboard = FakeClipboard("z" * 300)
    env.write("a" * 150)
    shortcut(env.surface, "v", "ctrl")
    check("pasting goes through the cap too",
          len(field.text) == 200 and field.text == "a" * 150 + "z" * 50, len(field.text))
    shortcut(env.surface, "a", "ctrl")
    type_text(env.surface, "q")
    check("... and replacing a full selection is not refused", field.text == "q", field.text)


# 6. The reason stays until the next try -------------------------------------------------------------------

def refusing():
    env = Env()
    env.services.answer = "the group is switched off"
    env.write("hi")
    press(env.surface, "enter")
    check("refused once: it says why",
          env.section.error.visible
          and env.section.error.text == "Not sent: the group is switched off", env.section.error.text)
    env.services.answer = "the server cannot be reached"
    press(env.surface, "enter")  # the field still holds its words
    check("refused again: the reason is the new one, still visible",
          env.section.error.visible
          and env.section.error.text == "Not sent: the server cannot be reached", env.section.error.text)
    env.services.answer = ""
    press(env.surface, "enter")
    check("... until the next try leaves: hidden and empty",
          not env.section.error.visible and env.section.field.text == "", env.section.error.text)
    check("... and all three tries said their words",
          env.services.said == ["hi", "hi", "hi"], env.services.said)


# 7. Dividers without and between messages -------------------------------------------------------------------

def dividers():
    env = Env()
    env.connect("Everyone")
    env.connect("Bounty")
    words = [word[2] for word in env.words()]
    check("a group change before any message leaves the divider and the placeholder",
          len(env.section.lines) == 1 and "Bounty" in words
          and any("Nobody has said" in word for word in words),
          (len(env.section.lines), words))
    env.hear("hello", who="Bea")
    env.connect("Everyone")
    words = [word[2] for word in env.seen()]
    check("a message between two changes leaves both dividers, in order",
          len(env.section.lines) == 3
          and [word for word in words if word in ("Bounty", "Everyone", "hello")]
          == ["Bounty", "hello", "Everyone"],
          (len(env.section.lines), words))


# 8. Messages missing their parts -------------------------------------------------------------------------

def sparse():
    env = Env()
    env.bus.publish(CHAT_CHANNEL, {"text": ""})
    env.bus.publish(CHAT_CHANNEL, {"handle": None, "text": None})
    check("messages missing their handle or text still arrive",
          len(env.section.lines) == 2, len(env.section.lines))
    check("... and the hour is drawn for them",
          any(word[2] == "21:04" for word in env.words()))


# 9. A message in flight when the section closes ---------------------------------------------------------------

def after_close():
    env = Env()
    queued = []
    real = wx.CallAfter
    wx.CallAfter = lambda call, *args: queued.append((call, args))
    try:
        env.hear("on its way")
        check("a message in flight waits for the main thread",
              env.section.lines == [] and len(queued) == 1, (env.section.lines, len(queued)))
        env.section.close()
        for call, args in queued:
            call(*args)
        check("... and one that lands after close says nothing",
              env.section.lines == [] and env.bus.listeners == {},
              (env.section.lines, env.bus.listeners))
    finally:
        wx.CallAfter = real


with contextlib.suppress(KeyboardInterrupt):
    section("huge", huge)
    section("breaks", breaks)
    section("turning", turning)
    section("scroll bounds", scroll_bounds)
    section("capping", capping)
    section("refusing", refusing)
    section("dividers", dividers)
    section("sparse", sparse)
    section("after close", after_close)
wx.CallAfter = _real_call_after
finish()