r"""The server's clock for the moments of the orders.

An order says when, by the server's milliseconds; the PC's own clock may be wrong by
minutes or jump while playing. Each app asks the server a few times, keeps the quickest
round trip -- the offset of the server's milliseconds from a monotonic timer, taken at
its middle -- and works its moments from that timer alone. It never looks at the PC's
clock: `timer` is all it has.

A measure taken while the connection is busy one way (somebody streaming) can be wrong
by half a second, and must not take the place of a good one. But two counters drift
apart, so what is known is worth a little less each second.
"""

import math
import time


DRIFT_MS = 0.05  # in each second: fifty millionths, what a cheap quartz may do


class ServerClock:
    """How far the server's milliseconds are from `timer`, from the quickest round
    trip. Before it is asked for, nothing is known; a server that does not answer
    leaves what was known."""

    def __init__(self, timer=time.perf_counter):
        self._timer = timer
        self._offset_ms = None
        self._error_ms = None
        self._known_at = 0.0

    def now_ms(self):
        """The server's milliseconds now, or None when nothing was ever measured."""
        if self._offset_ms is None:
            return None
        return self._timer() * 1000 + self._offset_ms

    @property
    def error_ms(self):
        """What `now_ms` may be wrong by: half of the round trip it comes from, and the
        drift since."""
        if self._error_ms is None:
            return None
        return self._error_ms + (self._timer() - self._known_at) * DRIFT_MS

    def measure(self, ask, tries: int = 8) -> bool:
        """Ask the server `tries` times (`ask` gives its milliseconds); keep the
        quickest round trip's middle as the offset, and half of it as the error,
        unless what is known is better. Whether something was kept."""
        best = None
        for _ in range(tries):
            began = self._timer()
            try:
                answer = ask()
            except Exception:
                continue  # no answer this time: what was known stays
            ended = self._timer()
            if isinstance(answer, bool) or not isinstance(answer, (int, float)) or not math.isfinite(answer):
                continue  # an answer that is no time is no answer
            rtt = (ended - began) * 1000
            if best is None or rtt < best[0]:
                best = (rtt, answer - (began * 1000 + rtt / 2))
        if best is None or self._error_ms is not None and best[0] / 2 > self.error_ms:
            return False
        self._offset_ms, self._error_ms, self._known_at = best[1], best[0] / 2, self._timer()
        return True
