"""A tiny Star Citizen for the tests: the files of the game that the atlas reads, written in
the game's own formats and with nothing of the game in them. Not a test: it runs nothing."""

import struct
import zlib
from pathlib import Path

import zstandard

STORED, DEFLATED, ZSTD = 0, 8, 100
VERSION = {"Data": {"Branch": "sc-alpha-9.9.9", "Version": "9.9.9.123", "RequestedP4ChangeNum": "123"}}


def packed(data, method):
    if method == ZSTD:
        return zstandard.ZstdCompressor().compress(data)
    if method == DEFLATED:
        maker = zlib.compressobj(wbits=-15)
        return maker.compress(data) + maker.flush()
    return data


def binary_xml(node):
    """(tag, attributes, children) as the game writes its XML."""
    words, where = bytearray(), {}

    def word(text):
        if text not in where:
            where[text] = len(words)
            words.extend(text.encode("utf-8") + b"\0")
        return where[text]

    order, children, attributes, nodes = [node], [], [], []
    for tag, pairs, under in order:  # it grows while it is walked
        first_child, first_attribute = len(children), len(attributes)
        for one in under:
            children.append(len(order))
            order.append(one)
        attributes += [(word(key), word(str(value))) for key, value in pairs.items()]
        nodes.append(struct.pack("<IIHHIIII", word(tag), word(""), len(pairs), len(under), 0, first_attribute, first_child, 0))
    at = 44
    parts, places = [b"".join(nodes), b"".join(struct.pack("<II", *a) for a in attributes), struct.pack(f"<{len(children)}I", *children), bytes(words)], []
    for part in parts:
        places.append(at)
        at += len(part)
    head = struct.pack("<9I", at, places[0], len(nodes), places[1], len(attributes), places[2], len(children), places[3], len(words))
    return b"CryXmlB\0" + head + b"".join(parts)


def guid_bytes(text):
    digits = text.replace("-", "")
    return bytes.fromhex(digits[:16])[::-1] + bytes.fromhex(digits[16:])[::-1]


def tables(records, version=8, spoil=b""):
    """Game2.dcb: [(guid, id, name key, icon)] as StarMapObject records, among others of another
    kind, with a parent whose fields come first and values of every width before the data."""
    texts, names = bytearray(b"\0"), bytearray(b"\0")

    def put(table, text):
        table.extend(text.encode("utf-8") + b"\0")
        return len(table) - len(text.encode("utf-8")) - 1

    base, star, other = 0, 1, 2
    properties = [("weight", 0, 0x0B, 0), ("name", 0, 0x0D, 0), ("shape", 0, 0x0310, 0), ("tags", 0, 0x0A, 1), ("hidden", 0, 0x01, 0),
                  ("inner", other, 0x10, 0), ("navIcon", 0, 0x0F, 0), ("count", 0, 0x04, 0)]
    # parent, how many properties, the first one, size
    structs = [("Thing", 0xFFFFFFFF, 1, 0, 4), ("StarMapObject", base, 6, 1, 4 + 4 + 20 + 8 + 1 + 4 + 4), ("Other", 0xFFFFFFFF, 1, 7, 4)]
    data, rows = bytearray(struct.pack("<ii", 7, 9)), []  # two of Other, before the star map's
    rows.append(struct.pack("<IIII16sHH", put(names, "Other.First"), 0, 0, other, guid_bytes("0" * 32), 0, 4))
    for number, (guid, ident, key, icon) in enumerate(records):
        data += struct.pack("<fI20sII?iI", 1.5, put(texts, key), b"\7" * 20, 0, 0, True, 3, put(texts, icon))
        rows.append(struct.pack("<IIII16sHH", put(names, "StarMapObject." + ident), 0, 0, star, guid_bytes(guid), number, structs[1][4]))
    counts = [3, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1]  # bool, i8..i64, u8..u64, single, double, guid, string, ...
    widths = [1, 1, 2, 4, 8, 1, 2, 4, 8, 4, 8, 16, 4, 4, 4, 8, 8, 20, 4]
    values = bytes(sum(c * v for c, v in zip(counts, widths)))
    struct_rows = b"".join(struct.pack("<IIHHI", put(names, name), parent, many, first, size) for name, parent, many, first, size in structs)
    property_rows = b"".join(struct.pack("<IHHHH", put(names, name), sub, kind, array, 0) for name, sub, kind, array in properties)
    maps = [(2, other), (len(records), star)]
    head = struct.pack("<ii8x5i19i2I", 0, version, len(structs), len(properties), 1, len(maps), len(rows), *counts, len(texts), len(names))
    return (head + struct_rows + property_rows + struct.pack("<IHH", 0, 0, 0) + b"".join(struct.pack("<II", *m) for m in maps)
            + b"".join(rows) + values + bytes(texts) + bytes(names) + bytes(data) + spoil)


