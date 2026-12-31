"""Makes the atlas of an install out of its Data.p4k.

    gui.py --atlas <install folder> <file>       (the exe takes the same)

leaves the file there in one step, or exits with UNREADABLE (the game is not as it was) or
NOT_NOW (whatever else, which may pass), and what was there before stays. What there is to say
goes to a text beside the file, a line for each thing: the exe has no other way to say it.
It runs apart from the app, at the lowest priority, because it goes through half a gigabyte of
the game's index: helpers.services.atlas_keeper starts it.

A patch may rename any of what is read here. A planet that comes out with less than half the
places it had keeps them, and says of which build of the game they are.

What it reads, with the names of LIVE 5.0.205 (2026-12-27):

- UI/starmap/textures/<system>/ui_sm_<system>_<n>...dds: the flat maps of the game's own star
  map. Only where they are is kept: picture.py reads the one that is needed.
- ObjectContainers/PU/system/<system>/.../<body>.socpak: a planet or a moon.
  - <body>.xml: what is placed on it, in metres from its centre. A child with a
    `starMapRecord` has its name in the tables.
  - <body>/entdata/*.entxml, in the newest planets: a sheet for each thing, with its name in
    brackets. A MissionLocationTemplate is a place, a BaseLocationTemplate an area.
  - <body>.ale: near its beginning, in plain JSON, the radius and the hours of a day.
- .../<system>system.socpak, its entdata/*.entxml: what goes round the star, one sheet each;
  the ones that hold a body's container say where its centre is, in metres from the star, and
  the others with a name are the map of the system: jump points, stations, bases.
- Game2.dcb and Localization/<language>/global.ini: the names.
- UI/Textures/EA/VehicleIcons/VehicleIcon_<ship>.dds, and some of the vector drawings of
  UI/Textures/Vector: what the web panel shows. Only where they are is kept, as with the
  maps: drawings.py reads the one that is needed.
"""

import contextlib
import ctypes
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from ..core.game_cfg import language
from .archive import Archive, Container, FormatError, formats, read_xml
from .atlas import AROUND_MADE, LANDING_ZONE, VERSION, Atlas, turned
from .tables import read_names, star_map

DONE, UNREADABLE, NOT_NOW = 0, 1, 3  # how it ends; 2 is a command that it does not understand
ARCHIVE, MANIFEST = "Data.p4k", "build_manifest.id"
TABLES = "data/game2.dcb"
WORDS = "data/localization/{}/global.ini"
# The web panel's drawings: what each one is for, and its file under UI/Textures/Vector.
_COMMON, _ENGINEERING = "general/commonicons/icon_common_", "ships/professionscreens/engineering/engineering_icon_item"
DRAWINGS = {
    "power": _ENGINEERING + "powerplant", "engines": _ENGINEERING + "thrusters", "shields": _ENGINEERING + "shieldgenerator",
    "weapons": _COMMON + "weapons", "gear": _COMMON + "landing_gear", "lights": _COMMON + "ship_headlight", "vtol": _COMMON + "vtol",
    "quantum": _COMMON + "quantum", "atc": "general/commonicons/icon_services_ship_landing", "docking": "general/commonicons/icon-ship-to-ship",
    "decoupled": _COMMON + "cpld", "gsafe": _COMMON + "gforce_limiter", "limiter": _COMMON + "velocity_limiter", "doors": _COMMON + "doors",
    "locks": _COMMON + "door_locked", "ping": _COMMON + "radar", "helmet": "pit/looting/icon_common_helmet", "flashlight": _COMMON + "light_normal",
    "inventory": "h_hudscreens/visor/sc/icons/icon_common_backpack_small",
    **{f"body/{part}": f"visor/status/bodyfill_{part}" for part in ("head", "torso", "left_arm", "right_arm", "left_leg", "right_leg")},
}
VECTORS = "data/ui/textures/vector/"
WANTED = re.compile(
    rb"(?i)Data\\(?:ObjectContainers\\PU\\system\\(\w+)\\(?:\w+\\)?\1(?:\d+[a-z]?|system)\.socpak"
    rb"|ObjectContainers\\PU\\system\\\w+\\(?:lagrangepoints|jumppoints)\\\w+\.socpak"
    rb"|UI\\starmap\\textures\\\w+\\ui_sm_\w+\.dds(?:\.7)?|UI\\Textures\\EA\\VehicleIcons\\VehicleIcon_\w+\.dds"
    rb"|UI\\Textures\\Vector\\(?:" + b"|".join(re.escape(file.replace("/", "\\")).encode() for file in DRAWINGS.values()) + rb")\.svg|Localization\\[^\\]+\\global\.ini|Game2\.dcb)")
