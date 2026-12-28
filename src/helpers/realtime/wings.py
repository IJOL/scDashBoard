"""The wings of a group: who flies with whom (gutiforall, 2026-12-28).

Whoever created the group puts its pilots in one of WINGS wings, with the names that they give them (a
wing may be the people on foot, or the capital ships), and everybody sees them on the web panel. It is
one more kind of event on the group's channel, `{"type": "wings", "who": {name: number}, "names":
[...]}`, which older apps let pass and which does nothing in anybody's game. It carries all of
it each time, so one that is lost does no harm, and it goes when something changes, a moment after
somebody comes, and every EVERY_S.

The others know who leads by the first that says so: while that pilot is there nobody else is heard.
It is no lock, as the names of the pilots are not: a changed app could say it is somebody else, inside a
group whose password it has. What it could do is to move names on a screen.
"""

import threading

from .chat import clean
from .payload import peer_handle

WINGS_TYPE = "wings"
WINGS = 6
NAME_MAX = 14
PILOTS_MAX = 64
EVERY_S = 30.0
HELLO_S = 1.5   # after somebody comes, for they are not listening yet
WINGS_KEY = "realtime.wings"  # {"group": id, "who": {name: wing}, "names": [...]}: the app may be restarted. The names are
#                              for the next group too

NOT_YOURS = "only who created the group moves people"


def _who(value) -> dict:
    """What came, or was kept, with only what is a name in a wing."""
    if not isinstance(value, dict):
        return {}
    good = {peer_handle(name): wing for name, wing in list(value.items())[:PILOTS_MAX]
            if isinstance(name, str) and name.strip() and type(wing) is int and 1 <= wing <= WINGS}
    return good


def _names(value) -> tuple:
    """The names of the wings, "" for one that has none."""
    value = value if isinstance(value, (list, tuple)) else ()
    return tuple(clean(name)[:NAME_MAX].strip() for name in (*value[:WINGS], *[""] * WINGS)[:WINGS])


class Wings:
    """One for the whole app. The bridge tells it of the group (entered), brings what comes (hear) and
    takes what is to go (due); the panel looks (who, leads) and moves people (put)."""

    def __init__(self, config, owns):
        self._config = config
        self._owns = owns  # whether this PC created that group: owns(group id)
        self._lock = threading.Lock()
        self._group, self._who, self._leads = "", {}, False
        self._names = _names(())
        self._leader = None  # whom the others hear
        self._next = None    # when it goes again, by the bridge's clock; 0: now; None: there is nothing to say

    @property
    def who(self) -> dict:
        return self._who

    @property
    def names(self) -> tuple:
        return self._names

    @property
    def leads(self) -> bool:
        return self._leads

    def entered(self, group_id):
        """This PC is in that group now; "" is none, or Everyone, which has no wings."""
        group_id = group_id or ""
        with self._lock:
            if group_id == self._group:
                return
            self._group, self._leader, self._who, self._names, self._next = group_id, None, {}, _names(()), None
            self._leads = bool(group_id) and bool(self._owns(group_id))
            kept = self._config.get(WINGS_KEY, None)
            if self._leads and isinstance(kept, dict):
                self._names = _names(kept.get("names"))
                self._who = _who(kept.get("who")) if kept.get("group") == group_id else {}
                self._next = 0.0 if self._who or any(self._names) else None

    def put(self, names, wing) -> str:
        """These pilots to that wing, or to none with 0: "" when done, else why not."""
        with self._lock:
            if not self._leads:
                return NOT_YOURS
            if type(wing) is not int or not 0 <= wing <= WINGS or not isinstance(names, list):
                return "no such wing"
            who = {**self._who, **{name: wing for name in names[:PILOTS_MAX] if isinstance(name, str)}}
            self._who = _who({name: number for name, number in who.items() if number})
            self._changed()
        return ""

    def name(self, wing, name) -> str:
        """That wing is called so from now on, or by its number with "": "" when done, else why not."""
        with self._lock:
            if not self._leads:
                return NOT_YOURS
            if type(wing) is not int or not 1 <= wing <= WINGS or not isinstance(name, str):
                return "no such wing"
            names = list(self._names)
            names[wing - 1] = name
            self._names = _names(names)
            self._changed()
        return ""

    def _changed(self):
        self._next = 0.0
        self._config.set(WINGS_KEY, {"group": self._group, "who": self._who, "names": list(self._names)})

    def came(self, now):
        """Somebody has come to the group."""
        with self._lock:
            if self._next is not None:
                self._next = min(self._next, now + HELLO_S)

    def due(self, now):
        """The event that has to go now, or None."""
        with self._lock:
            if not self._leads or self._next is None or now < self._next:
                return None
            self._next = now + EVERY_S
            return {"type": WINGS_TYPE, "who": self._who, "names": list(self._names)}

    def hear(self, handle, event, there):
        """What came from `handle`. `there` are the names of who is in the group now."""
        with self._lock:
            if self._leads or not self._group or not isinstance(event.get("who"), dict):
                return
            if self._leader not in (None, handle) and self._leader in there:
                return
            self._leader, self._who, self._names = handle, _who(event["who"]), _names(event.get("names"))
