"""Reads the planets of the game from the player's own files: their places, size, day and flat maps.

usage: read_game.py <install folder> [<body> | all] [--pictures <folder>]

The proof the maps' design was written from (docs/superpowers/specs/2026-12-27-maps-and-on-foot-design.md).
Read only. The app's own reader is made from this one, with its tests; then this file goes. It needs
`zstandard`. What it prints and saves is the game's: never in git.

What is where in Data.p4k (LIVE 5.0.205, 2026-12-27), a ZIP64 of 1.4 million files; none of these is encrypted:

- UI/starmap/textures/<system>/ui_sm_<system>_<n>[_<name>].dds: the game's own flat maps. The .dds is the
  header, the .dds.7 the picture, 4096 x 2048 in DXT1. North is up; its left edge is longitude 90.
- ObjectContainers/PU/system/<system>/.../<body>.socpak: a zip, with the other slash in its local headers.
  - <body>.xml: the children placed on it, each `pos` in metres from the body's centre; the ones with a
    `starMapRecord` have a name in the tables. This is how every body but Nyx I tells its places.
  - <body>/entdata/*.entxml, on Nyx I: one entity each. MissionLocationTemplate is a place and
    BaseLocationTemplate an area, with the name in brackets: "location_... (Padre's Storage)".
  - <body>.ale: plain JSON somewhere inside, with fPlanetTerrainRadius (metres) and fRotationSpeed (the
    hours of a day).
- ObjectContainers/PU/system/<system>/<system>system.socpak: what hangs in space, as OrbitingObjectContainer
  entities with `Pos` in metres from the star. A station walked down from there was 2 m from where
  /showlocation said, on 2026-12-27.
- Game2.dcb: the tables. StarMapObject records are called StarMapObject.<id>, and <id> is what the telemetry
  gives as LocationName.id. Their `name` is a key of Localization/<language>/global.ini.

The axes turn with the body: longitude = atan2(y, x), east to the right of the map; latitude = asin(z / r).
"""
import math
import re
import struct
import sys
import time
import zipfile
import zlib
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import zstandard

SYSTEMS = rb"nyx|pyro|stanton"
WANTED = re.compile(rb"(?i)Data\\(?:ObjectContainers\\PU\\system\\(?:" + SYSTEMS + rb")\\(?:\w+\\)?\w+\.socpak"
                    rb"|UI\\starmap\\textures\\\w+\\ui_sm_\w+\.dds(?:\.7)?|Localization\\english\\global\.ini|Game2\.dcb)")
BODY = re.compile(r"data/objectcontainers/pu/system/(?:nyx|pyro|stanton)/(?:\w+/)?((?:nyx|pyro|stanton)\d[a-f]?)\.socpak")
IN_BRACKETS = re.compile(r"\((.+)\)\s*(?:-\d+)?$")
NOT_PLACES = {"Unoccupied Territory"}
SAME_SITE_KM = 2.0
KINDS = {"campsite": "Camp", "outlaw_supplycache": "Outlaw cache", "science": "Science site", "surveyance": "Survey site",
         "habitation": "Homes", "securitypost": "Security post", "construction": "Construction site", "cave": "Cave",
         "communications": "Comms site", "extraction": "Mine", "compound": "Compound", "logistics": "Depot",
         "moisture": "Moisture farm", "agriculture": "Farm"}


def unpacked(method, data, size):
    if method == 100:
        return zstandard.ZstdDecompressor().decompress(data, max_output_size=size)
    return zlib.decompress(data, -15) if method == 8 else data


class Archive:
    """Data.p4k. Its index is searched as bytes: one entry each would be a million and a half objects."""

    def __init__(self, path, wanted=WANTED):
        self._file = open(path, "rb")
        self._file.seek(0, 2)
        self._file.seek(self._file.tell() - 70000)
        tail = self._file.read()
        self._file.seek(struct.unpack_from("<Q", tail, tail.rfind(b"PK\x06\x07") + 8)[0])
        size, start = struct.unpack_from("<QQ", self._file.read(56), 40)
        self._file.seek(start)
        index = self._file.read(size)
        self.files = {}
        for found in wanted.finditer(index):
            at = found.start() - 46
            if index[at:at + 4] != b"PK\x01\x02":
                continue  # the name of another entry's comment, or half a name
            method, = struct.unpack_from("<H", index, at + 10)
            packed, real, name_len, extra_len = struct.unpack_from("<IIHH", index, at + 20)
            offset, = struct.unpack_from("<I", index, at + 42)
            name = index[at + 46:at + 46 + name_len].decode("latin-1").lower().replace("\\", "/")
            extra, q = index[at + 46 + name_len:at + 46 + name_len + extra_len], 4
            if extra[:2] == b"\x01\x00":  # ZIP64: only the ones that did not fit, in this order
                if real == 0xFFFFFFFF:
                    real, q = struct.unpack_from("<Q", extra, q)[0], q + 8
                if packed == 0xFFFFFFFF:
                    packed, q = struct.unpack_from("<Q", extra, q)[0], q + 8
                if offset == 0xFFFFFFFF:
                    offset = struct.unpack_from("<Q", extra, q)[0]
            self.files[name] = method, packed, real, offset

    def read(self, name) -> bytes:
        method, packed, real, offset = self.files[name]
        self._file.seek(offset + 26)
        name_len, extra_len = struct.unpack("<HH", self._file.read(4))
        self._file.seek(offset + 30 + name_len + extra_len)
        return unpacked(method, self._file.read(packed), real)


