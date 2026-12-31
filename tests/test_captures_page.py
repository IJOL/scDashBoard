r"""Tests for the CAPTURES page (helpers.ui.captures_page): record, the list
of captures, and the player bar, drawn with wxhud.

Run from the project root:  .venv\Scripts\python.exe tests\test_captures_page.py

Plan 4, Task 5 (the capture-control checks of the old window, rewritten for
wxhud). The page is built on a headless wxhud Surface and never shown. The
captures folder is a temporary one with small fixture captures; the capture
controller is a fake (as the old window's test had); the file chooser, the
Recycle Bin and the confirm dialog are fakes, so nothing on the desktop is
ever touched. The bus is a real MessageBus.
"""

import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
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

from wxhud import Button, Segmented, Slider, Table  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402

from helpers.core.channels import PLAYBACK_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402

try:
    from helpers.ui import captures_page  # noqa: E402
    from helpers.ui.captures_page import CapturesPage, capture_duration  # noqa: E402
except ImportError as exc:
    check("helpers.ui.captures_page imports", False, f"{type(exc).__name__}: {exc}")
    finish()

SYNC = "test.sync"
BUSES = []


# -- fixture captures ----------------------------------------------------------------

def write_capture(folder, name, times, mtime, garbage_middle=False, half_last=False):
    path = Path(folder) / name
    lines = [json.dumps({"t": t, "frame": {"header": {"sequence": str(i)}}}) for i, t in enumerate(times)]
    if garbage_middle and len(lines) > 2:
        lines.insert(1, "not json at all")
    text = "\n".join(lines) + "\n"
    if half_last:
        text += '{"t": 99999.0, "frame": {"hea'
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def fixture_folder():
    folder = Path(tempfile.mkdtemp(prefix="scdash-captures-"))
    write_capture(folder, "old.jsonl", [1000.0, 1010.0, 1083.0], mtime=1_700_000_000)
    write_capture(folder, "new.jsonl", [2000.0, 2001.5, 2125.0], mtime=1_700_000_300)
    write_capture(folder, "mid.jsonl", [3000.0, 3001.0, 3062.0], mtime=1_700_000_100,
                  garbage_middle=True, half_last=True)
    write_capture(folder, "new.sent.jsonl", [1.0, 2.0], mtime=1_700_000_400)
    (folder / "empty.jsonl").write_text("\n\n", encoding="utf-8")
    os.utime(folder / "empty.jsonl", (1_699_999_000, 1_699_999_000))
    (folder / "binary.jsonl").write_bytes(b"\xff\xfe\x00garbage\xff")
    os.utime(folder / "binary.jsonl", (1_699_998_000, 1_699_998_000))
    (folder / "notes.txt").write_text("not a capture", encoding="utf-8")
    return folder


# -- fakes --------------------------------------------------------------------------

class FakeService:
    def __init__(self, running):
        self.is_running = running

    def start(self):
        self.is_running = True

    def stop(self):
        self.is_running = False


class FakePlayer:
    def __init__(self, calls):
        self.calls = calls

    def pause(self):
        self.calls.append("pause")

    def resume(self):
        self.calls.append("resume")

    def set_speed(self, speed):
        self.calls.append(("speed", speed))

    def seek(self, seconds):
        self.calls.append(("seek", seconds))


class FakeCaptures:
    """The capture controller as the page sees it (the old window's fake)."""

    def __init__(self, service):
        self.calls = []
        self.service = service
        self.recording = self.playing = False
        self.player = None
        self.recorder = types.SimpleNamespace(path=None, frames=0, error=None)
        self.next_path = None

    def record(self):
        if self.playing:
            raise RuntimeError("cannot record while a capture plays")
        self.calls.append("record")
        self.recording = True
        self.recorder.path, self.recorder.frames, self.recorder.error = self.next_path, 0, None
        return self.recorder.path

    def stop_recording(self):
        self.calls.append("stop_recording")
        self.recording = False
        return self.recorder.path, self.recorder.frames

    def play_records(self, records, name, says=()):
        self.calls.append(("play", name, len(records)))
        self.says = says
        if self.recording:
            self.stop_recording()
        self.playing = True
        self._was_running = self.service.is_running
        self.service.stop()
        self.player = FakePlayer(self.calls)
        return self.player

    def stop_playback(self):
        self.calls.append("stop_playback")
        self.playing = False
        self.player = None
        if getattr(self, "_was_running", False):
            self.service.start()


