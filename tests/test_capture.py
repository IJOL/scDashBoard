r"""Regression tests for recording and playing captures inside the app.

Run from the project root:  .venv\Scripts\python.exe tests\test_capture.py
"""

import datetime
import json
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def wait_until(condition, timeout=3.0):
    """Poll `condition` until it holds or `timeout` seconds pass; returns whether it held."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return condition()


class FakeBus:
    """A synchronous bus: subscribers run inside publish(), on the caller's thread."""

    def __init__(self):
        self._subscribers = {}
        self.published = []

    def subscribe(self, channel, callback):
        key = f"{channel}#{len(self._subscribers)}"
        self._subscribers[key] = (channel, callback)
        return key

    def unsubscribe(self, key):
        self._subscribers.pop(key, None)

    def publish(self, channel, content, *args, **kwargs):
        self.published.append((channel, content))
        for subscribed, callback in list(self._subscribers.values()):
            if subscribed == channel:
                callback(types.SimpleNamespace(content=content))

    def on(self, channel):
        return [content for published, content in self.published if published == channel]


# 1. names, folders and loading -----------------------------------------------------
# 2026-12-19 (user): "la app tiene que tener un modo record y play igual que la
# tool que has creado pero integrado en la app principal, grabar y reproducir".
from helpers.core.channels import FRAME_CHANNEL, PLAYBACK_CHANNEL  # noqa: E402
from helpers.services import capture  # noqa: E402

check("capture names carry the date and time",
      capture.capture_name(datetime.datetime(2026, 12, 19, 20, 5, 9)) == "20261219-200509.jsonl")
check("from source, captures go to the repo's captures folder", capture.captures_dir() == ROOT / "captures")


def frame(seq, state="GAME_STATE_IN_GAME", details=None, revision=None, tracked=True):
    built = {"header": {"sequence": str(seq)}, "game": {"state": state}}
    if tracked:
        contract = {}
        if details is not None:
            contract["details"] = details
        if revision is not None:
            contract["revision"] = revision
        built["actor"] = {"state": {"tracked_contract": contract}}
    return built


with tempfile.TemporaryDirectory() as tmp:
    damaged = Path(tmp) / "damaged.jsonl"
    damaged.write_text("\n".join([
        json.dumps({"t": 100.0, "frame": frame(1, "GAME_STATE_FRONT_END", tracked=False)}),
        "",
        '{"t": 101.0, "frame": {"header": {"seq',  # an app killed in the middle of a write
        json.dumps({"t": 101.5, "frame": frame(2)}),
        json.dumps({"no": "frame"}),
        json.dumps({"t": "x", "frame": frame(3)}),
    ]) + "\n", encoding="utf-8")
    loaded = capture.load_capture(damaged)
check("loading keeps the good lines and skips blank, broken and odd ones",
      [f["header"]["sequence"] for _t, f in loaded] == ["1", "2"], loaded)

# 2. the rules shared with the replay tool ----------------------------------------
DETAILS = {"title": "Bounty Hunt", "objectives_completed": 0}
records = [(0.0, frame(1, details=DETAILS, revision=7)), (1.0, frame(2, revision=7)), (2.0, frame(3, tracked=False))]
seeded = capture.seeded_frame(records, 1)
check("a frame without contract details gets the last ones seen before it",
      seeded["actor"]["state"]["tracked_contract"].get("details") == DETAILS
      and seeded["actor"]["state"]["tracked_contract"].get("revision") == 7)
check("seeding never changes the loaded records", "details" not in records[1][1]["actor"]["state"]["tracked_contract"])
check("a frame without a tracked contract is left as it is", capture.seeded_frame(records, 2) is records[2][1])
check("a frame with its own details is left as it is", capture.seeded_frame(records, 0) is records[0][1])
menu_then_game = [(0.0, frame(1, "GAME_STATE_FRONT_END", tracked=False)),
                  (1.0, frame(2, "GAME_STATE_LOADING", tracked=False)), (2.0, frame(3))]
check("playback starts at the first in-game frame", capture.first_in_game(menu_then_game) == 2)
check("a capture with no in-game frame starts at its first frame", capture.first_in_game(menu_then_game[:2]) == 0)

