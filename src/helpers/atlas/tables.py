"""The game's tables that name its places: Game2.dcb and a language's global.ini.

Game2.dcb (the DataCore) begins with its own description: the kinds of record, their fields,
where each kind's records are. Only StarMapObject is read here. Its records are called
`StarMapObject.<id>`, and the telemetry gives that very <id> with every place it names.
"""

import struct

from .archive import FormatError, formats

VERSION = 8
STAR_MAP_OBJECT = "StarMapObject"
NOBODY = 0xFFFFFFFF
NOWHERE = {0x110: b"\xff" * 4, 0x310: b"\xff" * 4}  # the number of the record that one leads to
CLASS = 0x10
BOOL, POINTERS = 1, (0x110, 0x310)  # of the types: yes or no, and what leads to another record
# How wide a field of each type is inside its record; an array takes 8 whatever it holds.
WIDTHS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 2, 8: 4, 9: 8, 10: 4, 11: 4, 12: 8, 13: 4, 14: 16, 15: 4, 0x110: 8, 0x210: 8, 0x310: 20}
# The shared values that come between the description and the records: how wide each kind is,
# in the order in which the header counts them.
SHARED = (1, 1, 2, 4, 8, 1, 2, 4, 8, 4, 8, 16, 4, 4, 4, 8, 8, 20, 4)


def _guid(raw) -> str:
    text = raw[7::-1].hex() + raw[15:7:-1].hex()
    return "-".join((text[:8], text[8:12], text[12:16], text[16:20], text[20:]))


@formats
def star_map(data, marks=None) -> dict:
    """{guid: (id, key of its name, icon)} of the star map's records. In `marks`, a dict, goes {id: what is said of it}:
    the names of its fields that are yes, or lead somewhere, as whether it is hidden or one cannot travel to it."""
    if struct.unpack_from("<i", data, 4)[0] != VERSION:
        raise FormatError("the tables are of another version")
    counts = struct.unpack_from("<5i", data, 16)
    shared = struct.unpack_from("<19i", data, 36)
    texts_size, names_size = struct.unpack_from("<2I", data, 112)
    at = 120

    def rows(layout, count):
        nonlocal at
        size = struct.calcsize(layout) * count
        out, at = list(struct.iter_unpack(layout, data[at:at + size])), at + size
        return out

    kinds = rows("<IIHHI", counts[0])     # name, parent, how many fields, the first, size
    fields = rows("<IHHHH", counts[1])    # name, kind inside, type, array or not, 0
    rows("<IHH", counts[2])
    groups = rows("<II", counts[3])       # how many records, of which kind
    records = rows("<IIII16sHH", counts[4])  # name, file, tag, kind, guid, number, size
    texts = at + sum(count * width for count, width in zip(shared, SHARED))
    names = texts + texts_size
    at = names + names_size
    first = {}
    for many, kind in groups:
        first[kind] = at
        at += many * kinds[kind][4]
    if at != len(data):
        raise FormatError("the tables do not end where they say")

    def word(start):
        return data[start:data.index(b"\0", start)].decode("utf-8", "replace")

    star = next((number for number, kind in enumerate(kinds) if word(names + kind[0]) == STAR_MAP_OBJECT), None)
    if star is None:
        raise FormatError("the tables have no star map")
    chain, kind, steps = [], star, 0
    while kind != NOBODY:  # the parents' fields come first
        steps += 1
        if steps > len(kinds):
            raise FormatError("the tables go round")
        _, parent, many, start, _ = kinds[kind]
        chain[:0] = fields[start:start + many]
        kind = parent
    where, offset, said = {}, 0, []
    for name, inside, type_, array, _ in chain:
        where[word(names + name)] = offset
        if type_ in (BOOL, *POINTERS) and not array:
            said.append((word(names + name), type_, offset))
        offset += 8 if array else kinds[inside][4] if type_ == CLASS else WIDTHS[type_]

    def text(place):
        return word(texts + struct.unpack_from("<I", data, place)[0])

    out = {}
    for name, _, _, kind, raw, number, size in records:
        if kind == star:
            place = first[star] + number * size
            out[_guid(raw)] = ident, *_rest = word(names + name).split(".", 1)[-1], text(place + where["name"]), text(place + where["navIcon"])
            if marks is not None:
                marks[ident] = [field for field, type_, at_ in said if (data[place + at_] if type_ == BOOL else data[place + at_:place + at_ + 4] != NOWHERE[type_])]
    return out


def read_names(data) -> dict:
    """A language's words by their key, in lower case. A key may bring a mark: `Key,P=words`."""
    out = {}
    for line in data.removeprefix(b"\xef\xbb\xbf").split(b"\n"):
        key, equals, words = line.partition(b"=")
        if equals:
            out[key.split(b",")[0].strip().lower().decode("latin-1")] = words.decode("utf-8", "replace").replace("\xa0", " ").strip()
    return out