class Env:
    def __init__(self, running=True):
        self.folder = fixture_folder()
        self.bus = MessageBus()
        self.bus.start()
        BUSES.append(self.bus)
        self.service = FakeService(running)
        self.captures = FakeCaptures(self.service)
        self.chosen = [None]
        self.recycled = []
        self.recycle_ok = [True]
        self.asked = []
        self.answer = [True]
        self.page = CapturesPage(self.bus, self.captures, folder=self.folder,
                                 choose_file=lambda: self.chosen[0], recycle=self._recycle,
                                 confirm=self._confirm)
        self.surface = Surface(self.page.widget)
        self.surface.resize(900, 1600)

    def _recycle(self, path):
        self.recycled.append(Path(path).name)
        if self.recycle_ok[0]:
            Path(path).unlink()
        return self.recycle_ok[0]

    def _confirm(self, title, message):
        self.asked.append((title, message))
        return self.answer[0]

    def names(self):
        return [Path(key).name for key, _cells in self.page.table._rows]

    def cells(self, name):
        for key, cells in self.page.table._rows:
            if Path(key).name == name:
                return [cell[0] if isinstance(cell, tuple) else cell for cell in cells]
        return None

    def key(self, name):
        return str(self.folder / name)

    def wait_loaded(self):
        return pump_until(lambda: not self.page.loading)

    def send(self, status):
        self.bus.publish(PLAYBACK_CHANNEL, status)
        settle(self.bus)


def pump_until(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while True:
        app.ProcessPendingEvents()
        wx.Yield()
        if predicate():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.005)


def settle(bus):
    arrived = []
    subscription = bus.subscribe(SYNC, lambda _message: wx.CallAfter(arrived.append, True))
    bus.publish(SYNC, None)
    ok = pump_until(lambda: bool(arrived))
    bus.unsubscribe(subscription)
    return ok


def status(state="playing", position=30.0, duration=120.0, speed=1.0, ended=False, name="new.jsonl"):
    return {"state": state, "file": name, "position_s": position, "duration_s": duration,
            "speed": speed, "ended": ended}


# 1. capture_duration reads the first and the last line only -------------------------------

def duration_checks():
    folder = Path(tempfile.mkdtemp(prefix="scdash-duration-"))
    plain = write_capture(folder, "a.jsonl", [10.0, 20.0, 95.5], mtime=1_700_000_000)
    check("the duration is the last line's t minus the first's", capture_duration(plain) == 85.5,
          capture_duration(plain))
    torn = write_capture(folder, "b.jsonl", [10.0, 20.0, 70.0], mtime=1_700_000_000,
                         garbage_middle=True, half_last=True)
    check("a broken middle line and a half-written last line are passed over", capture_duration(torn) == 60.0,
          capture_duration(torn))
    check("a file that cannot be read is 0.0", capture_duration(folder / "missing.jsonl") == 0.0)
    (folder / "blank.jsonl").write_text("\n\n", encoding="utf-8")
    check("a file without frames is 0.0", capture_duration(folder / "blank.jsonl") == 0.0)
    (folder / "bin.jsonl").write_bytes(b"\xff\xfe\x00\xff")
    check("a file that is not text is 0.0", capture_duration(folder / "bin.jsonl") == 0.0)
    big = folder / "big.jsonl"
    with open(big, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"t": 0.0, "frame": {}}) + "\n")
        filler = json.dumps({"t": 1.0, "frame": {"pad": "x" * 2000}}) + "\n"
        for _ in range(3000):  # about 6 MB
            handle.write(filler)
        handle.write(json.dumps({"t": 3600.0, "frame": {}}) + "\n")
    reads = []
    real_open = captures_page.open if hasattr(captures_page, "open") else open

    class CountingFile:
        def __init__(self, inner):
            self.inner = inner

        def __getattr__(self, name):
            return getattr(self.inner, name)

        def read(self, *args):
            data = self.inner.read(*args)
            reads.append(len(data))
            return data

        def readline(self, *args):
            data = self.inner.readline(*args)
            reads.append(len(data))
            return data

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self.inner.__exit__(*exc)

        def __iter__(self):
            for line in self.inner:
                reads.append(len(line))
                yield line

    captures_page.open = lambda *args, **kwargs: CountingFile(real_open(*args, **kwargs))
    try:
        value = capture_duration(big)
    finally:
        del captures_page.open
    check("a long capture's duration comes from its ends", value == 3600.0, value)
    check("and reads far less than the whole file", sum(reads) < 200_000, sum(reads))


