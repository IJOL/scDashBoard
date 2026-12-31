"""Captures: recording the telemetry the app receives, and playing it back.

2026-12-19 (user): "la app tiene que tener un modo record y play igual que la
tool que has creado pero integrado en la app principal, grabar y
reproducir". A capture holds one JSON line per frame,
``{"t": <unix seconds>, "frame": {...}}`` — the format of
tools/record_telemetry.py — so the tools and the app play each other's
recordings. The rules shared with tools/replay_server.py live here.

- CaptureRecorder writes every live frame the bus carries to a timestamped
  file; a replayed frame is never recorded.
- What the telemetry does not have goes on lines of its own (2026-12-30, user), each
  with its "t": "seen", what the Game.log says of the helmet, the contracts and the mission
  (GameLogService.seen), at the start and when it changes; "log", an event of the
  Game.log, {"kind", "text"}; and "point", the [x, y, z] of a `/showlocation`.
- CapturePlayer publishes a capture's frames on the frame channel, as the
  game would, with their recorded timing divided by the speed, from the
  first in-game frame; it pauses, seeks and pauses at the end. Every frame
  it publishes carries ``"_replay": true``; its state goes on
  PLAYBACK_CHANNEL. What else the capture says goes on the channel of each thing,
  with the same mark, and `seen` is what the Game.log said at that moment.
- CaptureController stops the live telemetry while a capture plays and
  brings it back on Stop when it ran before; it never records a replay.
"""

import bisect
import copy
import datetime
import json
import logging
import math
import threading
import time
from pathlib import Path
from typing import NamedTuple

from ..core.channels import FRAME_CHANNEL, GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL, PLAYBACK_CHANNEL, POINT_CHANNEL
from ..core.paths import app_dir, is_frozen

log = logging.getLogger(__name__)

REPLAY_KEY = "_replay"
# On a frame to which the telemetry service gave back the details of the tracked contract,
# which the game sends once for each revision: a recording leaves them out again.
KEPT_KEY = "_details_kept"
SPEEDS = (1.0, 2.0, 4.0)
DEFAULT_GAP_S = 0.05      # between two records with the same timestamp
STATUS_EVERY_S = 0.25     # how often the position reaches the time bar
ASK_EVERY_S = 1.0         # how often a recording asks what the Game.log says


# --- the format and the rules shared with the replay tool ------------------------

def captures_dir() -> Path:
    """Where captures go: next to the exe when frozen, the repo's captures/ from source."""
    return app_dir() / "captures" if is_frozen() else app_dir().parent / "captures"


def capture_name(now: datetime.datetime) -> str:
    return now.strftime("%Y%m%d-%H%M%S") + ".jsonl"


class Capture(NamedTuple):
    """What a file has: [(t, frame)], and [(t, kind, value)] by t, for each line that is
    no frame: its kind is one of SAID."""

    records: list
    says: list


def _has(value, **kinds) -> bool:
    """A dict with each of those keys, of its kind."""
    return isinstance(value, dict) and all(isinstance(value.get(key), kind) for key, kind in kinds.items())


def _seen(value):
    """What the Game.log said, as GameLogService.seen gives it, or None when it is not that: the
    screens read all of it without looking."""
    if not _has(value, active=list):
        return None
    helmet, ended, mission = (value.get(key) for key in ("helmet", "ended", "mission"))
    ok = ((helmet is None or _has(helmet, on=bool, where=str))
          and (ended is None or _has(ended, title=str, how=str))
          and (mission is None or _has(mission, title=str, objectives=list)
               and all(isinstance(one, list) and len(one) == 2 and isinstance(one[0], str) for one in mission["objectives"]))
          and all(_has(one, id=str, contract=str, title=str, objectives=list)
                  and all(_has(step, text=str, state=str, optional=bool) for step in one["objectives"]) for one in value["active"]))
    return {"helmet": None, "ended": None, "mission": None, **value} if ok else None


def _event(value):
    return value if isinstance(value, dict) and all(isinstance(value.get(key), str) for key in ("kind", "text")) else None


def _point(value):
    ok = isinstance(value, list) and len(value) == 3 and all(isinstance(one, (int, float)) and math.isfinite(one) for one in value)
    return tuple(value) if ok else None


SAID = {"seen": _seen, "log": _event, "point": _point}  # the kinds of line that are no frame, and what each has


def load_capture(path) -> list:
    """The frames of a capture: [(t, frame)]."""
    return read_capture(path).records


