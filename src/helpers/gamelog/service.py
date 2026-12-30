"""Follow Game.log and publish the residual events on the message bus.

A daemon thread tails the file by byte offset (the spike's approach: seek
to the last stored offset, read up to the last complete newline, parse),
detects rotation by a shrinking size (the game started again), and
publishes one message per event on GAMELOG_CHANNEL as
``{"kind": ..., "text": ...}``. Publishing is a queue put, so the worker
never blocks on anything else.

The panel shows the kinds the approved design knows (kill,
ship_destroyed, hangar_queue, hangar_granted); marker events are published
for future UI and ignored by the panel's event line.

For the web panel (2026-12-28) the same lines become events too, as in SCLogAnalyzer (events.py),
and two readers hear them: the helmet and every accepted contract. They publish nothing: `seen()`
gives what they know, to whoever asks.

The file is the Game.log of the install in use (GameEnvironment, resolved
on every poll), so switching between PTU and LIVE needs no restart.
"""

import logging
import threading
import time

from ..core.channels import GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.game_env import GameEnvironment
from .contracts import Contracts
from .events import Detector
from .helmet import Helmet
from .patterns import LogParser, MissionTracker

log = logging.getLogger(__name__)


class GameLogService:
    """One instance per application; owns the tailing thread."""

    def __init__(self, bus, config: ConfigManager | None = None, env=None):
        self._bus = bus
        config = config or ConfigManager.get_instance()
        self._env = env or GameEnvironment(config)
        self._path = None
        self._interval = float(config.get("gamelog.poll_interval_s", 0.5))
        self._stop = threading.Event()
        self._thread = None
        self._parser = LogParser()
        self._mission = MissionTracker()
        self._last_mission = None
        self._detector, self._helmet, self._contracts = Detector(), Helmet(), Contracts()
        self._seeing = threading.Lock()  # seen() is asked from another thread
        self._faults = set()
        self._pos = 0
        self._primed = False   # first poll parses without publishing (item 18)
        self._head = None      # first line of the file: session signature

    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gamelog-tail", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0):
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        self._thread = None

    def seen(self, now=None) -> dict:
        """What only the log says, as it is now: {"helmet", "active", "ended"} (helmet.py and
        contracts.py) and "mission", the last snapshot that was published."""
        now = time.time() if now is None else now
        with self._seeing:
            return {"helmet": self._helmet.look(now), **self._contracts.look(now), "mission": self._last_mission}

    # -- internals -----------------------------------------------------------

    def _from_the_start(self):
        self._pos = 0
        self._parser.reset()
        self._mission.reset()
        with self._seeing:
            for one in (self._detector, self._helmet, self._contracts):
                one.reset()

    def _see(self, line):
        events = self._detector.detect(line)
        if not events:
            return
        with self._seeing:
            self._tell(events)

    def _tell(self, events):
        for name, data in events:
            for reader in (self._helmet, self._contracts):
                try:
                    reader.hear(name, data)
                except Exception as exc:  # something that a patch has changed: the others go on
                    fault = type(reader).__name__, name, type(exc).__name__
                    if fault not in self._faults:
                        self._faults.add(fault)
                        log.warning("the Game.log reader %s failed on %s: %s (said once)", *fault)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.poll()
            except Exception:
                log.exception("gamelog tail failed")
            self._stop.wait(self._interval)

    def poll(self):
        """Read and publish everything appended since the last poll.

        The very first poll parses the existing content without publishing
        it: it still learns the own GEID and the seen markers, but replaying
        the whole old log as fresh events would show stale kills and wrecks
        whenever the app starts mid-session (review item 18). A rotation, a
        restart or a switch to another install is a new game session, and
        its lines are published.
        """
        path = self._env.game_log_path()
        if path is None:
            return  # no install configured
        if path != self._path:
            if self._path is not None:
                # The other game (PTU <-> LIVE) is running now: its log is
                # a different session, read from its start.
                log.info("following %s", path)
                self._head = None
                self._from_the_start()
            self._path = path

        try:
            size = self._path.stat().st_size
        except OSError:
            return  # the game is not installed here, or the log is gone

        head = self._read_head()
        if self._head is not None and head is not None and head != self._head:
            # The game restarted: a new log even when it already grew past
            # the old offset (review item 20).
            self._from_the_start()
        elif size < self._pos:
            # The game started again and rotated the log: start over.
            self._from_the_start()
        self._head = head

        if size == self._pos:
            return
        with open(self._path, "rb") as handle:
            handle.seek(self._pos)
            data = handle.read()
        cut = data.rfind(b"\n") + 1
        if cut <= 0:
            return  # no complete line yet
        self._pos += cut

        publish = self._primed
        self._primed = True
        for raw in data[:cut].split(b"\n"):
            if not raw:
                continue
            line = self._decode(raw)
            self._see(line)
            try:
                events = self._parser.feed(line) + self._mission.feed(line)
            except Exception:
                # One bad line must not lose the rest of the chunk
                # (review item 20).
                log.exception("gamelog line failed to parse; skipped")
                continue
            if publish:
                for kind, text in events:
                    self._bus.publish(GAMELOG_CHANNEL, {"kind": kind, "text": text})

        # The mission snapshot is state, not an event: publish it even on
        # the priming poll, so the mission box knows the current mission
        # at startup instead of waiting for the next notification.
        snapshot = self._mission.snapshot()
        if snapshot != self._last_mission:
            self._last_mission = snapshot
            self._bus.publish(GAMELOG_MISSION_CHANNEL, snapshot)

    def _read_head(self):
        """The first line of the file: build and start time change per session."""
        try:
            with open(self._path, "rb") as handle:
                chunk = handle.read(512)
        except OSError:
            return None
        end = chunk.find(b"\n")
        return chunk[:end] if end != -1 else chunk

    @staticmethod
    def _decode(raw: bytes) -> str:
        """The log is not valid UTF-8 (cp1252 bytes appear in names)."""
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1252", "replace")
