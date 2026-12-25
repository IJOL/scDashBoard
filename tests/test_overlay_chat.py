r"""Tests for the group's chat on the overlay: the last messages under the pilots.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_chat.py

The canvas is the real one with every word written down: the checks read what is drawn,
where and in which colour, and never pixels. No window is shown and nothing is read of
the player's own settings.
"""

import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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

from overlay_fakes import BIG, Config, fresh, overlay, pilot  # noqa: E402

from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, CW, CYAN, HMAX, RED, TEXT, W, Changes, compact_height, compact_panel, height, panel, settled_height,
)
from helpers.overlay.place import Hold  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402

try:
    from helpers.core.channels import CHAT_CHANNEL  # noqa: E402
    from helpers.overlay.panel import (  # noqa: E402
        BITMAP_H, BOX_H, CHAT_LINE_H, CHAT_MAX_H, CHAT_SHOW_S, chat_height, chat_lines,
    )
except ImportError as exc:
    check("the overlay knows of the chat", False, f"{type(exc).__name__}: {exc}")
    finish()

FRAME = {
    "header": {"sequence": "1"},
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Me"}},
}
AT_MENU = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_FRONT_END"}}
LAYOUTS = (("full", panel, height, W), ("compact", compact_panel, compact_height, CW))


def state(*messages, now=100.0, pilots=2, view="pve", frame=FRAME):
    """The state at `now`; each message is (how long ago, who, words, own, lost)."""
    tracker = Tracker()
    for ago, who, words, *how in messages:
        tracker.add_chat(who, words, now - ago, *how)
    tracker.set_participants([pilot(number) for number in range(pilots)])
    S = tracker.update(copy.deepcopy(frame), now)
    S.view = view
    return S


