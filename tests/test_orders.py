r"""Tests for one order of a group's creator: signing it, checking it, and what each member
does with it and when. Plain functions: no network, no game, no window.

Run from the project root:  .venv\Scripts\python.exe tests\test_orders.py
"""

import base64
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


try:
    from helpers.realtime import clock as clock_module  # noqa: E402
    from helpers.realtime.clock import ServerClock  # noqa: E402
    from helpers.realtime.orders import (  # noqa: E402
        Order, Reader, follower_id, forbidden, moments, new_keys, rest, signed,
    )
except ImportError as exc:
    check("orders and the server's clock have modules of their own", False, f"{type(exc).__name__}: {exc}")
    finish()

PRIVATE, PUBLIC = new_keys()
GROUP, NOW = "11111111-2222-3333-4444-555555555555", 1_798_000_000_000
LINE = ("aaaaaaaa", "", "cccccccc")  # the second place is empty: whoever had it is away
FORBIDDEN = ("v_self_destruct", "v_eject", "v_emergency_exit", "v_jettison_volatile_cargo")


def order(number=1, **changes):
    values = {"id": f"{number:08x}", "group": GROUP, "by": "Ana", "at": NOW + 1500, "kind": "press", "line": LINE, "action": "emote_salute"}
    return Order(**{**values, **changes})