# 3. recording ---------------------------------------------------------------------
bus = FakeBus()
with tempfile.TemporaryDirectory() as tmp:
    recorder = capture.CaptureRecorder(bus, folder=tmp, clock=lambda: 1234.5,
                                       now=lambda: datetime.datetime(2026, 12, 19, 21, 0, 0))
    path = recorder.start()
    bus.publish(FRAME_CHANNEL, frame(1))
    bus.publish(FRAME_CHANNEL, dict(frame(2), _replay=True))  # a replay is never recorded
    bus.publish(FRAME_CHANNEL, frame(3))
    written, count = recorder.stop()
    lines = [json.loads(line) for line in Path(written).read_text(encoding="utf-8").splitlines()]
    bus.publish(FRAME_CHANNEL, frame(4))  # after stop: nothing more
    after = Path(written).read_text(encoding="utf-8").count("\n")
check("a recording is a timestamped file in the captures folder",
      path == written and Path(path).name == "20261219-210000.jsonl" and Path(path).parent == Path(tmp))
check("each live frame becomes one line in the tools' format",
      count == 2 and [line["frame"]["header"]["sequence"] for line in lines] == ["1", "3"]
      and all(set(line) == {"t", "frame"} and line["t"] == 1234.5 for line in lines), lines)
check("nothing is written after stop", after == 2 and not recorder.recording)


class BrokenFile:
    def write(self, text):
        raise OSError("disk full")

    def close(self):
        pass


with tempfile.TemporaryDirectory() as tmp:
    failing = capture.CaptureRecorder(bus, folder=tmp)
    failing.start()
    failing._handle = BrokenFile()  # the disk fails in the middle of a recording
    try:
        bus.publish(FRAME_CHANNEL, frame(5))
        check("a failing write stops the recording and is reported, never raised",
              not failing.recording and "disk full" in (failing.error or ""), failing.error)
    except Exception as exc:
        check("a failing write stops the recording and is reported, never raised", False, repr(exc))
    failing.stop()

# 2026-12-26: after a disk error there is nothing to write, and yet each frame went on being
# turned into a line, twenty times a second, for the rest of the run.
with tempfile.TemporaryDirectory() as tmp:
    idle_bus, stamps = FakeBus(), []
    idle = capture.CaptureController(idle_bus, types.SimpleNamespace(is_running=False), folder=tmp)
    idle.recorder._clock = lambda: stamps.append(1) or 1.0
    idle.record()
    idle_bus.publish(FRAME_CHANNEL, frame(1))
    idle.recorder._handle = BrokenFile()
    idle_bus.publish(FRAME_CHANNEL, frame(2))  # the disk fails
    before = len(stamps)
    for number in range(3, 8):
        idle_bus.publish(FRAME_CHANNEL, frame(number))
    check("after a disk error no frame is turned into a line", len(stamps) == before, (before, len(stamps)))
    check("... and the reason is still there to read", "disk full" in (idle.recorder.error or ""), idle.recorder.error)
    idle.close()
    left = [key for key, (channel, _callback) in idle_bus._subscribers.items() if channel == FRAME_CHANNEL]
    check("... nor does the app keep listening to the frames when it closes", left == [], left)

# Final review: Record again after a disk error writes each frame once, and two
# recordings started in the same second never overwrite each other.
SAME_SECOND = lambda: datetime.datetime(2026, 12, 19, 21, 0, 0)  # noqa: E731
with tempfile.TemporaryDirectory() as tmp:
    restart_bus = FakeBus()
    restarted = capture.CaptureRecorder(restart_bus, folder=tmp, now=SAME_SECOND)
    restarted.start()
    restarted._handle = BrokenFile()
    restart_bus.publish(FRAME_CHANNEL, frame(1))  # the disk fails: the recording stops
    restarted.start()                             # Record again
    restart_bus.publish(FRAME_CHANNEL, frame(2))
    restart_bus.publish(FRAME_CHANNEL, frame(3))
    restarted_path, restarted_count = restarted.stop()
    sequences = [json.loads(line)["frame"]["header"]["sequence"]
                 for line in Path(restarted_path).read_text(encoding="utf-8").splitlines()]
    left = [key for key, (channel, _callback) in restart_bus._subscribers.items() if channel == FRAME_CHANNEL]