class Drawn:
    """A real canvas that writes down every word: (left, right, baseline, words, colour, alpha)."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, BITMAP_H)
        self.texts = []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), color[3] if len(color) > 3 else 1.0))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    def find(self, words):
        return next((text for text in self.texts if text[3] == words), None)


# 1. which ones show, and how -------------------------------------------------------------

def which():
    check("three lines, fifteen seconds each, and a bitmap with room for them and for the box", (CHAT_SHOW_S, CHAT_LINE_H, BOX_H, CHAT_MAX_H)
          == (15.0, 19, 30, 91) and BITMAP_H >= HMAX + 91, (CHAT_SHOW_S, CHAT_LINE_H, BOX_H, CHAT_MAX_H, BITMAP_H))
    S = state((5, "Ana", "one"), (4, "Ana", "two"), (3, "Bea", "three"), (2, "Ana", "four"), (1, "Bea", "five"))
    for name, draw, _height, _width in LAYOUTS:
        drawn = Drawn(draw, S)
        shown = [drawn.find(words) for words in ("one", "two", "three", "four", "five")]
        check(f"the last three, the oldest on top ({name})", shown[:2] == [None, None] and None not in shown[2:]
              and shown[2][2] < shown[3][2] < shown[4][2], shown)
        rows = [text[2] for text in drawn.texts if text[3].startswith("Pilot_")]
        check(f"under the pilots ({name})", max(rows) < shown[2][2], (rows, shown[2]))
    S = state((14.9, "Ana", "young"), (15.1, "Bea", "old"))
    check("one of 15 s goes", Drawn(panel, S).find("young") and not Drawn(panel, S).find("old"))
    S.t += 0.2  # the overlay's own time goes on between two frames
    check("... with no new frame from the game", Drawn(panel, S).find("young") is None)
    alphas = [Drawn(panel, state((ago, "Ana", "words"))).find("words")[5] for ago in (0, 12.9, 13.5, 14.5)]
    check("it goes out little by little in its last two seconds", alphas[0] == alphas[1] == 1.0 > alphas[2] > alphas[3] > 0, alphas)


def colours():
    S = state((3, "Ana", "theirs"), (2, "Me", "mine", True), (1, "Me", "help", True, True))
    for name, draw, _height, width in LAYOUTS:
        drawn = Drawn(draw, S)
        names = {text[4] for text in drawn.texts if text[3] in ("Ana",)}
        check(f"their name in cyan, their words in white ({name})", names == {CYAN} and drawn.find("theirs")[4] == TEXT, names)
        check(f"mine in amber ({name})", any(text[3] == "Me" and text[4] == AMBER for text in drawn.texts), drawn.texts)
        check(f"one that never left says so, in red ({name})", (drawn.find("not sent: help") or (0,) * 6)[4] == RED, drawn.texts)
    long = state((1, "W" * 40, "W" * 200))
    for name, draw, _height, width in LAYOUTS:
        drawn = Drawn(draw, long)
        wide = [text for text in drawn.texts if set(text[3].rstrip(".")) == {"W"}]
        check(f"the longest name and the longest message stay in their columns ({name})", len(wide) == 2
              and min(text[0] for text in wide) >= 25 and sorted(wide)[0][1] <= 126 and sorted(wide)[1][0] >= 126
              and sorted(wide)[1][1] <= width - 10, wide)


def heights():
    for frame, place in ((FRAME, "in game"), (AT_MENU, "at the menu")):
        for view in ("pve", "pvp"):
            for name, draw, tall, _width in LAYOUTS:
                bare = tall(state(view=view, frame=frame))
                grown = [tall(state(*[(1, "Ana", str(n)) for n in range(count)], view=view, frame=frame)) - bare for count in (1, 2, 3, 6)]
                check(f"23, 42 and 61 px taller with messages, and no more ({name}, {view}, {place})", grown == [23, 42, 61, 61], grown)
    S = state()
    check("without messages it has no chat", chat_height(S) == 0 and chat_lines(S) == [])
    quiet, talking = state(), state((2, "Ana", "one"), (1, "Bea", "two"))
    check("what the corner holds does not count them: your own block does not move for a message", settled_height(quiet) == settled_height(talking)
          and settled_height(quiet, True) == settled_height(talking, True), (settled_height(quiet), settled_height(talking)))
    event = Tracker()
    event.add_chat("Ana", "hello", 99.0)
    event.add_event("kill", "Buccaneer", 99.0)
    S = event.update(copy.deepcopy(FRAME), 100.0)
    drawn = Drawn(panel, S)
    line = next(text for text in drawn.texts if "Buccaneer" in text[3])
    check("the event stays the last line, inside the panel", drawn.find("hello")[2] < line[2] < height(S), (line, height(S)))


def crowded():
    """Everyone has no limit of pilots, and the bitmap has room for eight: with more, the
    messages fell off its end, the newest first."""
    said = (3, "Ana", "one"), (2, "Bea", "two"), (1, "Ana", "three")
    for view in ("pve", "pvp"):
        for name, draw, tall, _width in LAYOUTS:
            eight = [Drawn(draw, state(*said, pilots=8, view=view)).find(words)[2] for words in ("one", "two", "three")]
            for pilots in (9, 14, 30):
                S = state(*said, pilots=pilots, view=view)
                drawn = Drawn(draw, S)
                lines = [(drawn.find(words) or (0, 0, 9999))[2] for words in ("one", "two", "three")]
                rows = {text[2] for text in drawn.texts if text[3].startswith("Pilot_")}
                check(f"with {pilots} pilots the three messages are where they are with eight ({name}, {view})", lines == eight and max(lines) < BITMAP_H and len(rows) == 8
                      and tall(S) == tall(state(*said, pilots=8, view=view)), (lines, eight, len(rows)))


def piled():
    from helpers.realtime.chat import clean

    def rows(words):
        data = bytes(Drawn(panel, state((1, "Ana", words))).canvas.buffer)
        return [data[y * W * 4:(y + 1) * W * 4] for y in range(BITMAP_H)]
    line = round(Drawn(panel, state((1, "Ana", "Zalgo"))).find("Zalgo")[2])
    plain, pile = rows("Zalgo"), rows(clean("Z" + "\u0301" * 196 + "algo"))
    touched = [y for y in range(BITMAP_H) if plain[y] != pile[y]]
    check("a pile of accents stays in its own line", touched and line - 15 <= min(touched) and max(touched) <= line + 4, (line, touched[:1], touched[-1:]))


def redraws():
    changes, S = Changes(), state((1, "Ana", "hello"))
    check("a message is drawn", changes.visible(S))
    check("... once", not changes.visible(S))
    check("another one is drawn too", changes.visible(state((1, "Ana", "hello"), (0, "Bea", "hi"))))
    fading, S = Changes(), state((12.8, "Ana", "hello"))
    fading.visible(S)
    count = 0
    for _ in range(30):  # three seconds at the overlay's own rate
        S.t += 0.1
        count += bool(fading.visible(S))
    check("going out costs eight redraws at most, and its end is one of them", 2 <= count <= 9, count)


# 2. the overlay itself --------------------------------------------------------------------

def put(hold, pilots=8, **values):
    """An overlay held there, with its group."""
    made, config, mouse = overlay(pilots=pilots, **values)
    made._hold, made._drawn = hold, None
    later(made)
    return made, config, mouse


def later(made):
    made._on_frame(fresh())
    made._on_tick()


def hear(made, *words, who="Ana"):
    for text in words:
        made.add_chat({"handle": who, "text": text, "own": False, "lost": False})
    later(made)


def forget(made):
    """Sixteen seconds later."""
    made._started_at -= 16
    later(made)


def bottom(made):
    """The bottom of what is drawn, on the screen."""
    return made._window.y + round(height(made._state, made._compact) * made._scale)


def on_screen():
    for zoom in (1, 2):
        made, config, _mouse = put(Hold(2560, 1440, "br"), overlay_zoom=zoom)
        quiet = made._window.y
        hear(made, "one", "two", "three")
        check(f"at the bottom of the screen it goes up just enough for three messages ({zoom}\u00d7)", bottom(made) == 1440 and made._window.y < quiet,
              (quiet, made._window.y, bottom(made)))
        forget(made)
        check(f"... and comes back when they are gone ({zoom}\u00d7)", made._window.y == quiet, (quiet, made._window.y))
        check("... and nothing of it is saved", config.saved == [], config.saved)

        made, config, _mouse = put(Hold(2500, 1300 - 60 * zoom, "br"), overlay_zoom=zoom)
        quiet = made._window.y
        hear(made, "one", "two", "three")
        check(f"with room under it, it does not move ({zoom}\u00d7)", made._window.y == quiet and bottom(made) <= 1440, (quiet, made._window.y, bottom(made)))
    second, _config, _mouse = put(Hold(4480, 1280, "br"))
    hear(second, "one", "two", "three")
    check("on a second monitor it looks at that one's bottom", bottom(second) == 1280, bottom(second))
    high, _config, _mouse = put(Hold(100, 0, "tl"))
    hear(high, "one", "two", "three")
    check("held by its top it only grows down", high._window.y == 0)
    made, _config, _mouse = put(Hold(2560, 1440, "br"), pilots=2)
    for number in range(20):
        hear(made, f"message {number}")
    check("a long talk keeps three", [line[2] for line in chat_lines(made._state)] == ["message 17", "message 18", "message 19"], chat_lines(made._state))


def dragged():
    made, config, mouse = put(Hold(2560, 1440, "br"))
    hear(made, "one", "two", "three")
    lifted = made._window.y
    mouse.held, mouse.at = True, (made._window.x + 50, lifted + 50)
    made._on_tick()
    mouse.pressed = True
    made._on_mouse("down", 50, 50)
    mouse.at = (450, 500)
    made._on_tick()
    check("while it is dragged it follows the cursor, messages or not", made._window.rect()[:2] == (400, 450), made._window.rect())
    hear(made, "four")
    check("... also when one arrives", made._window.rect()[:2] == (400, 450), made._window.rect())
    mouse.pressed = False
    made._on_mouse("up", 0, 0)
    mouse.held = False
    made._on_tick()
    dropped = made._window.rect()[:2]
    forget(made)
    check("where it is dropped is its place, with the messages and without them", dropped == made._window.rect()[:2] == (400, 450), (dropped, made._window.rect()))


def replayed():
    made, _config, _mouse = put(Hold(100, 100, "tl"))
    replay = fresh()
    replay[REPLAY_KEY] = True
    made._on_playback({"state": "playing", "speed": 1.0})
    made._on_frame(replay)
    made.add_chat({"handle": "Ana", "text": "watching?", "own": False, "lost": False})
    replay = fresh()
    replay[REPLAY_KEY] = True
    made._on_frame(replay)
    check("with a capture playing the messages show too", [line[2] for line in chat_lines(made._state)] == ["watching?"], chat_lines(made._state))
    made._on_playback({"state": "stopped"})
    later(made)
    check("... and when it stops they are still there", [line[2] for line in chat_lines(made._state)] == ["watching?"], chat_lines(made._state))


def with_a_capture():
    """Play, pause and Stop in the middle of a talk: nothing goes, and nothing waits."""
    def said(made):
        return [line[2] for line in chat_lines(made._state)]

    def of_the_capture(made):
        replay = fresh()
        replay[REPLAY_KEY] = True
        made._on_frame(replay)
        made._on_tick()

    made, _config, _mouse = put(Hold(100, 100, "tl"))
    hear(made, "before Play")
    made._on_playback({"state": "playing", "speed": 1.0})
    of_the_capture(made)
    check("what was said just before Play goes on showing", said(made) == ["before Play"], said(made))
    made._on_playback({"state": "paused", "speed": 1.0})
    made._on_tick()
    shown = len(made._window.presented)
    made.add_chat({"handle": "Bea", "text": "in the pause", "own": False, "lost": False})
    made._on_tick()  # and no frame comes: the capture is paused
    check("what is said while it is paused shows at the next tick", said(made) == ["before Play", "in the pause"] and len(made._window.presented) == shown + 1,
          (said(made), len(made._window.presented) - shown))
    made._started_at -= 16
    made._on_tick()
    check("... and goes after its fifteen seconds, paused or not", said(made) == [], said(made))
    made.add_chat({"handle": "Ana", "text": "still there?", "own": False, "lost": False})
    made._on_playback({"state": "stopped"})
    later(made)
    check("after Stop each is there once", said(made) == ["still there?"], said(made))


def early():
    """A message that comes before the first frame of the game."""
    import helpers.overlay.overlay as module

    class Clock:
        now = 1000.0
        perf_counter = staticmethod(lambda: Clock.now)

    real, module.time = module.time, Clock
    try:
        made, _config, _mouse = overlay(live=False)
        made.add_chat({"handle": "Ana", "text": "long ago", "own": False, "lost": False})
        made._on_tick()
        check("with no live data nothing breaks", made._window.presented != [])
        Clock.now += 60
        made.add_chat({"handle": "Ana", "text": "just now", "own": False, "lost": False})
        Clock.now += 5
        later(made)
        check("when the game is there the new ones show, and not one of a minute ago", [line[2] for line in chat_lines(made._state)] == ["just now"],
              chat_lines(made._state))
    finally:
        module.time = real


def from_the_group():
    from helpers.core.app_services import AppServices
    import types
    heard, calls = [], []
    real, wx.CallAfter = wx.CallAfter, lambda call, *args: (calls.append(call), call(*args))
    try:
        bus = MessageBus()
        bus.start()
        fake = types.SimpleNamespace(add_chat=heard.append, set_participants=lambda rows: None, add_event=lambda *a: None, stop=lambda: None)
        services = AppServices(bus, Config(), types.SimpleNamespace(is_running=False), None, factories={"overlay": lambda bus, config: fake})
        services.start("overlay")
        message = {"handle": "Ana", "text": "hello", "own": False, "lost": False}
        bus.publish(CHAT_CHANNEL, message)
        import time
        end = time.monotonic() + 2
        while not heard and time.monotonic() < end:
            time.sleep(0.02)
        check("the overlay hears the group, on the window's thread", heard == [message] and calls != [], heard)
        services.stop("overlay")
        bus.publish(CHAT_CHANNEL, message)
        time.sleep(0.2)
        check("... and stopped it hears nothing", len(heard) == 1, heard)
        bus.stop()
    finally:
        wx.CallAfter = real


section("which", which)
section("colours", colours)
section("heights", heights)
section("crowded", crowded)
section("piled", piled)
section("redraws", redraws)
section("on screen", on_screen)
section("dragged", dragged)
section("replayed", replayed)
section("with a capture", with_a_capture)
section("early", early)
section("from the group", from_the_group)
finish()
