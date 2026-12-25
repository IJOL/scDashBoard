r"""Tests for the CHAT section of the GROUPS tab (helpers.ui.chat_section): the whole
conversation of the session, and a line to answer from the window.

Run from the project root:  .venv\Scripts\python.exe tests\test_chat_section.py

Headless: the section lives on a wxhud Surface and is never shown. The bus is a fake
that calls its listeners at once, the services answer what the test says, and the
clock is the test's.
"""

import contextlib
import sys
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

from wxhud.painter import Painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, paint, press, type_text, wheel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402

from helpers.core.channels import REALTIME_STATUS_CHANNEL  # noqa: E402

try:
    from helpers.core.channels import CHAT_CHANNEL  # noqa: E402
    from helpers.ui.chat_section import KEPT, LIST_H, ChatSection  # noqa: E402
except ImportError as exc:
    check("helpers.ui.chat_section imports", False, f"{type(exc).__name__}: {exc}")
    finish()

LONG = "two on me at Everus Harbor and a third one coming from the south, I need help before they get to the station, bring the big ship"


class Bus:
    def __init__(self):
        self.listeners = {}

    def subscribe(self, channel, callback):
        self.listeners[(channel, id(callback))] = callback
        return channel, id(callback)

    def unsubscribe(self, subscription):
        self.listeners.pop(subscription, None)

    def publish(self, channel, content):
        class Message:
            pass
        message = Message()
        message.channel, message.content = channel, content
        for (name, _), callback in list(self.listeners.items()):
            if name == channel:
                callback(message)


class Services:
    def __init__(self):
        self.said, self.answer = [], ""

    def say(self, text):
        self.said.append(text)
        return self.answer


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
        self.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected", "group": group, "handle": "Me", "channel": "x"})

    def words(self):
        """What is drawn: (x, y, words, colour), from top to bottom, only what the list shows."""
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


# 1. what was said ---------------------------------------------------------------------------

def reading():
    env = Env()
    check("before anybody speaks it says so", any(word[2] == "Nobody has said anything yet." for word in env.words()), env.words())
    env.hear("on my way")
    drawn = env.seen()
    check("a message has its hour, its name and its words", [word[2] for word in drawn if word[2] in ("21:04", "Ana", "on my way")]
          == ["21:04", "Ana", "on my way"], drawn)
    colours = {word[2]: word[3] for word in drawn}
    check("the hour is dim and their name in cyan", colours["21:04"] == T.dim[:3] and colours["Ana"] == T.cyan[:3], colours)
    check("and nobody says any more that nobody has spoken", not any("Nobody has said" in word[2] for word in env.words()))
    env.hear("coming", who="Me", own=True)
    env.hear("help", who="Me", own=True, lost=True)
    colours = {word[2]: word[3] for word in env.seen()}
    check("mine in amber", colours.get("Me") == T.amber[:3], colours)
    check("one that never left says so in red", colours.get("not sent: help") == T.red[:3], colours)

    for width in (790, 540):  # the window's usual width and its smallest
        env = Env(width=width)
        env.hear(LONG)
        drawn = [word for word in env.seen() if word[2] not in ("21:04", "Ana")]
        check(f"a long one is there whole, on as many lines as it needs ({width} px)", " ".join(word[2] for word in drawn) == LONG and len(drawn) > 1, drawn)
        check(f"... one under the other, at the same place ({width} px)", len({word[0] for word in drawn}) == 1
              and [word[1] for word in drawn] == sorted({word[1] for word in drawn}), drawn)
        left, _top, wide, _tall = env.section.list.rect
        painter_width = max(word[0] for word in drawn)
        check(f"... inside the list ({width} px)", left <= painter_width < left + wide, (left, wide, drawn))