BODY = re.compile(r"data/objectcontainers/pu/system/(\w+)/(?:\w+/)?(\1\d+[a-z]?)\.socpak")
SHIP = re.compile(r"data/ui/textures/ea/vehicleicons/vehicleicon_(\w+)\.dds")
SYSTEM = re.compile(r"data/objectcontainers/pu/system/(\w+)/\1system\.socpak")
STOP = re.compile(r"data/objectcontainers/pu/system/\w+/(?:lagrangepoints|jumppoints)/(\w+)\.socpak")
PICTURE = re.compile(r"data/ui/starmap/textures/\w+/ui_sm_([a-z]+)_(\d+[a-z]?)(?:_\w+)?\.dds")

IN_BRACKETS = re.compile(r"\((.+)\)\s*(?:-\d+)?$")
NOT_PLACES = {"Unoccupied Territory"}
SAME_SITE_KM = 2.0   # nearer than this, the same name is another part of the same site
AREA_KM = 100.0      # an area that reaches further is a sector, half a continent
SITE = "Site"
# The places of the newest planets say what they are inside the names of their sheets.
KINDS = {"campsite": "Camp", "outlaw_supplycache": "Outlaw cache", "science": "Science site", "surveyance": "Survey site",
         "habitation": "Homes", "securitypost": "Security post", "construction": "Construction site", "cave": "Cave",
         "communications": "Comms site", "extraction": "Mine", "compound": "Compound", "logistics": "Depot", "moisture": "Moisture farm",
         "agriculture": "Farm"}
ICONS = {"Outpost": "Outpost", "LandingZone": LANDING_ZONE, "Station": "Station"}
NOT_FILLED = "<="    # how the names begin that the makers have not written: "<= UNINITIALIZED =>"
ALE_HEAD = 8 << 20  # of the .ale, 150 MB in the largest, only the beginning is unpacked
BACKGROUND, FOREGROUND = 0x10000, 0x20000


