r"""Tests for writing to the group from the game: Ctrl+Alt and a key open a line on the
overlay, which takes the keyboard while one writes and gives it back.

Run from the project root:  .venv\Scripts\python.exe tests\test_chat_box.py

No window is shown and no keyboard is taken: the desktop is a made-up one, the box's
window is a surface that nobody sees, and the overlay runs on the made-up window of
overlay_fakes.
"""

import logging
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(ascii(f"FAILURES: {len(failures)}: " + ", ".join(failures)).strip("'\""))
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

from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import press as key  # noqa: E402
from wxhud.testing import type_text  # noqa: E402

from overlay_fakes import BIG, SMALL, fresh, overlay, pilot  # noqa: E402

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, BITMAP_H, BOX_H, CW, DIM, W, Changes, compact_height, compact_panel, height, mode_button_rect, panel, settled_height,
    view_button_rect, zoom_button_rects,
)
from helpers.overlay.place import Hold  # noqa: E402

try:
    from helpers.overlay import chat_box as module  # noqa: E402
    from helpers.overlay.chat_box import KEYS, ChatBox  # noqa: E402
    from helpers.overlay.panel import box_rect, chat_button_rect  # noqa: E402
except ImportError as exc:
    check("the overlay has a box to write in", False, f"{type(exc).__name__}: {exc}")
    finish()

ENTER, ESC, HOME = 0x0D, 0x1B, 0x24


class Desk:
    """Who has the keyboard, and what Windows says when it is asked for."""

    def __init__(self):
        self.front, self.gives, self.asked, self.down = "the game", True, [], set()
        self.arrives = True  # False: Windows says yes and the keyboard stays where it was

    def foreground(self):
        return self.front

    def give(self, hwnd):
        self.asked.append(hwnd)
        if self.gives and self.arrives:
            self.front = hwnd
        return self.gives

    def held(self, vk):
        return vk in self.down


class BoxWindow:
    """The box's window, on a surface that nobody sees."""

    made = []

    def __init__(self, field, rect, scale):
        self.field, self.rect, self.scale, self.hwnd = field, rect, scale, f"box {len(BoxWindow.made)}"
        self.surface = Surface(field)
        self.surface.resize(rect[2] / scale, rect[3] / scale)
        self.closed, self.focused, self.moves, self.asked_to_close = False, 0, 0, False
        BoxWindow.made.append(self)

    def take_focus(self):
        self.focused += 1
        self.surface.focus(self.field)

    def place(self, rect, scale):
        self.rect, self.scale = rect, scale
        self.moves += 1

    def close(self):
        self.closed = True


class Clock:
    now = 1000.0
    perf_counter = staticmethod(lambda: Clock.now)


module.time = Clock
RECT = (300, 400, 500, 18)


def made(answer=""):
    """(box, desktop, what was said) of a box that nobody has opened yet."""
    desk, said = Desk(), []
    box = ChatBox(lambda text, group: said.append((text, group)) or answer, desktop=desk, make_window=BoxWindow)
    return box, desk, said


def window():
    return BoxWindow.made[-1]


# 1. the box --------------------------------------------------------------------------------------