class Container:
    """A .socpak. zipfile refuses to read it: its two headers write the names with a different slash."""

    def __init__(self, data):
        self._data = data
        self.files = {info.filename.lower(): info for info in zipfile.ZipFile(BytesIO(data)).infolist()}

    def read(self, name) -> bytes:
        info = self.files[name]
        name_len, extra_len = struct.unpack_from("<HH", self._data, info.header_offset + 26)
        start = info.header_offset + 30 + name_len + extra_len
        return unpacked(info.compress_type, self._data[start:start + info.compress_size], info.file_size)


def read_xml(data):
    """CryEngine's binary XML as (tag, attributes, children); a few files are plain XML."""
    if data[:7] != b"CryXmlB":
        def plain(element):
            return element.tag, dict(element.attrib), [plain(child) for child in element]
        return plain(ElementTree.fromstring(data))
    _, nodes, count, attributes, _, children, _, text, _ = struct.unpack_from("<9I", data, 8)

    def word(at):
        return data[text + at:data.index(b"\0", text + at)].decode("utf-8", "replace")

    made = []
    for i in range(count):
        tag, _, n_attributes, n_children, _, first_attribute, first_child, _ = struct.unpack_from("<IIHHIIII", data, nodes + 28 * i)
        pairs = (struct.unpack_from("<II", data, attributes + 8 * (first_attribute + j)) for j in range(n_attributes))
        made.append(((word(tag), {word(k): word(v) for k, v in pairs}, []), n_children, first_child))
    for node, n_children, first_child in made:
        node[2].extend(made[struct.unpack_from("<I", data, children + 4 * (first_child + j))[0]][0] for j in range(n_children))
    return made[0][0]


def guid(raw) -> str:
    text = raw[7::-1].hex() + raw[15:7:-1].hex()
    return "-".join((text[:8], text[8:12], text[12:16], text[16:20], text[20:]))


class Tables:
    """Game2.dcb, version 8: its star map records, {guid: (id, name key, icon)}."""

    SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 2, 8: 4, 9: 8, 10: 4, 11: 4, 12: 8, 13: 4, 14: 16, 15: 4,
             0x110: 8, 0x210: 8, 0x310: 20}
    # The counts of the values in the header, and the order and the width they are kept in after it.
    COUNTED = ("bool i8 i16 i32 i64 u8 u16 u32 u64 single double guid string locale enum strong weak reference option").split()
    KEPT = {"i8": 1, "i16": 2, "i32": 4, "i64": 8, "u8": 1, "u16": 2, "u32": 4, "u64": 8, "bool": 1, "single": 4, "double": 8,
            "guid": 16, "string": 4, "locale": 4, "enum": 4, "strong": 8, "weak": 8, "reference": 20, "option": 4}

    def __init__(self, data):
        self._data = data
        version, = struct.unpack_from("<i", data, 4)
        if version != 8:
            raise ValueError(f"tables of version {version}")
        n_structs, n_properties, n_enums, n_maps, n_records = struct.unpack_from("<5i", data, 16)
        counts = dict(zip(self.COUNTED, struct.unpack_from("<19i", data, 36)))
        texts, names = struct.unpack_from("<2I", data, 112)
        self._at = 120
        self._structs = self._table("<IIHHI", n_structs)       # name, parent, properties, first, size
        self._properties = self._table("<IHHHH", n_properties)  # name, struct, type, array or not
        self._table("<IHH", n_enums)
        maps = self._table("<II", n_maps)                        # how many, of which struct
        records = self._table("<IIII16sHH", n_records)           # name, file, tag, struct, guid, instance, size
        self._at += sum(width * counts[kind] for kind, width in self.KEPT.items())
        self._texts, self._names = self._at, self._at + texts
        self._at += texts + names
        start = {}
        for many, struct_index in maps:
            start[struct_index] = self._at
            self._at += many * self._structs[struct_index][4]
        if self._at != len(data):
            raise ValueError("the tables do not end where they should: their format changed")
        star = next(i for i, s in enumerate(self._structs) if self._name(s[0]) == "StarMapObject")
        fields = self._offsets(star)
        self.star_map = {}
        for name, _, _, struct_index, raw, instance, size in records:
            if struct_index == star:
                at = start[star] + instance * size
                self.star_map[guid(raw)] = (self._name(name).split(".", 1)[-1], self._text(at + fields["name"]), self._text(at + fields["navIcon"]))

    def _table(self, layout, count):
        size = struct.calcsize(layout)
        rows = list(struct.iter_unpack(layout, self._data[self._at:self._at + size * count]))
        self._at += size * count
        return rows

    def _word(self, at):
        return self._data[at:self._data.index(b"\0", at)].decode("utf-8", "replace")

    def _name(self, offset):
        return self._word(self._names + offset)

    def _text(self, at):
        return self._word(self._texts + struct.unpack_from("<I", self._data, at)[0])

    def _offsets(self, index) -> dict:
        """{property: where it is in an instance}, the parents' first."""
        chain = []
        while index != 0xFFFFFFFF:
            _, parent, many, first, _ = self._structs[index]
            chain[:0] = self._properties[first:first + many]
            index = parent
        out, at = {}, 0
        for name, sub, kind, array, _ in chain:
            out[self._name(name)] = at
            at += 8 if array else self._structs[sub][4] if kind == 0x10 else self.SIZES[kind]
        return out