# 2. The list ---------------------------------------------------------------------------

def list_checks():
    env = Env()
    page = env.page
    check("widget is a wxhud ScrollView", isinstance(page.widget, ScrollView), type(page.widget).__name__)
    check("the list is a wxhud Table", isinstance(page.table, Table), type(page.table).__name__)
    check("the folder's captures newest first, without the replay tool's .sent.jsonl or other files",
          env.names() == ["new.jsonl", "mid.jsonl", "old.jsonl", "empty.jsonl", "binary.jsonl"], env.names())
    check("rows are keyed by the file's path", [key for key, _ in page.table._rows][0] == env.key("new.jsonl"),
          [key for key, _ in page.table._rows][:1])
    new = env.cells("new.jsonl") or []
    check("a row shows the name, the date, the duration and the size",
          "new.jsonl" in new and "2:05" in new and any(str(c).endswith("KB") or str(c).endswith("MB") for c in new),
          new)
    check("the date is the file's modification time",
          time.strftime("%Y-%m-%d %H:%M", time.localtime(1_700_000_300)) in new, new)
    check("the duration skips broken lines", "1:02" in (env.cells("mid.jsonl") or []), env.cells("mid.jsonl"))
    x, wide = page.table._column_spans()[4]
    first = min(rect[0] for rect, _name, _call in page.table._action_geometry(0))
    check("the icons of a row are not over its size", x + wide <= first, (x, wide, first))
    check("the actions are play, rename and delete", [name for name, _cb in page.table.actions] ==
          ["play", "rename", "delete"], [name for name, _cb in page.table.actions])
    write_capture(env.folder, "newest.jsonl", [1.0, 2.0], mtime=1_700_000_900)
    page.refresh_list()
    check("refresh_list() reads the folder again", env.names()[:1] == ["newest.jsonl"], env.names())
    (env.folder / "old.jsonl").unlink()
    page.refresh_list()
    check("a file deleted outside leaves the list without an error", "old.jsonl" not in env.names(), env.names())
    gone = Env()
    for item in gone.folder.iterdir():
        item.unlink()
    gone.folder.rmdir()
    gone.page.refresh_list()
    check("a folder that does not exist gives an empty list", gone.names() == [], gone.names())


# 3. Playing ----------------------------------------------------------------------------