check("Record again after a disk error writes each frame once",
      sequences == ["2", "3"] and restarted_count == 2, (sequences, restarted_count))
check("... and stop leaves no frame subscription behind", left == [], left)

with tempfile.TemporaryDirectory() as tmp:
    same_bus = FakeBus()
    same = capture.CaptureRecorder(same_bus, folder=tmp, now=SAME_SECOND)
    first_path = same.start()
    same_bus.publish(FRAME_CHANNEL, frame(1))
    same.stop()
    second_path = same.start()
    same_bus.publish(FRAME_CHANNEL, frame(2))
    same.stop()
    first_lines = Path(first_path).read_text(encoding="utf-8").splitlines()
check("two recordings in the same second get two files, the first one kept",
      Path(first_path) != Path(second_path) and len(first_lines) == 1, (first_path, second_path, len(first_lines)))
check("the second one is named with -2", Path(second_path).name == "20261219-210000-2.jsonl", Path(second_path).name)

# 4. playing ------------------------------------------------------------------------
tape = [(10.0, frame(1, "GAME_STATE_FRONT_END", tracked=False)),
        (10.001, frame(2, details=DETAILS, revision=3)),
        (10.002, frame(3, revision=3)),
        (10.003, frame(4, revision=3)),
        (10.004, frame(5, revision=3))]
bus = FakeBus()
player = capture.CapturePlayer(bus, tape, "tape.jsonl")
check("the duration and the start position come from the capture",
      abs(player.duration() - 0.004) < 1e-9 and abs(player.position() - 0.001) < 1e-9)
player.play()
ended = wait_until(lambda: any(s.get("ended") for s in bus.on(PLAYBACK_CHANNEL)))
frames = bus.on(FRAME_CHANNEL)
check("playing publishes the capture from the first in-game frame to the end",
      ended and [f["header"]["sequence"] for f in frames] == ["2", "3", "4", "5"],
      [f["header"]["sequence"] for f in frames])
check("every published frame is marked as a replay", all(f.get("_replay") is True for f in frames))
last = bus.on(PLAYBACK_CHANNEL)[-1]
check("at the end it pauses on the last frame",
      last["state"] == "paused" and last["ended"] and last["file"] == "tape.jsonl", last)
player.seek(0.002)  # back to frame 3, which has no details of its own
wait_until(lambda: bus.on(FRAME_CHANNEL)[-1]["header"]["sequence"] == "3")
jumped = bus.on(FRAME_CHANNEL)[-1]
check("a seek publishes the frame at that point, with the contract details seeded",
      jumped["header"]["sequence"] == "3" and jumped["actor"]["state"]["tracked_contract"].get("details") == DETAILS
      and jumped.get("_replay") is True, jumped)
player.stop()
check("stop ends the player thread", wait_until(lambda: not player.alive()))
check("stop is announced", bus.on(PLAYBACK_CHANNEL)[-1]["state"] == "stopped")
count_after_stop = len(bus.on(FRAME_CHANNEL))
time.sleep(0.05)
check("nothing is published after stop", len(bus.on(FRAME_CHANNEL)) == count_after_stop)

slow = [(0.0, frame(1)), (30.0, frame(2)), (60.0, frame(3))]
bus = FakeBus()
paced = capture.CapturePlayer(bus, slow, "slow.jsonl")
check("the delay to the next frame is the recorded gap", paced.next_delay() == 30.0)
paced.set_speed(4)
check("the speed divides the delay", paced.next_delay() == 7.5)
paced.set_speed(5)
check("only 1x, 2x and 4x are speeds: 5 becomes 4", paced.speed() == 4.0)
paced.play()
wait_until(lambda: len(bus.on(FRAME_CHANNEL)) == 1)
paced.pause()
check("pause is announced", wait_until(lambda: bus.on(PLAYBACK_CHANNEL)[-1]["state"] == "paused"))
paced.seek(59.0)  # a seek while paused shows the frame at that point and stays paused
check("a seek while paused shows that point and stays paused",
      wait_until(lambda: bus.on(FRAME_CHANNEL)[-1]["header"]["sequence"] == "2")
      and bus.on(PLAYBACK_CHANNEL)[-1]["state"] == "paused")
