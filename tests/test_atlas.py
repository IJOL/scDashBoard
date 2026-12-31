r"""Tests for the atlas: the readers of the game's files, the builder and what the app asks
(helpers.atlas).

Run from the project root:  .venv\Scripts\python.exe tests\test_atlas.py

The game here is a tiny one that tests/game_files.py makes in a temporary folder, in the
game's own formats. The player's game is never opened.
"""

import json
import os
import re
import struct
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import game_files as game  # noqa: E402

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


def raised(call, *args):
    """The name of the error that it raises, or ""."""
    try:
        call(*args)
    except Exception as exc:
        return type(exc).__name__
    return ""


_TEMPORARY = tempfile.TemporaryDirectory(prefix="scdash-atlas-")
FOLDER = Path(_TEMPORARY.name)
ALL = re.compile(rb"(?i)Data\\[^\0]*?\.(?:dds(?:\.\d)?|socpak|ini|dcb(?:\.old)?|txt)")


# 1. The game's formats -----------------------------------------------------------------------------

def archive_checks():
    from helpers.atlas.archive import Archive, FormatError, read_entry
    install = game.install(FOLDER / "one")
    archive = Archive(install / "Data.p4k", ALL)
    wanted = {name.lower().replace("\\", "/"): data for name, (data, _m) in game.game_files().items()}
    check("every file is found, in lower case and with one kind of slash", set(archive.files) == set(wanted), sorted(set(archive.files) ^ set(wanted)))
    wrong = [name for name, data in wanted.items() if archive.read(name) != data]
    check("... and read whole, stored or packed, wherever its sizes are written", wrong == [], wrong)
    with open(install / "Data.p4k", "rb") as handle:
        name = "data/game2.dcb"
        check("an entry can be read later, with what the index said of it", read_entry(handle, archive.files[name]) == wanted[name])
    few = Archive(install / "Data.p4k", re.compile(rb"(?i)Data\\Game2\.dcb"))
    check("only what was asked for is kept, by its whole name", list(few.files) == ["data/game2.dcb"], list(few.files))
    check("a file that is not there says so", raised(few.read, "data/nothing") == "FormatError")
    here = install / "Data.p4k"
    here.rename(install / "moved.p4k")
    here.write_bytes(b"the launcher's new one")
    check("while it is open the launcher can put another in its place", archive.read("data/last/file.txt") == b"end")
    with open(install / "moved.p4k", "r+b") as handle:
        handle.write(b"PK")
    check("... or write in the one there is", archive.read("data/last/file.txt") == b"end")
    here.unlink()
    (install / "moved.p4k").rename(here)
    for one in (archive, few):
        one.close()
    check("closed, it reads no more", raised(archive.read, "data/last/file.txt") == "FormatError", raised(archive.read, "data/last/file.txt"))

    whole = (install / "Data.p4k").read_bytes()
    damaged = {
        "empty": b"", "a stub": whole[:20], "half of it, as while the launcher writes": whole[:len(whole) // 2], "not a ZIP": b"x" * 90000,
        "without its ZIP64 end": game.zipped(game.game_files()),
        "with an index that lies further than its end": whole.replace(struct.pack("<4sQ", b"PK\x06\x06", 44)[:12], b"PK\x06\x06" + bytes(8)).replace(
            whole[whole.rfind(b"PK\x06\x07") + 8:whole.rfind(b"PK\x06\x07") + 16], struct.pack("<Q", 1 << 40)),
    }
    for what, data in damaged.items():
        path = FOLDER / "damaged.p4k"
        path.write_bytes(data)
        check(f"a Data.p4k {what}: FormatError", raised(Archive, path, ALL) == "FormatError", raised(Archive, path, ALL))
    check("one that is not there is the system's error", raised(Archive, FOLDER / "no.p4k", ALL) == "FileNotFoundError")
    archive = Archive(install / "Data.p4k", ALL)
    method, size, real, offset = archive.files["data/game2.dcb"]
    for what, entry in (("packed in another way", (55, size, real, offset)), ("cut", (method, size // 2, real, offset)), ("of another length", (method, size, real + 1, offset)),
                        ("somewhere else", (method, size, real, offset + 7)), ("past the end", (method, size, real, 1 << 45))):
        archive.files["bad"] = entry
        check(f"a file {what}: FormatError", raised(archive.read, "bad") == "FormatError", raised(archive.read, "bad"))
    archive.close()
    check("FormatError is a ValueError", issubclass(FormatError, ValueError))


def turned_checks():
    """Pyro is turned when an atlas is loaded (2026-12-30): what goes back to a file must not be turned twice."""
    from helpers.atlas.atlas import VERSION, Atlas
    from helpers.atlas.build import _keep
    was = {"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [["Pyro1", "Pyro I", "pyro", 411.7, 2.42, None, "", [1.7e9, -8.0e9, 0.0]]],
           "places": [["", f"Site {n}", "Site", "", "Pyro1", 400.0, float(n), 0.0, ""] for n in range(4)]}
    now, notes = {**was, "bodies": [], "places": []}, []
    _keep(now, Atlas(was), notes)
    kept, before = Atlas(now).bodies["Pyro1"].centre, Atlas(was).bodies["Pyro1"].centre
    check("a planet that a patch has renamed keeps its places, and is where it was", len(now["places"]) == 4 and all(abs(a - b) < 0.01 for a, b in zip(kept, before)), (kept, before))


def space_checks():
    """What goes round the star, for the map of the system (2026-12-30, user: "tenemos que tener mapas estelares")."""
    from helpers.atlas import build
    from helpers.atlas.atlas import Atlas
    files = game.game_files()
    files["Data\\Game2.dcb"] = (game.tables(game.RECORDS + game.SPACE_RECORDS), game.ZSTD)
    words = files["Data\\Localization\\english\\global.ini"]
    files["Data\\Localization\\english\\global.ini"] = (words[0] + b"\nJump_Name=Nyx - Pyro Jump Point\nL1_Name=NYX L1\nHub_Name=The Hub\nMine_Name=RMB-ZARF\nGate_Name=Pyro Gateway\nStop_Name=Checkmate\nPss_Name=Service Station Alpha\nLevski_Name=Levski\n", words[1])
    files["Data\\ObjectContainers\\PU\\system\\nyx\\lagrangepoints\\nyx1_l1.socpak"] = (game.nyx_point(), 0)
    files["Data\\ObjectContainers\\PU\\system\\nyx\\jumppoints\\jumppoint_nyx_pyro.socpak"] = (b"nonsense", 0)  # one that cannot be read is nobody's trouble
    data = build.gather(game.install(FOLDER / "space", files), [])
    atlas = Atlas(json.loads(json.dumps(data)))
    check("each one with its name, what it is and where", [(one.id, one.name, one.kind, one.system, one.at) for one in sorted(atlas.space, key=lambda one: one.name)] == [
        ("RR_P2_L4", "Checkmate", "station", "nyx", (5e9 - 19125581.19675, -3e9 + 10432690.747529, 17665446.105198)), ("Nyx_Levski", "Levski", "station", "nyx", (-2e10, 1e9, 0.0)), ("Pyro2_L4", "NYX L1", "point", "nyx", (5e9, -3e9, 0.0)), ("RR_JP_NyxPyro", "Pyro Gateway", "jump", "nyx", (1e10, 2e10, -3e6)),
        ("Nyx_Mine_1", "RMB-ZARF", "base", "nyx", (-1e9, 2e9, 0.0)), ("Nyx_Mine_1", "RMB-ZARF", "station", "nyx", (8e9, 8e9, 0.0)),
        ("AsteroidClusterBase_Nyx_Social_Keeger_001", "Service Station Alpha", "station", "nyx", (7e9, 7e9, 0.0)), ("Nyx_Hub", "The Hub", "station", "nyx", (5e9, -3.1e9, 7.0))], atlas.space)
    check("a wreck with figures that are none takes nobody else with it", atlas.bodies["Nyx1"].centre is not None)
    turned = Atlas({**data, "space": [["", "There", "jump", "pyro", 4.0e10, 0.0, 5.0, ""]]}).space[0].at
    check("... where the game has it: Pyro is turned", abs(turned[0] - 4.0e10) > 1e9 and turned[2] == 5.0, turned)
    old = {key: value for key, value in data.items() if key != "space"}
    check("... and one made before the stations were where they are", not Atlas({**data, "around": 1}).fits(data["archive"]))
    check("an atlas made before there were any serves, and does not fit", Atlas(old).space == [] and not Atlas(old).fits(data["archive"]) and Atlas(data).fits(data["archive"]))


def drawing_checks():
    """Where the web panel's drawings are (2026-12-28): entries alone, as with the flat maps."""
    from helpers.atlas import build
    from helpers.atlas.archive import read_entry
    from helpers.atlas.atlas import Atlas
    folder = game.install(FOLDER / "drawings", {**game.game_files(), **game.drawings()})
    notes = []
    data = build.gather(folder, notes)
    atlas = Atlas(json.loads(json.dumps(data)))
    check("the ships that have a silhouette, by their name", set(atlas.ships) == {"drak_cutlass", "rsi_aurora", "tmbl_nova"}, sorted(atlas.ships))
    check("the drawings, by the name of what they are for", set(atlas.drawings) == {"vtol", "docking", "body/left_arm"}, sorted(atlas.drawings))
    with open(folder / "Data.p4k", "rb") as handle:
        check("... and each one is where it says", read_entry(handle, atlas.ships["drak_cutlass"]) == game.silhouette()
              and read_entry(handle, atlas.drawings["docking"]) == game.SVG)
    check("what is missing is nobody's trouble", notes == [], notes)
    check("the planets are the same as without them", len(atlas.bodies) == 2 and atlas.fits(build.stamp(folder)))
    plain = game.install(FOLDER / "no drawings")
    none = build.gather(plain)
    check("a game with none of them has a whole atlas", Atlas(none).ships == {} == Atlas(none).drawings and Atlas(none).fits(build.stamp(plain)))
    before = {key: value for key, value in none.items() if key not in ("ships", "drawings")}
    old = Atlas(before)
    check("an atlas of the version before serves, and asks to be made again", len(old.bodies) == 2 and old.ships == {} and not old.fits(build.stamp(plain)))
    check("each name has one file, and none is asked for twice", len(set(build.DRAWINGS.values())) == len(build.DRAWINGS) == 25, len(build.DRAWINGS))
    check("a broken entry is no atlas", raised(Atlas, dict(none, ships={"x": [1, 2]})) in ("ValueError", "TypeError"))


def container_checks():
    from helpers.atlas.archive import Container, read_xml
    box = Container(game.nyx1())
    check("a container's files are found whatever its slashes", "nyx1/entdata/1.entxml" in box.files and len(box.files) == 15, sorted(box.files)[:4])
    tag, attributes, _children = read_xml(box.read("nyx1/entdata/1.entxml"))
    check("a sheet in the game's binary XML", (tag, attributes["EntityClass"], attributes["Pos"]) ==
          ("Entity", "MissionLocationTemplate", "-559609.5,-829849.5,-33587.5"), attributes)
    check("... with its children", read_xml(box.read("nyx1.xml"))[2][1][2][0][1]["entityName"] == "nyx1_sky")
    moon = Container(game.stanton2b())
    plain = read_xml(moon.read("stanton2b.xml"))
    check("a plain XML reads the same", plain[0] == "ObjectContainer" and [c[1].get("pos") for c in plain[2][0][2]][:2] == ["295000,0,0", "0,0,-295000"], plain[:2])
    tree = ("a", {"\u00e1": "\u20ac"}, [("b", {}, [("c", {"n": "1"}, [])]), ("b", {"x": ""}, [])])
    check("a tree comes back as it was, signs included", read_xml(game.binary_xml(tree)) == tree)
    good = game.binary_xml(tree)
    for what, data in (("empty", b""), ("cut", good[:60]), ("cut at its words", good[:-6]), ("nonsense", b"<a><b></a>"), ("only the name", b"CryXmlB\0"),
                       ("with a node that has a million attributes", good[:52] + struct.pack("<H", 65535) + good[54:])):
        check(f"an XML {what}: FormatError", raised(read_xml, data) == "FormatError", raised(read_xml, data))
    check("a container that is no ZIP: FormatError", raised(Container, b"nothing") == "FormatError", raised(Container, b"nothing"))
    check("... and a file it does not have", raised(box.read, "nyx1/none.xml") == "FormatError")


def tables_checks():
    from helpers.atlas.tables import read_names, star_map
    got = star_map(game.tables(game.RECORDS))
    check("the star map's records, by their guid", got == {guid: (ident, key, icon) for guid, ident, key, icon in game.RECORDS}, got)
    marks = {}
    star_map(game.tables(game.RECORDS), marks)
    check("... and what is said of each", marks == {ident: ["shape", "hidden"] for _guid, ident, _key, _icon in game.RECORDS}, marks)
    for what, data in (("of another version", game.tables(game.RECORDS, version=9)), ("longer than they say", game.tables(game.RECORDS, spoil=b"more")),
                       ("cut", game.tables(game.RECORDS)[:-3]), ("empty", b""), ("of nothing", bytes(300))):
        check(f"tables {what}: FormatError", raised(star_map, data) == "FormatError", raised(star_map, data))
    turning = bytearray(game.tables(game.RECORDS))
    struct.pack_into("<I", turning, 120 + 16 + 4, 1)  # the star map's kind, a child of itself
    began = time.monotonic()
    check("tables whose kinds go round: FormatError, and at once", raised(star_map, bytes(turning)) == "FormatError" and time.monotonic() - began < 1)
    names = read_names(game.ENGLISH.encode("utf-8") + b"Bad=\xff\xfe\r\n")
    check("the words of a language, by their key in lower case", (names["nyx1"], names["stanton2b"]) == ("Nyx I", "Daymar"), names)
    check("... with the marks of a key left out, and the odd spaces of a word", (names["shubin_name"], names["cave_name"]) == ("Shubin Mining SCD-1", '"Old Cave"'), names)
    check("... and bytes that are no text do no harm", "bad" in names)


# 2. The atlas ----------------------------------------------------------------------------------------

def built(name, **more):
    from helpers.atlas.build import gather
    install = game.install(FOLDER / name, **more)
    return install, gather(install)


def build_checks():
    from helpers.atlas.atlas import Atlas
    from helpers.atlas.build import gather, stamp
    install, data = built("atlas")
    atlas = Atlas(json.loads(json.dumps(data)))
    check("it says of which game it is", atlas.build == "9.9.9.123", atlas.build)
    check("its bodies, with their name, radius and day", [(b.id, b.name, b.system, b.radius, round(b.day or 0, 2)) for b in atlas.bodies.values()] ==
          [("Nyx1", "Nyx I", "nyx", 1000.0, 2.48), ("Stanton2b", "Daymar", "stanton", 295.0, 0)], list(atlas.bodies.values()))
    check("... and where it is, from its star, when the game says it", atlas.bodies["Nyx1"].centre == (6469339219.7629251, -3794425469.1674671, 0.0) and atlas.bodies["Stanton2b"].centre is None,
          atlas.bodies["Nyx1"].centre)
    check("a day of 0 is none", atlas.bodies["Stanton2b"].day is None)
    places = {(p.body, p.name): p for p in atlas.places}
    padre = places.get(("Nyx1", "Padre's Storage"))
    check("a place of the newest planet, in kilometres", padre and padre.km == (-559.6095, -829.8495, -33.5875), padre)
    check("... with its kind and the area it is in, the nearest that reaches it", (padre.kind, padre.area) == ("Outlaw cache", "Liar's Ford"), padre)
    check("... and no area where none reaches", places[("Nyx1", "Covalex Hub")].area == "", places[("Nyx1", "Covalex Hub")])
    check("a sector is too large to be an area", places[("Nyx1", "Campsite")].area == "", places[("Nyx1", "Campsite")])
    check("a name that the game has not filled is no place, and the quotes around one are not its name",
          not [p.name for p in atlas.places if "<=" in p.name] and ("Stanton2b", "Old Cave") in places, sorted(p.name for p in atlas.places))
    check("an area is no place", ("Nyx1", "Liar's Ford") not in places)
    check("nobody's territory is left out", not [p for p in atlas.places if "Unoccupied" in p.name])
    check("the parts of a site are one place", sum(p.name == "Covalex Hub" for p in atlas.places) == 1)
    twins = [p.km for p in atlas.places if p.name == "Moraine Dig Site"]
    check("... but two sites of one name are two", twins == [(0.0, 999.999, 0.01), (0.0, -999.999, 0.01)], twins)
    check("a kind that the game adds later is a Site; a sheet without a place, nothing", ("Nyx1", "Nowhere") not in places)
    outpost = places.get(("Stanton2b", "Shubin Mining SCD-1"))
    check("a place that is a child, named by the tables", outpost and (outpost.id, outpost.kind, outpost.km) == ("Stanton2b_Shubin", "Outpost", (295.0, 0.0, 0.0)), outpost)
    check("... whose icon says nothing is a Site", places[("Stanton2b", "Old Cave")].kind == "Site", places[("Stanton2b", "Old Cave")])
    check("a record without words, or none at all, is no place", len([p for p in atlas.places if p.body == "Stanton2b"]) == 2, atlas.places)
    check("in English there is no other name", {p.english for p in atlas.places} == {""})

    _install, spanish = built("spanish", language="Spanish_(Spain) ")
    cave = next(p for p in Atlas(spanish).places if p.id == "Stanton2b_Cave")
    check("in the game's language, with the English name beside", (cave.name, cave.english) == ("Cueva vieja", "Old Cave"), cave)
    check("... and in English what that language does not have", "Shubin Mining SCD-1" in {p.name for p in Atlas(spanish).places})
    _install, odd = built("klingon", language="klingon_(qo'nos)")
    check("a language that the game has not is English", "Old Cave" in {p.name for p in Atlas(odd).places})

    # the file it is kept in
    path = FOLDER / "atlas.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    kept = Atlas.load(path)
    check("kept in a file it comes back the same", (kept.build, kept.bodies, kept.places) == (atlas.build, atlas.bodies, atlas.places))
    check("it fits the game it was made of", kept.fits(stamp(install)))
    for what, text in (("cut short", json.dumps(data)[:-40]), ("of another version", json.dumps(dict(data, version=99))), ("that is something else", "[1, 2]"),
                       ("empty", ""), ("without its places", json.dumps({k: v for k, v in data.items() if k != "places"})),
                       ("with a place of no body", json.dumps(dict(data, places=[["x", "y", "z", "", "Mars", 1, 2, 3, ""]])))):
        path.write_text(text, encoding="utf-8")
        check(f"a file {what} is no atlas", Atlas.load(path) is None)
    check("nor one that is not there", Atlas.load(FOLDER / "none.json") is None)

    before = stamp(install)
    check("a stamp has the size, the date, the build and the language", set(before) == {"size", "modified", "build", "language"} and
          (before["build"], before["language"]) == ("9.9.9.123", "english"), before)
    (install / "USER.cfg").write_text("g_language = spanish_(spain)\n", encoding="utf-8")
    check("another language does not fit: the names are others", not kept.fits(stamp(install)))
    (install / "USER.cfg").unlink()
    check("... and back to the first it does", kept.fits(stamp(install)))
    with open(install / "Data.p4k", "ab") as handle:
        handle.write(b" ")
    check("a Data.p4k of another size does not fit", not kept.fits(stamp(install)))
    check("no Data.p4k, no stamp", stamp(FOLDER) is None)
    (install / "build_manifest.id").write_text("not json", encoding="utf-8")
    check("a manifest that says nothing leaves the build out", stamp(install)["build"] == "")
    check("... and does not matter for the fit", Atlas(dict(data, archive=dict(stamp(install), build="another"))).fits(stamp(install)))

    from helpers.atlas import build
    real, looks = build.stamp, []

    def moving(folder):
        looks.append(folder)
        return dict(real(folder), size=len(looks))
    build.stamp = moving
    try:
        check("a Data.p4k that changes while it is read gives no atlas", raised(build.gather, game.install(FOLDER / "moving")) == "FormatError")
    finally:
        build.stamp = real

    # what may be missing in a patch
    def lacking(name, *gone, **changed):
        files = {k: v for k, v in game.game_files().items() if not k.lower().endswith(gone)} if gone else game.game_files()
        files.update(changed.get("files", {}))
        return game.install(FOLDER / name, files=files)
    trial = lacking("trial", files={"Data\\ObjectContainers\\PU\\system\\green\\green1.socpak": (game.zipped({"green1.xml": (b"<a/>", 0)}), 0)})
    check("a planet of the makers' trials, with neither places nor map, is not in it", list(Atlas(gather(trial)).bodies) == ["Nyx1", "Stanton2b"],
          list(Atlas(gather(trial)).bodies))
    moonless = Atlas(gather(lacking("moonless", "stanton2b.socpak")))
    check("a body without its container is not there, and the others are", list(moonless.bodies) == ["Nyx1"], list(moonless.bodies))
    check("... nor a body without its picture lacks its places", (lambda a: (a.bodies["Nyx1"].picture, len(a.places) > 3))(Atlas(gather(lacking("blind", "nyx_1.dds")))) == (None, True))
    broken = lacking("broken", files={"Data\\objectcontainers\\pu\\System\\stanton\\stanton2b\\stanton2b.socpak": (b"nonsense", 0)})
    notes = []
    kept = Atlas(gather(broken, notes))
    check("a container that cannot be read leaves that body with its map alone", kept.bodies["Stanton2b"].picture is not None and
          kept.bodies["Stanton2b"].radius is None and {p.body for p in kept.places} == {"Nyx1"}, kept.bodies)
    check("... and it is noted", len(notes) == 1 and "Daymar" in notes[0], notes)
    notes = []
    lost = Atlas(gather(lacking("lost", files={"Data\\ObjectContainers\\PU\\system\\nyx\\nyxsystem.socpak": (b"nonsense", 0)}), notes))
    check("a system that cannot be read leaves its planets with their places and no centre, and is noted", lost.bodies["Nyx1"].centre is None and len(lost.places) > 3 and len(notes) == 1 and "Nyx" in notes[0], notes)
    for what, gone in (("tables", "game2.dcb"), ("words", "english\\global.ini")):
        check(f"without the {what} there is no atlas", raised(gather, lacking(f"no-{what}", gone)) == "FormatError")
    both = lacking("bare", ".socpak")
    check("... nor without a single body", raised(gather, both) == "FormatError", raised(gather, both))


def picture_checks():
    from helpers.atlas.atlas import Atlas
    from helpers.atlas.picture import read_picture
    install, data = built("pictures")
    atlas = Atlas(data)
    got = read_picture(install, atlas, "Nyx1")
    check("the flat map comes out in its own size", got and got[:2] == (16, 8) and len(got[2]) == 16 * 8 * 3, got and got[:2])
    width, height, pixels = got
    colors = [tuple(pixels[(y * width + x) * 3:(y * width + x) * 3 + 3][::-1]) for y in (0, height - 1) for x in (0, 3, 4, 7, 8, 11, 12, 15)]
    near = [[abs(a - b) <= 8 for a, b in zip(c, w)] for c, w in zip(colors, [game.WHITE, game.WHITE, game.RED, game.RED, game.GREEN, game.GREEN, game.BLUE, game.BLUE] * 2)]
    check("... turned a quarter: what the game has three quarters along is longitude 0", all(map(all, near)), colors[:8])
    check("one that is stored, too", read_picture(install, atlas, "Stanton2b")[:2] == (16, 8))
    width, height, small = read_picture(install, atlas, "Nyx1", 8)
    check("... and smaller when that is enough", (width, height, len(small)) == (8, 4, 96), (width, height, len(small)))
    ends = [tuple(small[n * 3:n * 3 + 3][::-1]) for n in (0, 7)]
    check("... with the same at its ends", all(abs(a - b) <= 40 for got, wanted in zip(ends, (game.WHITE, game.BLUE)) for a, b in zip(got, wanted)), ends)
    check("... and never larger than it is", read_picture(install, atlas, "Nyx1", 4000)[:2] == (16, 8))
    check("a body that is not there: None", read_picture(install, atlas, "Mars") is None)
    with open(install / "Data.p4k", "ab") as handle:
        handle.write(b" ")
    check("when Data.p4k has changed: None, until there is an atlas of it", read_picture(install, atlas, "Nyx1") is None)
    (install / "Data.p4k").unlink()
    check("... nor when it is gone", read_picture(install, atlas, "Nyx1") is None)
    files = game.game_files()
    files["Data\\UI\\starmap\\textures\\Nyx\\ui_sm_nyx_1.dds.7"] = (b"no picture at all", 0)
    spoilt = game.install(FOLDER / "spoilt", files=files)
    from helpers.atlas.build import gather
    check("a picture that Windows cannot open: None", read_picture(spoilt, Atlas(gather(spoilt)), "Nyx1") is None)


def patch_checks():
    """What a patch may do to an atlas that was good."""
    import ctypes
    from helpers.atlas import build
    from helpers.atlas.atlas import Atlas
    NYX, MOON = "Data\\ObjectContainers\\PU\\system\\nyx\\nyx1.socpak", "Data\\objectcontainers\\pu\\System\\stanton\\stanton2b\\stanton2b.socpak"
    folder = FOLDER / "patched"
    out = folder / "kept" / "LIVE.json"
    said = out.with_suffix(".txt")

    def patched(version="9.9.9.124", **files):
        """(exit code, the atlas there is, what was said) after a patch that changes those files of the good game."""
        out.parent.mkdir(parents=True, exist_ok=True)
        game.install(folder)
        assert build.main([str(folder), str(out)]) == 0 and not said.exists()
        there = game.game_files()
        there.update({{"nyx": NYX, "moon": MOON}.get(name, name): value for name, value in files.items() if value is not None})
        for name in [name for name, value in files.items() if value is None]:
            del there[name]
        game.install(folder, files=there)
        (folder / "build_manifest.id").write_text(json.dumps({"Data": {"Version": version}}), encoding="utf-8")
        code = build.main([str(folder), str(out)])
        return code, Atlas.load(out), said.read_text(encoding="utf-8").splitlines() if said.exists() else []

    code, atlas, lines = patched()
    check("a patch that breaks nothing leaves the atlas of the new game, and nothing to say", (code, atlas.build, lines) == (0, "9.9.9.124", []), (code, atlas.build, lines))
    whole, many = {(p.body, p.name) for p in atlas.places}, len(atlas.places)
    check("... each body with the build that its places are of", {b.build for b in atlas.bodies.values()} == {"9.9.9.124"}, atlas.bodies)
    code, atlas, lines = patched(nyx=(game.nyx1(kind="PlaceTemplate"), 0))
    check("a planet that a patch leaves without places keeps the ones it had", code == 0 and {(p.body, p.name) for p in atlas.places} == whole, len(atlas.places))
    check("... says of which build they are, and the others are of the new one", (atlas.build, atlas.bodies["Nyx1"].build, atlas.bodies["Stanton2b"].build) ==
          ("9.9.9.124", "9.9.9.123", "9.9.9.124"), atlas.bodies)
    from helpers.atlas.picture import read_picture
    check("... its map is the new game's, and opens", read_picture(folder, atlas, "Nyx1") is not None)
    check("... and it is said, in one line", len(lines) == 1 and "Nyx I" in lines[0] and "5" in lines[0], lines)
    second = build.main([str(folder), str(out)])
    check("the next patch still knows of which build they are", second == 0 and Atlas.load(out).bodies["Nyx1"].build == "9.9.9.123")
    code, atlas, lines = patched(nyx=(b"nonsense", 0))
    check("one whose container cannot be read keeps all it had", code == 0 and {(p.body, p.name) for p in atlas.places} == whole and
          (atlas.bodies["Nyx1"].radius, round(atlas.bodies["Nyx1"].day, 2)) == (1000.0, 2.48) and atlas.bodies["Nyx1"].centre is not None, atlas.bodies)
    code, atlas, lines = patched(**{name: None for name in game.game_files() if "nyx1" in name.lower() or "nyx_1" in name.lower()})
    check("... and one that is gone, with its map: nobody knows whether it was a patch or the format", code == 0 and {(p.body, p.name) for p in atlas.places} == whole and
          atlas.bodies["Nyx1"].picture is None, (code, atlas and atlas.bodies))
    code, atlas, lines = patched(nyx=(game.nyx1(without=(5, 7)), 0))
    check("a few places less are the game's own changes", code == 0 and len(atlas.places) == many - 1 and lines == [] and atlas.bodies["Nyx1"].build == "9.9.9.124", (len(atlas.places), lines))
    code, atlas, lines = patched(nyx=(game.nyx1(without=(1, 5, 7, 8)), 0))
    check("... and less than half are not", {(p.body, p.name) for p in atlas.places} == whole and len(atlas.places) == many and len(lines) == 1, (len(atlas.places), lines))
    good = out.read_bytes()
    (folder / "Data.p4k").write_bytes(b"half")
    check("a game that cannot be read at all: 1, its reason, and the old atlas stays", build.main([str(folder), str(out)]) == 1 and out.read_bytes() == good and
          said.read_text(encoding="utf-8").strip() != "", said.exists() and said.read_text(encoding="utf-8"))

    out.unlink()
    game.install(folder, files={name: ((b"nonsense", 0) if name.lower().endswith("socpak") else value) for name, value in game.game_files().items()})
    check("with no atlas before and not a place in it there is none", build.main([str(folder), str(out)]) == 1 and not out.exists())
    game.install(folder)
    out.write_text(json.dumps({"version": 99}), encoding="utf-8")
    check("an old file of another version is nothing to go by", build.main([str(folder), str(out)]) == 0 and Atlas.load(out) is not None)

    # in one step, or not at all
    good, real = out.read_bytes(), os.replace

    def refuses(*_paths):
        raise PermissionError(13, "in use, with a \u00f1", str(out))
    build.os.replace = refuses
    try:
        code = build.main([str(folder), str(out)])
    finally:
        build.os.replace = real
    check("a file that cannot be put in its place: 3, and the old one is whole", code == 3 and out.read_bytes() == good, code)
    check("... with nothing left beside it but the reason, which has no path", sorted(p.name for p in out.parent.iterdir()) == ["LIVE.json", "LIVE.txt"] and
          said.read_text(encoding="utf-8").strip() == "in use, with a \u00f1", said.read_text(encoding="utf-8"))
    handle = ctypes.WinDLL("kernel32").CreateFileW
    handle.restype, handle.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p] + [ctypes.c_uint32] * 2 + [ctypes.c_void_p] + [ctypes.c_uint32] * 2 + [ctypes.c_void_p]
    alone = handle(str(folder / "Data.p4k"), 0x80000000, 0, None, 3, 0, None)
    code = build.main([str(folder), str(out)])
    ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(alone))
    check("a game's file that somebody has for themselves: 3 too, it will pass", code == 3 and out.read_bytes() == good, code)
    check("once it is made there is nothing beside it", build.main([str(folder), str(out)]) == 0 and [p.name for p in out.parent.iterdir()] == ["LIVE.json"],
          [p.name for p in out.parent.iterdir()])

    # out of the game's way
    def disk():
        priority = ctypes.c_ulong(99)
        ctypes.WinDLL("ntdll").NtQueryInformationThread(ctypes.c_void_p(-2), 22, ctypes.byref(priority), 4, None)
        return priority.value
    seen, real = [], build.gather

    def looks(*args):
        seen.append(disk())
        return real(*args)
    before, build.gather = disk(), looks
    try:
        build.main([str(folder), str(out)])
    finally:
        build.gather = real
    check("while it reads, the disk serves it the last, and then as before", seen == [0] and disk() == before > 0, (seen, before, disk()))


def command_checks():
    import subprocess
    from helpers.atlas.atlas import Atlas
    install = game.install(FOLDER / "command")
    out = FOLDER / "deep" / "er" / "LIVE.json"
    def run(*args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "src" / "gui.py"), "--atlas", *map(str, args)], capture_output=True, text=True, timeout=60)
    done = run(install, out)
    check("gui.py --atlas <install> <file> leaves the atlas there", done.returncode == 0 and Atlas.load(out) is not None, (done.returncode, done.stderr[-300:]))
    check("... and nothing else beside it", [p.name for p in out.parent.iterdir()] == ["LIVE.json"])
    good = out.read_bytes()
    (install / "Data.p4k").write_bytes(b"half")
    done = run(install, out)
    said = out.with_suffix(".txt").read_text(encoding="utf-8")
    check("a game that cannot be read: exit 1, its reason beside it, and the old atlas stays", done.returncode == 1 and said.strip() and out.read_bytes() == good, (done.returncode, said))
    check("... in one line and without a path of the player", len(said.strip().splitlines()) == 1 and str(FOLDER) not in said, said)
    check("without its two paths: exit 2", run(install).returncode == 2)


for title, body in (("the archive", archive_checks), ("the containers", container_checks), ("the tables", tables_checks), ("the atlas", build_checks), ("the drawings", drawing_checks), ("what is turned", turned_checks), ("the space", space_checks),
                    ("the pictures", picture_checks), ("the patches", patch_checks), ("the command", command_checks)):
    section(title, body)
finish()
