"""Every change of the player's money, with its moment, in a file of this PC (helpers.services.money).

The game's telemetry has the balance and its log has no payment at all: a sale that is paid twice, or
not at all, can only be told with this. `telemetry.money` switches it on; it is off at first. The file
is money.csv, beside the config; it is never sent anywhere, and a capture that plays writes nothing.
"""

import csv
import logging
import time
from pathlib import Path

from ..core.channels import FRAME_CHANNEL
from ..overlay.state import money
from .capture import REPLAY_KEY

log = logging.getLogger(__name__)

KEY = "telemetry.money"
FILE = "money.csv"


class MoneyLog:
    def __init__(self, bus, config, folder, clock=time.time):
        self._bus, self._config, self._path, self._clock = bus, config, Path(folder) / FILE, clock
        self._last = None
        self._subscription = None

    def start(self):
        if self._subscription is None:
            self._subscription = self._bus.subscribe(FRAME_CHANNEL, self._on_frame)

    def stop(self):
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None

    def _on_frame(self, message):
        frame = message.content
        if not isinstance(frame, dict) or frame.get(REPLAY_KEY) or not self._config.get(KEY, False):
            self._last = None
            return
        actor = frame.get("actor")
        state = actor.get("state") if isinstance(actor, dict) else None
        now = money(state.get("uec_balance")) if isinstance(state, dict) else None
        if now is None:
            return
        before, self._last = self._last, now
        if before is not None and now != before:
            self._write(now - before, now)

    def _write(self, change, balance):
        at = self._clock()
        try:
            new = not self._path.exists()
            with open(self._path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as out:
                rows = csv.writer(out, delimiter=";")
                if new:
                    rows.writerow(["local", "utc", "change", "balance"])
                rows.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)) + f".{int(at % 1 * 1000):03d}",
                               time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(at)), change, balance])
        except OSError as exc:  # open in a spreadsheet, most likely
            log.warning("the change of money was not written: %s", type(exc).__name__)
