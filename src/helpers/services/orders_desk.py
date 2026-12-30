"""The desk of the orders: what this PC does in a group that was made for them.

It knows whether one follows the orders of the group's creator, gives them when one is
that creator, and presses in one's own game each thing at its moment, by the server's
clock. The bridge only carries: an order that comes goes to hear(), one that is given
leaves through `send`, and told() is what the others have to know, which goes with one's
own state.

Who directs a group is who has the key that signs its orders, and that is the PC that
created it (helpers.realtime.groups). Anybody else is a member, and follows from when they
say so: in the question that JOIN asks (accept), with the button of GROUPS (follow), or
with Alt+Shift and `overlay.orders_key`. Each start of the app begins without following;
in the same run, whoever comes back to the group goes on as they were.

An order says the moment and who has each number; what one does with it is worked out by
helpers.realtime.orders. The creator's own PC does it when the order comes back from the
server, as everybody: that is the proof that it left. What is to be done waits in a list for
the desk's own thread, that sleeps until the next moment. Before each press it looks again:
the player must be in the game, with no capture playing. The game may take seconds to
answer, so the key is looked at by another thread, each LOOK_S: one can always stop. A third
one asks for the server's time. The three live only while one is in a group of these.

Of the lights it keeps how they are and not what to press, for on foot there is only a
switch: a beat that the game missed does not turn the rest upside down. Whatever cuts a rhythm
short (the key, STOP, leaving the group, closing the app) leaves them as the rhythm would
have, and asks for it for a while when the game does not take it: nobody stays in the dark. A
STOP ends the rhythms that were given before it, so it may come late, and an old one said
again touches nothing.

Nothing here touches wx, and no key, password nor member id is logged, told or published.
"""

import dataclasses
import logging
import re
import threading
import time
import uuid
from bisect import insort
from collections import OrderedDict
from collections.abc import Callable
from typing import NamedTuple

from ..core.actions import Action
from ..core.channels import FRAME_CHANNEL, ORDERS_CHANNEL, PARTICIPANTS_CHANNEL
from ..core.telemetry_client import CALL_TIMEOUT_S, ActionCallError
from ..overlay.grab import CHAT_KEYS, Win32Input, orders_key
from ..overlay.state import GAME_PHASES, PHASE_GAME
from ..realtime.clock import ServerClock
from ..realtime.groups import api_from_config, keep_orders, member_id, orders_kept
from ..realtime.orders import BEAT_MIN_MS, Order, Reader, follower_id, forbidden, moments, rest, signed
from .capture import REPLAY_KEY

log = logging.getLogger(__name__)

LEAD_MS = 1500  # from the click to the moment: enough for a slow connection
LATE_MS = 1000  # what is later than this is not pressed any more: the PC slept, the game was stuck
LOOK_S = 0.05   # how often the key is looked at
NEAR_S = 0.02   # the last stretch before a moment is slept by a finer clock than a lock's
IDLE_S = 0.25   # the most that the desk's thread sleeps without looking at the clock
AGAIN_MS = (250, 250, 500, 500, 1000, 1000, 1000, 1000, 2000, 2000)  # when the game does not put the lights back: a menu, too soon
REFUSED = ("FILTERED", "RATE_LIMITED", "MAP_INACTIVE", "UNKNOWN_ACTION", "HOLD_NOT_ALLOWED", "PERMISSION_DENIED", "FAILED_PRECONDITION",
           "UNIMPLEMENTED", "UNAUTHENTICATED", "NOT_IN_GAME", "PLAYING")  # answers that say it was not done; with any other, it may have been
