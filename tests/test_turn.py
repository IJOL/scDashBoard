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


from helpers.atlas.atlas import TURNED, VERSION, Atlas, Body, turned  # noqa: E402
from helpers.atlas.calibration import KNOWN  # noqa: E402
from helpers.atlas.turn import Turn, body_at, measure, on_body, read_point  # noqa: E402

NYX = (6469339219.763, -3794425469.167, 0.0)
PAD = (1798385313.959, (6469915591.204, -3794306578.906, 808551.425))
SAME = (1798385368.786, (6469910576.000, -3794284433.775, 808551.425))
OTHER = (1798385897.585, (6469820168.500, -3793949821.840, 736529.665))


def the_atlas():
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [], "bodies": [
        ["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)], ["Pyro5e", "Fuego", "pyro", 465.67, None, None, "", [42364517620.414696, -7328409974.584119, 0.0]],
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
    x, y, z = atlas.bodies["Pyro5e"].centre
    check("a moon by its own size", body_at(atlas, (x + 466000.0, y, z)).id == "Pyro5e" and body_at(atlas, (x + 700000.0, y, z)) is None)


def pyro_checks():
    """The user, 2026-12-30: "estoy en fuego en la unica marca del planeta", with no mark of them on the map. The game
    has the whole of Pyro turned from where its files put it, and Fuego does not turn at all."""
    outpost = (-275.511, 20.378, -376.469)
    reading, later = (-3780114613.035898, -42826919628.018745, -376545.407766), (-3780114613.035389, -42826919628.01808, -376545.407294)
    fuego = the_atlas().bodies["Pyro5e"]
    check("a reading at Fuego's outpost is on Fuego", getattr(body_at(the_atlas(), reading), "id", None) == "Pyro5e")
    here, still = (on_body(fuego, KNOWN["Pyro5e"], point, at) for point, at in ((reading, 1798654409.486), (later, 1798654425.560)))
    check("... at the outpost, by the angle that the app has", math.dist(here, outpost) < 0.13, (here, math.dist(here, outpost)))
    check("... and it stays there, for that moon does not turn", math.dist(here, still) < 1e-5 and math.dist(here, on_body(fuego, KNOWN["Pyro5e"], reading, 1.9e9)) < 1e-9, math.dist(here, still))
    from helpers.overlay.whereabouts import name_of
    lone = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [
        ["Pyro5e", "Fuego", "pyro", 465.67, None, None, "", None], ["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", None]],
        "places": [["", "Derelict Outpost", "Outpost", "", "Pyro5e", *outpost, ""], *(["", "Derelict Outpost", "Outpost", "", "Nyx1", float(n), 0.0, 900.0, ""] for n in range(40))]})
    near = (outpost[0] + 1.0, outpost[1] + 0.6, outpost[2])
    check("a kilometre from it, it is said so, though other planets have many of that name", name_of(lone, "Pyro5e", near).endswith(" km from Derelict Outpost"), name_of(lone, "Pyro5e", near))
    # Ruin Station goes round Terminus with its ground: the user was there twice, an hour and three quarters apart
    ruin = (-315.346452214, 302.409057066, -100.477857041)
    terminus = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [
        ["Pyro6", "Terminus", "pyro", 285.0, 2.86999989, None, "", [-52336519522.54081, -43918227841.00922, 0.0]]], "places": [["", "Ruin Station", "Station", "", "Pyro6", *ruin, ""]]})
    for at, point in ((1798653261.684, (-48118079644.88438, 48502739535.632355, -99691.892648)), (1798659558.493, (-48118672523.003975, 48503310414.5503, -99790.860507))):
        body = body_at(terminus, point)
        km = on_body(body, KNOWN["Pyro6"], point, at) if body else (0, 0, 0)
        check("a station in orbit is of its planet, and turns with it", body is not None and math.dist(km, ruin) < 1.0 and "Ruin Station" in name_of(terminus, "Pyro6", km), (km, math.dist(km, ruin)))
    check("... and a little farther out one is in space", body_at(terminus, tuple(c + d for c, d in zip(terminus.bodies["Pyro6"].centre, (0.0, 0.0, 480000.0)))) is None)

    # Pyro IV: twice at Goner's Deal without moving, 79 seconds apart (the user, 2026-12-30)
    deal = (104.78606505799999, -151.985391511, 265.30541497599995)
    fourth = Body("Pyro4", "Pyro IV", "pyro", 321.4, 4.09000015, None, "", (-3704137173.5709033, -43071659033.47023, 0.0))
    for point, at in (((-3704316901.81917, -43071616933.352905, 265326.319173), 1798668137.3518193), ((-3704318225.232144, -43071623047.70871, 265326.319443), 1798668216.7715647)):
        km = on_body(fourth, KNOWN.get("Pyro4"), point, at)
        check("Pyro IV turns by its day, from Goner's Deal", km is not None and math.dist(km, deal) < 0.05, km)
    check("Nyx is where its files say", the_atlas().bodies["Nyx1"].centre == NYX and set(TURNED) == {"pyro"})
    check("what is turned can be put back, for a file of the atlas", math.dist(turned(turned((4.0e10, -7.0e9, 5.0), "pyro"), "pyro", back=True), (4.0e10, -7.0e9, 5.0)) < 0.01)


def turn_checks():
    nyx, turn = the_atlas().bodies["Nyx1"], KNOWN["Nyx1"]
    one, two, three = (on_body(nyx, turn, point, at) for at, point in (PAD, SAME, OTHER))
    check("the same place 55 seconds later is the same to a metre, though it has gone 22 km with the ground", math.dist(one, two) * 1000 < 1.5 and math.dist(PAD[1], SAME[1]) > 22000, math.dist(one, two) * 1000)
    check("the other site is where it was, 154 km away", abs(math.dist(one, three) - 153.6) < 1.5, math.dist(one, three))
    check("... at its height over the centre", abs(math.hypot(*three) - 1000) < 1.0 and three[2] == OTHER[1][2] / 1000, three)
    check("a day later it is there still", math.dist(one, on_body(nyx, turn, PAD[1], PAD[0] + 3600 * nyx.day)) * 1000 < 1.5)
    check("half a day later it is at the other side", math.dist(one[:2], [-v for v in on_body(nyx, turn, PAD[1], PAD[0] + 1800 * nyx.day)[:2]]) < 0.01)
    check("without a turn nobody knows", on_body(nyx, None, *PAD[::-1]) is None)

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
    x, y, z = the_atlas().bodies["Pyro5e"].centre
    check("on a body that does not turn it is", why(the_atlas().bodies["Pyro5e"], (x + 465000.0, y, z), 5.0, (465.0, 0.0, 0.0)) == "")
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


for title, body in (("the text", text_checks), ("the planet", body_checks), ("Pyro", pyro_checks), ("the turn", turn_checks)):
    section(title, body)
finish()
