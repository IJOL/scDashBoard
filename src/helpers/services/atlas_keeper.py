"""Keeps the atlas of the game in use (helpers.atlas): makes it when there is none, and anew
when the game's launcher has changed Data.p4k.

The builder is the app's own program in another process, at the lowest priority: it takes some
seconds and half a gigabyte. One thread looks every few seconds which install is in use and
whether its atlas is the one of its files; the rest of the app reads `atlas` and `install`,
which change together and are never half made. While a new one is made, or when a patch cannot
be read, the old one serves.

What happens goes out on ATLAS_CHANNEL:

    {"state": "making" | "ready" | "failed" | "none", "build": ..., "reason": ...}

A game that cannot be read is tried twice, and no more until it changes: a patch has made it
another. What may pass (a file in use, no time) is tried until it does, each time later.

`none` is that no install is known, or that it does not hold the game's files.
"""

import ctypes
import logging
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from ..atlas import drawings
from ..atlas.atlas import Atlas
from ..atlas.build import DONE, UNREADABLE, stamp
from ..atlas.picture import read_picture
from ..atlas.spots import Finder
from ..core.channels import ATLAS_CHANNEL
from ..core.game_env import GameEnvironment
from ..core.paths import is_frozen

log = logging.getLogger(__name__)

EVERY_S = 5.0          # between two looks
EVERY_MAKING_S = 0.5   # ... while the builder runs
SETTLED_S = 60.0       # a Data.p4k that was written later than this may not be whole yet
LONGEST_S = 1800.0     # what the builder is given: five seconds of work, but the game comes first
AGAIN_S = 60.0         # after a game that could not be read, before the only other try
TRIES = 2
LATER_S = 300.0        # after what may pass; then twice as long each time,
LATEST_S = 3600.0      # ... up to this
STOP_WAIT_S = 3.0
DRAWINGS_KEPT = 64     # of the web panel's: its icons, and the ships of an afternoon

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
EXTENDED_LIMITS, KILL_ON_CLOSE = 9, 0x2000


class _Limits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; only the flags are set."""

    _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sets", ctypes.c_size_t * 2), ("active", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD), ("io", ctypes.c_uint64 * 6),
                ("memory", ctypes.c_size_t * 4)]


def launch(command, popen, flags=subprocess.IDLE_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW):
    """(the process, its job). Windows ends whatever is in the job when the app is gone, also
    when it was killed: an update must find the exe free. The caller closes the job."""
    process = popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=flags)
    handle = getattr(process, "_handle", None)
    if handle is None:
        return process, None  # a false one, in the tests
    job, limits = _kernel32.CreateJobObjectW(None, None), _Limits(flags=KILL_ON_CLOSE)
    if job:
        _kernel32.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        if not _kernel32.AssignProcessToJobObject(job, int(handle)):
            log.warning("a program that the app has started is on its own: it ends by itself")
    return process, job


def _program() -> list:
    """The app's own program, as it was started."""
    return [sys.executable] if is_frozen() else [sys.executable, str(Path(__file__).resolve().parents[2] / "gui.py")]


