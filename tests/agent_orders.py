r"""Edge cases of the orders (review item 322, Task 3) that the arbiter leaves out:
bodies at their exact bounds, the flood window and the memory of ids at their edges,
the rhythms with one beat, and the server's clock with nothing to measure.

Run from the project root:  .venv\Scripts\python.exe tests\agent_orders.py

Headless: no window, no key, no network, no game.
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


from helpers.realtime.clock import ServerClock  # noqa: E402
from helpers.realtime.orders import (  # noqa: E402
    Order, Reader, follower_id, forbidden, moments, new_keys, rest, signed,
)

PRIVATE, PUBLIC = new_keys()
GROUP, NOW = "11111111-2222-3333-4444-555555555555", 1_798_000_000_000
LINE = ("aaaaaaaa", "", "cccccccc")
ON, OFF, TORCH = "v_lights_on", "v_lights_off", "toggle_flashlight"


def order(number=1, **changes):
    values = {"id": f"{number:08x}", "group": GROUP, "by": "Ana", "at": NOW + 1500, "kind": "press", "line": LINE, "action": "emote_salute"}
    return Order(**{**values, **changes})


def keys():
    made = [new_keys() for _ in range(4)]
    check("four pairs of keys, all of them their own",
          all(len(private) == 44 and len(public) == 44 and len(base64.b64decode(private)) == 32 and len(base64.b64decode(public)) == 32 for private, public in made)
          and len({private for private, _ in made}) == 4 and len({public for _, public in made}) == 4)


def handles():
    check("a follower id is eight digits that never change",
          follower_id("ana", GROUP) == follower_id("ana", GROUP)
          and len(follower_id("ana", GROUP)) == 8
          and all(char in "0123456789abcdef" for char in follower_id("ana", GROUP))
          and follower_id("ana", GROUP) != follower_id("bo", GROUP)
          and follower_id("ana", GROUP) != follower_id("ana", "other"))
    check("... even for the empty ones", len(follower_id("", "")) == 8)


def travels():
    whole = order(9, kind="blink", step_ms=250, seconds=5, line=("aaaaaaaa",) * 64)
    check("a rhythm with a full line travels and comes back the same one", Reader(GROUP, PUBLIC).read(signed(whole, PRIVATE), NOW) == whole)
    again = signed(order(), PRIVATE)
    check("the same key writes the same bytes twice", again["body"] == signed(order(), PRIVATE)["body"] and again["sig"] == signed(order(), PRIVATE)["sig"])
    check("the envelope of the event is ignored beyond its two parts",
          Reader(GROUP, PUBLIC).read({**again, "extra": 1, "type": "order"}, NOW) is not None)


def bounds():
    # A body at its exact bound: 4,000 characters goes, one more is no order.
    base = json.loads(signed(order(), PRIVATE)["body"])
    base["by"] = ""
    room = 4000 - len(json.dumps(base))
    check("the room of the bound is honest", room > 0, room)
    at = NOW + 1500

    def body_of(padding):
        base["by"] = "x" * padding
        return signed(Order(**{**base, "group": GROUP, "at": at}), PRIVATE)

    reader = Reader(GROUP, PUBLIC)
    check("a body of exactly 4,000 characters is read", reader.read(body_of(room), NOW) is not None and len(json.loads(body_of(room)["body"])) == 10)
    reader = Reader(GROUP, PUBLIC)
    began = time.perf_counter()
    got = reader.read(body_of(room + 1), NOW)
    check("one character over it is no order, and quickly", got is None and reader.refused["malformed"] == 1 and time.perf_counter() - began < 0.005, got)
    reader = Reader(GROUP, PUBLIC)
    check("... and one under it, too", reader.read(body_of(room - 1), NOW) is not None)

    reader = Reader(GROUP, PUBLIC)
    check("an id of 64 goes and 65 is no order",
          reader.read(signed(order(1, id="a" * 64), PRIVATE), NOW) is not None
          and reader.read(signed(order(2, id="a" * 65), PRIVATE), NOW) is None)
    reader = Reader(GROUP, PUBLIC)
    check("an action of 120 goes and 121 is no order",
          reader.read(signed(order(3, action="a" * 120), PRIVATE), NOW) is not None
          and reader.read(signed(order(4, action="a" * 121), PRIVATE), NOW) is None)
    reader = Reader(GROUP, PUBLIC)
    check("a line of 64 goes and 65 is no order",
          reader.read(signed(order(5, line=("a" * 8,) * 64), PRIVATE), NOW) is not None
          and reader.read(signed(order(6, line=("a" * 8,) * 65), PRIVATE), NOW) is None)
    reader = Reader(GROUP, PUBLIC)
    check("a hold of 10 s goes and one more millisecond is no order",
          reader.read(signed(order(7, hold_ms=10000), PRIVATE), NOW) is not None
          and reader.read(signed(order(8, hold_ms=10001), PRIVATE), NOW) is None)
    reader = Reader(GROUP, PUBLIC)
    check("a rhythm of 60 s goes and one more is no order",
          reader.read(signed(order(9, kind="blink", step_ms=250, seconds=60), PRIVATE), NOW) is not None
          and reader.read(signed(order(10, kind="blink", step_ms=250, seconds=61), PRIVATE), NOW) is None)
    reader = Reader(GROUP, PUBLIC)
    began = time.perf_counter()
    check("a signature of the right shape but the wrong length is no order",
          reader.read({"type": "order", "body": "{}", "sig": base64.b64encode(b"\x00" * 63).decode("ascii")}, NOW) is None
          and reader.refused["malformed"] == 1 and time.perf_counter() - began < 0.005)


def moments_edge():
    check("press with a place and a step waits its turn", moments(order(at=0, step_ms=300, hold_ms=500), 2, True) == [(600, "emote_salute", 500)])
    check("stop and the numbers give nothing to press", moments(order(kind="stop", action=""), 1, True) == [] and moments(order(kind="line", action=""), 1, False) == [])
    check("blink of one second in a ship", moments(order(at=0, kind="blink", step_ms=500, seconds=1), 0, True) == [(0, ON, 0), (500, OFF, 0), (1000, ON, 0)])
    check("... and on foot", moments(order(at=0, kind="blink", step_ms=500, seconds=1), 0, False) == [(0, TORCH, 0), (500, TORCH, 0)])
    check("a run with no line has no beat to light", moments(order(at=0, kind="run", step_ms=250, seconds=1, line=()), 0, True) == [(0, OFF, 0), (1000, ON, 0)])
    check("a place beyond the line stays in the dark", moments(order(at=0, kind="run", step_ms=250, seconds=1), 9, True) == [(0, OFF, 0), (1000, ON, 0)])
    check("no place, nothing", moments(order(), None, True) == [] and moments(order(kind="blink", step_ms=250, seconds=2), None, False) == [])
    check("the four ways of leaving the lights", [rest(True, False), rest(True, True), rest(False, True), rest(False, False)] == [ON, "", TORCH, ""])
    names = {"v_jettison": True, "v_jettison_volatile_cargo": True, "my_jettisoning": False, "jettison": True, "": False, "v_lights_on": False}
    check("... known by its words, whole words only", {name: forbidden(name) for name in names} == names)
    try:
        order().at = 0
        frozen = False
    except Exception:
        frozen = True
    check("a frozen order stays frozen", frozen)


def flood_edge():
    reader = Reader(GROUP, PUBLIC)
    read = lambda number, after=0, **more: reader.read(signed(order(number, at=NOW + after, **more), PRIVATE), NOW + after) is not None  # noqa: E731
    check("four in the window go, the fifth does not", [read(n, n * 100) for n in range(5)] == [True] * 4 + [False])
    check("a stop in the middle does not spend the window", read(10, 100, kind="stop", action="") and read(11, 200, kind="stop", action=""))
    check("... and after two seconds from the first the window has room again", read(12, 2100))
    reader = Reader(GROUP, PUBLIC)
    reader.read(signed(order(30), PRIVATE), NOW)
    for number in range(257):  # the memory of ids is a few hundred, not every one
        reader.read(signed(order(1000 + number, kind="line", action=""), PRIVATE), NOW)
    check("an id is forgotten after a few hundred others", reader.read(signed(order(30), PRIVATE), NOW) is not None)
    reader = Reader(GROUP, PUBLIC)
    got = [reader.read(signed(order(40 + index, at=NOW + shift), PRIVATE), now) for index, (shift, now) in enumerate(((-1000, NOW), (-1001, NOW), (10000, NOW), (10001, NOW)))]
    check("the edges of late and early, to the millisecond",
          [got[0] is not None, got[1] is None, got[2] is not None, got[3] is None]
          and [reader.refused["late"], reader.refused["early"]] == [1, 1], (got, reader.refused))


def clock_edge():
    mine = ServerClock(timer=lambda: 0.0)
    check("nothing to measure, nothing known", mine.measure(lambda: 1.0, tries=0) is False and mine.now_ms() is None and mine.error_ms is None)

    class Mini:
        """A server 5 s ahead, a trip of 10 ms out and 90 ms back."""

        def __init__(self):
            self.seconds = 0.0

        def timer(self):
            return self.seconds

        def ask(self):
            self.seconds += 0.010
            answer = self.seconds * 1000 + 5000
            self.seconds += 0.090
            return answer

    world = Mini()
    mine = ServerClock(timer=world.timer)
    check("asked once, the quickest trip is kept within its own word",
          mine.measure(world.ask) and abs(mine.error_ms - 50) < 0.001 and abs(mine.now_ms() - (world.seconds * 1000 + 5000)) <= mine.error_ms)
    before = mine.now_ms()

    def gone():
        raise OSError("no network")

    check("a second ask that answers nothing leaves what was known", mine.measure(gone, tries=2) is False and mine.now_ms() == before)
    check("an answer that is no time is no answer",
          all(ServerClock(timer=lambda: 0.0).measure(lambda value=value: value, tries=1) is False for value in (float("inf"), float("-inf"), True, None)))


section("the keys", keys)
section("the numbers", handles)
section("the travels", travels)
section("the bounds", bounds)
section("what each one does, at the edges", moments_edge)
section("the flood and the memory", flood_edge)
section("the server's clock, at the edges", clock_edge)
finish()