NUMBERS_EVERY_MS, NUMBERS_GAP_MS = 30_000, 1000  # they are said again for who did not hear, and when they change
CLICKS, CLICKS_MS = 4, 3000  # the creator's: a second more than the members count, for the network brings them in bunches
CLOCK_EVERY_S, CLOCK_AGAIN_S = 300.0, 10.0  # how often the server's time is asked for, and when it did not come
POOR_MS, POOR_TRIES = 100, 6  # or came with a doubt of so much, that many times: a connection may be always so
CLOSE_WAIT_S = 1.5  # how long closing the app waits, and CALL_TIMEOUT_S more with the lights still to be seen to
PLACES = 64         # numbers in a line
SENT_KEPT, DID_KEPT = 6, 4  # orders of the creator that are remembered, and answers of one's own that are told

RHYTHMS = {"blink": "Lights: blink", "turns": "Lights: odd / even", "run": "Lights: run"}
FOLLOWER = re.compile(r"[0-9a-f]{8}")

NOT_YOURS = "you do not direct this group"
NOT_CONNECTED = "not connected to the group"
NEVER = "it never goes by order"
NO_CLOCK = "the server's clock is not known yet"
TOO_MANY = "four in two seconds at most"


def title(order: Order) -> str:
    """An order in words, for a line of the window or of the overlay."""
    return RHYTHMS.get(order.kind) or Action(order.action, "", False).label


@dataclasses.dataclass(frozen=True)
class Sent:
    """An order that this PC gave: who was following then, (handle, what their game said) as
    it comes, and what one's own said ("LOST" when the order never came back)."""

    order: Order
    asked: tuple = ()
    answers: tuple = ()
    own: str = ""


@dataclasses.dataclass(frozen=True)
class DeskState:
    """What there is to tell of the orders, in the window and on the overlay."""

    role: str = ""            # "member" or "creator"; "" out of the groups for orders
    group: str = ""           # its name
    following: bool = False
    place: int | None = None  # one's own number, from 0, which is the creator's; None: none yet
    count: int = 0            # how many numbers there are, with the ones whose owner is away
    followers: tuple = ()     # for the creator: (handle, id) of who follows now
    others: int = 0           # and how many others there are in the group
    order: str = ""           # the last order, in words, and whose it is
    order_id: str = ""
    by: str = ""
    at_ms: int = 0            # when it is one's turn, by the server's clock
    ends_ms: int = 0          # and when one's part is over
    did: str = ""             # what one's own game said
    sent: tuple = ()          # for the creator: the last orders given, the last one first
    now: Callable = dataclasses.field(default=lambda: 0.0, compare=False, repr=False)

    @property
    def answers(self) -> tuple:
        """What the games of the others said of the last order given."""
        return self.sent[0].answers if self.sent else ()

    def in_s(self) -> float:
        """Seconds left until one's turn; under zero when it has come."""
        return (self.at_ms - self.now()) / 1000

    def past_s(self) -> float:
        """Seconds since it was over; under zero while it is not."""
        return (self.now() - self.ends_ms) / 1000


@dataclasses.dataclass(frozen=True)
class _Lights:
    """The lights as a rhythm has them. `sure` is whether the game said so."""

    on: bool
    in_ship: bool
    sure: bool
    order: str
    since: float  # when that rhythm began

    @property
    def at_rest(self) -> bool:
        """As a rhythm leaves them: a ship's on, without a doubt; the flashlight off."""
        return self.on and self.sure if self.in_ship else not self.on


class _Job(NamedTuple):
    """Something to do at a moment. `n` tells apart the ones of the same moment, and
    `since` is when the rhythm that a light, or an end, belongs to begins."""

    at: float
    n: int
    what: str  # "press", "light", "end" (of the lights) or "lost" (an order that never came back)
    order: str = ""
    action: str = ""
    hold_ms: int = 0
    lit: bool = False
    in_ship: bool = False
    since: float = 0.0
    tries: int = 0


