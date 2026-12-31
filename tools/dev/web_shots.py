r"""Pictures of every page of the web panel, to know whether a change in its code has changed what one sees or what it sends.

usage: web_shots.py take <folder> [--web <src/web>] [--only <word> ...] [--at-once 6]
       web_shots.py compare <before> <after>

`take` goes, with the Edge that Windows brings and no window, through each screen (SHAPES), language, page and state of
the game (LOOKS), and presses what somebody would press (JOURNEYS): some forty in all. Of each it keeps a picture, the texts that are read, the buttons and where they are, what was sent to the PC, and what the browser
complained of. `compare` says each thing that is not as before, leaves a picture of where in <after>/differ, and ends
with 1. Two takes of the same code are the same: the clock stands still and nothing moves (web_shots.js), and the states,
the drawings and the answers of the PC are made up (web_panel.py).

The pictures are not kept in git: take them of the code of before, in another worktree or with --web, and of the one of now.
Somebody may be playing on this PC:  .venv\Scripts\python.exe tools\dev\quiet.py .venv\Scripts\python.exe tools\dev\web_shots.py ...
"""

import argparse
import contextlib
import difflib
import io
import itertools
import json
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from browser import Edge, Left, Tab  # noqa: E402
from web_panel import BUILD, LIMBS, STATES, answer, drawing, state  # noqa: E402

FACTS = "facts.json"
STILL = Path(__file__).with_suffix(".js")
NOW = 1798744530  # the time of web_shots.js: 2026-12-31, 20:15:30 in Madrid

# The screens where it is used: (width, height, the token of the page that the app opens on a touch screen).
SHAPES = {"phone": (390, 750, ""), "edge": (2560, 720, "x"), "monitor": (1920, 1080, ""), "ipad": (1180, 746, "")}  # `edge` is gutiforall's Xeneon Edge
LOOKS = [  # (page, state, where it is looked at)
    ("main", "ship", ("phone", "edge")), ("main", "foot", ("phone", "edge")), ("actions", "ship", ("phone",)), ("mission", "mission", ("phone",)),
    ("group", "fleet", ("phone", "edge", "monitor", "ipad")), ("group", "fleet-pvp", ("monitor",)), ("spots", "spots-many", ("phone", "edge", "monitor")),
    ("own", "ship", ("phone", "edge", "monitor", "ipad")), ("own", "foot", ("monitor",)), ("own", "broken", ("monitor",))]
SPANISH = ("phone", "monitor")  # where it is looked at in Spanish too

# The ways through it: (shapes, page, the state at first, the steps[, how the PC answers]). A step is the words of a button, in English,
# and it may say which of those that say the same ("Join|2"); or
#   >state     another state comes             !button    it is held down for a while        :1         a finger in the first field
#   *words     a finger on what says that      =words     they are written                   ~by        the wheel, in the middle
#   @x,y       a finger at that place, in parts of the window: @.5,.5                        @x,y>x,y   and it moves to another
#   +ms        time goes by; +3600 with nothing heard of the PC                              cut        the PC is lost
JOURNEYS = [
    (("phone",), "actions", "ship", ["!Power", "Power", "Gear"]),
    (("phone",), "group", "fleet", ["Fighters", "Organize", "Mirlo", "FPS", "Names", "Casa Pepe", "=Zorros", "Save"]),
    (("edge",), "group", "group", ["Groups", "Join|4", "s", "e", "Join"]),
    (("monitor",), "group", "fleet", ["Technical", "Fighters", "*Tuerca", "Meet there", ":1", "=hello", "Send"]),
    (("phone",), "spots", "spots-many", ["Explore places", "Stanton", "Crusader", "Daymar", "Power"]),
    (("phone",), "spots", "spots-many", ["Search", "=jump", "Jump Town"]),
    (("monitor",), "own", "ship", ["Edit", "@.13,.06", "Take away", "@.13,.06", "Noise", "Done", "As at first"]),
]


# --- a folder of pictures ------------------------------------------------------------------------------

