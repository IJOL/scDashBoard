"""Makes the atlas of an install out of its Data.p4k.

    gui.py --atlas <install folder> <file>       (the exe takes the same)

leaves the file there in one step, or exits with 1 and a line that says why; what was there
before stays. It runs apart from the app, at the lowest priority, because it goes through half
a gigabyte of the game's index: helpers.services.atlas_keeper starts it.

What it reads, with the names of LIVE 5.0.205 (2026-12-27):

- UI/starmap/textures/<system>/ui_sm_<system>_<n>...dds: the flat maps of the game's own star
  map. Only where they are is kept: picture.py reads the one that is needed.
- ObjectContainers/PU/system/<system>/.../<body>.socpak: a planet or a moon.
  - <body>.xml: what is placed on it, in metres from its centre. A child with a
    `starMapRecord` has its name in the tables.
  - <body>/entdata/*.entxml, in the newest planets: a sheet for each thing, with its name in
    brackets. A MissionLocationTemplate is a place, a BaseLocationTemplate an area.
  - <body>.ale: near its beginning, in plain JSON, the radius and the hours of a day.
- Game2.dcb and Localization/<language>/global.ini: the names.
"""

import json
import logging
import math
import os
import re
import sys
from pathlib import Path

from ..core.game_cfg import language
from .archive import Archive, Container, FormatError, formats, read_xml
from .atlas import VERSION
from .tables import read_names, star_map

log = logging.getLogger(__name__)

ARCHIVE, MANIFEST = "Data.p4k", "build_manifest.id"
TABLES = "data/game2.dcb"
WORDS = "data/localization/{}/global.ini"
WANTED = re.compile(
    rb"(?i)Data\\(?:ObjectContainers\\PU\\system\\(\w+)\\(?:\w+\\)?\1\d+[a-z]?\.socpak"
    rb"|UI\\starmap\\textures\\\w+\\ui_sm_\w+\.dds(?:\.7)?|Localization\\[^\\]+\\global\.ini|Game2\.dcb)")
BODY = re.compile(r"data/objectcontainers/pu/system/(\w+)/(?:\w+/)?(\1\d+[a-z]?)\.socpak")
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
ICONS = {"Outpost": "Outpost", "LandingZone": "Landing zone", "Station": "Station"}
ALE_HEAD = 8 << 20  # of the .ale, 150 MB in the largest, only the beginning is unpacked


def _game_version(install) -> str:
    try:
        return str(json.loads((Path(install) / MANIFEST).read_text(encoding="utf-8-sig"))["Data"]["Version"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def stamp(install) -> dict | None:
    """What tells one Data.p4k from another, and the game's version; None when there is none."""
    try:
        info = (Path(install) / ARCHIVE).stat()
    except OSError:
        return None
    return {"size": info.st_size, "modified": info.st_mtime_ns, "build": _game_version(install)}


def _km(text) -> tuple:
    x, y, z = (float(value) / 1000 for value in text.split(","))
    if not all(map(math.isfinite, (x, y, z))):
        raise ValueError("a place without its figures")
    return x, y, z


class _Words:
    """The game's names in its language, and in English."""

    def __init__(self, archive, chosen):
        self._english = read_names(archive.read(WORDS.format("english")))
        file = WORDS.format(chosen)
        self._own = read_names(archive.read(file)) if chosen != "english" and file in archive.files else self._english

    def of(self, key) -> tuple:
        """(the name, the English one when it is another), or ("", "")."""
        key = key.lstrip("@").lower()
        english = self._english.get(key, "")
        name = self._own.get(key) or english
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
        name = IN_BRACKETS.search(sheet.get("Name", ""))
        if name is None or not sheet.get("Pos") or name[1].strip() in NOT_PLACES:
            continue
        if sheet.get("EntityClass") == "BaseLocationTemplate":
            areas.append((name[1].strip(), float(sheet.get("Radius") or 0) / 1000, _km(sheet["Pos"])))
        elif sheet.get("EntityClass") == "MissionLocationTemplate":
            what = sheet["Name"].split(" (")[0].lower()
            places.append(("", name[1].strip(), next((kind for word, kind in KINDS.items() if word in what), SITE), "", _km(sheet["Pos"])))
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


def gather(install) -> dict:
    """The whole atlas of the install, as Atlas takes it. Raises FormatError or OSError."""
    made_of = stamp(install)
    archive = Archive(Path(install) / ARCHIVE, WANTED)
    try:
        records = star_map(archive.read(TABLES))
        words = _Words(archive, language(install))
        known = {ident.lower(): (ident, key) for ident, key, _ in records.values()}
        pictures = {}
        for name in archive.files:
            found = PICTURE.fullmatch(name)
            if found and f"{name}.7" in archive.files:
                pictures[found[1] + found[2]] = [archive.files[name], archive.files[f"{name}.7"]]
        bodies, places = [], []
        for name in sorted(archive.files):
            found = BODY.fullmatch(name)
            if found is None:
                continue
            system, body = found[1], found[2]
            ident, key = known.get(body, (body.capitalize(), ""))
            try:
                container = Container(archive.read(name))
                sites = _sites(*_placed(container, body, records, words))
                radius, day = _size_and_day(container, body)
            except FormatError as exc:
                log.warning("%s was left out of the atlas: %s", ident, exc)
                continue
            if not sites and body not in pictures:
                continue  # one of the makers' trials: the game has a "Green" that nobody can visit
            bodies.append([ident, (words.of(key)[0] if key else "") or ident, system, radius, day, pictures.get(body)])
            places += [[place_id, name_, kind, area, ident, *km, english] for place_id, name_, kind, area, km, english in sites]
    finally:
        archive.close()
    if not bodies:
        raise FormatError("no planet could be read")
    if stamp(install) != made_of:
        raise FormatError("Data.p4k changed while it was read")
    return {"version": VERSION, "archive": made_of, "bodies": bodies, "places": places}


def main(args) -> int:
    if len(args) != 2:
        return 2
    install, out = map(Path, args)
    try:
        text = json.dumps(gather(install), ensure_ascii=False, separators=(",", ":"))
        out.parent.mkdir(parents=True, exist_ok=True)
        new = out.with_name(f"{out.name}.new")
        new.write_text(text, encoding="utf-8")
        os.replace(new, out)
    except (FormatError, OSError) as exc:
        if sys.stderr is not None:  # a windowed exe may have none
            said = str(exc) if isinstance(exc, FormatError) else exc.strerror
            print(f"{type(exc).__name__}: {said}", file=sys.stderr)
        return 1
    return 0
