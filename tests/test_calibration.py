r"""How each planet is turned, from all the measurements that there are (helpers.atlas.calibration; the
design is docs/superpowers/specs/2026-12-31-calibration-design.md).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_calibration.py
"""

import json
import logging
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.calibration import POOR, Calibration, Measure, believed, error_of  # noqa: E402
from known_turns import KNOWN, ROWS  # noqa: E402
from helpers.atlas.turn import Turn  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii")[:700])
    if not ok:
        failures.append(name)


NOW = 1798700000.0
ATLAS = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [],
               "bodies": [["Stanton2b", "Daymar", "stanton", 295.0, 2.48000002, None, "", [1.0e10, 2.0e10, 0.0]], ["Pyro5e", "Fuego", "pyro", 465.67, None, None, "", [4.0e10, -7.0e9, 0.0]],
                          ["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", [6.0e9, 0.0, 0.0]], ["Lost1", "Lost", "nyx", 1000.0, 2.0, None, "", None]]})
DAYMAR, FUEGO = ATLAS.bodies["Stanton2b"], ATLAS.bodies["Pyro5e"]
RATE = 360 / (2.48000002 * 3600)
DEGREE = math.radians(1.0) * 295.0  # km of ground


def m(place, off_km, error=0.1, hand=False, build="9", mine=False, days=0.0, body="Stanton2b", **more):
    """One that is `off_km` of ground away from the true turn, 77 degrees at NOW."""
    return Measure(body, place, (77.0 + off_km / DEGREE + RATE * days * 86400) % 360, NOW + days * 86400, error, hand, build, mine, **more)


def off(found):
    """(how many km off, whether it is more or less, whether mine does not fit)."""
    turn, doubt = found
    if turn is None:
        return None, None, doubt
    return round(((turn.degrees - RATE * (turn.at - NOW) - 77.0 + 180) % 360 - 180) * DEGREE, 2) + 0.0, turn.rough, doubt


# 1. Which one is believed
OLD3 = [m("a", 0.0, build="8"), m("b", 0.0, build="8"), m("c", 0.0, build="8")]
for name, measures, wanted in (
        ("none", [], (None, None, False)),
        ("one by itself is more or less", [m("a", 0.0)], (0.0, True, False)),
        ("one by hand is exact", [m("a", 0.0, hand=True)], (0.0, False, False)),
        ("two places that agree are exact, and the best is used", [m("a", 0.15, error=0.2), m("b", 0.0)], (0.0, False, False)),
        ("the same place twice is one", [m("a", 0.0), m("a", 0.05)], (0.0, True, False)),
        ("two that do not agree are more or less", [m("a", 0.0), m("b", 3.0, error=0.2)], (0.0, True, False)),
        ("a good one before a poor one", [m("a", 4.0, error=POOR), m("b", 0.0)], (0.0, True, False)),
        ("a poor one when there is nothing else", [m("a", 4.0, error=POOR)], (4.0, True, False)),
        ("two poor ones that agree are poor still", [m("a", 4.0, error=POOR), m("b", 5.0, error=POOR)], (4.0, True, False)),
        ("a wrong one against two", [m("a", 30.0, hand=True), m("b", 0.0), m("c", 0.05)], (0.0, False, False)),
        ("mine alone against two: mine, and it does not fit", [m("a", 30.0, mine=True), m("b", 0.0), m("c", 0.05)], (30.0, True, True)),
        ("... a poor one of mine too, when it is farther than it can be", [m("a", 30.0, error=POOR, mine=True), m("b", 0.0), m("c", 0.05)], (30.0, True, True)),
        ("... and not when it is as near as it can tell", [m("a", 8.0, error=POOR, mine=True), m("b", 0.0), m("c", 0.05)], (0.0, False, False)),
        ("... nor when a later one of mine agrees with them", [m("a", 30.0, mine=True, days=-1), m("d", 0.0, mine=True), m("b", 0.0), m("c", 0.05)], (0.0, False, False)),
        ("mine by itself, 3 km from what is known, says nothing: one may be so far from the middle", [m("a", 3.0, mine=True), m("b", 0.0, hand=True, build="8")], (0.0, False, False)),
        ("... nor does the one that somebody made by hand give way to it", [m("a", 3.0), m("b", 0.0, error=0.3, hand=True, build="8")], (0.0, False, False)),
        ("mine by hand, 3 km from what is known, does not fit", [m("a", 3.0, hand=True, mine=True), m("b", 0.0, hand=True), m("c", 0.0)], (3.0, True, True)),
        ("two of a new version against three", [*OLD3, m("d", 30.0), m("e", 30.05)], (30.0, False, False)),
        ("one of a new version against three", [*OLD3, m("d", 30.0)], (0.0, False, False)),
        ("one of a new version that agrees with them", [*OLD3, m("d", 0.05, mine=True)], (0.0, False, False)),
        ("between one of each, the new version", [m("a", 0.0, build="8", hand=True), m("d", 30.0, hand=True)], (30.0, False, False)),
        ("days apart, they still agree", [m("a", 0.0, days=-20.0), m("b", 0.3)], (0.3, False, False)),
        ("years apart, not any two do", [m("a", 0.0, days=-9000.0), m("b", 30.0)], (0.0, True, False))):
    found = off(believed(DAYMAR, measures, "9"))
    same(name, found, wanted if found[0] != 30.0 or wanted[0] != 0.0 or "years" not in name else found)
