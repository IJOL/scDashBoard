r"""The web panel on a touch screen of this PC (helpers.web.touch_screen): from the browser's start
to its end, the touches, the pointer and the focus.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_touch_screen.py

Plan 2026-12-28-web-panel-4, Task 3. Windows is a made-up desktop: no window, no browser, and the
real pointer is not touched. Of the real one two things are tried: the reading of the screens, and our
own window, with fingers that Windows makes. No touch screen is needed for it.
"""

import atexit
import ctypes
import shutil
import sys
import tempfile
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core.game_process import process_paths  # noqa: E402
from helpers.web import screens as s  # noqa: E402
from helpers.web.touch_screen import TouchScreen, browser_folder, remove_browser_folder  # noqa: E402

failures = []
HERE = Path(tempfile.mkdtemp(prefix="scdash-touch-test-"))  # never the real one: the app may have it open
atexit.register(shutil.rmtree, HERE, ignore_errors=True)
PROFILE = HERE / "browser"
MAIN, EDGE, FREE = (0, 0, 2560, 1440), (0, 1440, 2560, 2160), (0, 0, 2560, 2160)


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:500])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return bool(predicate())


class Config:
    def __init__(self, **values):
        self.values = {"web.screen": s.name_of(EDGE), "web.mouse_out": False, **values}

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value


class Server:
    port = 8765

    def __init__(self):
        self.told, self.invited = [], None

    def invite_screen(self):
        self.invited = "token"
        return "token"

    def forget_screen(self):
        self.invited = None

    def touch(self, event):
        self.told.append(event)


class Process:
    pid = 77

    def __init__(self):
        self.code = None

    def poll(self):
        return self.code


class MadeUp:
    """A desktop with a main screen, a touch bar under it, and a game in front."""

    def __init__(self, screens=(MAIN, EDGE), exe=r"C:\x\chrome.exe", window=5, touch=()):
        self.touch = list(touch)
        self._screens, self.exe, self.window = list(screens), exe, window
        self.did, self.clip, self.keys, self.process = [], FREE, False, None
        self.covering, self.page_there = threading.Event(), True
        self.messages = []
        self.game = None  # where its window is, when it is in front
        self.fronts = ["the game"]  # what is in front, one look after another; the last one stays

    def screens(self):
        return list(self._screens)

    def touch_screens(self):
        return list(self.touch)

    def browser(self):
        return self.exe

    def start(self, command):
        self.did.append(("start", command[2]))
        folder = Path(next(one for one in command if one.startswith("--user-data-dir=")).partition("=")[2]) / "Default"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "History").write_text("what a browser keeps", encoding="utf-8")
        self.process = Process()
        return self.process, "job"

    def end(self, process, job):
        self.did.append(("end", process is self.process, job))

    def window_of(self, pid):
        return self.window if pid == 77 else None

    def in_front(self):
        return self.fronts.pop(0) if len(self.fronts) > 1 else self.fronts[0]

    def give_front(self, *windows):
        self.did.append(("front", windows[0] if windows else None))

    def settle(self, window, rect):
        self.did.append(("settle", window, rect))

    def pointer_place(self):
        return self.clip

    def game_place(self):
        return self.game

    def shut_pointer(self, rect):
        self.did.append(("pointer", rect))
        self.clip = rect or FREE

    def lock_keys(self):
        return self.keys

    def capture(self, on):
        self.did.append(("capture", on))

    def cover(self, page, rect, on_message, on_tick):
        self.did.append(("cover", page, rect))
        self.on_message = on_message
        self._stop = False
        self.covering.set()
        while self.page_there and not self._stop and on_tick() is not False:
            time.sleep(0.002)

    def uncover(self):
        self._stop = True


def make(config=None, desktop=None, server=None, on=True):
    server = server or Server()
    screen = TouchScreen(config or Config(), lambda: server if on else None, desktop=desktop or MadeUp(), sleep=lambda _s: time.sleep(0.001), folder=PROFILE)
    return screen, screen.desktop, server


