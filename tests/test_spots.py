r"""Tests for the places in the game's sentences, on its telemetry and in the group's states
(helpers.atlas.spots, helpers.realtime.payload).

Run from the project root:  .venv\Scripts\python.exe tests\test_spots.py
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


from small_atlas import R, the_atlas  # noqa: E402


def text_checks():
    from helpers.atlas.spots import Finder, Spot
    find = Finder(the_atlas()).in_text
    padre = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
    for text in ("Go to Padre's Storage", "Return to Padre\u2019s Storage", "GO TO PADRE'S STORAGE", "Padre's Storage: neutralize the target", "Deliver 3/5 boxes to Padre's Storage."):
        check(f"{text!r} names it", find(text) == padre, find(text))
    for text in ("Neutralize Tango Oram", "", "Go to Asteroid Mining Base", "Go to Padre's Storages", "Go to MyPadre's Storage", None):
        check(f"{text!r} names nothing", find(text) is None, find(text))
    check("the longest name wins", find("Go to Covalex Hub G7DD04").name == "Covalex Hub G7DD04" and find("Go to Covalex Hub").name == "Covalex Hub")
    check("a name of several words counts anywhere", find("Clear The Yard of hostiles").name == "The Yard")

    # names that are ordinary words, and those of a maker
    check("a name of one word counts after where it is said to be", find("Deliver the cargo to Lorville").name == "Lorville" and find("Go to Fetch").name == "Fetch")
    for text in ("Fetch the package", "Look elsewhere", "Go to fetch the package", "Leave nothing for Elsewhere Inc", "Help Hurston Security", "Goods from Hurston Dynamics"):
        check(f"{text!r} is no place", find(text) is None, find(text))
    check("one that can be nothing else counts anywhere", find("HDMS-Bezdek on Arial").name == find("The cargo for hdms-bezdek").name == "HDMS-Bezdek", find("HDMS-Bezdek on Arial"))
    check("somebody's is as one of one word", find("Go to Wheeler's").name == "Wheeler's" and find("Wheeler's crew is there") is None and find("Bring the wheeler's box") is None)
    for text in ("Ve a Lorville", "Vuelve al punto en Lorville", "Entrega la carga cerca de Lorville"):
        check(f"{text!r}, in Spanish too", (find(text) or Spot("", "", None)).name == "Lorville", find(text))

    check("letters of anywhere change nothing: a pilot may send any", find("\u0130\u0130\u0130\u0130 \u1e9e go to Lorville").name == "Lorville" and find("\u0130" * 40) is None)

    # a body
    check("a body alone is somewhere on it", find("Go to a debris field above Euterpe") == Spot("Stanton4c", "Euterpe", None), find("Go to a debris field above Euterpe"))
    check("... its name in two words anywhere", find("Nyx I: clear the camp") == Spot("Nyx1", "Nyx I", None), find("Nyx I: clear the camp"))
    check("a place says more than its body", find("Go to Padre's Storage on Nyx I") == padre)

    # what the atlas has several times
    check("a name that the atlas has three times or more is no name", find("Go to Derelict Outpost") is None and find("Go to Survey Site") is None)
    check("... though it says on which body", find("Go to the Survey Site on Daymar") == Spot("Stanton2b", "Daymar", None), find("Go to the Survey Site on Daymar"))
    check("a name on two bodies is none", find("Go to Twice") is None, find("Go to Twice"))
    check("... unless the text says which", find("Go to Twice on Daymar") == Spot("Stanton2b", "Twice", (0.0, 0.0, 295.0)), find("Go to Twice on Daymar"))
    check("a name twice on one body is there, nobody knows where", find("Go to Two Doors") == Spot("Nyx1", "Two Doors", None), find("Go to Two Doors"))
    spanish = Finder(the_atlas([["", "Cueva vieja", "Site", "", "Nyx1", 1.0, 2.0, 3.0, "Old Cave"]])).in_text
    check("the English name serves too, and the one of the game's language is written", spanish("Go to Old Cave").name == spanish("Ve a Cueva vieja").name == "Cueva vieja")
    check("an atlas without places finds bodies", Finder(the_atlas(named=())).in_text("Go to Daymar").body == "Stanton2b")


def location_checks():
    from helpers.atlas.spots import Finder, Spot
    finder = Finder(the_atlas())
    path = [{"id": "StantonSolarSystem", "display_name": "Stanton System"}, {"id": "StantonStar", "display_name": "Stanton"}, {"id": "Stanton1", "display_name": "Hurston"}]
    lorville = Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0))
    check("a place by its id, whatever its name is in that language", finder.of_location(path + [{"id": "Stanton1_Lorville", "display_name": "Villa Lor"}]) == lorville)
    check("... or by its name on that body, when the atlas has no id", finder.of_location(
        [*path[:2], {"id": "Nyx1", "display_name": "Nyx I"}, {"id": "NavPoint", "display_name": "Padre's Storage"}]) == Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0)))
    check("... but not a name of another body", finder.of_location(path + [{"id": "x", "display_name": "Padre's Storage"}]) == Spot("Stanton1", "Hurston", None))
    check("only the body: somewhere on it", finder.of_location(path) == Spot("Stanton1", "Hurston", None), finder.of_location(path))
    check("in space there is none", finder.of_location(path[:2]) is None and finder.of_location([]) is None and finder.of_location(None) is None)
    check("... nor in what is no list of places", finder.of_location([None, 7, {"id": None}]) is None)
    check("the destination of a jump, by its id", finder.of_id("Stanton1_Lorville") == lorville and finder.of_id("Stanton2b") == Spot("Stanton2b", "Daymar", None))
    check("... and one that is on no body", finder.of_id("RR_JP_PyroNyx") is None and finder.of_id("") is None and finder.of_id(None) is None)


def mark_checks():
    from helpers.atlas.spots import Finder, Spot
    mark = Finder(the_atlas()).mark
    padre, moon = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0)), Spot("Stanton4c", "Euterpe", None)
    check("a sentence that names the place lacks only the planet", mark(padre, "Go to Padre's Storage") == mark(padre, "GO TO PADRE\u2019S STORAGE") == ("", "Nyx I"), mark(padre, "Go to Padre's Storage"))
    check("... and one that does not, both", mark(padre, "Neutralize Tango Oram") == mark(padre, "") == mark(padre, None) == ("Padre's Storage", "Nyx I"), mark(padre, ""))
    check("... and one that says both, nothing", mark(padre, "Go to Padre's Storage on Nyx I") == ("", ""), mark(padre, "Go to Padre's Storage on Nyx I"))
    check("the name as a part of another word does not name it", mark(padre, "Go to Padre's Storages") == ("Padre's Storage", "Nyx I"))
    check("of a body, the body", mark(moon, "Neutralize Tango Oram") == ("", "Euterpe"), mark(moon, "Neutralize Tango Oram"))
    check("... unless the sentence says it", mark(moon, "Go to a debris field above Euterpe") == ("", ""))
    check("a body that this atlas does not have has no mark: one of a newer game", mark(Spot("Pyro9", "Somewhere", None), "") == ("", ""))
    check("... and no spot has none", mark(None, "Go to Padre's Storage") == ("", ""))
    check("asked again and again it is thought once: the overlay asks at each redraw", mark(padre, "Neutralize Tango Oram") is mark(padre, "Neutralize Tango Oram"))
    check("the name that somebody else sent is written as it came", mark(Spot("Nyx1", "Almac\u00e9n de Padre", (1.0, 2.0, 3.0)), "") == ("Almac\u00e9n de Padre", "Nyx I"))


def distance_checks():
    from helpers.atlas.spots import Spot, far, surface_km
    atlas = the_atlas()
    def spot(x, y, z, body="Nyx1"):
        return Spot(body, "x", (x, y, z))
    check("over the surface and not through it", abs(surface_km(atlas, spot(R, 0, 0), spot(0, R, 0)) - math.pi / 2 * R) < 0.001)
    check("the same place is at 0, and the opposite one at half a turn", surface_km(atlas, spot(R, 0, 0), spot(R, 0, 0)) == 0 and
          abs(surface_km(atlas, spot(R, 0, 0), spot(-R, 0, 0)) - math.pi * R) < 0.001)
    check("the height does not count", abs(surface_km(atlas, spot(R + 40, 0, 0), spot(0, R - 3, 0)) - math.pi / 2 * R) < 0.001)
    check("on another body there is none", surface_km(atlas, spot(R, 0, 0), spot(1, 0, 0, "Stanton1")) is None)
    check("... nor without a spot, nor at the centre, nor without a radius", [surface_km(atlas, a, b) for a, b in (
        (spot(R, 0, 0), Spot("Nyx1", "x", None)), (None, spot(R, 0, 0)), (spot(0, 0, 0), spot(R, 0, 0)), (spot(1, 0, 0, "Pyro5e"), spot(0, 1, 0, "Pyro5e")))] == [None] * 4)
    for km, wanted in ((0.0, "0 m"), (0.049, "50 m"), (0.35, "350 m"), (0.994, "990 m"), (0.996, "1.0 km"), (3.24, "3.2 km"), (9.94, "9.9 km"), (9.96, "10 km"), (917.6, "918 km"),
                       (2756.2, "2,756 km")):
        check(f"{km} km read {wanted}", far(km) == wanted, far(km))


def contract_checks():
    from helpers.atlas.spots import ContractSpot, Finder, Spot
    finder, where = Finder(the_atlas()), ContractSpot()
    def mission(objective, title="Put a Stop to Tango Oram"):
        return {"title": title, "objectives": [("done", True)] * 2 + ([(objective, False)] if objective else []), "total": 3, "ends": None}
    check("no contract, no place", where.update(None, finder) is None)
    check("the objective's", where.update(mission("Go to Padre's Storage"), finder).name == "Padre's Storage")
    check("it stays while the next ones name none", where.update(mission("Neutralize Tango Oram"), finder).name == "Padre's Storage" and where.update(mission(""), finder).name == "Padre's Storage")
    check("... and moves when one names another", where.update(mission("Deliver it to Lorville"), finder).name == "Lorville")
    check("another contract forgets it", where.update(mission("Neutralize Clint Lake", "Another"), finder) is None)
    first = ContractSpot()
    first.update({**mission("Go to Padre's Storage"), "id": "a", "ends": None}, finder)
    check("... also one with the same title: the game's name for it, or its end, is another", first.update({**mission("Wait"), "id": "b", "ends": None}, finder) is None and
          first.update({**mission("Go to Padre's Storage"), "id": "b", "ends": None}, finder) is not None and first.update({**mission("Wait"), "id": "b", "ends": 5.0}, finder) is None)
    check("the title serves when no objective does", where.update(mission("Wait", "Retake The Yard"), finder).name == "The Yard")
    check("... and an objective goes before it", where.update(mission("Go to Lorville", "Retake The Yard"), finder).name == "Lorville")
    check("the contract's end ends it", where.update(None, finder) is None and where.update(mission("Wait"), finder) is None)
    late = ContractSpot()
    check("without an atlas there is none", late.update(mission("Go to Padre's Storage"), None) is None)
    check("... and there is as soon as it comes", late.update(mission("Go to Padre's Storage"), finder).name == "Padre's Storage")
    gone_by = ContractSpot()
    for text in ("Go to Padre's Storage", "Neutralize Tango Oram"):
        gone_by.update(mission(text), None)
    check("... though the objective that named the place has gone by", (gone_by.update(mission("Neutralize Tango Oram"), finder) or Spot("", "", None)).name == "Padre's Storage")
    calls = []
    class Counting:
        def in_text(self, text):
            calls.append(text)
            return None
    counting, same = Counting(), ContractSpot()
    for _ in range(50):
        same.update(mission("Go to Padre's Storage"), counting)
    check("a text is looked at once, not at every frame", len(calls) <= 2, len(calls))


def group_checks():
    from helpers.atlas.spots import Spot
    from helpers.realtime.payload import read_spot, spot_payload
    padre = Spot("Nyx1", "Padre's Storage", (-600.1234567, -799.9876543, 12.3456789))
    sent = spot_payload(padre)
    check("a spot travels as its body, its name and its km to the ten metres", sent == {"body": "Nyx1", "name": "Padre's Storage", "km": [-600.12, -799.99, 12.35]}, sent)
    check("... without km when nobody knows where on it", spot_payload(Spot("Nyx1", "Nyx I", None)) == {"body": "Nyx1", "name": "Nyx I"})
    check("... and none is nothing", spot_payload(None) is None)
    check("it comes back the same", read_spot(sent) == Spot("Nyx1", "Padre's Storage", (-600.12, -799.99, 12.35)), read_spot(sent))
    check("... and without km", read_spot({"body": "Nyx1", "name": "Nyx I"}) == Spot("Nyx1", "Nyx I", None))
    for what, value in (("nothing", None), ("text", "Nyx1"), ("a list", [1]), ("no body", {"name": "x"}), ("a body that is a number", {"body": 7, "name": "x"}),
                        ("a body as long as a book", {"body": "N" * 400, "name": "x"}), ("a body with a line in it", {"body": "Nyx1\n", "name": "x"}), ("no name", {"body": "Nyx1"}),
                        ("an empty name", {"body": "Nyx1", "name": "  "})):
        check(f"{what} is no spot", read_spot(value) is None, read_spot(value))
    for what, km in (("two figures", [1, 2]), ("four", [1, 2, 3, 4]), ("text", ["1", 2, 3]), ("NaN", [float("nan"), 0, 1]), ("infinity", [float("inf"), 0, 1]), ("a yes", [True, 0, 1]),
                     ("the other end of the system", [1e9, 0, 0]), ("the centre", [0, 0, 0])):
        check(f"km that are {what}: only the body is known", read_spot({"body": "Nyx1", "name": "x", "km": km}) == Spot("Nyx1", "x", None), read_spot({"body": "Nyx1", "name": "x", "km": km}))
    long = read_spot({"body": "Nyx1", "name": "a\nb" + "\u0301" * 50 + "c" * 500})
    check("a name is one bounded line, without piles of accents", "\n" not in long.name and len(long.name) <= 120 and long.name.count("\u0301") <= 2, long.name[:40])


for title, body in (("the sentences", text_checks), ("the telemetry", location_checks), ("the marks", mark_checks), ("the distances", distance_checks),
                    ("the contract", contract_checks), ("the group", group_checks)):
    section(title, body)
finish()