paced.stop()
check("a paused player stops too", wait_until(lambda: not paced.alive()))
empty = capture.CapturePlayer(FakeBus(), [], "empty.jsonl")
try:
    empty.play()
    empty.stop()
    check("an empty capture plays nothing and never raises", wait_until(lambda: not empty.alive()))
except Exception as exc:
    check("an empty capture plays nothing and never raises", False, repr(exc))

# 5. the controller: the live telemetry swapped for a capture and back --------------


class FakeService:
    """The live telemetry service: only whether it runs matters here."""

    def __init__(self, running):
        self.is_running = running
        self.starts = self.stops = 0

    def start(self):
        self.is_running = True
        self.starts += 1

    def stop(self):
        self.is_running = False
        self.stops += 1


def write_capture(folder, name, count=5):
    path = Path(folder) / name
    path.write_text("".join(json.dumps({"t": 100.0 + i, "frame": frame(i + 1)}) + "\n" for i in range(count)),
                    encoding="utf-8")
    return path


with tempfile.TemporaryDirectory() as tmp:
    recorded = write_capture(tmp, "recorded.jsonl")
    bus, live = FakeBus(), FakeService(running=True)
    controller = capture.CaptureController(bus, live, folder=tmp)
    check("nothing plays or records at first", not controller.playing and not controller.recording)
    controller.play(recorded)
    check("playing stops the live telemetry", controller.playing and not live.is_running and live.stops == 1)
    check("the capture's frames go out marked as a replay",
          wait_until(lambda: any(f.get(capture.REPLAY_KEY) for f in bus.on(FRAME_CHANNEL))))
    try:
        controller.record()
        check("recording is refused while a capture plays", False, "no error")
    except RuntimeError:
        check("recording is refused while a capture plays", not controller.recording)
    player = controller.player
    controller.stop_playback()
    check("stop ends the player and brings the live telemetry back",
          not controller.playing and not player.alive() and live.is_running and live.starts == 1,
          (controller.playing, player.alive(), live.is_running, live.starts))

    idle = FakeService(running=False)
    quiet = capture.CaptureController(FakeBus(), idle, folder=tmp)
    quiet.play(recorded)
    quiet.stop_playback()
    check("stop leaves the live telemetry off when it was not running before Play",
          not idle.is_running and idle.starts == 0)

    switching = FakeService(running=True)
    again = capture.CaptureController(FakeBus(), switching, folder=tmp)
    again.play(recorded)
    first_player = again.player
    again.play(write_capture(tmp, "other.jsonl"))
    check("playing another capture ends the first player and keeps the live telemetry off",
          wait_until(lambda: not first_player.alive()) and again.playing and not switching.is_running)
    again.stop_playback()
    check("... and stop still brings the live telemetry back",
          switching.is_running and switching.starts == 1, switching.starts)

    taping = FakeService(running=True)
    tape = capture.CaptureController(FakeBus(), taping, folder=tmp)
    tape.record()
    tape.play(recorded)
    check("playing ends a recording first", not tape.recording and tape.playing)
    tape.stop_playback()

    kept = FakeService(running=True)
    unreadable = capture.CaptureController(FakeBus(), kept, folder=tmp)
    try:
        unreadable.play(Path(tmp) / "missing.jsonl")
        check("a capture that cannot be read changes nothing", False, "no error")
    except OSError:
        check("a capture that cannot be read changes nothing",
              not unreadable.playing and kept.is_running and kept.stops == 0)

    # Final review: a capture without frames (the replay tool's <capture>.sent.jsonl
    # sits in captures\ too) and a file that is not text are refused up front.
    untouched = FakeService(running=True)
    refusing = capture.CaptureController(FakeBus(), untouched, folder=tmp)
    try:
        refusing.play(write_capture(tmp, "empty.jsonl", count=0))
        check("a capture without frames is refused before anything changes", False, "no error")
    except ValueError as exc:
        check("a capture without frames is refused before anything changes",
              not refusing.playing and untouched.is_running and untouched.stops == 0 and "no frames" in str(exc),
              str(exc))
    binary = Path(tmp) / "binary.jsonl"
    binary.write_bytes(b"\xff\xfe\x00 not a capture\n")
    try:
        refusing.play(binary)
        check("a file that is not text is refused before anything changes", False, "no error")
    except ValueError:
        check("a file that is not text is refused before anything changes",
              not refusing.playing and untouched.is_running and untouched.stops == 0)

    leaving = FakeService(running=True)
    closing = capture.CaptureController(FakeBus(), leaving, folder=tmp)
    closing.play(recorded)
    closing_player = closing.player
    closing.close()
    check("closing the app ends the player without starting the live telemetry",
          not closing.playing and not closing_player.alive() and not leaving.is_running and leaving.starts == 0)
    taped = capture.CaptureController(FakeBus(), FakeService(running=False), folder=tmp)
    taped.record()
    taped.close()
    check("closing the app closes a recording", not taped.recording)