class Album:
    """A folder with a picture of each name and, in facts.json, what was read, pressed and sent with it."""

    def __init__(self, folder):
        self.folder, self._facts, self._lock = Path(folder), {}, threading.Lock()
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)

    def add(self, name, picture, facts):
        file = f"{len(name)}-{re.sub(r'[^a-zA-Z0-9.-]+', '_', name)[:110]}"  # the names of the steps may be any
        with self._lock:
            if name in self._facts:
                raise ValueError(f"two pictures of {name}")
            while any(one["file"] == file for one in self._facts.values() if one["file"][:20] == file[:20]):
                file += "_"
            self._facts[name] = {**facts, "file": file}
        (self.folder / f"{file}.png").write_bytes(picture)

    def save(self):
        (self.folder / FACTS).write_text(json.dumps(dict(sorted(self._facts.items())), ensure_ascii=False, indent=0), encoding="utf-8")

    def __len__(self):
        return len(self._facts)


def _pixels(png):
    """(height, width, 3) of what a PNG shows."""
    import numpy  # it comes with wxPython
    import wx
    image = wx.Image(io.BytesIO(png), wx.BITMAP_TYPE_PNG)
    return numpy.frombuffer(bytes(image.GetData()), numpy.uint8).reshape(image.GetHeight(), image.GetWidth(), 3)


def _where(before, after, to) -> str:
    """What changes from one picture to the other: "" when nothing; `to` gets both, one over the other, with it marked."""
    import numpy
    import wx
    old, new = _pixels(before), _pixels(after)
    (high, wide, _), (high2, wide2, _) = old.shape, new.shape
    if old.shape != new.shape:
        return f"it was {wide}x{high} and is {wide2}x{high2}"
    apart = (old.astype(int) - new).__abs__().max(axis=2)
    apart[apart <= 1] = 0  # a rounding of the browser's, that nobody sees
    count = int((apart > 0).sum())
    if not count:
        return ""
    rows, columns = numpy.nonzero(apart)
    marked = new // 3
    marked[rows, columns] = (255, 32, 96)
    to.parent.mkdir(exist_ok=True)
    along = 0 if wide > high else 1
    gap = numpy.zeros((10, wide, 3) if along == 0 else (high, 10, 3), numpy.uint8)
    sheet = numpy.concatenate([old, gap, new, gap, marked], axis=along)
    wx.Image(sheet.shape[1], sheet.shape[0], sheet.tobytes()).SaveFile(str(to), wx.BITMAP_TYPE_PNG)
    return f"{count} pixel{'s' * (count > 1)}, from {columns.min()},{rows.min()} to {columns.max()},{rows.max()}, by {int(apart.max())} at most"


def _lines(value) -> list:
    return value.split("\n") if isinstance(value, str) else [json.dumps(one, ensure_ascii=False) for one in value] if isinstance(value, list) else [json.dumps(value)]


def compare(before, after) -> list:
    """Each thing that is not as before, a line each; and in <after>/differ, a picture of where."""
    before, after, said = Path(before), Path(after), []
    old, new = (json.loads((folder / FACTS).read_text(encoding="utf-8")) for folder in (before, after))
    differ = after / "differ"
    shutil.rmtree(differ, ignore_errors=True)
    for name in sorted({*old, *new}):
        if name not in new or name not in old:
            said.append(f"{name}: it is {'missing' if name in old else 'new'}")
            continue
        was, now = old[name], new[name]
        one, two = ((folder / f"{facts['file']}.png").read_bytes() for folder, facts in ((before, was), (after, now)))
        if one != two and (where := _where(one, two, differ / f"{now['file']}.png")):
            said.append(f"{name}: {where}")
        for part in sorted({*was, *now} - {"file"}):
            if was.get(part) != now.get(part):
                words = [line for line in difflib.unified_diff(_lines(was.get(part, "")), _lines(now.get(part, "")), lineterm="", n=0) if not line.startswith(("---", "+++", "@@"))]
                said.append(f"{name}: {part}: " + "  ".join(words[:12]) + (f"  and {len(words) - 12} more" if len(words) > 12 else ""))
    return said