def from_start_to_end():
    screen, desk, server = make()
    check("before: closed", (screen.state, screen.error) == ("", ""))
    screen.open()
    check("it opens", desk.covering.wait(3) and until(lambda: screen.state == "open"), screen.state)
    screen.open()
    check("open twice is once", [d[0] for d in desk.did].count("start") == 1)
    check("in order: the browser, its place, the game in front again, and then our window",
          desk.did[:4] == [("start", "http://127.0.0.1:8765/screen/token"), ("settle", 5, EDGE), ("front", "the game"), ("cover", 5, EDGE)], desk.did)
    check("while it is open the browser has its folder", PROFILE.is_dir())
    screen.close()
    check("closed: the folder goes with it", not PROFILE.exists())
    check("closed: the browser ends and nobody is invited", desk.did[-1] == ("end", True, "job") and server.invited is None and (screen.state, screen.error) == ("", ""), (desk.did[-1], screen.error))
    screen.close()
    desk.covering.clear()
    screen.open()
    check("it can be opened again", desk.covering.wait(3))
    screen.close()


def the_touches():
    screen, desk, server = make()
    screen.open()
    desk.covering.wait(3)
    touches = lambda: [t for t in server.told if t["t"] != "mouse"]  # noqa: E731
    spot = 1800 << 16 | 1280
    took = desk.on_message(s.WM_POINTERDOWN, 6 << 16 | 7, spot), desk.on_message(s.WM_POINTERUP, 7, spot)
    check("a finger reaches the page, and Windows makes no mouse of it", took == (True, True) and [t["t"] for t in touches()] == ["down", "up"], (took, touches()))
    server.told.clear()
    desk.on_message(s.WM_MOUSEMOVE, 0, 5)
    check("the mouse that only goes over it says nothing", touches() == [])
    for message in (s.WM_LBUTTONDOWN, s.WM_MOUSEMOVE, s.WM_LBUTTONUP, s.WM_MOUSEMOVE):
        desk.on_message(message, 1, 10)
    check("a press of the mouse, whole", [t["t"] for t in touches()] == ["down", "move", "up"], touches())
    check("... held until it ends", [d for d in desk.did if d[0] == "capture"] == [("capture", True), ("capture", False)])
    check("what is not a touch goes on to Windows", desk.on_message(0x0F, 0, 0) is False)
    screen.close()


def the_mouse():
    config = Config()
    screen, desk, server = make(config)
    screen.open()
    desk.covering.wait(3)
    check("the page is told that the mouse can come in", until(lambda: {"t": "mouse", "out": False} in server.told))
    check("... and the pointer is left alone", not [d for d in desk.did if d[0] == "pointer"])
    desk.keys = True
    check("Alt+Shift+B: out", until(lambda: desk.clip == MAIN) and config.values["web.mouse_out"] is True and until(lambda: server.told[-1] == {"t": "mouse", "out": True}), (desk.clip, server.told[-1]))
    time.sleep(0.03)
    check("held down it is one press", config.values["web.mouse_out"] is True)
    desk.clip = FREE  # another window has come in front
    check("Windows lets it go: shut again", until(lambda: desk.clip == MAIN))
    count = len(desk.did)
    desk.clip = (100, 100, 900, 700)
    time.sleep(0.03)
    check("the game holds it in a smaller place: left there", desk.clip == (100, 100, 900, 700) and len(desk.did) == count, desk.did[count:])
    desk.clip = MAIN
    game = desk.game = (200, 100, 1800, 1000)
    check("the game in front: the mouse does not leave its window", until(lambda: desk.clip == game), desk.clip)
    desk.game = None
    check("another program in front: only kept out of the panel", until(lambda: desk.clip == MAIN), desk.clip)
    desk.game = (0, 0, 2560, 2160)
    time.sleep(0.03)
    check("a game that is under the panel too keeps nothing", desk.clip == MAIN, desk.clip)
    desk.game = None
    desk.keys = False
    time.sleep(0.01)
    screen.toggle_mouse()  # the page's button, or SETTINGS
    check("in again: free", until(lambda: desk.did[-1] == ("pointer", None)), desk.did[-1])
    screen.toggle_mouse()
    until(lambda: desk.clip == MAIN)
    screen.close()
    check("closed with the mouse out: free", desk.clip == FREE and ("pointer", None) in desk.did[-2:], desk.did[-2:])
    screen, desk, server = make(Config(**{"web.screen": s.name_of(MAIN), "web.mouse_out": True}), MadeUp(screens=(MAIN,)))
    screen.open()
    desk.covering.wait(3)
    time.sleep(0.02)
    check("one screen alone: the mouse is not shut anywhere", not [d for d in desk.did if d[0] == "pointer"] and {"t": "mouse", "out": True} not in server.told)
    screen.close()