def scrolling():
    env = Env()
    for number in range(30):
        env.hear(f"message {number}")
    view = env.section.list
    check("the list has a height of its own", view.rect[3] == LIST_H == 132, view.rect)
    check("at the end, a new message scrolls to it", view.offset == int(view.max_offset()) > 0
          and any(word[2] == "message 29" for word in env.seen()), (view.offset, view.max_offset()))
    wheel(env.surface, view.rect[0] + 30, view.rect[1] + 30, 2)
    before = [(word[1], word[2]) for word in env.seen()]
    env.hear("a new one")
    check("with the player reading further up, nothing under their eyes moves", [(word[1], word[2]) for word in env.seen()] == before, before)
    wheel(env.surface, view.rect[0] + 30, view.rect[1] + 30, -50)
    env.hear("the last")
    check("back at the end it follows again", any(word[2] == "the last" for word in env.seen()), env.seen())

    env = Env()
    for number in range(KEPT):
        env.hear(f"message {number}")
    view = env.section.list
    view.scroll_to(view.max_offset() / 2)
    before = [(word[1], word[2]) for word in env.seen()]
    env.hear("one too many")
    check("200 are kept: the first goes and what one reads does not move", KEPT == 200 and len(env.section.lines) == 200
          and [(word[1], word[2]) for word in env.seen()] == before, (len(env.section.lines), before[:3], env.seen()[:3]))


def groups():
    env = Env()
    env.connect("Everyone")
    check("the first connection adds nothing", env.section.lines == [], env.section.lines)
    env.hear("hello")
    env.connect("Everyone")
    check("nor does a reconnection", len(env.section.lines) == 1, env.section.lines)
    env.connect("Bounty")
    env.hear("hi", who="Bea")
    check("another group has a line of its own between", [word[2] for word in env.seen() if word[2] in ("hello", "Bounty", "hi")] == ["hello", "Bounty", "hi"], env.seen())
    env.connect("Everyone")
    env.connect("Bounty")
    check("two changes with nobody speaking leave one line, the last", len(env.section.lines) == 4
          and sum(word[2] == "Bounty" for word in env.words()) == 2, [word[2] for word in env.words()])
    env.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "error", "code": "X"})
    env.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected"})
    check("a state without a group says nothing", len(env.section.lines) == 4, len(env.section.lines))


# 2. answering ---------------------------------------------------------------------------------

def writing():
    env = Env()
    env.write("on my way")
    press(env.surface, "enter")
    check("Enter says it and empties the field", env.services.said == ["on my way"] and env.section.field.text == "", (env.services.said, env.section.field.text))
    type_text(env.surface, "again")
    button = env.section.send_button
    click(env.surface, button.rect[0] + 5, button.rect[1] + 5)
    check("one can go on writing, and SEND says it too", env.services.said == ["on my way", "again"] and env.section.field.text == "", env.services.said)
    click(env.surface, button.rect[0] + 5, button.rect[1] + 5)
    env.write("   ")
    press(env.surface, "enter")
    check("nothing written, nothing said", env.services.said == ["on my way", "again"], env.services.said)

    env.services.answer = "the group is switched off"
    env.section.field.set_text("")
    env.write("anybody there")
    press(env.surface, "enter")
    error = env.section.error
    check("refused: the words stay and it says why, in red", env.section.field.text == "anybody there" and error.visible
          and error.text == "Not sent: the group is switched off" and error.color == T.red, (env.section.field.text, error.text))
    env.services.answer = ""
    press(env.surface, "enter")
    check("the next one that leaves takes the reason away", not error.visible and env.section.field.text == "", error.text)
    click(env.surface, 2, 2)
    check("leaving the field says nothing", len(env.services.said) == 4, env.services.said)

    env = Env()
    env.write("x" * 230)
    check("200 characters at most", len(env.section.field.text) == 200, len(env.section.field.text))
    env.section.field._insert_text("y" * 50)
    env.section.field._changed()
    check("... pasted ones too", len(env.section.field.text) == 200, len(env.section.field.text))


def leaving():
    env = Env()
    check("it listens to the group and to its state", len(env.bus.listeners) == 2, env.bus.listeners)
    env.section.close()
    check("closed, it leaves no listener behind", env.bus.listeners == {}, env.bus.listeners)
    env.section.close()
    narrow = Env(width=520)
    narrow.hear("W" * 200, who="W" * 40)
    left, right = 0, 520
    outside = [widget.rect for widget in walk(narrow.section.widget) if widget.rect and widget.rect[2] and not (left <= widget.rect[0] and widget.rect[0] + widget.rect[2] <= right)]
    check("in the smallest window nothing leaves the section", outside == [], outside)


def walk(widget):
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(node.children)
    return out


with contextlib.suppress(KeyboardInterrupt):
    section("reading", reading)
    section("scrolling", scrolling)
    section("groups", groups)
    section("writing", writing)
    section("leaving", leaving)
wx.CallAfter = _real_call_after
finish()