def writing():
    check("the five keys", KEYS == {"home": 0x24, "end": 0x23, "insert": 0x2D, "pageup": 0x21, "pagedown": 0x22}, KEYS)
    box, desk, said = made()
    check("closed to begin with", box.writing is False and box.note == "")
    check("it opens where it is told and takes the keyboard", box.open(RECT, 1.5, "g1") is True and box.writing and desk.front == window().hwnd
          and (window().rect, window().scale) == (RECT, 1.5) and window().focused == 1, (desk.front, window().rect, window().focused))
    type_text(window().surface, "on my way")
    box.tick()
    count = len(BoxWindow.made)
    check("opened again, it is the same one with its words", box.open(RECT, 1.5, "g1") is True and len(BoxWindow.made) == count and window().field.text == "on my way", window().field.text)
    desk.down = {ENTER}
    key(window().surface, "enter")
    check("Enter says it once, for its group", said == [("on my way", "g1")], said)
    box.tick()
    check("... and while Enter is down the keyboard is not the game's: it would repeat itself there", box.writing and desk.front == window().hwnd, desk.front)
    desk.down = set()
    box.tick()
    check("let go, it closes and the game has the keyboard", not box.writing and window().closed and desk.front == "the game", (box.writing, desk.front))
    box.open(RECT, 1.5, "g1")
    check("the next time it is empty", window().field.text == "", window().field.text)

    box, desk, said = made()
    box.open(RECT, 1, "")
    key(window().surface, "enter")
    box.tick()
    check("with nothing written Enter only closes", said == [] and not box.writing and desk.front == "the game", (said, desk.front))
    box.open(RECT, 1, "")
    type_text(window().surface, "x" * 230)
    check("200 characters at most", len(window().field.text) == 200, len(window().field.text))
    desk.down = {ESC}
    key(window().surface, "escape")
    box.tick()
    check("Esc waits for its own key too: in the game it opens a menu", box.writing)
    desk.down = set()
    box.tick()
    check("... and closes, says nothing and forgets it", not box.writing and said == [] and desk.front == "the game", (said, desk.front))
    box.open(RECT, 1, "")
    check("... for good", window().field.text == "")

    box, desk, said = made()
    box.open(RECT, 1, "")
    type_text(window().surface, "hello")
    desk.down = {ENTER}
    key(window().surface, "enter")
    Clock.now += 0.4
    key(window().surface, "enter")  # held down, it repeats itself
    box.tick()
    waits = box.writing
    Clock.now += 0.2
    box.tick()
    check("a key that is held for long does not keep it open, and says it once", waits and not box.writing and len(said) == 1, (waits, box.writing, said))


def refused():
    answers = ["the group is switched off"]
    desk, said = Desk(), []
    box = ChatBox(lambda text, group: said.append(text) or answers[0], desktop=desk, make_window=BoxWindow)
    box.open(RECT, 1, "")
    type_text(window().surface, "anybody there")
    key(window().surface, "enter")
    box.tick()
    check("refused: it stays with the words and says why", box.writing and window().field.text == "anybody there" and box.note == "Not sent: the group is switched off", (box.note, window().field.text))
    answers[0] = ""
    key(window().surface, "enter")
    box.tick()
    check("taken the next time, it closes", not box.writing and said == ["anybody there"] * 2 and box.note == "", (said, box.note))
    answers[0] = "the group has changed"
    box.open(RECT, 1, "")
    type_text(window().surface, "help")
    key(window().surface, "enter")
    key(window().surface, "escape")
    box.tick()
    box.open(RECT, 1, "")
    check("a reason does not outlive its line", box.note == "", box.note)


def taken_away():
    box, desk, said = made()
    box.open(RECT, 1, "g1")
    box.tick()
    type_text(window().surface, "half a sen")
    desk.front, desk.asked = "a browser", []
    box.tick()
    check("the keyboard goes elsewhere: it closes and takes it from nobody", not box.writing and window().closed and desk.front == "a browser" and desk.asked == [], (desk.front, desk.asked))
    desk.front = "the game"
    box.open(RECT, 1, "g1")
    check("... and keeps the words for the next time", window().field.text == "half a sen" and window().field.caret == 10, (window().field.text, window().field.caret))
    box.tick()
    type_text(window().surface, "tence")
    check("... to go on writing", window().field.text == "half a sentence", window().field.text)
    desk.front = "a browser"
    box.tick()
    desk.front = "the game"
    box.open(RECT, 1, "g2")
    check("... but not for another group", window().field.text == "", window().field.text)