# Review items 51 and 52: the pause race, and a failed final write on Stop.
import threading

race_bus = FakeBus()
race = capture.CapturePlayer(race_bus, [(0.0, frame(1)), (0.1, frame(2))], "tape.jsonl")
entered = threading.Event()
release = threading.Event()
status_thread = threading.Thread(target=race._status, kwargs={"force": True})
# Block only the status thread's call: pause()'s own must run free, or the
# race is a coin toss (review item 62).
race._status_hook = lambda: (entered.set(), release.wait(5.0)) \
    if threading.current_thread() is status_thread else None
status_thread.start()
check("the status hook blocks inside the lock", entered.wait(5.0))
pause_thread = threading.Thread(target=race.pause)
pause_thread.start()
time.sleep(0.05)  # pause() must still be waiting for the lock
check("pause waits for the lock the status thread holds", pause_thread.is_alive())
release.set()
status_thread.join(5.0)
pause_thread.join(5.0)
race_states = race_bus.on(PLAYBACK_CHANNEL)
check("pause wins the race for the last published state",
      race_states and race_states[-1]["state"] == "paused"
      and any(s["state"] == "playing" for s in race_states), race_states)

with tempfile.TemporaryDirectory() as tmp:
    rec = capture.CaptureRecorder(FakeBus(), folder=tmp)
    rec.start()

    class BadClose:
        def write(self, _line):
            pass

        def close(self):
            raise OSError("disk full")

    rec._handle = BadClose()
    rec.stop()
    check("a failed final write is kept in the error, not silent",
          bool(rec.error) and "disk full" in rec.error, rec.error)
    class BadWrite:
        def write(self, _line):
            raise OSError("write boom")

        def close(self):
            raise OSError("disk full")

    rec2 = capture.CaptureRecorder(FakeBus(), folder=tmp)
    rec2.start()
    rec2._handle = BadWrite()
    rec2._on_frame(types.SimpleNamespace(content={"header": {"sequence": "1"}}))
    check("the write failure keeps its cause when the close fails too (item 64)",
          rec2.error == "write boom", rec2.error)
    rec2.stop()

with tempfile.TemporaryDirectory() as tmp:
    huge = Path(tmp) / "huge.jsonl"
    # A JSON integer of hundreds of digits: float(int) raises OverflowError.
    huge.write_text(json.dumps({"t": 1.0, "frame": frame(1)}) + "\n"
                    + json.dumps({"t": int("9" * 400), "frame": frame(2)}) + "\n", encoding="utf-8")
    records = capture.load_capture(huge)
    check("a hundreds-of-digits t is skipped, not fatal (item 59)",
          len(records) == 1 and records[0][0] == 1.0, len(records))