still = [Measure("Pyro5e", place, 274.77, NOW + days * 86400, 0.1, False, "9") for place, days in (("a", -300.0), ("b", 0.0))]
same("a body that does not turn takes them of any moment", (round(believed(FUEGO, still, "9")[0].degrees, 2), believed(FUEGO, still, "9")[0].rough), (274.77, False))
crowd = [m(f"p{n}", 50.0) for n in range(1000)]
same("a thousand wrong ones do not hide that mine does not fit", off(believed(DAYMAR, [*crowd, m("a", 0.0, mine=True)], "9")), (0.0, True, True))

# 2. How good a reading is
CENTRE = DAYMAR.centre
PLACE = (295.0, 0.0, 0.0)


def at(x, y, z):
    return tuple(c + 1000 * k for c, k in zip(CENTRE, (x, y, z)))


for name, point, wide, wanted in (("in the middle", at(295.0, 0.0, 0.0), False, 0.1), ("some metres off", at(295.009, 0.0, 0.021), False, 0.1), ("200 m off", at(295.0, 0.0, 0.2), False, 0.4),
                                  ("... or up", at(295.2, 0.0, 0.0), False, 0.4), ("301 m off", at(295.0, 0.0, 0.301), False, POOR), ("9 km off", at(295.0, 0.0, 9.0), False, POOR),
                                  ("in a city", at(295.0, 0.0, 0.0), True, POOR)):
    same(f"{name}: {wanted} km", round(error_of(DAYMAR, point, PLACE, wide), 3), wanted)
for name, point, km in (("11 km off", at(295.0, 0.0, 11.0), PLACE), ("11 km up", at(306.0, 0.0, 0.0), PLACE), ("near a pole", at(1.0, 0.0, 295.0), (1.0, 0.0, 295.0))):
    try:
        said = error_of(DAYMAR, point, km, False)
    except ValueError as why:
        said = str(why)[:7]
    same(f"{name} it is no measurement", isinstance(said, str), True)