class Heard(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def not_given():
    heard = Heard()
    logging.getLogger("helpers.overlay.chat_box").addHandler(heard)
    try:
        box, desk, said = made()
        desk.gives = False
        check("Windows does not give it the keyboard: it does not open", box.open(RECT, 1, "") is False and not box.writing and window().closed, box.writing)
        check("... and the log says so", len(heard.lines) == 1 and "keyboard" in heard.lines[0], heard.lines)
        desk.gives, desk.arrives = True, False
        box.open(RECT, 1, "")
        Clock.now += 0.1
        box.tick()
        check("Windows says yes and it does not come: it waits a moment", box.writing)
        Clock.now += 0.3
        box.tick()
        check("... and closes: no key goes to a box that looks open and is not", not box.writing and window().closed and desk.front == "the game" and len(heard.lines) == 2, (box.writing, heard.lines))
    finally:
        logging.getLogger("helpers.overlay.chat_box").removeHandler(heard)


def placed():
    box, desk, said = made()
    box.place(RECT, 1)  # closed: nothing to move
    box.open(RECT, 1, "")
    box.place(RECT, 1)
    check("where it is already it does not move", window().moves == 0, window().moves)
    box.place((300, 380, 500, 18), 1)
    box.place((300, 380, 750, 27), 1.5)
    check("it goes with the overlay, and with its zoom", window().moves == 2 and (window().rect, window().scale) == ((300, 380, 750, 27), 1.5), (window().moves, window().rect))
    box.tick()
    type_text(window().surface, "wait")
    box.close()
    check("closed from outside it gives the keyboard back and keeps the words", not box.writing and desk.front == "the game" and box.open(RECT, 1, "") and window().field.text == "wait",
          (desk.front, window().field.text))
    box.close()
    box.close()
    check("closed twice is closed", not box.writing)


# 2. the overlay ---------------------------------------------------------------------------------------

def ready(hold=Hold(1000, 700, "bl"), live=True, pilots=2, say=True, **how):
    """(overlay, config, mouse, desktop, said) of an overlay that can write."""
    game, config, mouse = overlay(live=live, pilots=pilots, **how)
    desk, said = Desk(), []
    if say:
        game._box = ChatBox(lambda text, group: said.append((text, group)) or "", desktop=desk, make_window=BoxWindow)
    game._hold, game._drawn = hold, None
    game._on_tick()
    return game, config, mouse, desk, said


def chord(game, mouse, vk=HOME):
    """Ctrl+Alt and the key, and all let go."""
    mouse.held = True
    game._on_tick()
    mouse.down = {vk}
    game._on_tick()
    mouse.down, mouse.held = set(), False
    game._on_tick()


def words_on_screen(game):
    """Where the words go, on the screen, as the overlay draws them now."""
    x, y, w, h = box_rect(game._state, game._compact)
    s, left, top = game._scale, *game._window.rect()[:2]
    return round(left + x * s), round(top + y * s), round(w * s), round(h * s)


def from_the_game():
    for zoom in (1, 1.5, 2):
        for how in ({}, {"overlay_compact": True}, {"overlay_mode": "pvp"}):
            game, _config, mouse, desk, said = ready(overlay_zoom=zoom, **how)
            quiet = (compact_height if game._compact else height)(game._state)
            chord(game, mouse)
            name = f"{zoom:g}\u00d7, {'compact' if game._compact else how.get('overlay_mode', 'full')}"
            check(f"Ctrl+Alt+Home opens the box ({name})", game._box.writing and desk.front == window().hwnd, desk.front)
            check(f"... over its place in the drawing, at the overlay's size ({name})", (window().rect, window().scale) == (words_on_screen(game), zoom), (window().rect, words_on_screen(game)))
            check(f"... which is 30 px taller for it ({name})", (compact_height if game._compact else height)(game._state) == quiet + BOX_H == quiet + 30)
            type_text(window().surface, "on my way")
            key(window().surface, "enter")
            game._on_tick()
            game._on_tick()
            check(f"Enter says it to Everyone and the overlay is as before ({name})", said == [("on my way", "")] and desk.front == "the game"
                  and (compact_height if game._compact else height)(game._state) == quiet, (said, desk.front))
    game, config, mouse, desk, said = ready()
    config["realtime.group"] = {"id": "g7", "name": "Night Ops", "private": True, "password": "x"}
    chord(game, mouse)
    type_text(window().surface, "hi")
    key(window().surface, "enter")
    check("it is said to the group there was when it was opened", said == [("hi", "g7")], said)

    count = len(BoxWindow.made)
    game, config, mouse, desk, said = ready()
    mouse.down = {HOME}
    game._on_tick()
    mouse.down = set()
    game._on_tick()
    check("the key alone is the game's", len(BoxWindow.made) == count and not game._box.writing)
    mouse.down = {HOME}
    game._on_tick()
    mouse.held = True
    game._on_tick()
    check("... also when Ctrl+Alt come after it", not game._box.writing)
    mouse.down, mouse.held = set(), False
    chord(game, mouse, KEYS["end"])
    check("another key does nothing", not game._box.writing)
    config["overlay.chat_key"] = "end"
    chord(game, mouse, KEYS["end"])
    check("... until SETTINGS says so", game._box.writing)
    for off in ("off", "nonsense", None):
        game, config, mouse, desk, said = ready(overlay_chat_key=off)
        chord(game, mouse)
        check(f"switched off, no key opens it ({off})", not game._box.writing)
    game, config, mouse, desk, said = ready(say=False)
    chord(game, mouse)
    check("an overlay with nobody to say it to has no box", game._box is None and game._window.presented != [])


def quick():
    game, config, mouse, desk, said = ready()
    started = []

    class Timer:
        def Start(self, ms):  # noqa: N802 - wx's name
            started.append(ms)

        def Stop(self):  # noqa: N802
            pass

    game._timer = Timer()
    mouse.held = True
    game._on_tick()
    check("with Ctrl+Alt down it looks every 15 ms, wherever the mouse is", started == [15] and not game._grabbing, started)
    game._on_tick()
    mouse.down = {HOME}
    game._on_tick()
    mouse.held, mouse.down = False, set()
    game._on_tick()
    check("... and while one writes", started == [15] and game._box.writing, started)
    key(window().surface, "escape")
    game._on_tick()
    game._on_tick()
    check("... and at its own pace when it is over", started == [15, game._interval_ms], started)


def with_the_panel():
    game, config, mouse, desk, said = ready(hold=Hold(1000, 1440, "bl"), pilots=8)
    quiet = game._window.y
    chord(game, mouse)
    check("at the bottom of the screen the overlay goes up for the box", game._window.y < quiet and window().rect == words_on_screen(game)
          and window().rect[1] + window().rect[3] <= 1440, (quiet, game._window.y, window().rect))
    game.set_participants([pilot(number) for number in range(3)])
    game._on_frame(fresh())
    game._on_tick()
    check("pilots go: the box moves with the panel", window().rect == words_on_screen(game), (window().rect, words_on_screen(game)))
    game.add_chat({"handle": "Ana", "text": "hello", "own": False, "lost": False})
    game._on_frame(fresh())
    game._on_tick()
    check("a message comes: the box goes under it", window().rect == words_on_screen(game) and game._box.writing, (window().rect, words_on_screen(game)))
    config["overlay.zoom"] = 2
    game._on_tick()
    check("another zoom: the box is as large", (window().rect, window().scale) == (words_on_screen(game), 2), (window().rect, window().scale))
    type_text(window().surface, "half")
    game._last_frame_at -= 10
    game._on_tick()
    check("the game goes quiet: the box closes and the game has the keyboard", not game._box.writing and desk.front == "the game", desk.front)
    game._on_frame(fresh())
    game._on_tick()
    check("... and it does not open by itself when it comes back", not game._box.writing and not game._state.writing)
    chord(game, mouse)
    check("... but the words are there", window().field.text == "half", window().field.text)
    mouse.held, mouse.at = True, (game._window.x + 60, game._window.y + 60)
    game._on_tick()
    mouse.pressed = True
    game._on_tick()
    mouse.at = (mouse.at[0] - 50, mouse.at[1] - 40)
    game._on_tick()
    check("dragging the overlay closes it", game._moved and not game._box.writing, (game._moved, game._box.writing))
    mouse.pressed = mouse.held = False
    game._on_tick()
    chord(game, mouse)
    game.stop()
    check("it goes with the overlay", window().closed and desk.front == "the game", desk.front)
    game, config, mouse, desk, said = ready(live=False)
    chord(game, mouse)
    check("without the game there is nobody to write from", not game._box.writing)


def refused_by_windows():
    game, config, mouse, desk, said = ready()
    desk.gives = False
    quiet = height(game._state)
    chord(game, mouse)
    game._on_tick()
    check("Windows says no: the overlay draws no box", not game._box.writing and height(game._state) == quiet, height(game._state))


def the_button():
    for how, width in (({}, W), ({"overlay_compact": True}, CW)):
        for tall in (21, 27, 44, 200):
            chat, minus, view, layout = chat_button_rect(width, tall), zoom_button_rects(width, tall)[0], view_button_rect(width, tall), mode_button_rect(width, tall)
            check(f"CHAT is at the left of the others, inside and without touching them ({width} px, {tall} px tall)", chat[0] > 100 and chat[0] + chat[2] + 4 <= minus[0]
                  and (chat[1], chat[3]) == (minus[1], minus[3]) and minus[0] < view[0] < layout[0], (chat, minus))
        for poll in (False, True):
            game, config, mouse, desk, said = ready(overlay_zoom=1.5, **how)
            mouse.held, mouse.at = True, (game._window.x + 5, game._window.y + 5)
            game._on_tick()
            x, y, w, h = chat_button_rect(width, game._rows)
            mouse.at = round(game._window.x + (x + w / 2) * 1.5), round(game._window.y + (y + h / 2) * 1.5)
            game._on_tick()
            mouse.pressed = True
            if not poll:
                game._on_mouse("down", mouse.at[0] - game._window.x, mouse.at[1] - game._window.y)
            game._on_tick()
            mouse.pressed = False
            game._on_tick()
            check(f"a click on CHAT opens the box and drags nothing ({width} px, {'the poll alone' if poll else 'with the message'})", game._box.writing and not game._dragging and config.saved == [],
                  (game._box.writing, config.saved))
            mouse.held = False
            game._on_tick()
            check("... and let go it is where the overlay goes", game._box.writing and window().rect == words_on_screen(game), (window().rect, words_on_screen(game)))


# 3. what is drawn --------------------------------------------------------------------------------------

class Drawn:
    """A real canvas that writes down every word: {words: (left, right, baseline, colour)}."""

    def __init__(self, draw, S, **how):
        self.canvas, self.said, self.rects = GdipCanvas(W, BITMAP_H), {}, []
        self.canvas.begin()
        draw(self, S, **how)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.said[s] = (left, left + width, y, tuple(color[:3]))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, *args, **more):
        self.rects.append((x, y, w, h))
        self.canvas.rect(x, y, w, h, *args, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)