# The telemetry switch flipped while a capture plays decides what Stop brings
# back (plan 4's final review): CaptureController.resume_live.
for _before, _wanted in ((True, False), (False, True)):
    with tempfile.TemporaryDirectory() as tmp:
        _service = FakeService(running=_before)
        _controller = capture.CaptureController(FakeBus(), _service, folder=tmp)
        _controller.resume_live = True  # outside a playback: no effect
        _idle = _controller.resume_live
        _controller.play_records([(0.0, frame(1)), (0.05, frame(2))], "x.jsonl")
        check(f"resume_live starts as 'it ran before Play' (ran: {_before})", _controller.resume_live is _before,
              _controller.resume_live)
        _controller.resume_live = _wanted
        _controller.stop_playback()
        check(f"Stop follows the switch flipped during the playback (ran: {_before}, switch: {_wanted})",
              _service.is_running is _wanted, _service.is_running)
        check("outside a playback resume_live stays False", _idle is False and _controller.resume_live is False,
              (_idle, _controller.resume_live))
        _controller.close()

# What only the Game.log says, and the /showlocations, in the capture (2026-12-30, user: "hay que
# registrar en log las cosas que sacamos del log, como el casco y demas").
from helpers.core.channels import GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL, POINT_CHANNEL  # noqa: E402


def said(on=True, title="A job"):
    """As GameLogService.seen gives it."""
    return {"helmet": {"on": on, "where": ""}, "active": [], "ended": None, "mission": {"title": title, "objectives": []}}


def lines_of(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


with tempfile.TemporaryDirectory() as tmp:
    log_bus, now, state, asked = FakeBus(), [100.0], [said()], []

    def ask():
        asked.append(now[0])
        if isinstance(state[0], Exception):
            raise state[0]
        return state[0]

    keeper = capture.CaptureController(log_bus, types.SimpleNamespace(is_running=False), folder=tmp)
    keeper.recorder._clock = lambda: now[0]
    keeper.hears(ask)
    where = keeper.record()

    def heard(at, sequence):
        now[0] = at
        log_bus.publish(FRAME_CHANNEL, frame(sequence))

    heard(100.0, 1)
    heard(100.5, 2)
    check("the log is asked at most once a second", asked == [100.0], asked)
    heard(101.1, 3)
    state[0] = said(on=False)
    heard(102.2, 4)
    log_bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "A"})
    log_bus.publish(POINT_CHANNEL, {"at": 110.0, "point": (1.0, 2.0, 3.0), "heard": 50.0, "game": True})  # by the clock of the frames, which is this PC's
    log_bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "B", "_replay": True})
    log_bus.publish(POINT_CHANNEL, {"at": 51.0, "point": (1.0, 2.0, 3.0), "_replay": True})
    for at, answer in ((103.3, None), (104.4, RuntimeError("the reader is going")), (105.5, said(on=False))):
        state[0] = answer
        heard(at, 5)
    _path, count = keeper.stop_recording()
    log_bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "C"})
    log_bus.publish(POINT_CHANNEL, {"at": 52.0, "point": (1.0, 2.0, 3.0)})
    lines = lines_of(where)
    check("the state of the log is written at the start and when it changes, and never twice alike",
          [(line["t"], line["seen"]["helmet"]["on"]) for line in lines if "seen" in line] == [(100.0, True), (102.2, False)], lines)
    check("... whole", [line for line in lines if "seen" in line][:1] == [{"t": 100.0, "seen": said()}], lines[:2])
    check("an event of the log is a line, a played one is not",
          [line for line in lines if "log" in line] == [{"t": 102.2, "log": {"kind": "kill", "text": "A"}}], lines)
    check("a showlocation is a line with the moment of its reading",
          [line for line in lines if "point" in line] == [{"t": 50.0, "point": [1.0, 2.0, 3.0]}], lines)
    check("the frames go on when the log is not read or fails, and they alone are counted",
          count == 7 and sum("frame" in line for line in lines) == 7, (count, len(lines)))
    check("stopping leaves nobody listening", log_bus._subscribers == {}, log_bus._subscribers)

with tempfile.TemporaryDirectory() as tmp:
    twice = capture.CaptureRecorder(FakeBus(), folder=tmp, clock=lambda: 7.0)
    twice.log = said
    for number in (1, 2):
        where = twice.start()
        twice._bus.publish(FRAME_CHANNEL, frame(number))
        twice.stop()
    check("the next recording has the state at its start too", any("seen" in line for line in lines_of(where)), lines_of(where))

