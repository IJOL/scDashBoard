r"""The button that asks the game where one is (helpers.services.locate).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_locate.py

Not one key is sent here: the desktop and the keyboard are false, and of the real one only what it
would press is looked at. That the game's chat takes it can only be seen in the game (docs/live-session.md, 9 i).
"""

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.services import locate  # noqa: E402
from helpers.services.locate import Keyboard, Locator  # noqa: E402

failures = []
GAME, BROWSER = 11, 22


def same(name, got, wanted):
    ok = got == wanted
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]"))
    if not ok:
        failures.append(name)


class Desktop:
    """The game's window, and which one is in front; `stuck` is a Windows that gives the front to nobody."""

    def __init__(self, game=GAME, front=GAME, stuck=False):
        self.game, self.front, self.stuck = game, front, stuck

    def game_window(self):
        return self.game

    def in_front(self):
        return self.front

    def give_front(self, window):
        if not self.stuck:
            self.front = window


class Keys:
    """What is pressed, in order; `then` happens after the first Enter."""

    def __init__(self, held=0, then=lambda: None):
        self.done, self.waits, self.then = [], held, then

    def layout(self, window):
        self.done.append(("layout of", window))
        return "es"

    def held(self):
        self.waits -= 1
        return self.waits >= 0

    def enter(self, layout):
        self.done.append("ENTER")
        self.then()

    def write(self, text, layout):
        self.done.append(text)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


def asked(desktop, keys, clock=None):
    clock = clock or Clock()
    return Locator(desktop, keys, clock, clock.sleep)


WHOLE = [("layout of", GAME), "ENTER", "/showlocation", "ENTER"]
keys = Keys()
same("with the game in front: Enter, the words, Enter", (asked(Desktop(), keys).ask(), keys.done), ("", WHOLE))
desktop, keys = Desktop(front=BROWSER), Keys()
one = asked(desktop, keys)
same("from a browser on another screen: the game is put in front, and not a key is pressed", (one.ask(), keys.done, desktop.front), (locate.BROUGHT, [], GAME))
same("... and the next press writes, with no wait", (one.ask(), keys.done), ("", WHOLE))
keys = Keys()
same("with the game closed nothing is pressed", (asked(Desktop(game=None, front=BROWSER), keys).ask(), keys.done), (locate.NO_GAME, []))
keys = Keys()
same("nor when it does not come to the front", (asked(Desktop(front=BROWSER, stuck=True), keys).ask(), keys.done), (locate.NOT_IN_FRONT, []))
keys = Keys(held=3)
clock = Clock()
keys = Keys(held=200)  # four seconds, at a look each fiftieth
same("a button that is pressed with keys held gives more time to let go of them", (asked(Desktop(), keys, clock).ask(released_s=10.0), keys.done), ("", WHOLE))
keys = Keys(held=1)
same("a key that would change the letters is waited for", (asked(Desktop(), keys).ask(), keys.done), ("", WHOLE))
keys = Keys(held=10_000)
same("... and not for ever", (asked(Desktop(), keys).ask(), keys.done), (locate.HELD, []))
desktop = Desktop()
keys = Keys(then=lambda: setattr(desktop, "front", BROWSER))
same("another window comes while the chat opens: not a letter for it", (asked(desktop, keys).ask(), keys.done), (locate.NOT_IN_FRONT, WHOLE[:2]))

clock, keys = Clock(), Keys()
one = asked(Desktop(), keys, clock)
same("twice in a row it is asked once", (one.ask(), one.ask(), keys.done.count("/showlocation")), ("", locate.WAIT, 1))
clock.now += locate.EVERY_S
same("... and later again", (one.ask(), keys.done.count("/showlocation")), ("", 2))


class Broken(Keys):
    def enter(self, layout):
        raise ctypes.WinError(5)


same("Windows says no: it is told, and does not fall", asked(Desktop(), Broken()).ask(), "Windows did not let it")

# The real keyboard, only asked what it would press: in this PC's layout those keys write those words.
real, user32 = Keyboard(), ctypes.WinDLL("user32")
user32.GetKeyboardLayout.argtypes, user32.GetKeyboardLayout.restype = [wintypes.DWORD], wintypes.HKL
user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.HKL]
user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_char_p, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, wintypes.HKL]
layout, written = user32.GetKeyboardLayout(0), ""
for letter in locate.WORDS:
    *with_, last = real.strokes(letter, layout)
    state, buffer = bytearray(256), ctypes.create_unicode_buffer(8)
    for scan in with_:
        state[user32.MapVirtualKeyExW(scan, 1, layout)] = 0x80  # MAPVK_VSC_TO_VK: Shift, Ctrl or Alt
    user32.ToUnicodeEx(user32.MapVirtualKeyExW(last, 1, layout), last, bytes(state), buffer, 8, 0, layout)
    written += buffer.value[:1]
same("the keys of the words write the words, with this PC's layout", written, locate.WORDS)
same("a letter that no key has goes as a letter", real.strokes("\u4e2d", layout), ())
desktop = Desktop()


class Leaves(Keys):
    """Alt+Tab: another window is in front when the keys are let go."""

    def held(self):
        desktop.front = BROWSER
        return super().held()


keys = Leaves(held=3)
same("gone to another program while the keys were held: not even the Enter for it", (asked(desktop, keys).ask(released_s=10.0), keys.done), (locate.NOT_IN_FRONT, []))
desktop, keys = Desktop(front=BROWSER), Keys()
same("a key of the player's in another program does not bring the game", (asked(desktop, keys).ask(fetch=False), keys.done, desktop.front), (locate.NOT_IN_FRONT, [], BROWSER))

# The user, 2026-12-30: "pone Showlocation, primera en mayus, y no va": on a Spanish keyboard the bar is Shift and 7, and
# the game had lost the 7 and kept the Shift.
sent = []
real = locate.Keyboard()
real._send = lambda scan, flags: sent.append((scan, flags))
for layout in (0x040A040A, 0x04090409, 0x04070407):  # Spanish, English, German
    sent.clear()
    real.write(locate.WORDS, layout)
    downs = [scan for scan, flags in sent if not flags & locate.KEYUP]
    same(f"the words are written with no Shift, Ctrl or Alt ({layout:#x})", (len(downs), set(downs) & {0x2A, 0x36, 0x1D, 0x38}), (len(locate.WORDS), set()))
    same("... the bar is the one of the number pad, which is alike in all of them", sent[:2], [(0x35, locate.SCANCODE | locate.EXTENDED), (0x35, locate.SCANCODE | locate.EXTENDED | locate.KEYUP)])
real._user32 = type("Down", (), {"GetAsyncKeyState": staticmethod(lambda vk: -32768 if vk == 0x24 else 0)})()
same("the key that was pressed is waited for too: Home would move the place where the game writes", real.held(), True)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