def read_capture(path) -> Capture:
    """All that a capture has. Blank lines, broken JSON (a recording cut
    by a crash ends with a half-written line), lines without a frame or one of SAID, and
    timestamps that are not numbers are skipped."""
    records, says = [], []
    skipped = 0
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    t = float(entry["t"])
                    kind = next((one for one in SAID if one in entry), None) if "frame" not in entry else None
                    if kind is not None:
                        value = SAID[kind](entry[kind]) if math.isfinite(t) else None
                        if value is None:
                            skipped += 1
                        else:
                            says.append((t, kind, value))
                        continue
                    frame = entry["frame"]
                except (ValueError, TypeError, KeyError, OverflowError):
                    # OverflowError: a "t" of hundreds of digits (item 59).
                    skipped += 1
                    continue
                if isinstance(frame, dict):
                    records.append((t, frame))
                else:
                    skipped += 1
    except UnicodeDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not a capture (not UTF-8 text)") from exc
    if skipped:
        log.warning("capture %s: skipped %d unreadable line(s)", Path(path).name, skipped)
    return Capture(records, sorted(says, key=lambda one: one[0]))


def _tracked(frame: dict):
    return ((frame.get("actor") or {}).get("state") or {}).get("tracked_contract")


def seeded_frame(records, index: int) -> dict:
    """Frame `index` as a client connected all along would see it.

    The game sends ActorContract.details only when the revision changes, so a
    replay that starts or jumps mid-capture would show "No mission" until the
    next change. When the frame's tracked contract lacks details, the last
    ones seen before it are copied in (review item 41). Returns a copy when
    it seeds; the records themselves are never changed.
    """
    frame = records[index][1]
    tracked = _tracked(frame)
    if tracked is None or "details" in tracked:
        return frame
    seed = None
    for _t, earlier in records[:index]:
        earlier_tracked = _tracked(earlier) or {}
        if earlier_tracked.get("details"):
            seed = earlier_tracked
    if seed is None:
        return frame
    frame = copy.deepcopy(frame)
    tracked = _tracked(frame)
    tracked["details"] = seed["details"]
    tracked["revision"] = seed.get("revision")
    return frame


def apply_start_offset(records, start_seconds):
    """The tool's --start-seconds: drop the records before the offset and seed
    the first kept one. Returns (records, seeded)."""
    if start_seconds <= 0 or not records:
        return records, False
    base = records[0][0]
    cut = next((i for i, record in enumerate(records) if record[0] - base >= start_seconds), len(records))
    if cut >= len(records):
        return [], False
    first = seeded_frame(records, cut)
    return [(records[cut][0], first)] + records[cut + 1:], first is not records[cut][1]


def first_in_game(records) -> int:
    """Index of the first frame with the game loaded (menus and loading
    skipped), or 0 when the capture has none."""
    return next((i for i, (_t, frame) in enumerate(records)
                 if (frame.get("game") or {}).get("state") == "GAME_STATE_IN_GAME"), 0)


# --- recording ----------------------------------------------------------------------

def as_it_came(frame: dict) -> dict:
    """A live frame as the game sent it. It copies only what it changes: the frame is
    everybody's."""
    if not frame.get(KEPT_KEY):
        return frame
    actor = dict(frame["actor"])
    state = actor["state"] = dict(actor["state"])
    state["tracked_contract"] = {key: value for key, value in state["tracked_contract"].items() if key != "details"}
    return {**{key: value for key, value in frame.items() if key != KEPT_KEY}, "actor": actor}