def _game_version(install) -> str:
    try:
        return str(json.loads((Path(install) / MANIFEST).read_text(encoding="utf-8-sig"))["Data"]["Version"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def stamp(install) -> dict | None:
    """What tells one game from another, and its version; None when there is no Data.p4k."""
    try:
        info = (Path(install) / ARCHIVE).stat()
    except OSError:
        return None
    return {"size": info.st_size, "modified": info.st_mtime_ns, "build": _game_version(install), "language": language(install)}


def _km(text) -> tuple:
    x, y, z = (float(value) / 1000 for value in text.split(","))
    if not all(map(math.isfinite, (x, y, z))):
        raise ValueError("a place without its figures")
    return x, y, z


def _name(text) -> str:
    """A place's name as it is read: without the quotes that some have around, "" when the
    game has none."""
    name = text.strip().strip('"').strip()
    return "" if name.startswith(NOT_FILLED) or name in NOT_PLACES else name


class _Words:
    """The game's names in its language, and in English."""

    def __init__(self, archive, chosen):
        self._english = read_names(archive.read(WORDS.format("english")))
        file = WORDS.format(chosen)
        self._own = read_names(archive.read(file)) if chosen != "english" and file in archive.files else self._english

    def of(self, key) -> tuple:
        """(the name, the English one when it is another), or ("", "")."""
        key = key.lstrip("@").lower()
        english = _name(self._english.get(key, ""))
        name = _name(self._own.get(key, "")) or english
        return name, english if english != name else ""


@formats
def _placed(container, body, records, words) -> tuple:
    """([(id, name, kind, english, km)], [(area, reach, centre)]) of a body, as the game has them."""
    places, areas = [], []
    for tag, _, children in read_xml(container.read(f"{body}.xml"))[2]:
        for _, child, _ in children if tag == "ChildObjectContainers" else ():
            ident, key, icon = records.get(child.get("starMapRecord"), ("", "", ""))
            name, english = words.of(key) if key else ("", "")
            if name and child.get("pos"):
                places.append((ident, name, ICONS.get(icon, SITE), english, _km(child["pos"])))
    for file in container.files:
        if not file.startswith(f"{body}/entdata/"):
            continue
        data = container.read(file)
        if b"LocationTemplate" not in data:
            continue  # one of the thousands that are not a place: not worth reading whole
        sheet = read_xml(data)[1]
        found = IN_BRACKETS.search(sheet.get("Name", ""))
        name = _name(found[1]) if found else ""
        if not name or not sheet.get("Pos"):
            continue
        if sheet.get("EntityClass") == "BaseLocationTemplate":
            areas.append((name, float(sheet.get("Radius") or 0) / 1000, _km(sheet["Pos"])))
        elif sheet.get("EntityClass") == "MissionLocationTemplate":
            what = sheet["Name"].split(" (")[0].lower()
            places.append(("", name, next((kind for word, kind in KINDS.items() if word in what), SITE), "", _km(sheet["Pos"])))
    return places, areas


def _sites(places, areas) -> list:
    """Each site once, with the area it is in: the nearest of those that reach it."""
    out = []
    for ident, name, kind, english, km in places:
        if any(name == other[1] and math.dist(km, other[4]) < SAME_SITE_KM for other in out):
            continue
        around = min(((math.dist(km, centre), area) for area, reach, centre in areas if math.dist(km, centre) <= reach <= AREA_KM), default=(0, ""))
        out.append((ident, name, kind, around[1], km, english))
    return out


@formats
def _size_and_day(container, body) -> tuple:
    """(radius in km, hours of a day); None for what the game does not say."""
    head = container.read(f"{body}.ale", ALE_HEAD) if f"{body}.ale" in container.files else b""

    def figure(field, unit):
        found = re.search(rb'"%s"\s*:\s*([\d.eE+-]+)' % field, head)
        value = float(found[1]) * unit if found else 0.0
        return value if 0 < value < 1e6 else None
    return figure(b"fPlanetTerrainRadius", 0.001), figure(b"fRotationSpeed", 1)


# What goes round a star, by the name of its sheet and what that holds; the first that is found.
AROUND = (("ab_collector", "station"), ("jumppoint", "jump"), ("lagrangepoint", "point"), ("commarray", "array"), ("asteroidcluster", "cluster"), ("gascloud", "cluster"),
          ("asteroidbase", "base"), ("ab_mine", "base"), ("ab_pyro", "base"), ("_segment_", "base"))
# Sheets that have no record of their own, and whose it is.
SHEETS = ((re.compile(r"glaciemring_segment_levski()"), "nyx_levski"), (re.compile(r"keeger_segment_social_(\d+)"), "asteroidclusterbase_nyx_social_keeger_{}"))
GATE, LAGRANGE = re.compile(r"JumpPoint_(\w+?)_(\w+)"), re.compile(r"(Pyro|Stanton)(\d)_L(\d)")
STANTON = {"1": "hur", "2": "cru", "3": "arc", "4": "mic"}  # its planets, in the ids of the rest stops
RUINED = "PYAM-"  # how the names of the stations begin that nobody keeps: they are left as the point they are at


def _rest_stop(ident, known, words) -> tuple:
    """(id, name, english) of the station at a jump point or at a Lagrange point, which is what the game
    calls the place, and everybody else too; ("", "", "") when there is none."""
    gate, point = GATE.fullmatch(ident), LAGRANGE.fullmatch(ident)
    stop = f"rr_jp_{gate[1]}{gate[2]}" if gate else f"rr_{f'p{point[2]}' if point[1] == 'Pyro' else STANTON.get(point[2], '')}_l{point[3]}" if point else ""
    ident, key = known.get(stop.lower(), ("", ""))
    name, english = words.of(key) if key else ("", "")
    return (ident, name, english) if name and not name.startswith(RUINED) else ("", "", "")


def _every(node):
    yield node[1]
    for part in node[2]:
        yield from _every(part)


@formats
def _stop_at(container) -> "list | None":
    """Where the station is from the middle of its Lagrange point or gate, in metres; None when it has none.
    Gaslight is 28,050 km from its own: the user, there on 2026-12-30, had it at 28 Mm on the HUD."""
    for file in container.files:
        if "/entdata/" not in file:
            continue
        data = container.read(file)
        if b"LocationObjectContainer" not in data:
            continue
        sheet = read_xml(data)
        if sheet[1].get("Pos") and re.search(r"rs_ext|LOC_RR", sheet[1].get("Name", "")):
            return [1000 * km for km in _km(sheet[1]["Pos"])]
    return None


def _turned_by(at, rotate) -> list:
    """That, turned as the sheet of what holds it says: "w,x,y,z"."""
    try:
        w, x, y, z = map(float, rotate.split(","))
    except (AttributeError, ValueError):
        return at
    a, b, c = at
    tx, ty, tz = 2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)
    return [a + w * tx + y * tz - z * ty, b + w * ty + z * tx - x * tz, c + w * tz + x * ty - y * tx]


@formats
def _around(container, system, records, words, stops) -> tuple:
    """({body: where its centre is}, [the rest of what goes round the star and has a name: id, name, kind,
    system, x, y, z, english]) of a system, in metres from the star."""
    held, out, space = re.compile(rf"(?i).*[/\\]({system}\d+[a-z]?)\.socpak"), {}, []
    known = {ident.lower(): (ident, key) for ident, key, _icon in records.values()}
    for file in container.files:
        if not file.startswith(f"{system}system/entdata/"):
            continue
        data = container.read(file)
        if b"OrbitingObjectContainer" not in data:
            continue
        sheet = read_xml(data)
        if not sheet[1].get("Pos"):
            continue
        try:
            at, parts = [1000 * km for km in _km(sheet[1]["Pos"])], list(_every(sheet))
        except ValueError:  # one with odd figures takes nobody else with it
            continue
        holds = [part["objectContainer"] for part in parts if part.get("objectContainer")]
        body = next(filter(None, map(held.fullmatch, holds)), None)
        if body:
            out[body[1].lower()] = at
            continue
        what = " ".join((sheet[1].get("Name", ""), *holds)).lower()
        ident, key, _icon = next((records[part["starmapRecord"]] for part in parts if part.get("starmapRecord") in records), ("", "", ""))
        kind = next((kind for word, kind in AROUND if word in what), "station")
        if not key:
            found = next(((sheet_of.search(what), whose) for sheet_of, whose in SHEETS if sheet_of.search(what)), None)
            if found:
                (ident, key), kind = known.get(found[1].format(found[0][1]), ("", "")), "station"
        name, english = words.of(key) if key else ("", "")
        stop = _rest_stop(ident, known, words)
        if stop[0]:
            if name and kind == "point":  # where the quantum drive goes; the station may be far from it
                space.append([ident, name, kind, system, *at, english])
            held_by = next((stops[key] for key in (one.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".socpak") for one in holds) if key in stops), None)
            if held_by:
                at = [one + off for one, off in zip(at, _turned_by(held_by, sheet[1].get("Rotate")))]
            (ident, name, english), kind = stop, "jump" if kind == "jump" else "station"
        if name:
            space.append([ident, name, kind, system, *at, english])
    return out, space