class AtlasKeeper:
    """`folder` is where the atlases are kept, one file for each install; `popen` and `clock`
    are the tests' way in."""

    def __init__(self, bus, config, folder, popen=subprocess.Popen, clock=time.monotonic):
        self.atlas = None    # the one of the install in use; None while there is none
        self.install = None  # its folder
        self.finder = None   # who finds places in it (helpers.atlas.spots)
        self._bus = bus
        self._environment = GameEnvironment(config)
        self._folder = Path(folder)
        self._popen = popen
        self._clock = clock
        self._every = EVERY_S
        self._real = None      # the install in use, whatever name leads to it
        self._on_disk = False  # whether its file has been looked at
        self._drawings, self._drawn_from = {}, None  # the ones asked for, and the atlas they are of
        self._drawing_lock = threading.Lock()
        self._process = self._job = None
        self._made_of = None   # the stamp that the builder is at
        self._began = 0.0
        self._failures = {}    # what it was made of: (times it could not be read, other times, when, the wait or None)
        self._said = None
        self._logged = set()
        self._ending = threading.Event()
        self._thread = None

    def picture(self, body_id, width=None):
        """(width, height, pixels) of a body's flat map (helpers.atlas.picture), as wide as is
        asked when that is less than it has, or None. It takes some 50 ms: never from the
        window's thread."""
        atlas, install = self.atlas, self.install
        return read_picture(install, atlas, body_id, width) if atlas is not None and install is not None else None

    def drawing(self, kind, name):
        """(what it is, its type) of a drawing for the web panel: "ship" and a name of
        `atlas.ships`, "icon" and one of `atlas.drawings`, or "planet" and one of `atlas.bodies`;
        None when there is none. Each is read once, in some tenths of a second: never from the
        window's thread. A planet is 2 MB, and is not kept: the browser keeps it."""
        atlas, install = self.atlas, self.install
        if kind == "planet":
            data = drawings.planet(install, atlas, name) if atlas is not None and install is not None else None
            return (data, "image/png") if data is not None else None
        make, form = {"ship": (drawings.silhouette, "image/png"), "icon": (drawings.drawing, "image/svg+xml")}.get(kind, (None, ""))
        if make is None or atlas is None or install is None:
            return None
        with self._drawing_lock:  # two pages that ask at once do not read it twice
            if self._drawn_from is not atlas:
                self._drawings, self._drawn_from = {}, atlas
            if (kind, name) not in self._drawings:
                while len(self._drawings) >= DRAWINGS_KEPT:
                    del self._drawings[next(iter(self._drawings))]
                self._drawings[kind, name] = make(install, atlas, name)
            data = self._drawings[kind, name]
        return (data, form) if data is not None else None

    # -- the thread ------------------------------------------------------------------

    def start(self):
        if self._thread is None:
            self._ending.clear()
            self._thread = threading.Thread(target=self._run, name="atlas-keeper", daemon=True)
            self._thread.start()

    def stop(self):
        """End the thread, and the builder with it."""
        self._ending.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(STOP_WAIT_S)
        self._end_builder()

    def _run(self):
        while not self._ending.is_set():
            try:
                self.look()
            except Exception as exc:  # one bad look must not end the thread, nor fill the log
                error = f"{type(exc).__name__}: {exc}"
                if error not in self._logged:
                    self._logged.add(error)
                    log.exception("the keeper of the atlas failed (said once)")
            self._ending.wait(EVERY_MAKING_S if self._process is not None and self._every > EVERY_MAKING_S else self._every)

    # -- one look --------------------------------------------------------------------

    def look(self):
        active = self._environment.active()
        folder = active[1] if active else None
        real = folder.resolve() if folder else None
        if real != self._real:
            self._end_builder()
            self._real, self.atlas, self.install, self._said, self._on_disk = real, None, None, None, False
            self.finder = None
        now = stamp(folder) if folder else None
        if now is None:
            self._end_builder()
            self.atlas = self.install = self.finder = None
            self._say("none")
            return
        if self._process is not None:
            self._mind_builder(folder)
        elif not self._on_disk:
            self._on_disk = True
            self._take(folder)
        if self.atlas is not None and self.install != folder:
            self.install = folder  # the same one, by another name
        if self._process is None and not (self.atlas is not None and self.atlas.fits(now)) and self._due(now):
            self._begin(folder, now)

    def _file(self) -> Path:
        return self._folder / f"{self._real.name}.json"

    def _take(self, folder) -> bool:
        """The atlas on disk, if there is a whole one: an old one serves until there is another."""
        found = Atlas.load(self._file())
        if found is None:
            return False
        self.finder = Finder(found)  # some milliseconds, here and not where it is asked
        self.atlas, self.install = found, folder
        if found.fits(stamp(folder)):
            self._say("ready", build=found.build)
        return True

    def _due(self, now) -> bool:
        """Whether it is time to make it: the file has settled, and it has not failed too much."""
        written = time.time() - now["modified"] / 1e9
        if 0 <= written < SETTLED_S:
            return False
        *_, when, wait = self._failures.get(self._key(now), (0, 0, self._clock(), -1.0))
        return wait is not None and self._clock() - when > wait

    def _key(self, now):
        return self._real, now["size"], now["modified"], now["language"]

    def _begin(self, folder, now):
        self._made_of, self._began = now, self._clock()
        self._say("making", build=now["build"])
        try:
            self._process, self._job = launch([*_program(), "--atlas", str(folder), str(self._file())], self._popen)
        except OSError as exc:
            self._fail(exc.strerror or type(exc).__name__, may_pass=True)

    def _mind_builder(self, folder):
        code = self._process.poll()
        if code is None:
            if self._clock() - self._began > LONGEST_S:
                self._end_builder()
                self._fail("it took too long", may_pass=True)
            return
        said = self._what_it_says()
        self._let_go()
        if code != DONE:
            self._fail(said[-1] if said else f"exit {code}", may_pass=code != UNREADABLE)
        elif not self._take(folder):
            self._fail("it left no atlas")
        else:
            for line in said:
                log.warning("the atlas of the game: %s", line)
            log.info("the atlas of %s was made in %.1f s: %d planets and moons, %d places", self.atlas.build or "the game",
                     self._clock() - self._began, len(self.atlas.bodies), len(self.atlas.places))

    def _what_it_says(self) -> list:
        """The lines that the builder has left beside the atlas, and they go."""
        file = self._file().with_suffix(".txt")
        try:
            lines = file.read_text(encoding="utf-8").splitlines()
            file.unlink()
        except (OSError, ValueError):
            return []
        return lines

    def _fail(self, reason, may_pass=False):
        key = self._key(self._made_of)
        unreadable, others = self._failures.get(key, (0, 0))[:2]
        if may_pass:
            others += 1
            wait = min(LATER_S * 2 ** (others - 1), LATEST_S)
        else:
            unreadable += 1
            wait = AGAIN_S if unreadable < TRIES else None
        self._failures[key] = unreadable, others, self._clock(), wait
        if (key, reason) not in self._logged:
            self._logged.add((key, reason))
            log.warning("the atlas of the game could not be made: %s", reason)
        self._say("failed", build=self._made_of["build"], reason=reason)

    def _end_builder(self):
        if self._process is not None:
            self._process.kill()
            try:
                self._process.wait(STOP_WAIT_S)
            except subprocess.TimeoutExpired:
                pass  # its job ends it
        self._let_go()

    def _let_go(self):
        job, self._job, self._process = self._job, None, None
        if job:
            _kernel32.CloseHandle(job)

    def _say(self, state, build="", reason=""):
        said = state, build, reason
        if said != self._said:
            self._said = said
            self._bus.publish(ATLAS_CHANNEL, {"state": state, "build": build, "reason": reason})