# ... and back out of it. The frames come apart from the rest: whoever reads frames sees no change.
import logging  # noqa: E402


class Heard(logging.Handler):
    def __init__(self):
        super().__init__()
        self.said = []

    def emit(self, record):
        self.said.append(record.getMessage())


def write_lines(folder, name, entries, end=""):
    path = Path(folder) / name
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries) + end, encoding="utf-8")
    return path


JOB = {"id": "m", "contract": "", "title": "A job", "objectives": [{"text": "Go", "state": "pending", "optional": False}]}
WRONG = [{"helmet": {}}, {"helmet": {"on": True}}, {"active": [{}]}, {"active": [{**JOB, "title": 3}]}, {"active": [{**JOB, "objectives": [{"text": "Go"}]}]},
         {"ended": {"title": "A job"}}, {"mission": {"title": "A job"}}, {"mission": {"title": "A job", "objectives": [["Go"]]}}]  # each would break a screen
with tempfile.TemporaryDirectory() as tmp:
    listener = Heard()
    good = {**said(), "active": [JOB], "ended": {"title": "Old", "how": "failed"}, "mission": {"title": "A job", "objectives": [["Go", True]]}}
    check("a whole state of the log is taken as it is", capture.read_capture(write_lines(tmp, "good.jsonl", [{"t": 1.0, "seen": good}])).says == [(1.0, "seen", good)])
    capture.log.addHandler(listener)
    whole = write_lines(tmp, "whole.jsonl", [
        {"t": 1.0, "frame": frame(1)}, {"t": 1.0, "seen": said()}, {"t": 2.0, "log": {"kind": "kill", "text": "A"}},
        {"t": 2.0, "frame": frame(2)}, {"t": 1.5, "point": [1.0, 2.0, 3.0]}])
    read = capture.read_capture(whole)
    check("a capture gives its frames, and apart what else it says, by its moment",
          [t for t, _frame in read.records] == [1.0, 2.0]
          and read.says == [(1.0, "seen", said()), (1.5, "point", (1.0, 2.0, 3.0)), (2.0, "log", {"kind": "kill", "text": "A"})], read.says)
    check("load_capture gives the frames alone, and calls no line unreadable",
          capture.load_capture(whole) == read.records and listener.said == [], listener.said)
    bad = write_lines(tmp, "bad.jsonl", [
        {"t": 1.0, "frame": frame(1)}, {"t": 1.1, "seen": ["helmet"]}, {"t": 1.1, "seen": {"helmet": True, "active": [], "ended": None, "mission": None}},
        {"t": 1.1, "seen": {"helmet": None}}, *({"t": 1.1, "seen": {**said(), **wrong}} for wrong in WRONG), {"t": 1.1, "log": {"kind": "kill"}}, {"t": 1.1, "point": [1.0, 2.0]},
        {"t": 1.1, "point": [1.0, 2.0, float("nan")]}, {"t": 1.1, "point": "abc"}, {"t": float("nan"), "log": {"kind": "kill", "text": "B"}},
        {"t": 1.2, "log": {"kind": "kill", "text": "C"}}], end='{"t": 3.0, "seen": {"hel')
    read = capture.read_capture(bad)
    check("what is not as it should be is left out, and the rest stays",
          len(read.records) == 1 and read.says == [(1.2, "log", {"kind": "kill", "text": "C"})], read.says)
    check("... and is said", len(listener.said) == 1 and f"skipped {9 + len(WRONG)}" in listener.said[0], listener.said)
    old = capture.read_capture(write_capture(tmp, "old.jsonl"))
    check("a capture of before has nothing else to say", old.says == [] and len(old.records) == 5)
    capture.log.removeHandler(listener)

SAYS = [(0.0, "seen", said(title="One")), (10.0, "log", {"kind": "kill", "text": "early"}), (20.0, "seen", said(on=False, title="Two")),
        (25.0, "point", (1.0, 2.0, 3.0)), (50.0, "log", {"kind": "kill", "text": "late"}), (55.0, "seen", said(title="Two"))]