# --- taking them ---------------------------------------------------------------------------------------

TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".png": "image/png", ".html": "text/html; charset=utf-8"}


class _Serves(BaseHTTPRequestHandler):
    """The page and its files, from the folder that was asked for, and what the PC would answer. What comes first in the
    address is how it answers: /refuses/ is the page of a PC that will not do what it is asked."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *_what):
        pass

    def _reply(self, status, body=b"", kind="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if kind != "application/json" and status == 200 else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        _, _, path = self.path.partition("?")[0].lstrip("/").partition("/")
        if self.path.partition("?")[0] in ("/", "/screen/x"):
            time.sleep(.2 if self.path.endswith("?late") else 0)
            self._reply(200, b"<!DOCTYPE html><title>the door</title>the door", TYPES[".html"])
            return
        if path.startswith("art/"):
            self._reply(200, *drawing(*path[4:].split("/", 1)))
            return
        file = self.server.web / (path.removeprefix("files/") or "panel.html")
        if file.suffix in TYPES and file.is_file():
            self._reply(200, file.read_bytes(), TYPES[file.suffix])
        else:
            self._reply(404)

    def do_POST(self):
        what = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        mood, _, where = self.path.lstrip("/").partition("/")
        status, said = answer(where, what, mood)
        if status is None:
            self.close_connection = True
            self.connection.close()  # nobody answers
            return
        self._reply(status, *((json.dumps(said).encode(), "application/json") if status == 200 else ()))  # as the app: when it refuses, it says no more


class _Server(ThreadingHTTPServer):
    daemon_threads, request_queue_size, web = True, 128, None

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)


TABS = 4  # of each browser: it draws them all in one thread, so more of them only wait for one another
ICONS = ("power", "engines", "shields", "weapons", "gear", "lights", "vtol", "quantum", "atc", "docking", "decoupled", "gsafe", "limiter", "doors", "locks", "ping", "helmet", "flashlight", "inventory")


def _drawings() -> list:
    """The addresses of all the drawings that the states may ask for."""
    ships = {one["art"]["ship"] for one in STATES.values() if one["art"]} | {pilot["art"] for one in STATES.values() for pilot in one["group"]["pilots"]}
    planets = {one["map"]["body"] for one in STATES.values() if one["map"]}
    return [f"art/{kind}/{name}?{BUILD}" for kind, names in (("icon", [*ICONS, *(f"body/{limb}" for limb in LIMBS)]), ("ship", ships), ("planet", planets)) for name in sorted(names) if name]


class _Desk:
    """What each of the threads that take them has: a browser that a few of them share, and in it a tab of its own for each
    language, which is always the same one: each new one would ask for all the files again, and with some thousands of
    them Windows has no doors left for anybody's connections."""

    def __init__(self, address, at_once):
        self.address = address
        with ThreadPoolExecutor(8) as several:
            self._edges = list(several.map(lambda _: Edge(), range(-(-at_once // TABS))))
        self._mine, self._turn, self._tabs = threading.local(), itertools.count(), []

    def tab(self, language) -> Tab:
        mine = self._mine.__dict__
        if "edge" not in mine:
            mine["edge"] = self._edges[next(self._turn) % len(self._edges)]
        if language not in mine:
            tab = mine[language] = mine["edge"].tab(100, 100, language)
            tab.before(STILL.read_text(encoding="utf-8"))
            self._tabs.append(tab)
        return mine[language]

    def close(self):
        for one in (*self._tabs, *self._edges):
            one.close()


class Panel:
    """The panel in a tab, on one of the screens, with the clock stopped."""

    def __init__(self, desk, shape, language, page, mood="well"):
        self.width, self.height, self.screen = SHAPES[shape]
        self.touch, self.page, self.last = bool(self.screen), page, None
        self._tab, self._address = desk.tab(language), f"{desk.address}/{mood}/" + (f"?screen={self.screen}" if self.screen else "")
        self._tab.resize(self.width, self.height)

    def open(self, name):
        """The page anew, with that state."""
        self._tab.open(self._address)
        self._tab.run(f"still.ready({json.dumps(_drawings())})")
        self.give(name)
        if self.page != "main":
            self._tab.run(f"document.querySelector('#menu [data-page=\"{self.page}\"]').click()")
        self.settle()

    def give(self, name):
        self.last = name
        self._tab.run(f"still.state({json.dumps(state(name, NOW))})")
        self.settle()

    def settle(self):
        """Until it rests; and if it goes to another page meanwhile, until that one does."""
        rest = "window.still && still.settle()"
        try:
            self._tab.run(rest)
        except Left:
            self._tab.run(rest)

    def gone(self) -> bool:
        """Whether it went for the door."""
        return self._tab.run("!document.getElementById('stage')")

    def sent(self) -> list:
        return [] if self.gone() else self._tab.run("still.facts().sent")

    def taken(self, noted=False) -> tuple:
        """(the picture, the facts) of now; with `noted`, for how long the page says what it says, too."""
        if self.gone():
            return self._tab.picture(), {"texts": self._tab.run("document.title"), "wrong": []}
        facts = self._tab.run("still.facts()")
        picture = self._tab.picture()
        wrong, self._tab._line.heard[:] = self._tab.faults, []
        return picture, {**facts, "wrong": [re.sub(r"http://127\.0\.0\.1:\d+", "", one) for one in wrong], **({"note": self._tab.run("still.noted()")} if noted else {})}

    def _finger(self, kind, x, y):
        if self.touch:
            self._tab.run(f"still.touch({json.dumps({'t': kind, 'id': 1, 'x': x / self.width, 'y': y / self.height})})")
        else:
            getattr(self._tab, kind)(x, y)

    def press(self, x, y, held=False, to=None):
        self._finger("down", x, y)
        if held:
            self._tab.run("still.pass(700)")
        for part in range(1, 5) if to else ():
            self._finger("move", x + (to[0] - x) * part / 4, y + (to[1] - y) * part / 4)
        self._finger("up", *(to or (x, y)))
        self.settle()

    def buttons(self) -> list:
        return self._tab.run("still.buttons()")

    def _found(self, words, any=False):
        """Where a finger touches what says that, in English or as the page says it in Spanish."""
        words, _, which = words.partition("|")
        said = {words, self._tab.run(f"window.translated ? translated({json.dumps(words)}) : {json.dumps(words)}")}
        return self._at(self._tab.run(f"still.find({json.dumps(sorted(said))}, {int(which or 1)}, {json.dumps(any)})"), words)

    @staticmethod
    def _at(found, words):
        if "x" not in found:
            raise LookupError(f"nothing says {words!r}: {found}")
        return found["x"], found["y"]

    def run(self, script):
        """What `script`, an expression, gives in the page."""
        return self._tab.run(script)

    def step(self, step):
        at = [[float(part) for part in one.split(",")] for one in step[1:].split(">")] if step.startswith("@") else []
        if step == "cut":
            self._tab.run("still.cut()")
        elif step.startswith(">"):
            self.give(step[1:])
        elif step.startswith(":"):
            self.press(*self._at(self._tab.run(f"still.field({step[1:]})"), step))
        elif step.startswith("*"):
            self.press(*self._found(step[1:], any=True))
        elif step.startswith("=") and len(step) > 1:
            self._tab.write(step[1:])
        elif step.startswith("+") and step[1:].isdigit():
            self._tab.run(f"still.pass({step[1:]}, {json.dumps(step != '+3600')})")  # 3.6 s with no beat, and the PC is lost
        elif step.startswith("~"):
            if self.touch:
                self._tab.run(f"still.touch({json.dumps({'t': 'wheel', 'by': int(step[1:]), 'x': .5, 'y': .5})})")
            else:
                self._tab.run(f"still.wheel({step[1:]})")
        elif at:
            self.press(at[0][0] * self.width, at[0][1] * self.height, to=(at[1][0] * self.width, at[1][1] * self.height) if len(at) > 1 else None)
        else:
            held = step.startswith("!")
            self.press(*self._found(step[held:]), held)
            return  # it has rested already
        self.settle()


def _look(desk, album, language, page, name, shape):
    panel = Panel(desk, shape, language, page)
    panel.open(name)
    album.add(f"{shape} {language} {page} {name}", *panel.taken())


def _journey(desk, album, language, number, shape):
    _shapes, page, first, steps, *mood = JOURNEYS[number]
    panel = Panel(desk, shape, language, page, *mood)
    done = f"{shape} {language} {page}{' ' + mood[0] if mood else ''} {first} way {number}"
    panel.open(first)
    sent = []
    for at, step in enumerate(steps):
        if panel.gone():
            break  # to the door: there is nothing else to press
        try:
            panel.step(step)
        except LookupError as exc:
            raise LookupError(f"step {at} ({step}): {exc}") from None
        if at < len(steps) - 1:
            sent += panel.sent()
    picture, facts = panel.taken(noted=True)
    album.add(done, picture, {**facts, "sent": sent + facts.get("sent", [])})


def jobs() -> list:
    """All that there is to take, [(what it is called, the function, its arguments)], the longest first."""
    out = [(f"{shape} {language} {page} {name}", _look, (language, page, name, shape)) for page, name, shapes in LOOKS for shape in shapes for language in (("en", "es") if shape in SPANISH else ("en",))]
    return out + [(f"{shape} en {page} {first} way {number}", _journey, ("en", number, shape)) for number, (shapes, page, first, *_) in enumerate(JOURNEYS) for shape in shapes]


@contextlib.contextmanager
def panels(web=ROOT / "src" / "web", at_once=1):
    """The panel served and a browser to open it in: `Panel(it, shape, language, page, mood)` is one, for the checks too."""
    server = _Server(("127.0.0.1", 0), _Serves)
    server.web = Path(web)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        desk = _Desk(f"http://127.0.0.1:{server.server_address[1]}", at_once)
        try:
            yield desk
        finally:
            desk.close()
    finally:
        server.shutdown()
        server.server_close()


def take(folder, web=ROOT / "src" / "web", only=(), at_once=6) -> int:
    """Takes them all, or those whose name has every word of `only`; how many there are."""
    album, failed = Album(folder), []
    chosen = [one for one in jobs() if all(word in one[0].split() for word in only)]

    def do(job):
        name, act, what = job
        try:
            act(desk, album, *what)
        except Exception as exc:  # the others go on
            failed.append(name)
            print(f"NOT TAKEN {name}: {type(exc).__name__}: {exc}", flush=True)

    with panels(web, min(at_once, len(chosen))) as desk, ThreadPoolExecutor(at_once) as several:
        list(several.map(do, chosen))
    album.save()
    if failed:
        raise SystemExit(f"{len(failed)} of {len(chosen)} could not be taken")
    return len(album)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    doing = parser.add_subparsers(dest="do", required=True)
    one = doing.add_parser("take")
    one.add_argument("folder", type=Path)
    one.add_argument("--web", type=Path, default=ROOT / "src" / "web")
    one.add_argument("--only", nargs="*", default=[])
    one.add_argument("--at-once", type=int, default=6)
    two = doing.add_parser("compare")
    two.add_argument("before", type=Path)
    two.add_argument("after", type=Path)
    asked = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="backslashreplace")
    if asked.do == "take":
        started = time.monotonic()
        print(f"{take(asked.folder, asked.web, asked.only, asked.at_once)} pictures in {time.monotonic() - started:.0f} s")
        return 0
    said = compare(asked.before, asked.after)
    print("\n".join(said) if said else "all as before")
    return 1 if said else 0


if __name__ == "__main__":
    sys.exit(main())