def gather(install, notes=None) -> dict:
    """The whole atlas of the install, as Atlas takes it; what could not be read of it goes to
    `notes`. Raises FormatError or OSError."""
    made_of, notes = stamp(install), [] if notes is None else notes
    archive = Archive(Path(install) / ARCHIVE, WANTED)
    try:
        marks = {}
        records = star_map(archive.read(TABLES), marks)
        words = _Words(archive, language(install))
        known = {ident.lower(): (ident, key) for ident, key, _ in records.values()}
        pictures = {}
        for name in archive.files:
            found = PICTURE.fullmatch(name)
            if found and f"{name}.7" in archive.files:
                pictures[found[1] + found[2]] = [archive.files[name], archive.files[f"{name}.7"]]
        ships = {found[1]: entry for found, entry in ((SHIP.fullmatch(name), entry) for name, entry in archive.files.items()) if found}
        drawings = {what: archive.files[f"{VECTORS}{file}.svg"] for what, file in DRAWINGS.items() if f"{VECTORS}{file}.svg" in archive.files}
        centres, space, stops = {}, [], {}
        for name in archive.files:
            found = STOP.fullmatch(name)
            with contextlib.suppress(FormatError):  # then the station is taken to be in the middle
                at = _stop_at(Container(archive.read(name))) if found else None
                if at:
                    stops[found[1]] = at
        for name in archive.files:
            found = SYSTEM.fullmatch(name)
            if found:
                try:
                    of_bodies, others = _around(Container(archive.read(name)), found[1], records, words, stops)
                    centres.update(of_bodies)
                    space += others
                except FormatError as exc:
                    notes.append(f"where the planets of {found[1].capitalize()} are could not be read: {exc}")
        bodies, places = [], []
        for name in sorted(archive.files):
            found = BODY.fullmatch(name)
            if found is None:
                continue
            system, body = found[1], found[2]
            ident, key = known.get(body, (body.capitalize(), ""))
            title = (words.of(key)[0] if key else "") or ident
            sites, radius, day = [], None, None
            try:
                container = Container(archive.read(name))
                sites = _sites(*_placed(container, body, records, words))
                radius, day = _size_and_day(container, body)
            except FormatError as exc:
                notes.append(f"{title} could not be read: {exc}")
            if not sites and body not in pictures:
                continue  # one of the makers' trials: the game has a "Green" that nobody can visit
            bodies.append([ident, title, system, radius, day, pictures.get(body), "", centres.get(body)])
            places += [[place_id, name_, kind, area, ident, *km, english] for place_id, name_, kind, area, km, english in sites]
    finally:
        archive.close()
    if not bodies:
        raise FormatError("no planet could be read")
    if stamp(install) != made_of:
        raise FormatError("Data.p4k changed while it was read")
    return {"version": VERSION, "archive": made_of, "bodies": bodies, "places": places, "ships": ships, "drawings": drawings, "space": space, "around": AROUND_MADE,
            "marks": {place[0]: marks[place[0]] for place in places if place[0] in marks}}


