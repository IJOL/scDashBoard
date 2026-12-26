r"""One order of a group's creator: signing it, checking it, and what each member does
with it and when.

An order is one more kind of event on the group's channel: its body is the JSON of the
fields of `Order`, signed with the Ed25519 key that only the creator's PC has, over the
bytes of the body as it travels -- so nobody has to write the same text again to check
it. `Reader` looks at the sizes first, then at the signature, and only then opens the
body; whatever comes, even well signed by a creator whose app has gone mad, it neither
raises nor takes more than a blink. Plain functions over plain data: no network, no
game, no window.
"""

import base64
import hashlib
import json
import os
import time
from collections import deque
from dataclasses import asdict, dataclass, fields

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..core.actions import Action
from .payload import peer_handle

KINDS = ("press", "blink", "turns", "run", "stop", "line")  # what an order says to do
RHYTHMS = ("blink", "turns", "run")  # the rhythms of the lights
LIGHTS_ON, LIGHTS_OFF = "v_lights_on", "v_lights_off"  # the ship's lights
FLASHLIGHT = "toggle_flashlight"  # on foot, the game only knows the switch

BODY_MAX = 4000  # characters of a body, looked at before the signature
ID_MAX, LINE_MAX, ACTION_MAX = 64, 64, 120  # an id, the places of a line, an action name
AT_MAX = 10 ** 13  # milliseconds by the server's clock: far beyond any real one
HOLD_MAX, STEP_MAX, SECONDS_MAX = 10000, 5000, 60  # a hold, a step, a rhythm
BEAT_MIN_MS = 200  # of a rhythm: the game refuses the same action twice in less
SEEN_MAX = 256  # ids remembered, not every one there has been
FLOOD_MAX, FLOOD_WINDOW_MS = 4, 2000  # four orders in two seconds at most
LATE_MS, EARLY_MS = 1000, 10000  # over a second late, over ten seconds ahead
STOP_LATE_MS = 75_000  # a STOP is good for as long as the longest rhythm, a minute, may last


@dataclass(frozen=True)
class Order:
    """One order of the creator: what to do, when, by whom, and in what order the line.

    `at` is milliseconds by the server's clock; `kind` is what it says (`press`, `blink`,
    `turns`, `run`, `stop`, `line`); `line` is the follower ids in order, the creator's
    first, `""` for an empty place, 64 at most.
    """

    id: str
    group: str
    by: str
    at: int
    kind: str
    line: tuple
    action: str = ""
    hold_ms: int = 0
    step_ms: int = 0
    seconds: int = 0


def new_keys() -> tuple:
    """(private, public): base64 of 32 bytes each. The private never leaves the PC that
    created the group; the public is kept with the group on the server."""
    seed = os.urandom(32)
    public = Ed25519PrivateKey.from_private_bytes(seed).public_key()
    return (
        base64.b64encode(seed).decode("ascii"),
        base64.b64encode(public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode("ascii"),
    )


def follower_id(member: str, group_id: str) -> str:
    """How a member is known in a group: the first 8 hexadecimal digits of the SHA-256
    of `member:group_id`, so the number says nothing of who they are."""
    return hashlib.sha256(f"{member}:{group_id}".encode("utf-8")).hexdigest()[:8]


def signed(order: Order, private: str) -> dict:
    """The order as an event of its own kind: {"type", "body", "sig"}. The signature is
    of the bytes of the body as sent, so checking it needs no re-writing of the body."""
    body = json.dumps(asdict(order))
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private))
    sig = base64.b64encode(key.sign(body.encode("utf-8"))).decode("ascii")
    return {"type": "order", "body": body, "sig": sig}


def forbidden(action) -> bool:
    """Whether the action has no way back: it never goes by order, however well signed.
    `actions.Action.no_way_back` decides it, and nothing else."""
    if not isinstance(action, str):
        return False
    return Action(action, "", False).no_way_back


def rest(in_ship: bool, lit: bool) -> str:
    """The action that leaves the lights as a rhythm ends them: the ship's on, the
    flashlight off; `""` when they are already so."""
    if in_ship:
        return LIGHTS_ON if not lit else ""
    return FLASHLIGHT if lit else ""


def moments(order: Order, place, in_ship: bool) -> list:
    """[(at, action, hold_ms)] of what one member does with this order and when.

    `press`: one press at `at + place * step_ms`. The rhythms, one beat each `step_ms`
    for `seconds`: `blink` on at the even beats, `turns` on when `beat + place` is even,
    `run` on when `beat % len(line) == place`. In a ship the lights, said at the first
    beat and then only when they change; on foot the flashlight, which only switches,
    from off and only when it changes. At the end the ship's are on and the flashlight
    off. `stop`, `line` and no place give nothing to do.
    """
    if place is None or order.kind in ("stop", "line"):
        return []
    if order.kind == "press":
        return [(order.at + place * order.step_ms, order.action, order.hold_ms)]
    if order.step_ms < 1 or order.seconds < 1:
        return []
    beats = int(order.seconds * 1000) // order.step_ms
    lit, out = False, []
    for beat in range(beats):
        if order.kind == "blink":
            on = beat % 2 == 0
        elif order.kind == "turns":
            on = (beat + place) % 2 == 0
        else:  # run
            on = bool(order.line) and beat % len(order.line) == place
        # In a ship they are said at the first beat and then only when they change; on
        # foot the flashlight, which only switches, only when it changes.
        if in_ship:
            if beat == 0 or on != lit:
                lit = on
                out.append((order.at + beat * order.step_ms, LIGHTS_ON if on else LIGHTS_OFF, 0))
        elif on != lit:
            lit = on
            out.append((order.at + beat * order.step_ms, FLASHLIGHT, 0))
    end = order.at + beats * order.step_ms
    if in_ship:
        if not lit:
            out.append((end, LIGHTS_ON, 0))
    elif lit:
        out.append((end, FLASHLIGHT, 0))
    return out