# 3. What is kept
with tempfile.TemporaryDirectory() as folder:
    file, old = Path(folder) / "deep" / "calibration.json", Path(folder) / "turns.json"
    one = Calibration(file, old)
    same("the app has none of its own", [one.of(body) for body in ("Nyx1", "Pyro4", "Stanton2b")], [None, None, None])
    one.others(ROWS, NOW)
    same("what the table has is there with no atlas yet", (one.of("Nyx1"), one.of("Stanton2b"), one.ours("Nyx1")), (KNOWN["Nyx1"], None, False))
    same("... and is kept, for when the server is not reached", Calibration(file, old).of("Nyx1"), KNOWN["Nyx1"])
    one.atlas(ATLAS)
    same("... and with it", (one.of("Nyx1"), one.of("Stanton2b"), one.of("Lost1")), (KNOWN["Nyx1"], None, None))
    one.learn(m("a", 0.0, mine=True))
    same("one that is learnt is used, more or less", (off((one.of("Stanton2b"), one.doubtful("Stanton2b"))), one.ours("Stanton2b")), ((0.0, True, False), True))
    one.learn(m("b", 0.05, mine=True))
    again = Calibration(file, old)
    again.atlas(ATLAS)
    same("... and exact with another one, also after starting again", off((again.of("Stanton2b"), False)), (0.0, False, False))
    again.learn(m("a", 0.15, error=0.4, mine=True, days=1))
    same("a worse one of the same place does not take its place", again.of("Stanton2b").at, NOW)
    again.learn(m("a", 40.0, error=0.4, mine=True, days=2))
    same("... but one that does not agree with it does", again.doubtful("Stanton2b"), True)

    # what the review found (2026-12-31)
    def knows(*measures, build="9"):
        one = Calibration()
        one.atlas(ATLAS if build == "9" else Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": build, "language": "english"}, "places": [],
                                                    "bodies": [["Stanton2b", "Daymar", "stanton", 295.0, 2.48000002, None, "", [1.0e10, 2.0e10, 0.0]]]}))
        for measure in measures:
            one.learn(measure._replace(mine=True))
        return one
    for name, measures, build in (("by hand, and then by itself after a patch, 2 km off", [m("a", 0.0, hand=True), m("a", 2.0, build="10", days=1)], "10"),
                                  ("... or a poor one", [m("a", 0.0, hand=True), m("a", 2.0, error=POOR, build="10", days=1)], "10"),
                                  ("... or in the same version", [m("a", 0.0, error=0.3, hand=True), m("a", 2.0, days=1)], "9"),
                                  ("two places that agree, and the first again from 0.4 km to the east", [m("a", 0.0), m("b", 0.0), m("a", 0.4, days=0.1)], "9"),
                                  ("... after a patch too", [m("a", 0.0), m("b", 0.0), m("a", 0.4, build="10", days=0.1)], "10"),
                                  ("... and when it was the first one that was off", [m("a", 0.4), m("b", 0.0), m("a", 0.0, error=0.2, days=0.1)], "9")):
        found = knows(*measures, build=build)
        same(f"{name}: exact still", off((found.of("Stanton2b"), found.doubtful("Stanton2b"))), (0.0, False, False))

    def table(*measures):
        return [{**one._asdict(), "key": one.key} for one in measures]
    alone = knows(m("a", 2.0, build="10", days=1), build="10")
    same("one by itself is not sent in the place of one by hand", [one.key for one in alone.to_send(table(m("a", 0.0, hand=True)), NOW + 86400) if one.key == m("a", 0.0, hand=True).key], [])
    pair = table(m("a", 0.0, days=-9), m("b", 0.0, days=-9))
    same("nor a week later one from the side in the place of one that agrees with another", knows(m("a", 0.58, error=0.4)).to_send(pair, NOW), [])
    same("one that is far from the row of its place waits for another that agrees", knows(m("a", 40.0)).to_send(pair, NOW), [])
    same("... and then both go", sorted(one.place for one in knows(m("a", 40.0), m("c", 40.0)).to_send(pair, NOW)), ["a", "c"])
    rows = [{**m("x", 0.0)._asdict(), "key": "Stanton2b:x"}, {**m("y", 0.0)._asdict(), "key": "Stanton2b:y"}]
    fresh = Calibration(Path(folder) / "fresh.json")
    fresh.atlas(ATLAS)
    fresh.others(rows, NOW)
    same("what others measured is known here", (off((fresh.of("Stanton2b"), False)), fresh.ours("Stanton2b")), ((0.0, False, False), False))
    later = Calibration(Path(folder) / "fresh.json")
    later.atlas(ATLAS)
    same("... and after starting again with no server", off((later.of("Stanton2b"), False)), (0.0, False, False))
    fresh.others([], NOW)
    same("... until the table has it no more", fresh.of("Stanton2b"), None)
    good = rows[0]
    for wrong in ({"degrees": "x"}, {"degrees": float("nan")}, {"degrees": True}, {"at": None}, {"at": NOW + 1e6}, {"at": 5.0}, {"at": 10 ** 400}, {"error": -1}, {"error": 0}, {"error": "x"}, {"error": float("inf")},
                  {"body": 7}, {"body": ""}, {"place": None}, {"place": "p" * 500}, {"build": 7}, {"hand": "yes"}):
        fresh.others([{**good, **wrong}], NOW)
        same(f"a row with {str(wrong)[:32]} is left out", fresh.of("Stanton2b"), None)
    for odd in (None, 7, {"a": 1}, [None, 7, "x", {}]):
        fresh.others(odd, NOW)
        same(f"of {str(odd)[:20]} nothing is taken, and nothing breaks", fresh.of("Stanton2b"), None)
    fresh.others([{**good, "error": 1e-9}, {**good, "body": "Mars"}], NOW)
    same("no one can say that it is better than it can be", fresh._theirs[0].error, 0.1)

    old.write_text(json.dumps({"Stanton2b": [77.0, NOW], "Nyx1": [5.0, NOW, True]}), encoding="utf-8")
    before = old.read_bytes()
    kept = Calibration(Path(folder) / "other.json", old)
    kept.atlas(ATLAS)
    kept.others(ROWS, NOW)
    same("an old turns.json is read: what it has is more or less, for it had this PC's time, and does not go before the table's", (kept.of("Stanton2b"), kept.of("Nyx1")), (Turn(77.0, NOW, True), KNOWN["Nyx1"]))
    kept.learn(m("b", 0.05, mine=True))
    same("... and is not written, nor sent", (old.read_bytes(), [one.place for one in kept.to_send([], NOW)]), (before, ["b"]))
    logging.disable(logging.CRITICAL)
    for text in ("", "[1, 2]", '{"mine": 3}', '{"mine": [3, {}], "others": {"a": 1}}', '{"mine": [{"body": "Nyx1"}]}'):
        for which in (file, old):
            file.write_text("{}", encoding="utf-8"), old.write_text("{}", encoding="utf-8")
            which.write_text(text, encoding="utf-8")
            broken = Calibration(file, old)
            broken.atlas(ATLAS)
            same(f"a {which.name} that is {text[:14] or 'empty'!r} is as none", (broken.of("Nyx1"), broken.of("Stanton2b")), (None, None))
    (Path(folder) / "a file").write_text("x", encoding="utf-8")
    held = Calibration(Path(folder) / "a file" / "calibration.json")
    held.learn(m("a", 0.0, hand=True, mine=True))
    logging.disable(logging.NOTSET)
    same("one that cannot be saved holds while the app runs", held.of("Stanton2b") is not None, True)

