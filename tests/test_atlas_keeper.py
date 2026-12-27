r"""Tests for the keeper of the atlas (helpers.services.atlas_keeper): when it is made, what
the app has meanwhile, and that nothing of it outlives the app.

Run from the project root:  .venv\Scripts\python.exe tests\test_atlas_keeper.py

The builder is a false process that leaves a file, but for the last section, which runs the
real one on the tiny game of tests/game_files.py. The player's game is never opened.
"""

import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import game_files as game  # noqa: E402

from helpers.core import config_utils  # noqa: E402

_TEMPORARY = tempfile.TemporaryDirectory(prefix="scdash-keeper-")
FOLDER = Path(_TEMPORARY.name)
config_utils.CONFIG_PATH = FOLDER / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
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


try:
    from helpers.atlas.build import gather, stamp
    from helpers.core.channels import ATLAS_CHANNEL
    from helpers.services import atlas_keeper
    from helpers.services.atlas_keeper import AtlasKeeper
except ImportError as error:
    check("helpers.services.atlas_keeper imports", False, f"{type(error).__name__}: {error}")
    finish()


class Settings:
    def __init__(self, choice="auto", **installs):
        self.values = {"game.installs": {name: str(path) for name, path in installs.items()}, "game.environment": choice}

    def get(self, key, default=None):
        return self.values.get(key, default)


class Bus:
    def __init__(self):
        self.said = []

    def publish(self, channel, content):
        self.said.append((channel, dict(content)))

    @property
    def states(self):
        return [content["state"] for channel, content in self.said if channel == ATLAS_CHANNEL]