class _Malformed(Exception):
    """A body that is no order at all: refused as malformed, never as anything else."""


class Reader:
    """One group's checker: what arrives on its channel, is it the creator's order for
    now, and what does one member do with it. `refused` counts each reason; `read`
    neither raises nor holds, whatever the creator's app has gone mad with."""

    def __init__(self, group_id: str, public: str):
        self.group_id = group_id
        self.refused = {reason: 0 for reason in ("signature", "group", "seen", "late", "early", "forbidden", "flood", "malformed")}
        self._seen = deque(maxlen=SEEN_MAX)
        self._recent = deque()  # when the counted orders arrived, for the flood
        try:
            self._pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(public, validate=True))
        except Exception:
            self._pub = None  # a broken key checks nothing, and breaks nothing

    def read(self, event_data, now_ms=None):
        """The order, or None with the reason counted. `now_ms` is the server's
        milliseconds now, or None when there is no clock yet: then neither late nor
        early."""
        try:
            return self._read(event_data, now_ms)
        except Exception:  # _Malformed, or whatever else a mad app may cause
            self.refused["malformed"] += 1
            return None

    def _read(self, event_data, now_ms):
        if not isinstance(event_data, dict):
            raise _Malformed()
        body, sig = event_data.get("body"), event_data.get("sig")
        # The sizes first: a body over 4,000 characters is no order, before any work.
        if not isinstance(body, str) or len(body) > BODY_MAX or not isinstance(sig, str):
            raise _Malformed()
        try:
            sig_bytes = base64.b64decode(sig, validate=True)
        except Exception:
            raise _Malformed()
        if len(sig_bytes) != 64:
            raise _Malformed()
        if self._pub is None:
            self.refused["signature"] += 1
            return None
        try:
            self._pub.verify(sig_bytes, body.encode("utf-8"))
        except Exception:
            self.refused["signature"] += 1
            return None
        try:
            values = json.loads(body)
        except Exception:
            raise _Malformed()
        if not isinstance(values, dict) or set(values) != {field.name for field in fields(Order)}:
            raise _Malformed()
        order = self._order(values)
        if order.group != self.group_id:
            self.refused["group"] += 1
            return None
        if order.id in self._seen:
            self.refused["seen"] += 1
            return None
        self._seen.append(order.id)
        if now_ms is not None:
            if now_ms - order.at > (STOP_LATE_MS if order.kind == "stop" else LATE_MS):
                self.refused["late"] += 1
                return None
            if order.at - now_ms > EARLY_MS:
                self.refused["early"] += 1
                return None
        if forbidden(order.action):
            self.refused["forbidden"] += 1
            return None
        if order.kind not in ("stop", "line"):
            # STOP and the numbers always go; the rest are four in two seconds at most,
            # by a counter of this PC: it needs no server's clock, nor one that is right.
            came = time.monotonic() * 1000 if now_ms is None else now_ms
            while self._recent and self._recent[0] < came - FLOOD_WINDOW_MS:
                self._recent.popleft()
            if len(self._recent) >= FLOOD_MAX:
                self.refused["flood"] += 1
                return None
            self._recent.append(came)
        return order

    def _order(self, values: dict) -> Order:
        """The body as an Order, or `_Malformed`: every field of its kind and bound."""
        def number(name, high):
            value = values[name]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= high:
                raise _Malformed()
            return value

        ident = values["id"]
        if not isinstance(ident, str) or not 0 < len(ident) <= ID_MAX:
            raise _Malformed()
        group = values["group"]
        if not isinstance(group, str):
            raise _Malformed()
        kind = values["kind"]
        if kind not in KINDS:
            raise _Malformed()
        line = values["line"]
        if not isinstance(line, list) or len(line) > LINE_MAX or not all(isinstance(place, str) for place in line):
            raise _Malformed()
        action = values["action"]
        if not isinstance(action, str) or len(action) > ACTION_MAX:
            raise _Malformed()
        at = number("at", AT_MAX)
        hold_ms, step_ms, seconds = number("hold_ms", HOLD_MAX), number("step_ms", STEP_MAX), number("seconds", SECONDS_MAX)
        if kind in RHYTHMS and (step_ms < BEAT_MIN_MS or seconds < 1):
            raise _Malformed()  # a rhythm needs a beat that the game can keep, and a length
        if kind == "press" and not action:
            raise _Malformed()  # a press of nothing presses nothing
        return Order(ident, group, peer_handle(values["by"]), at, kind, tuple(line), action, hold_ms, step_ms, seconds)