def raw(body, key=PRIVATE):
    """An event with that text as its body, properly signed."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    text = body if isinstance(body, str) else json.dumps(body)
    signature = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key)).sign(text.encode("utf-8"))
    return {"type": "order", "body": text, "sig": base64.b64encode(signature).decode("ascii")}


# 1. signing and checking -------------------------------------------------------------------------------

def trusted():
    check("two keys, of 32 bytes each, and never the same twice", all(len(base64.b64decode(key)) == 32 and len(key) == 44 for key in (PRIVATE, PUBLIC)) and new_keys()[0] != PRIVATE)
    who = follower_id("0123456789abcdef", GROUP)
    check("a member is known in a group by eight digits that do not say who they are", len(who) == 8 and set(who) <= set("0123456789abcdef") and who not in "0123456789abcdef"
          and who == follower_id("0123456789abcdef", GROUP) and who != follower_id("0123456789abcdef", "another"), who)
    sent = signed(order(hold_ms=2000, step_ms=500), PRIVATE)
    check("an order travels as an event of its own kind", sent["type"] == "order" and set(sent) == {"type", "body", "sig"} and json.loads(json.dumps(sent)) == sent, list(sent))
    got = Reader(GROUP, PUBLIC).read(sent, NOW)
    check("read, it is the same one", got == order(hold_ms=2000, step_ms=500), got)
    check("the key that signs is nowhere in it", PRIVATE not in str(sent) and base64.b64decode(PRIVATE).hex() not in str(sent))


def refused():
    def answer(sent, now=NOW, reader=None):
        """(what it made of it, why it refused it)."""
        reader = reader or Reader(GROUP, PUBLIC)
        before = dict(reader.refused)
        got = reader.read(sent, now)
        return got, [reason for reason, count in reader.refused.items() if count != before.get(reason, 0)]

    good = signed(order(), PRIVATE)
    changed = {**good, "body": good["body"].replace("emote_salute", "emote_saluta")}
    letter = "A" if good["sig"][10] != "A" else "B"
    cases = {
        "one letter of what it says changed": (changed, "signature"),
        "one letter of the signature changed": ({**good, "sig": good["sig"][:10] + letter + good["sig"][11:]}, "signature"),
        "another member's key": (signed(order(), new_keys()[0]), "signature"),
        "no signature": ({"type": "order", "body": good["body"]}, "malformed"),
        "of another group": (signed(order(group="another"), PRIVATE), "group"),
        "a second and a bit late": (signed(order(at=NOW - 1100), PRIVATE), "late"),
        "for a while from now": (signed(order(at=NOW + 10_100), PRIVATE), "early"),
    }
    got = {name: answer(sent) for name, (sent, _why) in cases.items()}
    check("an order that is not the creator's, or not for now, is refused, each for its reason", got == {name: (None, [why]) for name, (_sent, why) in cases.items()}, got)
    reader = Reader(GROUP, PUBLIC)
    check("the same one twice is one", (reader.read(good, NOW) == order(), answer(good, reader=reader)) == (True, (None, ["seen"])), reader.refused)
    got = [answer(signed(order(at=NOW + shift), PRIVATE), now) for shift, now in ((-900, NOW), (9900, NOW), (-3_600_000, None), (3_600_000, None))]
    check("a little late, or a little early, is in time; and with no clock yet nothing is", all(what is not None for what, _why in got), got)
    stop = lambda late: answer(signed(order(kind="stop", action="", at=NOW - late), PRIVATE))  # noqa: E731
    got = [stop(late)[0] is not None for late in (0, 1200, 60_000, 90_000)]
    check("a STOP is good for as long as there may be something to stop", got == [True, True, True, False], got)
    got = {name: answer(signed(order(action=name), PRIVATE)) for name in FORBIDDEN}
    check("what has no way back never goes by order, however well signed", got == {name: (None, ["forbidden"]) for name in FORBIDDEN}, got)
    names = {**dict.fromkeys(FORBIDDEN, True), "V_EJECT": True, "v_lights_on": False, "emote_salute": False, "v_ejection_help": False, "": False}
    check("... known by its words", {name: forbidden(name) for name in names} == names, {name: forbidden(name) for name in names})


def floods():
    reader, now = Reader(GROUP, PUBLIC), [NOW]
    read = lambda number, after=0, **more: reader.read(signed(order(number, at=NOW + after, **more), PRIVATE), NOW + after) is not None  # noqa: E731
    got = [read(number, number * 100) for number in range(6)]
    check("four in two seconds are done, and the rest are not", got == [True] * 4 + [False] * 2 and reader.refused["flood"] == 2, (got, reader.refused))
    got = [read(20, 700, kind="stop", action=""), read(21, 700, kind="line", action="")]
    check("STOP and the numbers always go", got == [True, True], got)
    check("two seconds later there is room again", read(22, 2200), reader.refused)
    blind = Reader(GROUP, PUBLIC)
    got = [blind.read(signed(order(100 + number), PRIVATE), None) is not None for number in range(6)]
    check("... and so for who has no clock yet", got == [True] * 4 + [False] * 2 and blind.refused["flood"] == 2, (got, blind.refused))
    del now
    for number in range(400):
        reader.read(signed(order(1000 + number, kind="line", action=""), PRIVATE), NOW)
    check("it remembers a few hundred, not every one there has been", len(reader._seen) <= 256, len(reader._seen))


def odd():
    good = signed(order(), PRIVATE)
    base = json.loads(good["body"])
    cases = {
        "no JSON": "{", "a list": "[]", "a number": "5", "nothing": "", "null": "null", "no kind": {k: v for k, v in base.items() if k != "kind"},
        "another kind": {**base, "kind": "dance"}, "no time": {**base, "at": None}, "a time in words": {**base, "at": "now"}, "NaN": '{"at": NaN}', "a huge time": {**base, "at": 10 ** 400},
        "true": {**base, "at": True}, "no id": {**base, "id": ""}, "a list for an id": {**base, "id": ["x"]}, "ten thousand places": {**base, "line": ["aaaaaaaa"] * 10_000},
        "sixty-five": {**base, "line": ["aaaaaaaa"] * 65}, "a line that is none": {**base, "line": "aaaaaaaa"}, "places that are none": {**base, "line": [1, None]},
        "a hold of an hour": {**base, "hold_ms": 3_600_000}, "a step of minus one": {**base, "step_ms": -1}, "a rhythm of an hour": {**base, "kind": "blink", "step_ms": 250, "seconds": 3600},
        "a rhythm with no step": {**base, "kind": "blink", "step_ms": 0, "seconds": 5}, "one that the game cannot keep": {**base, "kind": "blink", "step_ms": 199, "seconds": 5},
        "a wave that lasts an hour": {**base, "step_ms": 60_000}, "an action that is none": {**base, "action": 7}, "one of a mile": {**base, "action": "x" * 3000},
        "a press of nothing": {**base, "action": ""}, "a novel": {**base, "note": "x" * 5000},
    }
    reader, slowest, wrong = Reader(GROUP, PUBLIC), 0.0, []
    for name, body in cases.items():
        event = raw(body)
        began = time.perf_counter()
        got = reader.read(event, NOW)
        slowest = max(slowest, time.perf_counter() - began)
        if got is not None:
            wrong.append((name, got))
    check("a creator whose app goes mad breaks nobody's", not wrong and reader.refused["malformed"] == len(cases), (wrong, reader.refused))
    check("... nor holds it", slowest < 0.005, round(slowest * 1000, 2))
    for event in (None, 5, [], {}, {"type": "order"}, {"body": 5, "sig": 5}, {"body": "x", "sig": "\u00f1"}, {"body": "x", "sig": "=="}, {"body": "x" * 5_000_000, "sig": "x"}, {"body": "x" * 20_000_000, "sig": good["sig"]}):
        began = time.perf_counter()
        got = reader.read(event, NOW)
        took = time.perf_counter() - began
        check(f"nor does what is no order ({str(event)[:30]})", got is None and took < 0.005, (got, took))
    long = reader.read(signed(order(77, by="Ev\ne" + "e" * 500), PRIVATE), NOW)
    check("the creator's name is one line, and a short one", long is not None and "\n" not in long.by and len(long.by) <= 120, long)
    check("a broken key checks nothing, and breaks nothing", Reader(GROUP, "not a key").read(signed(order(), PRIVATE), NOW) is None and Reader(GROUP, "").read(signed(order(), PRIVATE), NOW) is None)


# 2. what each one does, and when -----------------------------------------------------------------------------

ON, OFF, TORCH = "v_lights_on", "v_lights_off", "toggle_flashlight"


def one_by_one():
    got = [moments(order(hold_ms=1000), place, True) for place in (0, 2)]
    check("all at once: the same moment for everybody", got == [[(NOW + 1500, "emote_salute", 1000)]] * 2, got)
    got = [moments(order(step_ms=500), place, False)[0][0] - NOW for place in (0, 1, 2)]
    check("one by one: each a step after the one before, and the empty place leaves its beat", got == [1500, 2000, 2500], got)
    got = [moments(order(kind=kind, action=""), 0, True) for kind in ("stop", "line")] + [moments(order(), None, True)]
    check("nothing to press: to stop, for the numbers, and without a place", got == [[], [], []], got)


def rhythm(kind, place, in_ship=True, seconds=2, step_ms=250, line=LINE):
    """[(ms from the start, action)]"""
    return [(at - NOW, action) for at, action, _hold in moments(order(kind=kind, action="", at=NOW, step_ms=step_ms, seconds=seconds, line=line), place, in_ship)]


def rhythms():
    blink = [(0, ON), (250, OFF), (500, ON), (750, OFF), (1000, ON), (1250, OFF), (1500, ON), (1750, OFF), (2000, ON)]
    check("BLINK: all on, all off, and on at the end", rhythm("blink", 0) == rhythm("blink", 2) == blink, rhythm("blink", 0))
    check("ODD / EVEN: the ones on while the others are off", rhythm("turns", 0) == blink and rhythm("turns", 1) == [
        (0, OFF), (250, ON), (500, OFF), (750, ON), (1000, OFF), (1250, ON), (1500, OFF), (1750, ON)], rhythm("turns", 1))
    check("RUN: one light that goes along the line, with the empty place in the dark", rhythm("run", 0) == [
        (0, ON), (250, OFF), (750, ON), (1000, OFF), (1500, ON), (1750, OFF), (2000, ON)] and rhythm("run", 2) == [
        (0, OFF), (500, ON), (750, OFF), (1250, ON), (1500, OFF), (2000, ON)], (rhythm("run", 0), rhythm("run", 2)))
    beats = {}
    for place in range(3):
        lit = False
        steps = dict(rhythm("run", place))
        for beat in range(8):
            lit = {ON: True, OFF: False}.get(steps.get(beat * 250), lit)
            beats.setdefault(beat, []).append(lit)
    check("... one at a time", all(sum(lit) == 1 for lit in beats.values()), beats)
    check("on foot the flashlight, that only switches, from off and back to off", rhythm("blink", 0, False) == [(n * 250, TORCH) for n in range(8)]
          and rhythm("run", 2, False) == [(500, TORCH), (750, TORCH), (1250, TORCH), (1500, TORCH)]
          and rhythm("turns", 1, False) == [(n * 250, TORCH) for n in range(1, 9)], (rhythm("blink", 0, False), rhythm("run", 2, False), rhythm("turns", 1, False)))
    for kind in ("blink", "turns", "run"):
        for place in range(3):
            for in_ship in (True, False):
                got = rhythm(kind, place, in_ship, seconds=30)
                same = [b[0] - a[0] for a in got for b in got if a[1] == b[1] and b[0] > a[0]]
                check(f"{kind}, {place}, {'ship' if in_ship else 'on foot'}: the game takes them all (0.2 s between two of the same), and it ends when it says",
                      min(same) >= 200 and got[-1][0] <= 30_000 and got == sorted(got) and (not in_ship and len(got) % 2 == 0 or in_ship and got[-1][1] == ON), (min(same), got[-1]))
    check("alone, a light that runs stays on", rhythm("run", 0, line=("aaaaaaaa",)) == [(0, ON)], rhythm("run", 0, line=("aaaaaaaa",)))
    check("a rhythm is a few seconds of beats, not a million", len(rhythm("blink", 0, seconds=60, step_ms=100)) <= 601)
    got = [rest(True, False), rest(True, True), rest(False, True), rest(False, False)]
    check("how the lights are left: the ship's on, the flashlight off", got == [ON, "", TORCH, ""], got)


# 3. the server's clock ------------------------------------------------------------------------------------------

class World:
    """A server whose clock is right, a PC whose clock may not be, and the way between them."""

    AHEAD = 5_000_000.0  # how far the server's milliseconds are from the PC's counter

    def __init__(self, *trips):
        self.seconds, self.trips = 100.0, list(trips)

    def timer(self):
        return self.seconds

    def true_ms(self):
        return self.seconds * 1000 + self.AHEAD

    def ask(self):
        there, back = self.trips.pop(0)
        self.seconds += there / 1000
        now = self.true_ms()
        self.seconds += back / 1000
        return now


def clock():
    world = World((900, 100), (300, 300), (40, 40), (300, 20), (60, 60))
    mine = ServerClock(timer=world.timer)
    check("before it is asked for, it is not known", mine.now_ms() is None and mine.error_ms is None)
    check("asked a few times, the quickest answer counts", mine.measure(world.ask, tries=5) and world.trips == []
          and abs(mine.now_ms() - world.true_ms()) < 0.001 and abs(mine.error_ms - 40) < 0.001, (mine.now_ms(), world.true_ms(), mine.error_ms))
    world.seconds += 3600
    check("an hour later it still is", abs(mine.now_ms() - world.true_ms()) < 0.001)
    for trips in (((10, 90),), ((90, 10),), ((5, 400), (100, 20))):
        world = World(*trips)
        mine = ServerClock(timer=world.timer)
        mine.measure(world.ask, tries=len(trips))
        wrong = abs(mine.now_ms() - world.true_ms())
        check(f"quicker one way than the other {trips}: wrong by less than it says", wrong <= mine.error_ms <= 60, (wrong, mine.error_ms))
    world = World((20, 20), (1400, 50), (900, 900), (25, 25), (60, 60), (60, 60))
    mine = ServerClock(timer=world.timer)
    wrong = lambda: abs(mine.now_ms() - world.true_ms())  # noqa: E731
    got = [(mine.measure(world.ask, tries=1), round(wrong(), 1)), (mine.measure(world.ask, tries=1), round(wrong(), 1)), (mine.measure(world.ask, tries=1), round(wrong(), 1))]
    check("a poor measure does not take the place of a good one", got == [(True, 0.0), (False, 0.0), (False, 0.0)] and mine.error_ms < 21, (got, mine.error_ms))
    world.seconds += 300
    check("one that is nearly as good does, five minutes later: two counters drift apart", mine.measure(world.ask, tries=1) and 24.9 <= mine.error_ms < 26, mine.error_ms)
    world.seconds += 5
    check("... and seconds later a worse one does not", mine.measure(world.ask, tries=1) is False and mine.error_ms < 27, mine.error_ms)
    world.seconds += 3600
    check("but no measure is good for ever", mine.error_ms > 60 and mine.measure(world.ask, tries=1) and 59.9 <= mine.error_ms < 61, mine.error_ms)
    world = World(*trips)
    mine = ServerClock(timer=world.timer)
    mine.measure(world.ask, tries=len(trips))
    kept, clock_module.time.time = clock_module.time.time, lambda: 0.0
    try:
        check("the clock of the PC does not matter: put back to 1970 it changes nothing", abs(mine.now_ms() - world.true_ms()) <= mine.error_ms)
    finally:
        clock_module.time.time = kept

    def fails():
        raise OSError("no network")

    before = mine.now_ms()
    check("a server that does not answer leaves what was known", mine.measure(fails, tries=3) is False and mine.now_ms() == before)
    check("... and what was not", ServerClock(timer=world.timer).measure(fails, tries=3) is False)
    answers = iter([OSError, 5.0, OSError, 7.0])

    def at_times():
        answer = next(answers)
        if answer is OSError:
            raise OSError("no network")
        return answer

    mine = ServerClock(timer=lambda: 1.0)
    check("one that answers at times is heard", mine.measure(at_times, tries=4) and mine.now_ms() in (5.0, 7.0), mine.now_ms())
    for odd in (None, "x", float("nan"), True):
        check(f"an answer that is no time is no answer ({odd})", ServerClock(timer=world.timer).measure(lambda odd=odd: odd, tries=2) is False)


section("who is trusted", trusted)
section("what is refused", refused)
section("too many", floods)
section("odd ones", odd)
section("one by one", one_by_one)
section("rhythms", rhythms)
section("the server's clock", clock)
finish()