def play_checks():
    env = Env()
    page = env.page
    dict(page.table.actions)["play"](env.key("new.jsonl"))
    check("Play loads in a worker: loading at once", page.loading is True)
    check("the controller is handed nothing before the load ends", env.captures.calls == [], env.captures.calls)
    check("the load finishes", env.wait_loaded())
    check("then the records go to the controller", env.captures.calls == [("play", "new.jsonl", 3)],
          env.captures.calls)
    env.send(status())
    page.refresh_list()
    marker = (env.cells("new.jsonl") or [""])[0]
    check("the playing capture is marked", bool(marker), env.cells("new.jsonl"))
    check("the others are not", not (env.cells("old.jsonl") or ["x"])[0], env.cells("old.jsonl"))
    page.table.on_activate(env.key("old.jsonl"))
    env.wait_loaded()
    check("a double click plays too", env.captures.calls[-1] == ("play", "old.jsonl", 3), env.captures.calls)
    for bad, word in (("empty.jsonl", "no frames"), ("binary.jsonl", "not a capture")):
        count = len(env.captures.calls)
        page.play(env.folder / bad)
        env.wait_loaded()
        check(f"{bad} is refused and the page says why",
              len(env.captures.calls) == count and word in page.message.text, (page.message.text, env.captures.calls))
    page.play(env.folder / "vanished.jsonl")
    env.wait_loaded()
    check("a file gone before Play says why", "Cannot play vanished.jsonl" in page.message.text, page.message.text)
    env.chosen[0] = str(env.folder / "mid.jsonl")
    page.open_button.on_click()
    env.wait_loaded()
    check("Open... plays the chosen file", env.captures.calls[-1] == ("play", "mid.jsonl", 3), env.captures.calls)
    count = len(env.captures.calls)
    env.chosen[0] = None
    page.open_button.on_click()
    env.wait_loaded()
    check("a cancelled Open... plays nothing", len(env.captures.calls) == count, env.captures.calls)


def loading_checks():
    env = Env()
    page = env.page
    gate = []
    real = captures_page.read_capture

    def slow(path):
        pump = time.monotonic() + 3
        while not gate and time.monotonic() < pump:
            time.sleep(0.005)
        return real(path)

    captures_page.read_capture = slow
    try:
        page.play(env.folder / "new.jsonl")
        check("while loading, Record and Open are disabled",
              page.record_button.enabled is False and page.open_button.enabled is False)
        page.play(env.folder / "old.jsonl")
        gate.append(True)
        env.wait_loaded()
        time.sleep(0.05)
        pump_until(lambda: False, timeout=0.2)
        check("a second Play during a load is dropped", [c for c in env.captures.calls if c[0] == "play"]
              == [("play", "new.jsonl", 3)], env.captures.calls)
        check("after the load Open is enabled again", page.open_button.enabled is True)
    finally:
        captures_page.read_capture = real
    with open(env.folder / "said.jsonl", "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"t": 1.0, "frame": {"game": {"state": "GAME_STATE_IN_GAME"}}}) + "\n"
                     + json.dumps({"t": 1.0, "log": {"kind": "kill", "text": "A"}}) + "\n")
    env.page.play(env.folder / "said.jsonl")
    env.wait_loaded()
    check("what else a capture says goes to the player with its frames (2026-12-30)",
          pump_until(lambda: list(getattr(env.captures, "says", ())) == [(1.0, "log", {"kind": "kill", "text": "A"})]), getattr(env.captures, "says", None))
    late = Env()
    late.page.play(late.folder / "new.jsonl")
    late.page.close()
    pump_until(lambda: False, timeout=0.3)
    check("a load that ends after close() hands nothing over", late.captures.calls == [], late.captures.calls)


# 4. Rename and delete ------------------------------------------------------------------