class CaptureRecorder:
    """Writes every live frame the bus carries to a capture file, and what only the
    Game.log says. `log` gives that (GameLogService.seen), or None while it is not read."""

    def __init__(self, bus, folder=None, clock=time.time, now=datetime.datetime.now):
        self._bus = bus
        self._folder = folder
        self._clock = clock
        self._now = now
        self._lock = threading.Lock()
        self._handle = None
        self._subscriptions = []
        self.log = lambda: None
        self._asked, self._said = None, None  # when the log was asked last, and what is written of it
        self.path = None
        self.frames = 0
        self.error = None

    @property
    def recording(self) -> bool:
        return self._handle is not None

    def start(self) -> Path:
        """Open a new capture and record from now on. Raises OSError when the
        file cannot be created."""
        with self._lock:
            if self._handle is not None:
                return self.path
            folder = Path(self._folder) if self._folder else captures_dir()
            folder.mkdir(parents=True, exist_ok=True)
            # Never overwrite: a second recording in the same second gets -2, -3...
            stem = capture_name(self._now())[:-len(".jsonl")]
            path, number = folder / f"{stem}.jsonl", 2
            while True:
                try:
                    self._handle = open(path, "x", encoding="utf-8")
                    break
                except FileExistsError:
                    path, number = folder / f"{stem}-{number}.jsonl", number + 1
            self.path, self.frames, self.error = path, 0, None
            self._asked, self._said = None, None
        # A disk error closes the file but leaves the subscriptions: reuse them,
        # or each Record after an error would write every frame once more.
        if not self._subscriptions:
            self._subscriptions = [self._bus.subscribe(FRAME_CHANNEL, self._on_frame),
                                   self._bus.subscribe(GAMELOG_CHANNEL, self._on_event),
                                   self._bus.subscribe(POINT_CHANNEL, self._on_point)]
        log.info("recording to %s", self.path)
        return self.path

    def stop(self):
        """Stop recording; returns (path, frames written)."""
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
        self._subscriptions = []
        with self._lock:
            self._close_locked()
            return self.path, self.frames

    def _on_frame(self, message):
        frame = message.content
        if not isinstance(frame, dict) or frame.get(REPLAY_KEY):
            return  # a replay is never recorded
        if self._handle is None:
            return  # nothing to write (e.g. a disk error stopped the recording):
            # no JSON work at all, twenty times a second (review item 329.4)
        now = self._clock()
        self._write({"t": now, "frame": as_it_came(frame)}, frames=1)
        self._ask(now)

    def _ask(self, now):
        """What the Game.log says, when it is another thing than what is written."""
        if self._asked is not None and 0 <= now - self._asked < ASK_EVERY_S:
            return
        self._asked = now
        try:
            said = self.log()
        except Exception as exc:  # the reader may be on its way out: the frames go on
            log.warning("what the Game.log says was not recorded: %s", type(exc).__name__)
            return
        if said is not None and said != self._said:
            self._said = said
            self._write({"t": now, "seen": said})

    def _on_event(self, message):
        event = message.content or {}
        if not event.get(REPLAY_KEY) and self._handle is not None:
            self._write({"t": self._clock(), "log": {"kind": event.get("kind"), "text": event.get("text")}})

    def _on_point(self, message):
        reading = message.content or {}
        if not reading.get(REPLAY_KEY) and self._handle is not None:
            self._write({"t": reading.get("heard", reading["at"]), "point": list(reading["point"])})

    def _write(self, entry, frames=0):
        line = json.dumps(entry, separators=(",", ":"))
        with self._lock:
            if self._handle is None:
                return  # the stop happened between the caller's check and the lock
            try:
                self._handle.write(line + "\n")
                self.frames += frames
            except OSError as exc:
                # The close that follows usually fails with the same error;
                # the first one is the cause worth showing (item 64).
                self.error = self.error or str(exc)
                log.warning("recording stopped: %s", exc)
                self._close_locked()

    def _close_locked(self):
        if self._handle is not None:
            try:
                self._handle.close()
            except OSError as exc:
                # The last buffered lines may never have reached the disk:
                # the window shows this instead of counting them as saved
                # (review item 52). A write failure already stored keeps
                # its cause (item 64).
                self.error = self.error or str(exc)
                log.warning("recording file close failed: %s", exc)
            self._handle = None


# --- playing ------------------------------------------------------------------------