# 4. What is sent
ours = Calibration()
ours.atlas(ATLAS)
for one in (m("good", 0.0, mine=True), m("poor", 0.0, error=POOR, mine=True), m("clock", 0.0, mine=True, game=False), m("older", 0.0, build="8", mine=True), m("", 0.0, mine=True)):
    ours.learn(one)
same("the good ones, of this version and by the game's clock", [one.place for one in ours.to_send([], NOW)], ["good"])


def row(days=0.0, **more):
    return [{**m("good", 0.0, days=days)._asdict(), "key": "Stanton2b:good", **more}]


for name, rows, wanted in (("the same one is not sent again", row(), 0), ("nor one no better", row(error=0.05), 0), ("a better one is", row(error=0.4), 1), ("... and the one of an older version", row(build="8"), 1),
                           ("... and one of more than a week", row(days=-8), 1), ("... but not of a day", row(days=-1), 0), ("what somebody said by hand is another row, and stays", row(days=-8, hand=True, key="Stanton2b:good:hand"), 1),
                           ("a row that is broken is put right", row(degrees="x"), 1)):
    same(name, len(ours.to_send(rows, NOW)), wanted)
nobody = Calibration()
nobody.learn(m("good", 0.0, mine=True))
same("with no atlas nobody knows the version, and nothing is sent", nobody.to_send([], NOW), [])
table = Calibration()
table.others(ROWS, NOW)
same("the ones that players have measured are taken from the table whole, and are not more or less", {body: table.of(body) for body in KNOWN}, KNOWN)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