def rename_checks():
    env = Env()
    page = env.page
    dict(page.table.actions)["rename"](env.key("old.jsonl"))
    check("the rename action opens the inline rename", page.table.renaming == env.key("old.jsonl"),
          page.table.renaming)
    page.table.on_rename(env.key("old.jsonl"), "patrol")
    check("a name without .jsonl keeps the extension", (env.folder / "patrol.jsonl").exists()
          and not (env.folder / "old.jsonl").exists(), sorted(p.name for p in env.folder.iterdir()))
    check("the list follows", "patrol.jsonl" in env.names(), env.names())
    page.table.on_rename(env.key("patrol.jsonl"), "trade run.jsonl")
    check("a name with .jsonl is kept as typed", (env.folder / "trade run.jsonl").exists(),
          sorted(p.name for p in env.folder.iterdir()))
    page.table.on_rename(env.key("trade run.jsonl"), "new")
    check("a name taken is refused", (env.folder / "trade run.jsonl").exists() and "new.jsonl" in env.names()
          and "taken" in page.message.text.lower(), page.message.text)
    for bad in ("a/b", "x:y", "what?", "CON", " ", "z.sent.jsonl"):
        page.table.on_rename(env.key("trade run.jsonl"), bad)
        check(f"an invalid name {bad!r} is refused and shown", (env.folder / "trade run.jsonl").exists()
              and bool(page.message.text), page.message.text)


def delete_checks():
    env = Env()
    page = env.page
    env.answer[0] = False
    dict(page.table.actions)["delete"](env.key("old.jsonl"))
    check("delete asks first", len(env.asked) == 1 and "old.jsonl" in env.asked[0][1], env.asked)
    check("a refusal recycles nothing", env.recycled == [] and "old.jsonl" in env.names(), env.recycled)
    env.answer[0] = True
    dict(page.table.actions)["delete"](env.key("old.jsonl"))
    check("an OK sends the file to the Recycle Bin", env.recycled == ["old.jsonl"], env.recycled)
    check("and the list follows", "old.jsonl" not in env.names(), env.names())
    env.recycle_ok[0] = False
    dict(page.table.actions)["delete"](env.key("new.jsonl"))
    check("a Recycle Bin that fails says so and keeps the row", "new.jsonl" in env.names()
          and "new.jsonl" in page.message.text, page.message.text)
    flags = getattr(captures_page, "RECYCLE_FLAGS", 0)
    check("the Recycle Bin call is undoable and warns before deleting for good (a drive with no bin)",
          bool(flags & 0x40) and bool(flags & 0x4000), hex(flags))


# 5. Record -------------------------------------------------------------------------------

def record_checks():
    env = Env()
    page = env.page
    env.captures.next_path = env.folder / "20261220-180000.jsonl"
    check("Record is a wxhud Button", isinstance(page.record_button, Button))
    page.record_button.on_click()
    check("Record starts a recording", env.captures.calls == ["record"], env.captures.calls)
    check("and offers to stop it", "Stop" in page.record_button.text, page.record_button.text)
    env.captures.recorder.frames = 42
    page.refresh()
    check("the file name and the frame count show while recording",
          "20261220-180000.jsonl" in page.record_line.text and "42" in page.record_line.text, page.record_line.text)
    write_capture(env.folder, "20261220-180000.jsonl", [1.0, 5.0], mtime=1_700_001_000)
    page.record_button.on_click()
    check("Stop recording stops it", env.captures.calls[-1] == "stop_recording", env.captures.calls)
    check("the saved line names the file and the frames",
          "Saved 20261220-180000.jsonl" in page.record_line.text and "42" in page.record_line.text,
          page.record_line.text)
    check("the list refreshes when a recording ends", env.names()[:1] == ["20261220-180000.jsonl"], env.names())
    page.record_button.on_click()
    env.captures.recording, env.captures.recorder.error = False, "No space left on device"
    page.refresh()
    check("a recording the disk stopped says why", "No space left on device" in page.record_line.text,
          page.record_line.text)
    check("and Record is offered again", "Stop" not in page.record_button.text, page.record_button.text)
    playing = Env()
    playing.captures.playing = True
    playing.page.refresh()
    check("Record is disabled while a capture plays", playing.page.record_button.enabled is False)
    playing.page.toggle_record()
    check("and refused if asked anyway", "record" not in playing.captures.calls
          and "Cannot record" in playing.page.record_line.text, playing.page.record_line.text)


# 6. The player bar -------------------------------------------------------------------------