def read_names(data) -> dict:
    """global.ini: {key in lower case: the words}."""
    out = {}
    for line in data.split(b"\n"):
        key, _, words = line.partition(b"=")
        out[key.split(b",")[0].strip().lower().decode("latin-1")] = words.strip().decode("utf-8", "replace").replace("\xa0", " ").strip()
    return out


def kilometres(text) -> list:
    return [float(v) / 1000 for v in text.split(",")]


def places_of(container, body, star_map, names):
    """[(id or "", name, kind, area, [x, y, z] in km)] of a body, each site once."""
    found, areas = [], []
    root = read_xml(container.read(f"{body}.xml"))
    for group in root[2]:
        for _, child, _ in group[2] if group[0] == "ChildObjectContainers" else ():
            record = star_map.get(child.get("starMapRecord"))
            name = names.get(record[1].lstrip("@").lower(), "") if record else ""
            if name:
                found.append((record[0], name, record[2], kilometres(child["pos"])))
    for file in container.files:
        if "/entdata/" in file:
            data = container.read(file)
            if b"LocationTemplate" not in data:
                continue
            _, entity, _ = read_xml(data)
            name = IN_BRACKETS.search(entity.get("Name", ""))
            if name is None or name[1].strip() in NOT_PLACES:
                continue
            if entity.get("EntityClass") == "BaseLocationTemplate":
                areas.append((name[1].strip(), float(entity.get("Radius", 0)) / 1000, kilometres(entity["Pos"])))
            elif entity.get("EntityClass") == "MissionLocationTemplate":
                kind = next((label for word, label in KINDS.items() if word in entity["Name"].split(" (")[0]), "Site")
                found.append(("", name[1].strip(), kind, kilometres(entity["Pos"])))
    out = []
    for ident, name, kind, km in found:
        if any(name == other[1] and math.dist(km, other[4]) < SAME_SITE_KM for other in out):
            continue  # another part of the same site
        around = sorted((math.dist(km, centre), area) for area, reach, centre in areas if math.dist(km, centre) <= reach and reach < 100)
        out.append((ident, name, kind, around[0][1] if around else "", km))
    return out, areas


def size_and_day(container, body):
    """(radius in km, hours of a day), from the JSON inside the .ale; None for what it does not say."""
    head = container.read(f"{body}.ale")
    return tuple(float(m[1]) * k if (m := re.search(rb'"%s": ([\d.eE+-]+)' % field, head)) else None
                 for field, k in ((b"fPlanetTerrainRadius", 0.001), (b"fRotationSpeed", 1)))


def picture(archive, name) -> bytes:
    """A whole one-level DDS file, that Windows opens (WIC)."""
    head = bytearray(archive.read(name)[:128])
    head[28:32] = (1).to_bytes(4, "little")
    return bytes(head) + archive.read(name + ".7")


def main(install, which="all", folder=None):
    started = time.perf_counter()
    archive = Archive(Path(install) / "Data.p4k")
    star_map = Tables(archive.read("data/game2.dcb")).star_map
    names = read_names(archive.read("data/localization/english/global.ini"))
    print(f"index and tables: {time.perf_counter() - started:.1f} s, {len(star_map)} star map records")
    bodies = sorted((found[1], file) for file in archive.files if (found := BODY.fullmatch(file)))
    known = {ident.lower(): names.get(key.lstrip("@").lower(), "") for ident, key, _ in star_map.values()}
    total = 0
    for body, file in bodies:
        if which not in ("all", body):
            continue
        container = Container(archive.read(file))
        places, areas = places_of(container, body, star_map, names)
        radius, day = size_and_day(container, body)
        total += len(places)
        print(f"{body:10} {known.get(body, ''):12} {radius or 0:7.1f} km  day {day or 0:5.2f} h  {len(places):4} places, {len(areas):3} areas")
        if which == body:
            for ident, name, kind, area, km in places:
                print(f"   {name:34} {kind:18} {area:22} {km[0]:9.2f} {km[1]:9.2f} {km[2]:9.2f}  {ident}")
    print(f"{total} places in {time.perf_counter() - started:.1f} s")
    if folder:
        for name in sorted(n for n in archive.files if n.endswith(".dds")):
            (Path(folder) / name.rsplit("/", 1)[1]).write_bytes(picture(archive, name))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    options = [a for a in sys.argv[1:] if a != "--pictures"]
    main(options[0], options[1] if len(options) > 1 else "all", options[2] if "--pictures" in sys.argv else None)
