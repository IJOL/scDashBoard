"""What one player measures of how a planet is turned, all know.

The measurements are rows of a table of the group's server (helpers.services.server_tables), one for each
body and place, with nothing of who made them; helpers.atlas.calibration says which are good enough to
send, and which one is believed. They are asked for on connecting and every half hour, in the thread of
helpers.services.locations. Nothing of them is logged.
"""

import logging
import time

from .server_tables import NotDone

log = logging.getLogger(__name__)

TABLE = "calibration"
COLUMNS = ("key", "body", "place", "degrees", "at", "error", "hand", "build")
EVERY_S = 1800.0
AGAIN_S = 120.0     # after one that failed
MANY = 50           # rows in one call


class CalibrationSync:
    def __init__(self, calibration, tables, clock=time.time):
        self._calibration, self._tables, self._clock = calibration, tables, clock
        self._next = 0.0     # when it is to be asked for
        self._rows = None    # what the table has, None until it is known
        self._failed = ""    # what the log knows already

    def step(self):
        """What there is to do now. It waits for the server."""
        now = self._clock()
        try:
            if now >= self._next:
                self._next, self._rows = now + AGAIN_S, None
                rows = self._tables.call("GET", TABLE, {"select": ",".join(COLUMNS), "order": "id.desc", "limit": 1000})
                if not isinstance(rows, list):
                    return
                self._rows, self._next = [row for row in rows if isinstance(row, dict)], now + EVERY_S
                if self._rows:  # an empty table, or none, says nothing: what was brought before stays, for the app has none of its own
                    self._calibration.others(self._rows, now)
            if self._rows is None:
                return
            better = [dict(one._asdict(), key=one.key) for one in self._calibration.to_send(self._rows, now)][:MANY]
            if better:
                better = [{column: one[column] for column in COLUMNS} for one in better]
                rows, self._rows = self._rows, None  # if it is refused, not again until it is asked for
                self._tables.call("POST", TABLE, {"on_conflict": "key"}, better)
                sent = {one["key"] for one in better}
                self._rows = better + [row for row in rows if row.get("key") not in sent]
            self._failed = ""
        except NotDone as why:
            if str(why) != self._failed:
                self._failed = str(why)
                log.warning("the calibration could not be shared: %s", why)