long_tape = [(0.0, frame(1)), (30.0, frame(2)), (60.0, frame(3))]
bus = FakeBus()
teller = capture.CapturePlayer(bus, long_tape, "tape.jsonl", SAYS)
teller.pause()
teller.play()
wait_until(lambda: bus.on(GAMELOG_MISSION_CHANNEL))
check("at the start it has the state of that moment", teller.seen == said(title="One"), teller.seen)
check("... and says its mission, marked", bus.on(GAMELOG_MISSION_CHANNEL) == [{"mission": said(title="One")["mission"], "_replay": True}], bus.on(GAMELOG_MISSION_CHANNEL))
order = [channel for channel, _content in bus.published]
check("... which is said before the frame: paused, no other comes to put it right", order.index(POINT_CHANNEL) < order.index(FRAME_CHANNEL), order)
check("... and that no reading of before holds", bus.on(POINT_CHANNEL) == [{"point": None, "_replay": True}], bus.on(POINT_CHANNEL))
bus.published.clear()
teller.seek(45.0)
wait_until(lambda: bus.on(GAMELOG_MISSION_CHANNEL))
check("a jump takes the last state before it", teller.seen == said(on=False, title="Two") and bus.on(GAMELOG_MISSION_CHANNEL)[-1]["mission"]["title"] == "Two", teller.seen)
check("... and says nothing of what was jumped over", bus.on(GAMELOG_CHANNEL) == [] and bus.on(POINT_CHANNEL) == [{"point": None, "_replay": True}], bus.published)
teller.seek(1.0)
check("a jump back takes the earlier one", wait_until(lambda: teller.seen == said(title="One")), teller.seen)
teller.stop()

bus = FakeBus()
walker = capture.CapturePlayer(bus, long_tape, "tape.jsonl", SAYS)
walker._publish(seed=True)
bus.published.clear()
walker._advance()
check("on the way each thing is said once, in its order, after its frame",
      [(channel, content) for channel, content in bus.published if channel != PLAYBACK_CHANNEL][1:] == [
          (GAMELOG_CHANNEL, {"kind": "kill", "text": "early", "_replay": True}),
          (GAMELOG_MISSION_CHANNEL, {"mission": said(title="Two")["mission"], "_replay": True}),
          (POINT_CHANNEL, {"at": 25.0, "point": (1.0, 2.0, 3.0), "_replay": True})]
      and bus.published[0][0] == FRAME_CHANNEL and walker.seen == said(on=False, title="Two"), bus.published)
bus.published.clear()
walker._advance()
check("... the mission only when it is another", bus.on(GAMELOG_MISSION_CHANNEL) == []
      and [event["text"] for event in bus.on(GAMELOG_CHANNEL)] == ["late"] and walker.seen == said(title="Two"), bus.published)

tail_bus = FakeBus()
tail = capture.CapturePlayer(tail_bus, [(0.0, frame(1)), (1.0, frame(2))], "tail.jsonl", [(1.4, "log", {"kind": "kill", "text": "last"})])
tail._publish(seed=True)
tail._advance()
check("what came after the last frame is said with it", [event["text"] for event in tail_bus.on(GAMELOG_CHANNEL)] == ["last"], tail_bus.on(GAMELOG_CHANNEL))
silent = capture.CapturePlayer(FakeBus(), long_tape, "old.jsonl")
silent._publish(seed=True)
check("a capture of before has no state", silent.seen is None, silent.seen)

with tempfile.TemporaryDirectory() as tmp:
    whole = write_lines(tmp, "whole.jsonl", [{"t": 1.0, "frame": frame(1)}, {"t": 1.0, "seen": said()}, {"t": 60.0, "frame": frame(2)}])
    owner = capture.CaptureController(FakeBus(), FakeService(running=False), folder=tmp)
    check("the controller has no state while nothing plays", owner.seen is None)
    owner.play(whole)
    check("... the capture's while one does", wait_until(lambda: owner.seen == said()), owner.seen)
    owner.stop_playback()
    check("... and none after Stop", owner.seen is None)
    owner.close()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