def when_it_cannot():
    for name, config, desktop, on, wanted in (
            ("the screen is not there", Config(**{"web.screen": "1920x1080 at 9,9"}), None, True, "that screen is not there now"),
            ("no browser", None, MadeUp(exe=None), True, "neither Chrome nor Edge is on this PC"),
            ("the panel is off", None, None, False, "the web panel is off")):
        screen, desk, _server = make(config, desktop, on=on)
        screen.open()
        check(f"{name}: why", until(lambda: screen.state == "") and screen.error == wanted and not desk.did, (screen.error, desk.did))
    screen, desk, server = make(desktop=MadeUp(window=None))
    screen.open()
    until(lambda: desk.process is not None)
    desk.process.code = 1
    check("the browser ends at once", until(lambda: screen.state == "") and screen.error == "the browser did not open" and desk.did[-1][0] == "end" and server.invited is None, screen.error)
    screen, desk, _server = make(Config(**{"web.mouse_out": True}))
    screen.open()
    desk.covering.wait(3)
    until(lambda: desk.clip == MAIN)
    desk.page_there = False
    check("the browser is closed while it is open: said, the mouse free, and it stays closed",
          until(lambda: screen.state == "") and screen.error == "the browser was closed" and desk.clip == FREE and [d[0] for d in desk.did].count("start") == 1, (screen.error, desk.clip))
    check("... and its folder goes", not PROFILE.exists())
    screen, desk, server = make()
    desk.settle = lambda *_a: 1 / 0
    screen.open()
    check("something fails: said, and nothing is left behind", until(lambda: screen.state == "") and "ZeroDivisionError" in screen.error and desk.did[-1][0] == "end" and not PROFILE.exists(), (screen.error, desk.did[-1]))


def with_the_app():
    for name, config, wanted in (("a screen was chosen", None, True), ("never by itself", Config(**{"web.screen": "none"}), False), ("the one that is found", Config(**{"web.screen": ""}), True)):
        screen, desk, _server = make(config, MadeUp(touch=(EDGE,)))
        screen.open_at_start()
        check(f"at the start: {name}", desk.covering.wait(0.5) is wanted)
        screen.close()


def the_focus_goes_back():
    for name, fronts, wanted in (("where one was, the browser in front meanwhile", ["the desktop", "the desktop", 5], "the desktop"),
                                 ("to the game, when one has gone to it while it opened", ["the desktop", "the desktop", "the game", 5], "the game"),
                                 ("nowhere, when there was nothing", [None, 5], None)):
        desk = MadeUp()
        desk.fronts = list(fronts)
        screen, desk, _server = make(desktop=desk)
        screen.open()
        desk.covering.wait(3)
        check(f"the focus goes back: {name}", ("front", wanted) in desk.did, desk.did[:4])
        screen.close()