def drawing():
    for compact, draw, tall, width in ((False, panel, height, W), (True, compact_panel, compact_height, CW)):
        name = "compact" if compact else "full"
        game, *_rest = ready(overlay_compact=compact)
        game.add_chat({"handle": "Ana", "text": "hello", "own": False, "lost": False})
        game.add_event("kill", "Buccaneer")
        game._on_frame(fresh())
        S = game._state
        S.writing, S.chat_note = True, ""
        drawn = Drawn(draw, S)
        x, y, w, h = box_rect(S, compact)
        hint, prompt = drawn.said["ENTER sends \u00b7 ESC closes"], drawn.said[">"]
        check(f"the prompt, the words' room and what the keys do, one beside the other ({name})", 10 < prompt[0] and prompt[1] <= x and x + w <= hint[0] and hint[1] <= width - 10
              and w > 150 and hint[3] == DIM, (prompt, (x, y, w, h), hint))
        event = next(value for words, value in drawn.said.items() if "Buccaneer" in words)
        check(f"under the messages and over the event ({name})", drawn.said["hello"][2] < y and y + h < event[2] - 9 and event[2] < tall(S), (drawn.said["hello"], y, event, tall(S)))
        frame = next((one for one in drawn.rects if one[0] == 10 and one[2] == width - 20 and one[3] == 22), None)
        check(f"... inside its frame ({name})", frame is not None and frame[1] < y and y + h < frame[1] + frame[3], (frame, y, h))
        S.chat_note = "Not sent: not connected to the group"
        noted = Drawn(draw, S)
        x, y, w, h = box_rect(S, compact)
        note = noted.said.get(S.chat_note)
        check(f"refused, the reason is in the place of the hint, in amber, and the words make room ({name})", note is not None and note[3] == AMBER and x + w <= note[0] and w > 120
              and "ENTER sends \u00b7 ESC closes" not in noted.said, (note, (x, w)))
        S.writing = False
        check(f"nobody writes: nothing of it ({name})", ">" not in Drawn(draw, S).said)
        S.writing = True
        check(f"the corner does not count it: your own block does not move for it ({name})", settled_height(S, compact) == settled_height(ready(overlay_compact=compact)[0]._state, compact))
    game, *_rest = ready()
    S, changes = game._state, Changes()
    S.writing, S.chat_note = False, ""
    changes.visible(S)
    S.writing = True
    first, second = changes.visible(S), changes.visible(S)
    S.chat_note = "Not sent: nobody"
    check("it is drawn when it opens and when it says something, and not again", (first, second, changes.visible(S)) == (True, False, True), (first, second))
    marks = {"CHAT"}
    from helpers.overlay.panel import Grab
    check("CHAT is among the buttons when one can write, and not when one cannot", marks <= set(Drawn(panel, S, grab=Grab(1, 3, True)).said)
          and not marks & set(Drawn(panel, S, grab=Grab(1, 3)).said))