class CapturePlayer:
    """Publishes a capture's frames on the frame channel, as the game would, and with each
    what the capture says (Capture.says) from the frame before it to that one."""

    def __init__(self, bus, records, name: str, says=()):
        self._bus = bus
        self._records = records
        self._says = list(says)
        self._says_at = [t for t, _kind, _value in self._says]
        self._seen = None         # what the Game.log said at this moment, or None
        self._times = [t for t, _frame in records]
        self._name = name
        self._base = records[0][0] if records else 0.0
        self._cond = threading.Condition()
        self._index = first_in_game(records)
        self._speed = 1.0
        self._paused = False
        self._ended = False
        self._stopped = False
        self._seek_to = None      # an index to jump to, set by seek()
        self._thread = None
        self._last_status_at = 0.0
        self._status_hook = None  # test seam: blocks inside the lock (item 51)

    # -- what the controls read ------------------------------------------------

    def duration(self) -> float:
        return self._records[-1][0] - self._base if self._records else 0.0

    def position(self) -> float:
        if not self._records:
            return 0.0
        return self._records[min(self._index, len(self._records) - 1)][0] - self._base

    def speed(self) -> float:
        return self._speed

    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def seen(self) -> "dict | None":
        """What only the Game.log said (GameLogService.seen) at this moment of the capture; None
        when it has none, as those from before 2026-12-30."""
        return self._seen

    def next_delay(self) -> float:
        """Seconds until the next frame at the current speed."""
        if self._index + 1 >= len(self._records):
            return 0.0
        gap = self._records[self._index + 1][0] - self._records[self._index][0]
        return (gap if gap > 0 else DEFAULT_GAP_S) / self._speed

    # -- the controls -------------------------------------------------------------

    def play(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="capture-player", daemon=True)
        self._thread.start()

    def pause(self):
        with self._cond:
            self._paused = True
            self._cond.notify_all()
        self._status(force=True)

    def resume(self):
        with self._cond:
            if self._ended:
                return  # at the end: seek back first
            self._paused = False
            self._cond.notify_all()
        self._status(force=True)

    def set_speed(self, speed: float):
        """1x, 2x or 4x; any other value picks the nearest of them."""
        with self._cond:
            self._speed = min(SPEEDS, key=lambda allowed: abs(allowed - float(speed)))
            self._cond.notify_all()
        self._status(force=True)

    def seek(self, seconds: float):
        """Jump to `seconds` into the capture: the frame that was on screen at
        that moment, the last one recorded at or before it."""
        if not self._records:
            return
        target = self._base + max(0.0, float(seconds))
        index = max(0, bisect.bisect_right(self._times, target) - 1)
        with self._cond:
            self._seek_to = index
            self._cond.notify_all()

    def stop(self):
        with self._cond:
            self._stopped = True
            self._cond.notify_all()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(5.0)

    # -- the thread ---------------------------------------------------------------

    def _run(self):
        if self._records:
            self._publish(seed=True)
        else:
            self._ended = self._paused = True
        while True:
            with self._cond:
                while (self._paused or self._ended) and not self._stopped and self._seek_to is None:
                    self._cond.wait()
                if self._stopped:
                    break
                if self._seek_to is not None:
                    self._index, self._seek_to = self._seek_to, None
                    self._ended = False
                    jumped = True
                else:
                    jumped = False
                    delay = self.next_delay()
            if jumped:
                self._publish(seed=True)
                continue
            with self._cond:
                interrupted = self._cond.wait_for(
                    lambda: self._stopped or self._paused or self._seek_to is not None, timeout=delay)
            if interrupted:
                continue
            self._advance()
        self._status(force=True, state="stopped")

    def _advance(self):
        with self._cond:
            if self._index + 1 >= len(self._records):
                self._ended = self._paused = True
            else:
                self._index += 1
        if self._ended:
            self._status(force=True)
        else:
            self._publish(seed=False)

    def _publish(self, seed: bool):
        frame = seeded_frame(self._records, self._index) if seed else self._records[self._index][1]
        if seed:  # before the frame: paused, no other comes to put right what is drawn with it
            self._tell(POINT_CHANNEL, {"point": None})
        self._bus.publish(FRAME_CHANNEL, dict(frame, **{REPLAY_KEY: True}))
        self._say(seed)
        if self._index + 1 >= len(self._records):
            with self._cond:
                self._ended = self._paused = True
            self._status(force=True)
        else:
            self._status(force=seed)

    def _say(self, seed: bool):
        """What the capture says with the frame that has just gone out. After a jump (`seed`)
        only the state of that moment: what was jumped over is not told."""
        index = self._index
        upto = len(self._says) if index + 1 >= len(self._records) else bisect.bisect_right(self._says_at, self._times[index])
        if seed:
            before = self._says[:bisect.bisect_right(self._says_at, self._times[index])]
            self._seen = next((value for _t, kind, value in reversed(before) if kind == "seen"), None)
            self._tell(GAMELOG_MISSION_CHANNEL, {"mission": (self._seen or {}).get("mission")})
            return
        for t, kind, value in self._says[bisect.bisect_right(self._says_at, self._times[index - 1]):upto]:
            if kind == "log":
                self._tell(GAMELOG_CHANNEL, value)
            elif kind == "point":
                self._tell(POINT_CHANNEL, {"at": t, "point": value})
            else:
                before, self._seen = (self._seen or {}).get("mission"), value
                if value["mission"] != before:
                    self._tell(GAMELOG_MISSION_CHANNEL, {"mission": value["mission"]})

    def _tell(self, channel, content):
        self._bus.publish(channel, {**content, REPLAY_KEY: True})

    def _status(self, force=False, state=None):
        now = time.monotonic()
        if not force and now - self._last_status_at < STATUS_EVERY_S:
            return
        # Deciding and publishing under the condition: pause() and the player
        # thread cannot interleave into a stale last state (review item 51).
        # bus.publish only queues, so holding the lock across it is safe.
        with self._cond:
            self._last_status_at = now
            if state is None:
                state = "paused" if self._paused or self._ended else "playing"
            if self._status_hook is not None:
                self._status_hook()
            self._bus.publish(PLAYBACK_CHANNEL, {
                "state": state, "file": self._name, "position_s": round(self.position(), 3),
                "duration_s": round(self.duration(), 3), "speed": self._speed, "ended": self._ended,
            })


