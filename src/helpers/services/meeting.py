"""A place to meet: the spot this PC's group is told to meet at, while it is in one.

A meeting is a spot and the moment it was set, by its author's clock (plan
2026-12-27-meeting, design section 6). It travels inside each state of its
author — helpers.realtime.payload carries Meet, meet_payload and read_meet,
the one home of the value — and it goes with their row: the server needs
nothing new. The window's thread sets it (set, clear), the bridge's sends it
(told), and that one and the membership's say of the group (entered): a group
that ends while the button is being pressed takes the meeting with it.

One each, in a group and not in Everyone, as the orders: a new one replaces
one's own, the same place again takes it away, another group than the last
one takes it away, and so does leaving. Nothing here touches wx, the game or
the log; the clock is the one it is given, for the tests.
"""

import threading
import time

from ..realtime.payload import Meet, meet_payload

NOT_IN_GROUP = "only in a group"  # why the button of a place says so: it is not in Everyone


class Meeting:
    """One for the whole app; the bridge carries it while a session runs."""

    def __init__(self, clock=time.time):
        self._clock = clock
        self._lock = threading.Lock()  # the group and the meeting change together
        self._group = None  # the last group it was told of, None until one is told
        self._meet = None   # the meeting, or None

    @property
    def allowed(self) -> bool:
        """Whether one may set a meeting: in a group, not in Everyone."""
        return bool(self._group)

    @property
    def meet(self):
        """My meeting, a Meet, or None."""
        return self._meet

    def entered(self, group_id):
        """This PC is in that group now; "" is none, or Everyone. Another group
        than the last one takes the meeting away."""
        group_id = group_id or ""
        with self._lock:
            if group_id != self._group:
                self._group, self._meet = group_id, None

    def set(self, spot) -> str:
        """The meeting at `spot`: "" when done, else why not. The same place
        again takes it away."""
        group = self._group
        at = self._clock() if group else 0.0
        with self._lock:
            if not group or group != self._group:
                return NOT_IN_GROUP
            again = self._meet is not None and self._meet.spot == spot
            self._meet = None if again else Meet(spot, at)
        return ""

    def clear(self):
        """Take the meeting away, whatever the group is."""
        with self._lock:
            self._meet = None

    def told(self) -> dict:
        """What goes with one's own state: the meeting as it travels, or nothing."""
        meet = self._meet  # the window's thread may take it away at this very moment
        return {} if meet is None else {"meet": meet_payload(meet)}