class Process:
    """What the builder looks like from outside: it runs until the test ends it."""

    def __init__(self, command, **more):
        self.command, self.more = command, more
        self.returncode, self.killed, self.waited = None, 0, 0

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed += 1
        self.returncode = 1

    def wait(self, timeout=None):
        self.waited += 1
        return self.returncode

    def end(self, code=0, said="", data=None):
        """It leaves the atlas of its install (or `data`) in its file and what it has to say
        beside it, and ends."""
        out = Path(self.command[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        if said:
            out.with_suffix(".txt").write_text(said, encoding="utf-8")
        if code == 0:
            out.write_text(json.dumps(data if data is not None else gather(self.command[-2])), encoding="utf-8")
        self.returncode = code


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


_count = 0


def keeper(choice="auto", folder=None, **installs):
    """(the keeper, its processes, its bus, its clock, its settings); looked at by hand, without its thread."""
    global _count
    _count += 1
    made, bus, clock, settings = [], Bus(), Clock(), Settings(choice, **installs)

    def popen(command, **more):
        made.append(Process(command, **more))
        return made[-1]
    return AtlasKeeper(bus, settings, folder or FOLDER / f"kept-{_count}", popen=popen, clock=clock), made, bus, clock, settings


class Heard(logging.Handler):
    """What the keeper and the atlas say in the log, while it is open."""

    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __enter__(self):
        logging.getLogger("helpers").addHandler(self)
        logging.getLogger("helpers").setLevel(logging.INFO)
        return self

    def __exit__(self, *_error):
        logging.getLogger("helpers").removeHandler(self)


def aged(install, seconds=3600):
    """Data.p4k as if it had been written that long ago."""
    when = time.time() - seconds
    os.utime(Path(install) / "Data.p4k", (when, when))
    return Path(install)


def an_install(name):
    folder = aged(game.install(FOLDER / name))
    (folder / "Game.log").write_text("", encoding="utf-8")
    return folder


# 1. When it is made ----------------------------------------------------------------------------------

def making_checks():
    live = an_install("a/LIVE")
    one, made, bus, _clock, _settings = keeper(LIVE=live)
    check("at first there is no atlas", one.atlas is None and one.install is None)
    one.look()
    check("with none on disk the builder starts", len(made) == 1 and one.atlas is None and bus.states == ["making"], (len(made), bus.states))
    command = [str(part) for part in made[0].command]
    check("... as the app's own program, with the install and the file", command[0] == sys.executable and command[-3] == "--atlas" and
          Path(command[-2]) == live and Path(command[-1]).name == "LIVE.json", command)
    check("... from source it is gui.py", Path(command[1]) == ROOT / "src" / "gui.py", command)
    flags = made[0].more.get("creationflags", 0)
    check("... at the lowest priority and without a window", flags & subprocess.IDLE_PRIORITY_CLASS and flags & subprocess.CREATE_NO_WINDOW, hex(flags))
    one.look()
    check("while it runs, no other", len(made) == 1)
    made[0].end()
    one.look()
    check("made: the app has it, and which install it is of", one.atlas is not None and one.install == live and len(one.atlas.places) > 3)
    check("... with a finder of its places, which there was not before", one.finder.atlas is one.atlas and one.finder.of_id("Nyx1").name == "Nyx I" and keeper(LIVE=live)[0].finder is None)
    check("... and everybody hears", bus.states == ["making", "ready"] and bus.said[-1][1]["build"] == "9.9.9.123", bus.said)
    for _ in range(3):
        one.look()
    check("nothing more while the game is the same", len(made) == 1 and bus.states == ["making", "ready"], bus.states)

    again, remade, heard, _clock, _settings = keeper(LIVE=live, folder=one._folder)
    again.look()
    check("the next time it is on disk already", again.atlas is not None and remade == [] and heard.states == ["ready"], heard.states)
    (live / "USER.cfg").write_text("g_language = spanish_(spain)\n", encoding="utf-8")
    other, begun, heard, _clock, _settings = keeper(LIVE=live, folder=one._folder)
    other.look()
    check("one of another language is made anew, and serves meanwhile, from the first look", len(begun) == 1 and other.atlas is not None and other.install == live and
          heard.states == ["making"], (len(begun), heard.states))
    begun[0].end(said="Daymar could not be read: why\n")
    with Heard() as log:
        other.look()
    check("... and what the builder says of a good one goes to the log", heard.states[-1] == "ready" and any("Daymar could not be read" in line for line in log.lines), log.lines)
    check("... and is not left on the disk", [p.name for p in one._folder.iterdir()] == ["LIVE.json"], [p.name for p in one._folder.iterdir()])
    check("... in that language", "Cueva vieja" in {p.name for p in other.atlas.places})
    (live / "USER.cfg").unlink()
    one._file().write_text(json.dumps(gather(live)), encoding="utf-8")

    check("it gives a planet's map, and none of one that is not there, whoever asks", one.picture("Nyx1")[:2] == (16, 8) and one.picture("Nyx1", 8)[:2] == (8, 4) and one.picture("Mars") is None and
          keeper(LIVE=live)[0].picture("Nyx1") is None)
    old = one.atlas
    with open(live / "Data.p4k", "ab") as handle:
        handle.write(b" patch")
    one.look()
    check("a file that was written just now is left alone: the launcher may be at it", len(made) == 1 and one.atlas is old, len(made))
    aged(live, 61)
    one.look()
    check("a minute later it is made anew, and the old one serves meanwhile", len(made) == 2 and one.atlas is old and bus.states[-1] == "making", (len(made), bus.states))
    made[1].end(data=dict(gather_quietly(live), archive=stamp(live)))
    one.look()
    check("... until the new one is there", one.atlas is not old and one.atlas.fits(stamp(live)) and bus.states[-1] == "ready")
    aged(live, 7200)
    one.look()
    check("another date alone is another game", len(made) == 3)

    ahead = an_install("ahead/LIVE")
    aged(ahead, -86400)
    early, begun, _bus, _clock, _settings = keeper(LIVE=ahead)
    early.look()
    check("a file from the future does not wait for it", len(begun) == 1)


def gather_quietly(install):
    """The atlas of that install though something was added at the end of its file."""
    whole = (Path(install) / "Data.p4k").read_bytes()
    clean = game.install(FOLDER / "clean", files=None)
    assert whole.startswith((clean / "Data.p4k").read_bytes()[:1000])
    return gather(clean)


def failing_checks():
    live = an_install("b/LIVE")
    one, made, bus, clock, _settings = keeper(LIVE=live)
    one.look()
    made[0].end(code=1, said="the tables are of another version, \u00f1\n")
    one.look()
    check("when it fails they hear why", bus.states == ["making", "failed"] and bus.said[-1][1]["reason"] == "the tables are of another version, \u00f1", bus.said)
    clock.now += 59
    one.look()
    check("... and it is not tried again at once", len(made) == 1)
    clock.now += 2
    one.look()
    check("... but it is, once, a minute later", len(made) == 2)
    made[1].end(code=1, said="the tables are of another version, \u00f1\n")
    one.look()
    for _ in range(5):
        clock.now += 600
        one.look()
    check("... and then no more, until the game changes", len(made) == 2 and bus.states.count("failed") == 2, (len(made), bus.states))
    (live / "USER.cfg").write_text("g_language = spanish_(spain)\n", encoding="utf-8")
    one.look()
    check("another language, a new try", len(made) == 3)
    made[2].end(code=1, said="odd\n")
    one.look()
    aged(live, 9000)
    one.look()
    check("a new game, a new try", len(made) == 4)
    made[3].end(data={"version": 99})
    one.look()
    check("one that leaves something that is no atlas has failed too", bus.states[-1] == "failed" and one.atlas is None, bus.said[-1])

    slow, running, heard, clock, _settings = keeper(LIVE=live)
    slow.look()
    clock.now += 1799
    slow.look()
    check("it has half an hour: with the game at full speed it gets one second in a hundred and fifty", running[0].killed == 0)
    clock.now += 2
    slow.look()
    check("... and then it is ended", running[0].killed == 1 and heard.states[-1] == "failed", heard.said[-1:])
    for _ in range(3):
        clock.now += 3601
        slow.look()
        clock.now += 1801
        slow.look()
    check("... and tried again as often as it takes", len(running) == 4, len(running))

    # what may pass is tried until it does, each time a little later
    busy, tries, heard, clock, _settings = keeper(LIVE=live)
    at = []
    with Heard() as log:
        for _ in range(12 * 60):  # half a day
            before = len(tries)
            busy.look()
            if len(tries) > before:
                at.append(round((clock.now - 1000) / 60))
                tries[-1].end(code=3, said="in use\n")
                busy.look()
            clock.now += 60
    check("a game's file that is in use is tried again: after five minutes, ten, twenty... and each hour", at[:5] in ([0, 6, 17, 38, 79], [0, 5, 15, 35, 75]) and
          all(b - a in (60, 61) for a, b in zip(at[4:], at[5:])) and len(at) > 10, at)
    check("... which the log says once", len([line for line in log.lines if "in use" in line]) == 1, log.lines[:5])
    tries[-1].returncode = None
    clock.now += 4000
    busy.look()
    tries[-1].end()
    busy.look()
    check("... until it can be read", busy.atlas is not None and heard.states[-1] == "ready", heard.states[-2:])

    # a file on the disk that is no atlas
    useless, twice, _bus, clock, _settings = keeper(LIVE=live)
    useless._folder.mkdir(parents=True)
    (useless._folder / "LIVE.json").write_text(json.dumps({"version": 99}), encoding="utf-8")
    with Heard() as log:
        for _ in range(720):
            useless.look()
            if twice and twice[-1].returncode is None:
                twice[-1].end(code=1, said="odd\n")
            clock.now += 5
    check("an hour with a file that is no use and a game that cannot be read is a few lines of the log", len(twice) == 2 and len(log.lines) <= 4, (len(twice), len(log.lines), log.lines[:5]))

    def refuses(command, **more):
        raise OSError("no such program")
    broken = AtlasKeeper(Bus(), Settings(LIVE=live), FOLDER / "refused", popen=refuses, clock=Clock())
    broken.look()
    check("a program that cannot be started is one more failure", broken._bus.states == ["making", "failed"], broken._bus.said)

    kept, first, _bus, clock, _settings = keeper(LIVE=live)
    kept.look()
    first[0].end()
    kept.look()
    served = kept.atlas
    aged(live, 10000)
    kept.look()
    first[1].end(code=1, said="x")
    kept.look()
    check("after a patch that cannot be read the old atlas still serves", kept.atlas is served and served is not None)


def install_checks():
    live, ptu = an_install("c/LIVE"), an_install("c/PTU")
    one, made, bus, _clock, settings = keeper("LIVE", LIVE=live, PTU=ptu)
    one.look()
    made[0].end()
    one.look()
    check("the install in use is the one of the settings", one.install == live)
    settings.values["game.environment"] = "PTU"
    one.look()
    check("another in use: its own atlas is made, and the other's does not pass for it", one.atlas is None and one.install is None and len(made) == 2 and
          Path(made[1].command[-1]).name == "PTU.json", (one.install, len(made)))
    made[1].end()
    one.look()
    settings.values["game.environment"] = "LIVE"
    one.look()
    check("back to the first, whose atlas is there", one.install == live and one.atlas is not None and len(made) == 2)
    settings.values["game.environment"] = "PTU"
    one.look()
    settings.values["game.installs"] = {}
    one.look()
    check("with no install there is none", one.atlas is None and one.finder is None and one.install is None and bus.states[-1] == "none", bus.states)
    one.look()
    check("... and it is said once", bus.states.count("none") == 1, bus.states)

    lost, _made, heard, _clock, _settings = keeper(LIVE=live, folder=one._folder)
    lost.look()
    had = lost.finder is not None and lost.atlas is not None
    (live / "Data.p4k").rename(live / "elsewhere.p4k")
    lost.look()
    check("a game whose file is taken away leaves nothing of it", had and lost.atlas is None and lost.finder is None and lost.install is None and heard.states[-1] == "none", heard.states)
    (live / "elsewhere.p4k").rename(live / "Data.p4k")

    changing, runs, _bus, _clock, values = keeper("LIVE", LIVE=an_install("d/LIVE"), PTU=an_install("d/PTU"))
    changing.look()
    values.values["game.environment"] = "PTU"
    changing.look()
    check("the builder of an install that is no longer in use is ended", runs[0].killed == 1 and len(runs) == 2, (runs[0].killed, len(runs)))

    empty = FOLDER / "e" / "LIVE"
    empty.mkdir(parents=True)
    nothing, none, heard, _clock, _settings = keeper(LIVE=empty)
    nothing.look()
    check("a folder without the game's file: nothing to make", none == [] and nothing.atlas is None and heard.states == ["none"], heard.states)

    link = FOLDER / "c" / "HOTFIX"
    made_link = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(live)], capture_output=True).returncode == 0
    if made_link:
        both, twice, _bus, _clock, values = keeper("LIVE", LIVE=live, HOTFIX=link)
        both.look()
        twice[0].end()
        both.look()
        first = both.atlas
        values.values["game.environment"] = "HOTFIX"
        both.look()
        check("two names of one folder share one atlas", len(twice) == 1 and both.atlas is first and first is not None and Path(twice[0].command[-1]).name == "LIVE.json")
        check("... and the install is called as it is now", both.install == link, both.install)
        os.rmdir(link)  # the link, not what it leads to
        check("... (the folder is still there)", (live / "Data.p4k").is_file())