# --- the controller -----------------------------------------------------------------

class CaptureController:
    """Records the live frames, and swaps the live telemetry for a capture
    player and back. The main window drives it; `player` is there for its
    pause, speed and time-bar controls."""

    def __init__(self, bus, service, folder=None):
        self._bus = bus
        self._service = service
        self._recorder = CaptureRecorder(bus, folder)
        self._player = None
        self._resume_live = False  # whether Stop restarts the live telemetry

    @property
    def recording(self) -> bool:
        return self._recorder.recording

    @property
    def recorder(self) -> CaptureRecorder:
        return self._recorder

    def hears(self, log):
        """`log` gives what only the Game.log says (GameLogService.seen), or None: a recording keeps it."""
        self._recorder.log = log

    @property
    def playing(self) -> bool:
        return self._player is not None

    @property
    def player(self):
        return self._player

    @property
    def resume_live(self) -> bool:
        """Whether Stop brings the live telemetry back: decided at the first
        Play (it ran before), and changed while a capture plays by the
        telemetry switch. Outside a playback it stays False."""
        return self._resume_live

    @resume_live.setter
    def resume_live(self, on):
        if self._player is not None:
            self._resume_live = bool(on)

    @property
    def seen(self) -> "dict | None":
        """What only the Game.log said at this moment of the capture that plays, or None."""
        player = self._player
        return player.seen if player is not None else None

    def record(self) -> Path:
        """Start recording. Refused while a capture plays (RuntimeError): a
        replay is never recorded. Raises OSError when the file cannot be made."""
        if self.playing:
            raise RuntimeError("cannot record while a capture plays")
        return self._recorder.start()

    def stop_recording(self):
        """Stop recording; returns (path, frames written)."""
        return self._recorder.stop()

    def play(self, path) -> CapturePlayer:
        """Play a capture instead of the live telemetry. The capture is read
        first, so one that cannot be read (OSError), is not text or holds no
        frames (ValueError) changes nothing. A recording in progress ends; a
        capture already playing is replaced."""
        records, says = read_capture(path)
        if not records:
            # e.g. the replay tool's <capture>.sent.jsonl, which sits in captures\ too
            raise ValueError(f"no frames in {Path(path).name}")
        return self.play_records(records, Path(path).name, says)

    def play_records(self, records, name: str, says=()) -> CapturePlayer:
        """Play already-loaded records: the window loads big captures off the
        main thread (review item 53) and calls this when the load finishes."""
        if not records:
            raise ValueError(f"no frames in {name}")
        if self.recording:
            self.stop_recording()
        if self._player is not None:
            self._player.stop()  # keep the decision taken at the first Play
        else:
            self._resume_live = self._service.is_running
            self._service.stop()
        self._player = CapturePlayer(self._bus, records, name, says)
        self._player.play()
        log.info("playing %s (%d frames)", name, len(records))
        return self._player

    def stop_playback(self):
        """Stop the capture; the live telemetry comes back if it ran before Play."""
        if self._player is None:
            return
        self._player.stop()
        self._player = None
        if self._resume_live:
            self._service.start()
        self._resume_live = False

    def close(self):
        """The app is closing: end a recording and a playback, and leave the
        live telemetry alone (the app stops it next)."""
        # Always stop the recorder: a disk error closes the file but keeps the
        # subscription, and close() must take it away too (review item 329.4).
        # stop() is a no-op when there is nothing recording.
        self.stop_recording()
        if self._player is not None:
            self._player.stop()
            self._player = None
        self._resume_live = False