def _keep(data, old, notes):
    """Give back to `data` the places of the bodies that have lost more than half of theirs: a
    patch has renamed something, and they are better old than none."""
    now = Counter(place[4] for place in data["places"])
    rows = {row[0]: row for row in data["bodies"]}
    for body in old.bodies.values():
        had = [[p.id, p.name, p.kind, p.area, p.body, *p.km, p.english] for p in old.places if p.body == body.id]
        if 2 * now[body.id] >= len(had):
            continue
        notes.append(f"{body.name} has {now[body.id]} places where it had {len(had)}: it keeps the ones of {body.build or 'before'}")
        data["places"] = [place for place in data["places"] if place[4] != body.id] + had
        row = rows.get(body.id)
        if row is None:
            row = [body.id, body.name, body.system, None, None, None, "", None]
            data["bodies"].append(row)
        row[3], row[4], row[6], row[7] = row[3] or body.radius, row[4] or body.day, body.build, row[7] or (list(turned(body.centre, body.system, back=True)) if body.centre else None)


@contextlib.contextmanager
def _in_the_background():
    """The disk and the memory serve this thread the last, as the processor does with the whole
    process: the game may be loading."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentThread.restype, kernel32.SetThreadPriority.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int]
    kernel32.SetThreadPriority(kernel32.GetCurrentThread(), BACKGROUND)
    try:
        yield
    finally:
        kernel32.SetThreadPriority(kernel32.GetCurrentThread(), FOREGROUND)


def _make(install, out, notes) -> int:
    new = out.with_name(f"{out.name}.new")
    try:
        data = gather(install, notes)
        old = Atlas.load(out)
        if old is not None:
            _keep(data, old, notes)
        if not data["places"]:
            raise FormatError("no place could be read")
        new.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(new, out)
    except FormatError as exc:
        notes.append(str(exc))
        return UNREADABLE
    except OSError as exc:
        with contextlib.suppress(OSError):
            new.unlink(missing_ok=True)
        notes.append(exc.strerror or type(exc).__name__)
        return NOT_NOW
    return DONE


def main(args) -> int:
    if len(args) != 2:
        return 2
    (install, out), notes = map(Path, args), []
    said = out.with_suffix(".txt")
    with _in_the_background():
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            said.unlink(missing_ok=True)
        except OSError:
            return NOT_NOW
        code = _make(install, out, notes)
        if notes:
            with contextlib.suppress(OSError):
                said.write_text("\n".join(notes) + "\n", encoding="utf-8")
    return code