def player_checks():
    env = Env(running=True)
    page = env.page
    controls = (page.pause_button, page.speed, page.stop_button, page.slider)
    check("the player bar's widgets", isinstance(page.speed, Segmented) and isinstance(page.slider, Slider)
          and page.speed.options == ["1\u00d7", "2\u00d7", "4\u00d7"], getattr(page.speed, "options", None))
    check("with nothing playing the player bar is disabled", all(c.enabled is False for c in controls),
          [c.enabled for c in controls])
    page.play(env.folder / "new.jsonl")
    env.wait_loaded()
    env.send(status(position=30.0, duration=120.0))
    check("while playing it is enabled", all(c.enabled is True for c in controls), [c.enabled for c in controls])
    check("the time line is playback_text", page.time_line.text == "new.jsonl  0:30 / 2:00", page.time_line.text)
    check("the time bar follows the position", abs(page.slider.value - 0.25) < 1e-6, page.slider.value)
    page.pause_button.on_click()
    check("Pause pauses", env.captures.calls[-1] == "pause", env.captures.calls)
    env.send(status(state="paused"))
    check("paused, the button offers Resume", page.pause_button.text == "Resume", page.pause_button.text)
    page.pause_button.on_click()
    check("Resume resumes", env.captures.calls[-1] == "resume", env.captures.calls)
    page.speed.on_change(2)
    check("4\u00d7 sets the speed", env.captures.calls[-1] == ("speed", 4.0), env.captures.calls)
    env.send(status(speed=2.0))
    check("the speed follows the player", page.speed.index == 1, page.speed.index)
    x, y, w, h = page.slider.rect
    from wxhud.events import MouseEvent
    env.surface.dispatch_mouse(MouseEvent("move", x + w * 0.5, y + h / 2))
    env.surface.dispatch_mouse(MouseEvent("down", x + w * 0.5, y + h / 2))
    env.surface.dispatch_mouse(MouseEvent("move", x + w * 0.7, y + h / 2))  # a drag while held
    held = page.slider.value
    env.send(status(position=100.0))
    check("the time bar never moves under the pointer", page.slider.value == held, (held, page.slider.value))
    check("no seek while held, the drag included",
          not any(isinstance(c, tuple) and c[0] == "seek" for c in env.captures.calls), env.captures.calls)
    env.surface.dispatch_mouse(MouseEvent("up", x + w * 0.7, y + h / 2))
    seeks = [c for c in env.captures.calls if isinstance(c, tuple) and c[0] == "seek"]
    check("the release seeks once, to the fraction of the duration",
          len(seeks) == 1 and abs(seeks[0][1] - held * 120.0) < 0.5, seeks)
    env.send(status(state="paused", position=120.0, ended=True))
    check("at the end Pause is disabled (the time bar seeks back first)", page.pause_button.enabled is False)
    page.stop_button.on_click()
    check("Stop stops the playback", env.captures.calls[-1] == "stop_playback", env.captures.calls)
    check("and live telemetry comes back, for it ran before Play", env.service.is_running is True)
    env.send(status(state="stopped"))
    check("stopped, the player bar is disabled again", all(c.enabled is False for c in controls),
          [c.enabled for c in controls])
    check("and the time line is empty", page.time_line.text == "", page.time_line.text)
    idle = Env(running=False)
    idle.page.play(idle.folder / "new.jsonl")
    idle.wait_loaded()
    idle.page.stop_button.on_click()
    check("Stop leaves telemetry off when it was off before Play", idle.service.is_running is False)


def close_checks():
    env = Env()
    env.page.close()
    env.page.close()
    env.send(status())
    check("after close() a playback status changes nothing", env.page.time_line.text == "", env.page.time_line.text)


section("capture_duration", duration_checks)
section("list", list_checks)
section("play", play_checks)
section("loading", loading_checks)
section("rename", rename_checks)
section("delete", delete_checks)
section("record", record_checks)
section("player", player_checks)
section("close", close_checks)
for bus in BUSES:
    bus.stop()
finish()