# 2. Its thread, and its end ------------------------------------------------------------------------------

def ending_checks():
    live = an_install("f/LIVE")
    one, made, _bus, _clock, _settings = keeper(LIVE=live)
    one._every = 0.02
    one.start()
    one.start()
    until = time.monotonic() + 5
    while not made and time.monotonic() < until:
        time.sleep(0.01)
    check("its thread looks by itself", len(made) == 1)
    before = time.monotonic()
    one.stop()
    check("stop ends the builder, waits for it, and is quick", made[0].killed == 1 and made[0].waited >= 1 and time.monotonic() - before < 2, (made[0].killed, made[0].waited))
    looked = len(made)
    time.sleep(0.1)
    check("... and nothing is looked at after it", len(made) == looked and not one._thread)
    one.stop()
    check("stopping twice does no harm", True)
    keeper(LIVE=live)[0].stop()
    check("... nor before it has started", True)

    noisy, made, _bus, _clock, settings = keeper(LIVE=live)
    settings.get = lambda *a: (_ for _ in ()).throw(RuntimeError("settings"))
    noisy._every = 0.02
    noisy.start()
    time.sleep(0.1)
    check("an error of its own does not end the thread", noisy._thread.is_alive())
    noisy.stop()


def real_checks():
    live = an_install("g/LIVE")
    bus = Bus()
    one = AtlasKeeper(bus, Settings(LIVE=live), FOLDER / "real")
    one._every = 0.05
    one.start()
    until = time.monotonic() + 30
    while one.atlas is None and time.monotonic() < until:
        time.sleep(0.05)
    one.stop()
    check("with the real builder: the atlas of the tiny game", one.atlas is not None and one.atlas.build == "9.9.9.123" and bus.states == ["making", "ready"], bus.said)

    # what is under it dies with whoever holds it, also when it is not asked to stop
    holder = (f"import sys, time; sys.path.insert(0, {str(ROOT / 'src')!r})\n"
              "from helpers.services.atlas_keeper import launch\n"
              "import subprocess\n"
              "p = launch([sys.executable, '-c', 'import time; time.sleep(60)'], subprocess.Popen)[0]\n"
              "print(p.pid, flush=True); time.sleep(60)\n")
    host = subprocess.Popen([sys.executable, "-c", holder], stdout=subprocess.PIPE, text=True)
    child = int(host.stdout.readline())
    host.kill()
    host.wait()

    def alive(pid):
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True, text=True).stdout
        return f'"{pid}"' in out
    until = time.monotonic() + 10
    while alive(child) and time.monotonic() < until:
        time.sleep(0.2)
    check("a builder does not outlive the app, whatever ends the app", not alive(child))


for title, body in (("making it", making_checks), ("failing", failing_checks), ("the installs", install_checks), ("its end", ending_checks),
                    ("the real builder", real_checks)):
    section(title, body)
finish()