def the_one_that_is_found():
    right = (2560, 0, 4480, 1080)
    config = Config(**{"web.screen": ""})
    screen, desk, _server = make(config, MadeUp(screens=(MAIN, right), touch=(right,)))
    check("found: its name, and which are touched", (screen.target, screen.touch_names()) == (s.name_of(right), [s.name_of(right)]), screen.target)
    screen.open()
    check("it opens there", desk.covering.wait(3) and ("settle", 5, right) in desk.did, desk.did)
    screen.close()
    desk.touch, desk.did = [], []
    screen.open()
    check("none: why, and no browser", until(lambda: screen.state == "") and screen.error == "no touch screen was found" and desk.did == [] and screen.target == "", (screen.error, desk.did))
    screen.open_at_start()
    check("... and at the start nothing is said of it", desk.did == [])
    desk.touch = [right]
    config.set("web.screen", "none")
    screen.open()
    check("never by itself, but asked for it opens", until(lambda: ("settle", 5, right) in desk.did), desk.did)
    screen.close()


def the_browsers_folder():
    held_in = HERE / "held"
    (held_in / "Default").mkdir(parents=True)
    held = open(held_in / "Default" / "Cookies", "w", encoding="utf-8")  # as a browser that has just ended does, for a moment
    remove_browser_folder(held_in)
    check("a file that is held: left for the next time, and nothing is raised", held_in.exists())
    threading.Timer(0.2, held.close).start()
    remove_browser_folder(held_in, 3)
    check("... and it goes as soon as it is let go", not held_in.exists())
    began = time.monotonic()
    remove_browser_folder(held_in, 3)
    check("with none there is nothing to wait for", time.monotonic() - began < 0.5)
    check("the real one is in the temporary folder, with a name of its own", browser_folder() == Path(tempfile.gettempdir()) / "scDashBoard-screen")


def the_real_screens():
    from helpers.web.desktop import Desktop
    found = Desktop().screens()
    check("... and the touch ones, which are some of them", set(Desktop().touch_screens()) <= set(found))
    check("the real screens are read", found and all(right > left and bottom > top for left, top, right, bottom in found), found)


class PointerInfo(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("id", w.UINT), ("frame", w.UINT), ("flags", w.UINT), ("device", w.HANDLE), ("window", w.HWND), ("at", w.POINT), ("himetric", w.POINT), ("raw", w.POINT),
                ("raw_himetric", w.POINT), ("time", w.DWORD), ("history", w.UINT), ("data", ctypes.c_int), ("keys", w.DWORD), ("counter", ctypes.c_uint64), ("change", ctypes.c_int)]


class TouchInfo(ctypes.Structure):
    _fields_ = [("pointer", PointerInfo), ("flags", w.UINT), ("mask", w.UINT), ("contact", w.RECT), ("raw_contact", w.RECT), ("orientation", w.UINT), ("pressure", w.UINT)]


class TypeInfo(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("touch", TouchInfo)]


PT_TOUCH, NOTHING_DRAWN = 2, 3
DOWN, STAY, UP = 0x10006, 0x20006, 0x40000  # POINTER_FLAG_DOWN, UPDATE (both in range and in contact) and UP


