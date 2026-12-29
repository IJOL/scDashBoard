r"""How often one's own state goes to the group (plan 2026-12-25-orders-group,
Task 1; review item 321).

A state goes out when others would see something new in it, once a second at
most (the setting), and what cannot wait (the status, the lock) goes at once.
How many pilots there are makes no difference: our server counts what comes to
it, twenty for one, and nothing of what it gives out.

Plain functions and one class: no thread, no bus, no clock of its own — the
time comes as `now`. The bridge (helpers.realtime.bridge) owns the loop that
asks `due` and says `sent`; nobody here knows the group.
"""

import random

# What others would notice in a state, and what they would not: a change of
# no more than the tolerance is not worth a message. The hull and each
# shield face, the health; in the combat part the boost and the speed (the
# larger of 10 and 5 % of the speed before), and on foot the oxygen. Anything else — a new mission,
# place, shard, alarm, mode, countermeasures, side hit, a key of another
# version — goes however small its difference. The time a state was sent at
# says nothing.
HULL_TOL = 0.02
FACE_TOL = 0.02
HEALTH_TOL = 1.0
BOOST_TOL = 0.1
SPEED_TOL_MIN = 10.0
SPEED_TOL_PCT = 0.05
OXYGEN_TOL = 4

# What cannot wait: trouble, each worse than the one before. That it is over can:
# in a fight one is hit for a second and not the next, and telling both at once
# doubles what one sends (a recorded fight, 2026-12-26).
TROUBLE = {"UNDER FIRE": 1, "MISSILE": 2, "DISABLED": 3, "DOWN": 4}

# The waits of the Pace: what cannot wait goes at once, but not quicker than
# URGENT_EVERY_S apart; with nothing new one state still goes every STILL_EVERY_S, so the
# group knows one is there; and each wait is JITTER shorter or longer at
# random, so that who starts together does not go on together.
URGENT_EVERY_S = 1.0
STILL_EVERY_S = 10.0
JITTER = 0.15


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _near(before, after, tolerance) -> bool:
    """Whether two values are close enough that nobody would notice: both
    numbers within `tolerance`; anything else, they must be equal."""
    if _number(before) and _number(after):
        return abs(before - after) <= tolerance
    return before == after


def _faces_differs(before, after) -> bool:
    """The shield faces: each within its tolerance, or a different number of
    them is something new."""
    if not isinstance(before, (list, tuple)) or not isinstance(after, (list, tuple)):
        return before != after
    if len(before) != len(after):
        return True
    return any(not _near(x, y, FACE_TOL) for x, y in zip(before, after))


def _combat_differs(before, after) -> bool:
    """The combat part: the boost, the speed and the oxygen within their tolerances,
    and anything else of it (the mode, the countermeasures, the alarms, the side
    hit, the lock, and on foot the EVA, the air, the crew and the health's ceiling) however small.
    A state without a combat part against one with it is something new, and
    nothing raises."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return before != after
    if not _near(before.get("boost"), after.get("boost"), BOOST_TOL) or not _near(before.get("oxygen"), after.get("oxygen"), OXYGEN_TOL):
        return True
    speed_before, speed_after = before.get("speed"), after.get("speed")
    if _number(speed_before) and _number(speed_after):
        if abs(speed_after - speed_before) > max(SPEED_TOL_MIN, SPEED_TOL_PCT * abs(speed_before)):
            return True
    elif speed_before != speed_after:
        return True
    for key in set(before) | set(after):
        if key not in ("boost", "speed", "oxygen") and before.get(key) != after.get(key):
            return True
    return False


def differs(before: dict, after: dict) -> bool:
    """Whether others would see something new in `after` against `before`:
    the tolerances above, and any difference else. The time a state was sent
    at says nothing."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return before != after
    kept_before = {k: v for k, v in before.items() if k != "timestamp"}
    kept_after = {k: v for k, v in after.items() if k != "timestamp"}
    if kept_before == kept_after:
        return False
    if not _near(kept_before.get("hull"), kept_after.get("hull"), HULL_TOL):
        return True
    if _faces_differs(kept_before.get("faces"), kept_after.get("faces")):
        return True
    if not _near(kept_before.get("health"), kept_after.get("health"), HEALTH_TOL):
        return True
    if _combat_differs(kept_before.get("combat"), kept_after.get("combat")):
        return True
    for key in set(kept_before) | set(kept_after):
        if key not in ("hull", "faces", "health", "combat") and kept_before.get(key) != kept_after.get(key):
            return True
    return False


def _lock(state) -> bool:
    combat = state.get("combat")
    return isinstance(combat, dict) and combat.get("lock") is True


def urgent(before: dict, after: dict) -> bool:
    """What cannot wait: worse trouble than what the others know of (under fire, a
    missile, disabled, down), that somebody has the ship targeted now, or a meeting
    the others do not know: one with a moment they have not seen (plan 2026-12-27-meeting)."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    worse = TROUBLE.get(after.get("status"), 0) > TROUBLE.get(before.get("status"), 0)
    meet = after.get("meet")
    return worse or (_lock(after) and not _lock(before)) or (meet is not None and meet != before.get("meet"))


class Pace:
    """When one's own state goes out. Due when: nothing has been sent yet (the
    first one at once); a `hurry` is due (somebody has come, whatever has
    changed); it is urgent and URGENT_EVERY_S have passed since the last
    state; it differs and `base` has passed (each wait this one's own JITTER
    shorter or longer); or STILL_EVERY_S have passed with nothing new. Plain: the loop brings the state and the `now`, and says
    what went with `sent`."""

    def __init__(self, base: float, rnd=random.random):
        self._base = float(base)
        self._rnd = rnd
        self._last = None       # the state last sent
        self._sent_at = None    # when it went (monotonic)
        self._factor = 1.0      # this wait's random shortening or lengthening
        self._hurry_at = None   # one more state at that time, whatever has changed

    def due(self, state, now: float) -> bool:
        if self._sent_at is None:
            return True  # the first one at once
        if self._hurry_at is not None and now >= self._hurry_at:
            return True
        waited = now - self._sent_at
        if self._last is not None:
            if urgent(self._last, state) and waited >= URGENT_EVERY_S:
                return True
            if differs(self._last, state) and waited >= self._base * self._factor:
                return True
        return waited >= STILL_EVERY_S

    def sent(self, state, now: float):
        """This state went at `now`: the next wait is measured from it, and
        one's own JITTER shorter or longer at random. Who had come already has
        it, so nothing more is owed to them."""
        self._last = state
        self._sent_at = now
        self._factor = 1.0 - JITTER + 2.0 * JITTER * self._rnd()
        self._hurry_at = None

    def hurry(self, at: float):
        """One more state at `at`, whatever has changed: somebody has come
        and is waiting to see everybody. The soonest of several is enough."""
        self._hurry_at = at if self._hurry_at is None else min(self._hurry_at, at)