# 4. the real window, made and never shown ----------------------------------------------------------------

def real():
    from helpers.overlay.chat_box import make_window
    from helpers.ui.chat_field import ChatField
    field = ChatField("on my way")
    box = make_window(field, (-20000, -20000, 750, 27), 1.5, show=False)
    try:
        check("it has the place and the size it is given", tuple(box.frame.GetRect()) == (-20000, -20000, 750, 27) and not box.frame.IsShown(), tuple(box.frame.GetRect()))
        check("... out of the taskbar, over everything, without a border", all(box.frame.GetWindowStyleFlag() & flag for flag in (wx.FRAME_NO_TASKBAR, wx.STAY_ON_TOP))
              and box.frame.GetClientSize() == (750, 27), box.frame.GetClientSize())
        check("... and the field fills it, at the overlay's scale", box.inner.scale == 1.5 and [round(value) for value in field.rect] == [0, 0, 500, 18], (box.inner.scale, field.rect))
        box.place((-21000, -20000, 1000, 36), 2)
        check("it moves and grows with the overlay", tuple(box.frame.GetRect()) == (-21000, -20000, 1000, 36) and box.inner.scale == 2 and [round(value) for value in field.rect] == [0, 0, 500, 18],
              (tuple(box.frame.GetRect()), field.rect))
        check("it has a window of Windows to give the keyboard to", isinstance(box.hwnd, int) and box.hwnd != 0, box.hwnd)
    finally:
        box.close()


def the_app():
    """The app's own overlay says it through the group's door."""
    import types

    import helpers.overlay.overlay as overlay_module
    from helpers.core.app_services import AppServices
    made_with = {}

    class Made:
        def __init__(self, bus, config, **more):
            made_with.update(more)

        show = stop = lambda self: None
        set_participants = add_event = add_chat = lambda self, *args: None

    class Bus:
        subscribe = lambda self, channel, call: "id"
        unsubscribe = lambda self, sub: None
        publish = lambda self, channel, content: None

    kept, overlay_module.Overlay = overlay_module.Overlay, Made
    try:
        services = AppServices(Bus(), {}, types.SimpleNamespace(is_running=False), None)
        services.start("overlay")
        check("the overlay is made with it", made_with.get("say") == services.say, made_with)
    finally:
        overlay_module.Overlay = kept


section("writing", writing)
section("refused", refused)
section("taken away", taken_away)
section("not given", not_given)
section("placed", placed)
section("from the game", from_the_game)
section("quick", quick)
section("with the panel", with_the_panel)
section("refused by Windows", refused_by_windows)
section("the button", the_button)
section("drawing", drawing)
section("real", real)
section("the app", the_app)
finish()