def the_real_window():
    """Our window over another, and what a finger and a mouse leave of its arrow. The finger is made by
    Windows (InjectSyntheticPointerInput) and comes as that of a touch screen does. WM_POINTERDOWN cannot
    be posted: Windows refuses it from any program (error 1002, ERROR_INVALID_MESSAGE). Nor is it the older
    InjectTouchInput: all the programs share its one device, and on 2026-12-29 it took every touch and
    brought none to any window, while this one did."""
    if process_paths("StarCitizen.exe"):
        print("SKIP the real window: no touches are made while the game is open")
        return
    from helpers.web import desktop as d
    desk, sent, box = d.Desktop(), [], {}
    u, mouse_at = desk._user32, w.POINT()
    for name, result, args in (("CreateSyntheticPointerDevice", w.HANDLE, [w.DWORD, w.ULONG, w.DWORD]), ("InjectSyntheticPointerInput", w.BOOL, [w.HANDLE, ctypes.POINTER(TypeInfo), w.UINT]),
                               ("DestroySyntheticPointerDevice", None, [w.HANDLE]),
                               ("GetCursorPos", w.BOOL, [ctypes.POINTER(w.POINT)]), ("SetThreadDpiAwarenessContext", ctypes.c_void_p, [ctypes.c_void_p])):
        function = getattr(u, name)
        function.restype, function.argtypes = result, args
    real_pixels = lambda: u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # noqa: E731  as the app has them, whatever the screen's scale
    real_pixels()
    u.GetCursorPos(ctypes.byref(mouse_at))
    top = 300 if mouse_at.y > 500 else 600  # away from the player's own mouse, which would be one more
    rect, middle = (0, top, 400, top + 100), w.POINT(200, top + 50)
    arrows = []
    real = u.ShowCursor
    u.ShowCursor = lambda on: arrows.append(bool(on)) or real(on)

    def live():
        real_pixels()
        page, game, wiki = (u.CreateWindowExW(d.WS_EX_NOACTIVATE, "Static", title, d.WS_POPUP, *place, None, None, None, None)
                            for title, place in (("page", (0, top, 400, 100)), ("Star Citizen ", (0, 0, 400, 300)), ("Star Citizen Wiki", (50, 50, 40, 40))))
        box["windows"] = page, game, wiki
        desk.cover(page, rect, lambda message, wparam, lparam: s.touch_of(message, wparam, lparam, rect) is not None and not sent.append(message), lambda: True)
    u.GetForegroundWindow = lambda: box.get("front")
    u.SetForegroundWindow = lambda window: box.__setitem__("front", window)
    thread = threading.Thread(target=live, daemon=True)
    thread.start()
    until(lambda: desk._over)
    page, game, wiki = box["windows"]
    for window, wanted in ((game, (0, 0, 400, 300)), (wiki, None), (None, None)):
        box["front"] = window
        check(f"the game's place, with window {[game, wiki, None].index(window)} in front", desk.game_place() == wanted, desk.game_place())
    box["front"] = game
    time.sleep(0.2)
    box["front"] = page
    check("the browser comes to the front: the game is put back", until(lambda: box["front"] == game))
    check("no arrow at first", arrows == [False], arrows)

    def inject(flags):
        return u.InjectSyntheticPointerInput(fingers, ctypes.byref(TypeInfo(PT_TOUCH, TouchInfo(PointerInfo(type=PT_TOUCH, flags=flags, at=middle)))), 1)

    def finger():
        """One touch in the middle of our window; whether it has come whole."""
        sent.clear()
        if not until(lambda: u.WindowFromPoint(middle) == desk._over) or not inject(DOWN):
            return False  # what is over ours is another program's: it is not touched
        end = time.monotonic() + 3
        while s.WM_POINTERDOWN not in sent and time.monotonic() < end:
            time.sleep(0.02)
            inject(STAY)  # Windows takes away a finger that says nothing for a while
        inject(UP)
        return until(lambda: s.WM_POINTERUP in sent) and s.WM_POINTERDOWN in sent

    def mouse():
        sent.clear()
        return bool(u.PostMessageW(desk._over, s.WM_MOUSEMOVE, 0, 0)) and until(lambda: s.WM_MOUSEMOVE in sent)
    fingers = u.CreateSyntheticPointerDevice(PT_TOUCH, 1, NOTHING_DRAWN)
    check("Windows makes touches", fingers, ctypes.get_last_error())
    check("a finger comes to our window", finger(), [hex(one) for one in sent])
    check("... and leaves no arrow, which would stay over the game", arrows == [False], arrows)
    check("a mouse comes, and has it", mouse() and arrows == [False, True], arrows)
    check("a finger again takes it away", finger() and arrows == [False, True, False], arrows)
    u.DestroySyntheticPointerDevice(fingers)
    desk.uncover()
    thread.join(3)
    check("closed: the count is as it was", not thread.is_alive() and arrows.count(True) == arrows.count(False), arrows)


for title, body in (("from start to end", from_start_to_end), ("the touches", the_touches), ("the mouse", the_mouse), ("when it cannot", when_it_cannot),
                    ("with the app", with_the_app), ("the focus goes back", the_focus_goes_back), ("the one that is found", the_one_that_is_found), ("the browser's folder", the_browsers_folder), ("the real screens", the_real_screens), ("the real window", the_real_window)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
