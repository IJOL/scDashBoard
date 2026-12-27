r"""Tests for the player's own spot from a `/showlocation` (helpers.atlas.turn), on the readings that
were made in the game on 2026-12-27 (the maps' design, section 6).

Run from the project root:  .venv\Scripts\python.exe tests\test_turn.py
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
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


from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.turn import KNOWN, Turn, body_at, measure, on_body, read_point  # noqa: E402

NYX = (6469339219.763, -3794425469.167, 0.0)
PAD = (1798385313.959, (6469915591.204, -3794306578.906, 808551.425))
SAME = (1798385368.786, (6469910576.000, -3794284433.775, 808551.425))
OTHER = (1798385897.585, (6469820168.500, -3793949821.840, 736529.665))


def the_atlas():
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [], "bodies": [
        ["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)], ["Pyro5e", "Fuego", "pyro", 60.0, None, None, "", [1.0e9, 0.0, 0.0]],
        ["Pyro1", "Pyro I", "pyro", 300.0, 3.0, None, "", None]]})


def text_checks():
    check("what the game leaves on the clipboard", read_point("Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702") == (6448258183.142506, -3813503950.390166, 5890.061702))
    check("... with whatever is around it", read_point("  Coordinates: x:1 y:-2.5 z:3\r\n") == (1.0, -2.5, 3.0))
    for text in ("", None, 7, "hello", "Coordinates: x:1 y:2", "Coordinates: x:a y:2 z:3", "my secret Coordinates: x:1 y:2 z:3", "Coordinates: x:1 y:2 z:3 and more", "Coordinates: x:1 y:2 z:3" + " " * 300):
        check(f"{str(text)[:30]!r} is none", read_point(text) is None, read_point(text))


def body_checks():
    atlas = the_atlas()
    check("a reading on the ground is of its planet", body_at(atlas, PAD[1]).id == "Nyx1")
    check("one in space is of none", body_at(atlas, (6448258183.1, -3813503950.4, 5890.1)) is None and body_at(atlas, (0.0, 0.0, 0.0)) is None)
    check("a moon by its own size", body_at(atlas, (1.0e9 + 61000.0, 0.0, 0.0)).id == "Pyro5e" and body_at(atlas, (1.0e9 + 95000.0, 0.0, 0.0)) is None)


def turn_checks():
    nyx, turn = the_atlas().bodies["Nyx1"], KNOWN["Nyx1"]
    one, two, three = (on_body(nyx, turn, point, at) for at, point in (PAD, SAME, OTHER))
    check("the same place 55 seconds later is the same to a metre, though it has gone 22 km with the ground", math.dist(one, two) * 1000 < 1.5 and math.dist(PAD[1], SAME[1]) > 22000, math.dist(one, two) * 1000)
    check("the other site is where it was, 154 km away", abs(math.dist(one, three) - 153.6) < 1.5, math.dist(one, three))
    check("... at its height over the centre", abs(math.hypot(*three) - 1000) < 1.0 and three[2] == OTHER[1][2] / 1000, three)
    check("a day later it is there still", math.dist(one, on_body(nyx, turn, PAD[1], PAD[0] + 3600 * nyx.day)) * 1000 < 1.5)
    check("half a day later it is at the other side", math.dist(one[:2], [-v for v in on_body(nyx, turn, PAD[1], PAD[0] + 1800 * nyx.day)[:2]]) < 0.01)
    check("without a turn, or without a day, nobody knows", on_body(nyx, None, *PAD[::-1]) is None and on_body(the_atlas().bodies["Pyro5e"], Turn(0.0, 0.0), (1.0e9, 1.0, 1.0), 5.0) is None)

    # measuring it
    again = measure(nyx, OTHER[1], OTHER[0], three)
    check("a reading at a place that is known gives the turn, the same from another place and another moment",
          math.dist(on_body(nyx, again, SAME[1], SAME[0]), two) * 1000 < 1.0, again)
    off = [value + 0.05 for value in three[:2]] + [three[2]]
    check("... and one that is 50 m off gives one that is as much off", math.dist(on_body(nyx, measure(nyx, OTHER[1], OTHER[0], off), SAME[1], SAME[0]), two) * 1000 < 120)
    def why(body, *reading):
        """Why it is not measured, or "" when it is."""
        try:
            measure(body, *reading)
        except ValueError as said:
            return str(said)
        return ""
    check("near a pole it is not measured, and it is said: a step there is many degrees", "pole" in why(nyx, (NYX[0] + 10.0, NYX[1], 1.0e6), 5.0, (0.01, 0.0, 1000.0)))
    check("nor on a body whose day nobody knows", "day" in why(the_atlas().bodies["Pyro5e"], (1.0e9 + 60000.0, 0.0, 0.0), 5.0, (60.0, 0.0, 0.0)))
    # how far north one is does not turn: a place that is not there cannot be where the reading was made
    x, y, z = three
    check("nor at a place that is on the other side of the equator", why(nyx, OTHER[1], OTHER[0], (x, y, -z)) == "Not there: you typed /showlocation 1,656 km further north", why(nyx, OTHER[1], OTHER[0], (x, y, -z)))
    south = why(nyx, (NYX[0] + 800000.0, NYX[1], -600000.0), 5.0, (600.0, 0.0, 800.0))
    check("... wherever that is", south == "Not there: you typed /showlocation 1,571 km further south", south)
    def north(km):
        """A spot that far north of the other site, on the ground."""
        up = math.asin(z / math.hypot(*three)) + km / 1000
        flat = math.cos(up) / math.hypot(x, y)
        return 1000 * flat * x, 1000 * flat * y, 1000 * math.sin(up)
    check("... though a landing zone is some kilometres wide", [why(nyx, OTHER[1], OTHER[0], north(km)) == "" for km in (0, 8, -8, 30, -30)] == [True, True, True, False, False],
          [why(nyx, OTHER[1], OTHER[0], north(km)) for km in (0, 8, -8, 30, -30)])


for title, body in (("the text", text_checks), ("the planet", body_checks), ("the turn", turn_checks)):
    section(title, body)
finish()
