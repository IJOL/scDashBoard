r"""The server's clock for the moments of the orders.

An order says when, by the server's milliseconds; the PC's own clock may be wrong by
minutes or jump while playing. Each app asks the server a few times, keeps the quickest
round trip -- the offset of the server's milliseconds from a monotonic timer, taken at
its middle -- and works its moments from that timer alone. It never looks at the PC's
clock: `timer` is all it has.
"""

import math
import time


class ServerClock:
    """How far the server's milliseconds are from `timer`, from the quickest round
    trip. Before it is asked for, nothing is known; a server that does not answer
    leaves what was known."""

    def __init__(self, timer=time.perf_counter):
        self._timer = timer
        self._offset_ms = None
        self._error_ms = None

    def now_ms(self):
        """The server's milliseconds now, or None when nothing was ever measured."""
        if self._offset_ms is None:
            return None
        return self._timer() * 1000 + self._offset_ms

    @property
    def error_ms(self):
        """Half of the quickest round trip seen: what `now_ms` may be wrong by."""
        return self._error_ms

    def measure(self, ask, tries: int = 8) -> bool:
        """Ask the server `tries` times (`ask` gives its milliseconds); keep the
        quickest round trip's middle as the offset, and half of it as the error.
        Whether anything at all was heard."""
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
        if best is None:
            return False
        self._error_ms = best[0] / 2
        self._offset_ms = best[1]
        return True