class OrdersDesk:
    """One for the whole app; the group's bridges come and go (RealtimeBridge.attach).
    `services` presses in the game (trigger_action) and knows of the captures. Without
    `threads` a test moves it with step()."""

    def __init__(self, bus, config, services, api_factory=api_from_config, keys=None, clock=ServerClock, threads=True):
        self._bus, self._config, self._services = bus, config, services
        self._api_factory, self._keys, self._threads = api_factory, keys, threads
        self._clock = clock()
        self._guess = 0.0  # how far the server's time is from this PC's counter, until it is known
        self.send = lambda event: False  # the bridge's: True when it takes the order
        self._cond = threading.Condition()
        self._frame = self._phase = None
        self._group = self._public = self._private = self._me = ""
        self._yes = set()  # the groups that one follows, or did when they were left
        self._reader = None
        self._line = []
        self._numbers_due = self._numbers_said = 0.0
        self._clicks = []
        self._jobs, self._n = [], 0
        self._last = None          # the last order that is one's own to do
        self._did = OrderedDict()  # order id -> what one's own game said
        self._lights, self._switching = None, False  # None: untouched; whether the game is being asked for one now
        self._rhythm_at = self._stopped = 0.0  # when the newest rhythm begins; the ones of before this are over
        self._key_was = False
        self._thread = self._over = None  # `_over` ends the other two
        self._closed = False
        self._subscriptions = []
        self._state = DeskState(now=self._now)

    @property
    def state(self) -> DeskState:
        return self._state

    # -- in and out of a group -----------------------------------------------------------

    def entered(self, group_id, name, public_key):
        """This PC is in that group now; "" is none, or Everyone. `public_key` checks the
        orders of its creator, "" when it takes none."""
        with self._cond:
            if self._closed:
                return
            if group_id and public_key and (group_id, public_key) == (self._group, self._public):
                self._tell(group=name)
                return
            self._leave()
            if group_id and public_key:
                self._enter(group_id, name, public_key)

    def _enter(self, group_id, name, public_key):
        self._group, self._public = group_id, public_key
        self._me = follower_id(member_id(self._config), group_id)
        self._reader = Reader(group_id, public_key)
        kept = orders_kept(self._config, group_id)
        creator, accepted = self._signs(kept.get("key")), group_id in self._yes
        if creator:
            line = kept.get("line") if isinstance(kept.get("line"), list) else []
            self._private, self._numbers_due = kept["key"], 0.0
            self._line = [self._me, *(who for who in line if isinstance(who, str) and who != self._me)][:PLACES]
        log.info("orders: in a group that takes them, as its %s", "creator" if creator else "member")
        self._tell(role="creator" if creator else "member", group=name, following=creator or accepted,
                   place=0 if creator else None, count=len(self._line))
        self._subscriptions = [self._bus.subscribe(FRAME_CHANNEL, self._on_frame),
                               self._bus.subscribe(PARTICIPANTS_CHANNEL, self._on_participants)]
        self._start()

    def _signs(self, private) -> bool:
        """Whether that is the key of this group's creator: an order signed with it is good
        for the others."""
        try:
            trial = signed(Order("trial", self._group, "", 0, "line", ()), private)
        except (ValueError, TypeError):
            return False
        return Reader(self._group, self._public).read(trial, None) is not None

    def _leave(self):
        if not self._group:
            return
        refused = {why: count for why, count in self._reader.refused.items() if count}
        if refused:
            log.info("orders: refused %s", refused)
        self._cut()  # with the game as it was last seen: the lights are still to be seen to
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
        self._subscriptions = []
        self._group = self._public = self._private = self._me = ""
        self._reader, self._last, self._line, self._clicks = None, None, [], []
        self._did.clear()
        if self._over is not None:
            self._over.set()
            self._over = None
        self._show(DeskState(now=self._now))

    def close(self):
        """For good: the lights as they should be, and nothing left behind."""
        with self._cond:
            if self._closed:
                return
            self._leave()
            self._closed = True
            thread = self._thread
        if thread is None:
            self.step()
            return
        until = time.monotonic() + CLOSE_WAIT_S
        while thread.is_alive() and time.monotonic() < until + (CALL_TIMEOUT_S if self._unsettled() else 0.0):
            thread.join(0.02)

    def _unsettled(self) -> bool:
        """Whether the lights are still to be put as they should be."""
        lights = self._lights
        return self._switching or lights is not None and not lights.at_rest

    # -- following -------------------------------------------------------------------------

    def accept(self, group_id):
        """Said yes to JOIN's question: on entering that group one follows."""
        with self._cond:
            self._yes.add(group_id)
            if group_id == self._group:
                self.follow(True)

    def follow(self, on):
        """A member stops, and what was to come with it, or follows from now on. The creator
        always does."""
        with self._cond:
            if self._state.role != "member" or bool(on) == self._state.following:
                return
            if on:
                self._yes.add(self._group)
            else:
                self._yes.discard(self._group)
                self._cut()
            self._tell(following=bool(on))

    def told(self) -> dict:
        """What the others have to know, for one's own state: that one follows, and what
        one's game said of the last orders."""
        with self._cond:
            if not self._state.following:
                return {}
            did = [[order_id, answer] for order_id, answer in self._did.items() if answer != "LOST"]
            return {"follow": self._me, **({"did": did} if did else {})}

    def hear(self, event_data):
        """An order that has come from the group. It is called from the bridge's thread, which
        cannot wait for the game."""
        with self._cond:
            if self._reader is None:
                return
            now = self._clock.now_ms()
            order = self._reader.read(event_data, now)
            if order is None:
                return
            if now is None:  # as if it had just been given
                lead = LEAD_MS if order.kind == "press" or order.kind in RHYTHMS else 0
                self._guess = order.at - lead - time.perf_counter() * 1000
            if not self._private:
                self._tell(place=self._place_in(order.line), count=len(order.line))
            if order.kind == "stop":
                self._cut(before=order.at + LEAD_MS)
            elif order.kind != "line" and self._state.following:
                self._take(order)

    # -- the creator's -----------------------------------------------------------------------

    def press(self, action, hold_ms=0, step_ms=0) -> str:
        """Whoever follows does it, this PC too: all at once, or one by one, `step_ms` apart.
        "" when it goes; else why it does not."""
        return self._give("press", action=action, hold_ms=int(hold_ms or 0), step_ms=int(step_ms or 0))

    def lights(self, kind, step_ms, seconds) -> str:
        """A rhythm of everybody's lights, one of RHYTHMS."""
        return self._give(kind, step_ms=int(step_ms), seconds=int(seconds))

    def _give(self, kind, **what) -> str:
        with self._cond:
            now = self._clock.now_ms()
            if not self._private:
                return NOT_YOURS
            if forbidden(what.get("action", "")):
                return NEVER
            if now is None:
                return NO_CLOCK
            self._clicks = [when for when in self._clicks if now - when < CLICKS_MS]
            if len(self._clicks) >= CLICKS:
                return TOO_MANY
            order = self._send(kind, now + LEAD_MS, **what)
            if order is None:
                return NOT_CONNECTED
            self._clicks.append(now)
            self._add(order.at, "lost", order=order.id)
            sent = Sent(order, tuple(handle for handle, _who in self._state.followers))
            self._tell(sent=(sent, *self._state.sent)[:SENT_KEPT])
            self._is_next(order, order.at, order.at + order.seconds * 1000)
            return ""

    def stop_lights(self) -> str:
        """The rhythm under way ends now, for everybody; one's own, also with no connection."""
        with self._cond:
            if not self._private:
                return NOT_YOURS
            self._cut(before=int(self._now()) + LEAD_MS)
            now = self._clock.now_ms()
            return "" if now is not None and self._send("stop", now) else NOT_CONNECTED

    def renumber(self):
        """The places whose owner is away are taken out: if they come back they go last."""
        with self._cond:
            if not self._private:
                return
            there = {self._me, *(who for _handle, who in self._state.followers)}
            self._numbered([who for who in self._line if who in there])

    def _send(self, kind, at, **what):
        """The order, when the bridge takes it; else None."""
        order = Order(uuid.uuid4().hex[:8], self._group, self._handle(), int(at), kind, tuple(self._line), **what)
        return order if self.send(signed(order, self._private)) else None

    def _on_participants(self, message):
        """Who else is in the group. The creator gives a number to each one that follows, and
        hears what their games said."""
        rows = [row for row in message.content or () if isinstance(row, dict)]
        with self._cond:
            if not self._private:
                return
            followers = tuple((str(row.get("handle")), row["follow"]) for row in rows
                              if isinstance(row.get("follow"), str) and FOLLOWER.fullmatch(row["follow"]))
            self._tell(followers=followers, others=len(rows), sent=self._answers_in(rows))
            line = list(dict.fromkeys([*self._line, *(who for _handle, who in followers)]))[:PLACES]
            if line != self._line:
                self._numbered(line)

    def _answers_in(self, rows) -> tuple:
        """The orders given, with what these rows say of each."""
        heard = {}
        for row in rows:
            for one in row.get("did") or ():
                if isinstance(one, (tuple, list)) and len(one) == 2 and all(isinstance(part, str) for part in one):
                    heard.setdefault(one[0], {})[str(row.get("handle"))] = one[1]
        return tuple(dataclasses.replace(sent, answers=tuple({**dict(sent.answers), **heard[sent.order.id]}.items()))
                     if sent.order.id in heard else sent for sent in self._state.sent)

    def _numbered(self, line):
        """Another line: it is kept with the group, and said to everybody."""
        self._line, self._numbers_due = line, 0.0
        keep_orders(self._config, self._group, line=list(line))
        self._tell(count=len(line))
        self._say_numbers()

    def _say_numbers(self):
        """The creator tells everybody their number: when the line changes, once a second at
        most, and now and then for who did not hear."""
        with self._cond:
            now = self._clock.now_ms()
            if not self._private or now is None or len(self._line) < 2:
                return
            if now < max(self._numbers_due, self._numbers_said + NUMBERS_GAP_MS):
                return
            self._numbers_said = now
            if self._send("line", now):
                self._numbers_due = now + NUMBERS_EVERY_MS

    # -- what is to be done, and when -----------------------------------------------------------

    def _take(self, order):
        """What one does with this order, each thing at its moment."""
        place, in_ship = self._place_in(order.line), self._in_ship()
        if place is None:
            return
        self._jobs = [job for job in self._jobs if (job.what, job.order) != ("lost", order.id)]
        self._did.pop(order.id, None)
        plan = moments(order, place, in_ship)
        if order.kind == "press":
            (at, action, hold_ms), = plan
            self._add(at, "press", order=order.id, action=action, hold_ms=hold_ms)
            self._is_next(order, at, at)
            return
        if order.at < self._stopped:  # its STOP came first
            return
        # It takes the place of the rhythm that there was, which goes on until just before.
        self._jobs = [job for job in self._jobs if job.what not in ("light", "end") or job.at <= order.at - BEAT_MIN_MS]
        self._rhythm_at = max(self._rhythm_at, order.at)
        lights_on, ends = rest(True, False), order.at + order.seconds * 1000
        for n, (at, action, _hold) in enumerate(plan):
            lit = action == lights_on if in_ship else n % 2 == 0  # a switch, from off
            self._add(at, "light", order=order.id, action=action, lit=lit, in_ship=in_ship, since=order.at)
        self._add(ends, "end", order=order.id, since=order.at)
        self._is_next(order, order.at, ends)

    def _is_next(self, order, at, ends):
        self._last = order
        self._tell(order=title(order), order_id=order.id, by=order.by, at_ms=int(at), ends_ms=int(ends), did=self._did.get(order.id, ""))

    def _cut(self, before=None):
        """Nothing more of what was to come, and the lights as a rhythm leaves them; with
        `before`, only of the rhythms that begin before then."""
        now = self._now()
        if before is None:
            self._jobs, since = [], self._rhythm_at
        else:
            self._jobs, since = [job for job in self._jobs if job.what in ("press", "lost") or job.since >= before], before - 1
            self._stopped = max(self._stopped, before)
        self._add(now, "end", since=since)
        over = before is None or self._last is not None and self._last.kind in RHYTHMS and self._last.at < before
        if over and self._state.ends_ms > now:
            self._tell(at_ms=min(self._state.at_ms, int(now)), ends_ms=int(now))

    def _add(self, at, what, **more):
        self._n += 1
        insort(self._jobs, _Job(at, self._n, what, **more))
        self._cond.notify_all()

    def step(self):
        """What there is to do by now."""
        self._look()
        self._work()

    def _look(self):
        """What waits for nobody: the key, and the numbers."""
        if self._group:
            self._look_at_the_key()
            self._say_numbers()

    def _work(self):
        while (job := self._due()) is not None:
            if job.what == "press":
                late = self._now() - job.at > LATE_MS
                self._answered(job.order, "LATE" if late else self._press(job.action, job.hold_ms))
            elif job.what == "light":
                self._light(job)
            elif job.what == "end":
                self._end(job)
            else:
                self._answered(job.order, "LOST")

    def _due(self):
        with self._cond:
            return self._jobs.pop(0) if self._jobs and self._jobs[0].at <= self._now() else None

    def _light(self, job):
        """One beat. One that is past is let go: what counts is how they should be now."""
        with self._cond:
            now = self._now()
            if now - job.at > LATE_MS or any(other.what == "light" and other.at <= now for other in self._jobs):
                return
        lights = self._lights
        if lights is not None and lights.in_ship != job.in_ship:  # they have got off the ship, or on it
            self._switch(lights)
            lights = self._lights = None
        known = bool(lights and lights.on) if not job.in_ship else lights.on if lights and lights.sure else None
        if job.lit == known:
            self._lights = lights and dataclasses.replace(lights, order=job.order, since=job.since)
            return
        self._switching = True
        try:
            answer = self._press(job.action)
            if answer == "OK":
                self._lights = _Lights(job.lit, job.in_ship, True, job.order, job.since)
            elif answer not in REFUSED and (job.in_ship or answer != "NOT_CONNECTED"):
                self._lights = _Lights(job.lit, job.in_ship, False, job.order, job.since)  # it may have done it
        finally:
            self._switching = False
        self._answered(job.order, answer)

    def _switch(self, lights) -> str:
        """Ask the game to put them as a rhythm leaves them."""
        return "OK" if lights.at_rest else self._press(rest(lights.in_ship, not lights.in_ship))

    def _end(self, job):
        """The lights as a rhythm leaves them. The game may not take it now (they have just
        been switched, a menu is open): it is asked again for a while. A flashlight is
        only a switch: when nobody knows whether it was, it is not switched again."""
        lights = self._lights
        if lights is not None and lights.since > job.since or self._rhythm_at > job.since and self._now() >= self._rhythm_at:
            return  # they are of a rhythm that was given later
        if lights is not None:
            answer = self._switch(lights)
            if answer != "OK" and (lights.in_ship or answer in REFUSED) and job.tries < len(AGAIN_MS):
                with self._cond:
                    self._add(self._now() + AGAIN_MS[job.tries], "end", order=job.order, since=job.since, tries=job.tries + 1)
                return
            self._lights = None
            if answer != "OK":
                self._answered(lights.order, answer)
        if job.order and job.order not in self._did:  # nothing of it was one's own to press
            self._answered(job.order, self._why_not() or "OK")

    def _press(self, action, hold_ms=0) -> str:
        """What the game says, or why it was not asked."""
        if not action:
            return "OK"
        why = self._why_not()
        if why:
            return why
        try:
            return self._services.trigger_action(action, hold_ms or None)[0]
        except ActionCallError as exc:
            return exc.code
        except Exception:
            log.exception("orders: the game could not be asked")
            return "FAILED"

    def _answered(self, order_id, answer):
        """What one's own game said of an order; of a rhythm, the first thing that went wrong."""
        with self._cond:
            if not self._group or self._did.get(order_id, "OK") not in ("OK", "LOST"):
                return
            self._did[order_id] = answer
            while len(self._did) > DID_KEPT:
                self._did.popitem(last=False)
            sent = tuple(dataclasses.replace(one, own=answer) if one.order.id == order_id else one for one in self._state.sent)
            self._tell(sent=sent, **({"did": answer} if order_id == self._state.order_id else {}))

    def _look_at_the_key(self):
        """With Alt+Shift down, the orders' key going down: a member stops, or follows again;
        the creator stops everybody's lights."""
        vk = CHAT_KEYS.get(orders_key(self._config))
        down = vk is not None and self._keys.key(vk)
        pressed = down and not self._key_was and all(self._keys.keys())
        self._key_was = down
        if pressed and self._private:
            self.stop_lights()
        elif pressed:
            self.follow(not self._state.following)

    # -- its threads -------------------------------------------------------------------------------

    def _start(self):
        if self._keys is None:
            self._keys = Win32Input()
        if not self._threads:
            return
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="orders-desk", daemon=True)
            self._thread.start()
        self._over = over = threading.Event()
        threading.Thread(target=self._watch, args=(over,), name="orders-keys", daemon=True).start()
        api = self._api_factory(self._config)
        if api is not None:
            threading.Thread(target=self._keep_time, args=(api, over), name="orders-clock", daemon=True).start()

    def _run(self):
        """Until one is out of these groups and the lights are as they should be."""
        while True:
            with self._cond:
                if not self._group and not self._jobs:
                    self._thread = None
                    return
                left = (self._jobs[0].at - self._now()) / 1000 if self._jobs else IDLE_S + NEAR_S
                if left > NEAR_S:
                    self._cond.wait(min(IDLE_S, left - NEAR_S))
                    left = 0.0
            if left > 0:
                time.sleep(left)
            try:
                self._work()
            except Exception:  # the next moment has to come all the same
                log.exception("orders: something could not be done")

    def _watch(self, over):
        while not over.wait(LOOK_S):
            try:
                self._look()
            except Exception:
                log.exception("orders: the key could not be looked at")

    def _keep_time(self, api, over):
        """The server's time, asked for a few times in a row, now and then."""
        poor = 0
        while not over.is_set():
            self._clock.measure(api.clock)
            known = self._clock.now_ms() is not None
            poor = 0 if known and self._clock.error_ms <= POOR_MS else poor + 1
            over.wait(CLOCK_EVERY_S if poor == 0 or known and poor >= POOR_TRIES else CLOCK_AGAIN_S)

    # -- what it knows ------------------------------------------------------------------------------

    def _now(self) -> float:
        """The server's milliseconds; until they are known, as the last order lets one guess."""
        known = self._clock.now_ms()
        return known if known is not None else time.perf_counter() * 1000 + self._guess

    def _on_frame(self, message):
        frame = message.content
        if isinstance(frame, dict):
            self._phase = GAME_PHASES.get((frame.get("game") or {}).get("state"), self._phase)
            self._frame = frame

    def _why_not(self) -> str:
        """Why nothing can be pressed in the game now; "" when it can."""
        if getattr(self._services.captures, "playing", False) or (self._frame or {}).get(REPLAY_KEY):
            return "PLAYING"
        return "" if self._phase == PHASE_GAME else "NOT_IN_GAME"

    def _in_ship(self) -> bool:
        return bool(((self._frame or {}).get("vehicle") or {}).get("state"))

    def _handle(self) -> str:
        actor = ((self._frame or {}).get("actor") or {}).get("state") or {}
        return actor.get("player_name") or self._config.get("realtime.username", "") or "Unknown"

    def _place_in(self, line):
        return line.index(self._me) if self._me in line else None

    def _tell(self, **changes):
        self._show(dataclasses.replace(self._state, **changes))

    def _show(self, state):
        if state != self._state:
            self._state = state
            self._bus.publish(ORDERS_CHANNEL, state)