def zipped(files, zip64=False, inner_slash="/"):
    """{name: (data, method)} as a ZIP. `inner_slash` is the one of the headers beside the data:
    the game's containers write there the other one."""
    body, index = bytearray(), bytearray()
    for number, (name, (data, method)) in enumerate(files.items()):
        inside, outside = name.replace("/", inner_slash).encode("utf-8"), name.encode("utf-8")
        content, at, crc = packed(data, method), len(body), zlib.crc32(data)
        body += struct.pack("<4sHHHHHIIIHH", b"PK\x03\x04", 45, 0, method, 0, 0, crc, len(content), len(data), len(inside), 3) + inside + b"abc" + content
        if zip64 and number % 2 == 0:  # as the game's: all three in the extra field
            extra = struct.pack("<HHQQQ", 1, 24, len(data), len(content), at) + b"\x99\x99\x02\x00zz"
            sizes, place = (0xFFFFFFFF, 0xFFFFFFFF), 0xFFFFFFFF
        elif zip64 and number % 4 == 1:  # only the place
            extra, sizes, place = struct.pack("<HHQ", 1, 8, at), (len(content), len(data)), 0xFFFFFFFF
        else:
            extra, sizes, place = b"", (len(content), len(data)), at
        index += struct.pack("<4sHHHHHHIIIHHHHHII", b"PK\x01\x02", 45, 45, 0, method, 0, 0, crc, *sizes, len(outside), len(extra), 0, 0, 0, 0, place) + outside + extra
    start, end = len(body), b""
    if zip64:
        end = struct.pack("<4sQHHIIQQQQ", b"PK\x06\x06", 44, 45, 45, 0, 0, len(files), len(files), len(index), start)
        end += struct.pack("<4sIQI", b"PK\x06\x07", 0, start + len(index), 1)
    end += struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, min(len(files), 0xFFFF), min(len(files), 0xFFFF), len(index), start, 0)
    return bytes(body + index + end)


