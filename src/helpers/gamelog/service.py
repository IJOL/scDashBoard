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
"""

import logging
import threading
import time
from pathlib import Path

from ..core.config_utils import ConfigManager
from .patterns import LogParser

log = logging.getLogger(__name__)

GAMELOG_CHANNEL = "gamelog.event"

DEFAULT_PATH = r"E:\Roberts Space Industries\StarCitizen\PTU\Game.log"


class GameLogService:
    """One instance per application; owns the tailing thread."""

    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        config = config or ConfigManager.get_instance()
        self._path = Path(config.get("gamelog.path", DEFAULT_PATH) or DEFAULT_PATH)
        self._interval = float(config.get("gamelog.poll_interval_s", 0.5))
        self._stop = threading.Event()
        self._thread = None
        self._parser = LogParser()
        self._pos = 0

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

    # -- internals -----------------------------------------------------------

    def _run(self):
        while not self._stop.is_set():
            try:
                self.poll()
            except Exception:
                log.exception("gamelog tail failed")
            self._stop.wait(self._interval)

    def poll(self):
        """Read and publish everything new since the last poll."""
        try:
            size = self._path.stat().st_size
        except OSError:
            return  # the game is not installed here, or the log is gone
        if size < self._pos:
            # The game started again and rotated the log: start over.
            self._pos = 0
            self._parser.reset()
        if size == self._pos:
            return
        with open(self._path, "rb") as handle:
            handle.seek(self._pos)
            data = handle.read()
        cut = data.rfind(b"\n") + 1
        if cut <= 0:
            return  # no complete line yet
        self._pos += cut
        for raw in data[:cut].decode("utf-8", "replace").splitlines():
            for kind, text in self._parser.feed(raw):
                self._bus.publish(GAMELOG_CHANNEL, {"kind": kind, "text": text})