def flat_map(columns, height=8):
    """(header, picture) of a DXT1 file: four pixels of each colour, from left to right."""
    width = 4 * len(columns)
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x81007, height, width, width * height // 2, 0, 10)
    head += struct.pack("<II4s5I", 32, 4, b"DXT1", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)

    def block(red, green, blue):
        color = red >> 3 << 11 | green >> 2 << 5 | blue >> 3
        return struct.pack("<HHI", color, color, 0)
    return head + b"small ones", b"".join(block(*color) for color in columns) * (height // 4)


def entity(name, kind, position, holds=None, **more):
    """A sheet of the game: a thing, and the container that it holds."""
    parts = [("Tags", {}, [])] + ([("PropertiesDataCore", {}, [("EntityComponentObjectContainer", {"objectContainer": holds}, [])])] if holds else [])
    return binary_xml(("Entity", {"Name": name, "EntityClass": kind, **({"Pos": position} if position else {}), **more}, parts))


NYX1, STANTON2B = "11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-aaaaaaaaaaaa"
OUTPOST, CAVE, NAMELESS = "bbbbbbbb-cccc-dddd-eeee-ffffffffffff", "01234567-89ab-cdef-0123-456789abcdef", "fedcba98-7654-3210-fedc-ba9876543210"
RECORDS = [(NYX1, "Nyx1", "@Nyx1", "Planet"), (STANTON2B, "Stanton2b", "@Stanton2b", "Moon"), (OUTPOST, "Stanton2b_Shubin", "@Shubin_Name", "Outpost"),
           (CAVE, "Stanton2b_Cave", "@Cave_Name", "Default"), (NAMELESS, "Stanton2b_Secret", "@Not_There", "Outpost")]
ENGLISH = "\ufeffNyx1=Nyx I\r\nStanton2b=Daymar\r\nShubin_Name,P=Shubin Mining SCD-1\r\nCave_Name=\"Old Cave\"\u00a0\r\nOdd line\r\n"
SPANISH = "\ufeffNyx1=Nyx I\r\nStanton2b=Daymar\r\nCave_Name=Cueva vieja\r\n"
RED, GREEN, BLUE, WHITE = (248, 0, 0), (0, 252, 0), (0, 0, 248), (248, 252, 248)


def nyx1(kind="MissionLocationTemplate", without=()):
    """A planet that tells its places one sheet each. `kind` is what the sheets of its places are
    called, and `without` the numbers of the ones that are not there."""
    sheets = {
        "nyx1/entdata/1.entxml": entity("location_ht_a_outlaw_supplycache_m_001d (Padre's Storage)", "MissionLocationTemplate", "-559609.5,-829849.5,-33587.5"),
        "nyx1/entdata/2.entxml": entity("location_ht_a_game_logic_xs_004 (Unoccupied Territory)-111", "MissionLocationTemplate", "1000,2000,3000"),
        "nyx1/entdata/3.entxml": entity("cluster_ht_a_surveyance_s_004_remote (Liar's Ford)", "BaseLocationTemplate", "-560000,-830000,-33000", Radius="17642.59"),
        "nyx1/entdata/4.entxml": entity("sector_ht_a_mountains_001 (Western Expanse)", "BaseLocationTemplate", "-500000,-800000,0", Radius="200000"),
        "nyx1/entdata/5.entxml": entity("location_ht_a_logistics_xl_hub_002_core (Covalex Hub)", "MissionLocationTemplate", "700000,0,714142"),
        "nyx1/entdata/6.entxml": entity("location_ht_a_logistics_xl_hub_002_storage (Covalex Hub)", "MissionLocationTemplate", "700500,0,714142"),
        "nyx1/entdata/7.entxml": entity("location_ht_a_extraction_s_002 (Moraine Dig Site)-7", "MissionLocationTemplate", "0,999999,10"),
        "nyx1/entdata/8.entxml": entity("location_ht_a_extraction_s_002 (Moraine Dig Site)", "MissionLocationTemplate", "0,-999999,10"),
        "nyx1/entdata/9.entxml": entity("tile_ht_a_landing_pad_100m_014", "ObjectContainer", "5,6,7"),
        "nyx1/entdata/10.entxml": entity("location_without_a_name", "MissionLocationTemplate", "5,6,7"),
        "nyx1/entdata/11.entxml": entity("location_ht_a_new_kind_s_001 (Nowhere)", "MissionLocationTemplate", None),
        "nyx1/entdata/12.entxml": entity("location_ht_a_campsite_s_001 (Campsite)", "MissionLocationTemplate", "-400000,-750000,10000"),
        "nyx1/entdata/13.entxml": entity("location_ht_a_campsite_s_002 (<= UNINITIALIZED =>)", "MissionLocationTemplate", "1,2,-999999"),
        "nyx1.xml": binary_xml(("ObjectContainer", {"name": "nyx1"}, [("Health", {}, []), ("ChildObjectContainers", {}, [
            ("Child", {"entityName": "nyx1_sky", "pos": "0,0,0"}, [])])])),
        "nyx1.ale": b"CrChF\7\0\0" + b'{\n\t"fPlanetTerrainRadius": 1000000.0,\n\t"fRotationSpeed": 2.48000002,\n}' + bytes(50),
    }
    sheets = {name: data.replace(b"MissionLocationTemplate", kind.encode()) for name, data in sheets.items() if name.split("/")[-1].split(".")[0] not in map(str, without)}
    return zipped({name: (data, DEFLATED) for name, data in sheets.items()}, inner_slash="\\")


# What goes round the star besides the bodies: the sheet's name, where, what it holds, and its record.
JUMP, POINT, HUB, MINE = (f"0000000{n}-0000-0000-0000-0000000000aa" for n in (1, 2, 3, 4))
GATE, STOP, PSS, LEVSKI = (f"0000000{n}-0000-0000-0000-0000000000aa" for n in (5, 6, 7, 8))
SPACE_RECORDS = [(JUMP, "JumpPoint_Nyx_Pyro", "@Jump_Name", "JumpPoint"), (POINT, "Pyro2_L4", "@L1_Name", "Station"), (GATE, "RR_JP_NyxPyro", "@Gate_Name", "Station"), (STOP, "RR_P2_L4", "@Stop_Name", "Station"),
                 (PSS, "AsteroidClusterBase_Nyx_Social_Keeger_001", "@Pss_Name", "Station"), (LEVSKI, "Nyx_Levski", "@Levski_Name", "LandingZone"), (HUB, "Nyx_Hub", "@Hub_Name", "Station"), (MINE, "Nyx_Mine_1", "@Mine_Name", "Station")]
AROUND = [("jumppoint_nyx_pyro", "1e10,2e10,-3e6", "ObjectContainers/PU/system/nyx/jumppoints/jumppoint_nyx_pyro.socpak", JUMP),
          ("nyx1_L1", "5e9,-3e9,0", "Data/ObjectContainers/PU/system/nyx/lagrangepoints/nyx1_l1.socpak", POINT),
          ("OOC_Hub", "5e9,-3.1e9,7", "objectcontainers/PU/station/hub.socpak", HUB),
          ("ab_mine_nyx_med_001", "-1e9,2e9,0", "objectcontainers/PU/loc/asteroidbase/ab_mine_001.socpak", MINE),
          ("keeger_segment_social_001", "7e9,7e9,0", "objectcontainers/PU/system/nyx/keegerbelt/keeger_segment_social_001.socpak", ""),
          ("ab_collector_gas_1", "8e9,8e9,0", "objectcontainers/PU/system/nyx/asteroidbase/ab_collector_gas_001.socpak", MINE),
          ("SD_Broken_001", "9,9", "objectcontainers/wreck.socpak", ""), ("SD_Broken_002", "nan,1,2", "objectcontainers/wreck.socpak", ""),
          ("SD_Cutlass_001", "9,9,9", "objectcontainers/wreck.socpak", ""),
          ("glaciemring_segment_levski", "-2e10,1e9,0", "objectcontainers/PU/system/nyx/glaciemRing/glaciemring_segment_levski.socpak", "")]


def nyx_point():
    """What is at a Lagrange point: rocks, and the station, thousands of kilometres from its middle."""
    sheets = {"nyx1_l1.xml": binary_xml(("ObjectContainer", {"name": "nyx1_l1"}, [])),
              "nyx1_l1/entdata/1.entxml": entity("Asteroid_Cluster_001", "LocationObjectContainer", "5000000,0,0", "objectcontainers/pu/asteroidcluster/one.socpak"),
              "nyx1_l1/entdata/2.entxml": entity("rs_ext_nyx1_l1", "LocationObjectContainer", "-19125581.19675,10432690.747529,17665446.105198", "objectcontainers/pu/loc/mod/reststop_ext/rs_ext_nyx1_l1.socpak")}
    return zipped({name: (data, DEFLATED) for name, data in sheets.items()}, inner_slash="\\")


def nyx_system():
    """Where the bodies of a system are, among other things that go round its star."""
    sheets = {"nyxsystem.xml": binary_xml(("ObjectContainer", {"name": "nyxsystem"}, [])),
              "nyxsystem/entdata/1.entxml": entity("OOC_Nyx_1_the_planet", "OrbitingObjectContainer", "6469339219.7629251,-3794425469.1674671,0", "ObjectContainers/PU/system/nyx/Nyx1.socpak"),
              "nyxsystem/entdata/2.entxml": entity("nyx1", "OrbitingObjectContainer", "1,2,3", "objectcontainers/pu/loc/station/nyx1_l1.socpak"),
              "nyxsystem/entdata/3.entxml": entity("nyx1", "Light", "4,5,6"),
              **{f"nyxsystem/entdata/{number}.entxml": entity(name, "OrbitingObjectContainer", where, holds, starmapRecord=guid) for number, (name, where, holds, guid) in enumerate(AROUND, 10)}}
    return zipped({name: (data, DEFLATED) for name, data in sheets.items()}, inner_slash="\\")


def stanton2b():
    """A moon that tells them as children, with its names in the tables, and in plain XML."""
    sheets = {
        "stanton2b.xml": b'<?xml version="1.0"?>\n<ObjectContainer name="stanton2b"><ChildObjectContainers>' + "".join(
            f'<Child entityName="x" pos="{position}" starMapRecord="{record}"/>' for record, position in (
                (OUTPOST, "295000,0,0"), (CAVE, "0,0,-295000"), (NAMELESS, "1,1,1"), ("00000000-0000-0000-0000-000000000000", "2,2,2"))).encode()
        + b'<Child entityName="rock" pos="3,3,3"/></ChildObjectContainers></ObjectContainer>',
        "stanton2b.ale": b"CrCh" + b'"fRotationSpeed": 0.0, "fPlanetTerrainRadius": 295000.0' + bytes(9),
        "stanton2b/entdata/1.entxml": entity("a rock", "ObjectContainer", "1,2,3"),
    }
    return zipped({name: (data, STORED if name.endswith("ale") else ZSTD) for name, data in sheets.items()}, inner_slash="\\")


def game_files():
    """{name inside Data.p4k: (data, method)} of the whole small game."""
    head, picture = flat_map([RED, GREEN, BLUE, WHITE])
    moon_head, moon_picture = flat_map([BLUE, BLUE, RED, RED])
    return {
        "Data\\Textures\\nothing.dds": (b"other" * 9, ZSTD),
        "Data\\UI\\starmap\\textures\\Nyx\\ui_sm_nyx_1.dds": (head, ZSTD), "Data\\UI\\starmap\\textures\\Nyx\\ui_sm_nyx_1.dds.6": (b"smaller", ZSTD),
        "Data\\UI\\starmap\\textures\\Nyx\\ui_sm_nyx_1.dds.7": (picture, ZSTD),
        "Data\\UI\\starmap\\textures\\Stanton\\ui_sm_stanton_2b_crusader_daymar.dds": (moon_head, STORED),
        "Data\\UI\\starmap\\textures\\Stanton\\ui_sm_stanton_2b_crusader_daymar.dds.7": (moon_picture, STORED),
        "Data\\ObjectContainers\\PU\\system\\nyx\\nyx1.socpak": (nyx1(), STORED),
        "Data\\ObjectContainers\\PU\\system\\nyx\\nyxsystem.socpak": (nyx_system(), STORED),
        "Data\\objectcontainers\\pu\\System\\stanton\\stanton2b\\stanton2b.socpak": (stanton2b(), STORED),
        "Data\\Localization\\english\\global.ini": (ENGLISH.encode("utf-8") + b"Bad=\xff\xfe\r\n", ZSTD),
        "Data\\Localization\\spanish_(spain)\\global.ini": (SPANISH.encode("utf-8"), ZSTD),
        "Data\\Game2.dcb": (tables(RECORDS), ZSTD),
        "Data\\Game2.dcb.old": (b"last year's", STORED),
        "Data\\Last\\file.txt": (b"end", STORED),
    }


def silhouette(size=16):
    """A DXT5 file of `size` pixels a side, white, that can only be seen in its left upper
    quarter and along the whole of its middle rows."""
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x81007, size, size, size * size, 0, 1)
    head += struct.pack("<II4s5I", 32, 4, b"DXT5", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    blocks, many = [], size // 4
    for down in range(many):
        for across in range(many):
            seen = 255 if (down < many // 2 and across < many // 2) or down == many // 2 else 0
            blocks.append(struct.pack("<BB6xHHI", seen, seen, 0xFFFF, 0xFFFF, 0))
    return head + b"".join(blocks)


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><path d="M0 0h8v8z"/></svg>'


def drawings():
    """The files of the web panel's drawings: two ships, two icons, a piece of the body, and others near them."""
    at = "Data\\UI\\Textures\\"
    return {
        at + "EA\\VehicleIcons\\VehicleIcon_DRAK_Cutlass.dds": (silhouette(), ZSTD), at + "EA\\VehicleIcons\\VehicleIcon_RSI_Aurora.dds": (silhouette(), STORED), at + "EA\\VehicleIcons\\VehicleIcon_TMBL_Nova.dds": (silhouette(), STORED),
        at + "EA\\VehicleIcons\\Other_RSI_Aurora.dds": (b"no ship", STORED), at + "EA\\VehicleIcons\\VehicleIcon_RSI_Aurora.dds.old": (b"no ship", STORED),
        at + "Vector\\General\\CommonIcons\\icon_common_VTOL.svg": (SVG, ZSTD), at + "Vector\\General\\CommonIcons\\icon-ship-to-ship.svg": (SVG, DEFLATED),
        at + "Vector\\General\\CommonIcons\\icon_common_other.svg": (SVG, ZSTD), at + "Vector\\Visor\\Status\\BodyFill_Left_Arm.svg": (SVG, ZSTD),
    }


def install(folder, files=None, language=None):
    """A folder with that game in it, as an install."""
    import json
    folder = Path(folder)
    (folder / "Bin64").mkdir(parents=True, exist_ok=True)
    (folder / "Bin64" / "StarCitizen.exe").write_bytes(b"MZ")
    (folder / "Data.p4k").write_bytes(zipped(game_files() if files is None else files, zip64=True))
    (folder / "build_manifest.id").write_text(json.dumps(VERSION), encoding="utf-8")
    if language is not None:
        (folder / "USER.cfg").write_text(f"g_language = {language}\n", encoding="utf-8")
    return folder
