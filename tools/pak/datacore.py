"""Reads any table of the game's DataCore (Game2.dcb): what kinds of record it has, and any record whole.

usage: datacore.py <from> kinds [<pattern>]          the kinds of record, and how many there are of each
       datacore.py <from> structs [<pattern>]         every kind of piece that records are made of, used or not
       datacore.py <from> fields <kind>               the fields of a kind, its parents' first
       datacore.py <from> find <pattern>              the records whose name or file match
       datacore.py <from> show <pattern> [<depth>]    the records whose name or file match, whole, as JSON
       datacore.py <from> save <kind> <file>          every record of a kind, a JSON object in each line

<from> is the game's install folder, or a Game2.dcb already out of its Data.p4k. Its header and its order are
those of src/helpers/atlas/tables.py, which reads the star map only. A record is a tree: what hangs from it
comes inside it, with `_kind` where the kind is not known beforehand; a mention of another record comes as
`@its name`, and one of a piece of the same tree as `-> kind number`.

Read only. What it prints and saves is the game's: never in git.
"""

import collections
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from helpers.atlas.archive import Archive  # noqa: E402

NOBODY = 0xFFFFFFFF
BOOL, I8, I16, I32, I64, U8, U16, U32, U64, STRING, SINGLE, DOUBLE, LOCALE, GUID, ENUM = range(1, 16)
CLASS, STRONG, WEAK, REFERENCE = 0x10, 0x110, 0x210, 0x310
NAMES = {BOOL: "bool", I8: "i8", I16: "i16", I32: "i32", I64: "i64", U8: "u8", U16: "u16", U32: "u32", U64: "u64", STRING: "string",
         SINGLE: "single", DOUBLE: "double", LOCALE: "locale", GUID: "guid", ENUM: "enum", STRONG: "strong", WEAK: "weak", REFERENCE: "reference"}
PLAIN = {BOOL: "<?", I8: "<b", I16: "<h", I32: "<i", I64: "<q", U8: "<B", U16: "<H", U32: "<I", U64: "<Q", SINGLE: "<f", DOUBLE: "<d"}
PLAIN = {kind: struct.Struct(layout) for kind, layout in PLAIN.items()}
WIDTH = {**{kind: layout.size for kind, layout in PLAIN.items()}, STRING: 4, LOCALE: 4, ENUM: 4, GUID: 16, STRONG: 8, WEAK: 8, REFERENCE: 20}
COUNTED = (BOOL, I8, I16, I32, I64, U8, U16, U32, U64, SINGLE, DOUBLE, GUID, STRING, LOCALE, ENUM, STRONG, WEAK, REFERENCE, "option")
KEPT = (I8, I16, I32, I64, U8, U16, U32, U64, BOOL, SINGLE, DOUBLE, GUID, STRING, LOCALE, ENUM, STRONG, WEAK, REFERENCE, "option")
TWO = struct.Struct("<II")


def guid(raw) -> str:
    text = raw[7::-1].hex() + raw[15:7:-1].hex()
    return "-".join((text[:8], text[8:12], text[12:16], text[16:20], text[20:]))


Record = collections.namedtuple("Record", "name file kind guid number")


def read_tables(place) -> bytes:
    """Game2.dcb, from an install folder or by itself."""
    if not Path(place).is_dir():
        return Path(place).read_bytes()
    archive = Archive(Path(place) / "Data.p4k", re.compile(rb"(?i)Data\\Game2\.dcb"))
    try:
        return archive.read("data/game2.dcb")
    finally:
        archive.close()


class DataCore:
    def __init__(self, data: bytes):
        self._data = data
        self.version, = struct.unpack_from("<i", data, 4)
        if self.version != 8:
            raise ValueError(f"tables of version {self.version}")
        many = struct.unpack_from("<5i", data, 16)
        counts = dict(zip(COUNTED, struct.unpack_from("<19i", data, 36)))
        texts, names = struct.unpack_from("<2I", data, 112)
        at = 120

        def rows(layout, count):
            nonlocal at
            size = struct.calcsize(layout) * count
            out, at = list(struct.iter_unpack(layout, data[at:at + size])), at + size
            return out

        structs, self._properties = rows("<IIHHI", many[0]), rows("<IHHHH", many[1])
        self._enums, maps, records = rows("<IHH", many[2]), rows("<II", many[3]), rows("<IIII16sHH", many[4])
        self._pool = {}
        for kind in KEPT:
            self._pool[kind] = at
            at += counts[kind] * WIDTH.get(kind, 4)
        self._texts, self._names = at, at + texts
        at += texts + names
        self.structs = structs
        self.struct_names = [self._word(self._names + one[0]) for one in structs]
        self.numbers = {name: number for number, name in enumerate(self.struct_names)}
        self.first, self.many = {}, collections.Counter()
        for count, kind in maps:
            self.first[kind] = at
            self.many[kind] = count
            at += count * structs[kind][4]
        if at != len(data):
            raise ValueError(f"the tables end at {at} and the file at {len(data)}: their format changed")
        self.records = [Record(self._word(self._names + name), self._word(self._texts + file), kind, guid(raw), number)
                        for name, file, _, kind, raw, number, _ in records]
        self.by_guid = {one.guid: one for one in self.records}
        self._fields = {}

    def _word(self, at) -> str:
        return self._data[at:self._data.find(b"\0", at)].decode("utf-8", "replace")

    def fields(self, kind):
        """[(name, type, kind inside, is it an array, where it is in the instance)], the parents' first."""
        if kind not in self._fields:
            chain, one = [], kind
            while one != NOBODY:
                _, parent, many, start, _ = self.structs[one]
                chain[:0] = self._properties[start:start + many]
                one = parent
            out, at = [], 0
            for name, inside, type_, array, _ in chain:
                out.append((self._word(self._names + name), type_, inside, array, at))
                at += 8 if array else self.structs[inside][4] if type_ == CLASS else WIDTH[type_]
            self._fields[kind] = out
        return self._fields[kind]

    def options(self, number):
        name, many, first = self._enums[number]
        at = self._pool["option"] + 4 * first
        return self._word(self._names + name), [self._word(self._texts + struct.unpack_from("<I", self._data, at + 4 * one)[0]) for one in range(many)]

    def _one(self, type_, inside, at, depth):
        if type_ == CLASS:
            return self._instance(inside, at, depth)
        if type_ in PLAIN:
            value, = PLAIN[type_].unpack_from(self._data, at)
            if type_ in (SINGLE, DOUBLE):
                return float(f"{value:.7g}") if abs(value) < 1e30 else str(value)  # neither infinite nor "no value" are JSON
            return value
        if type_ in (STRING, LOCALE, ENUM):
            return self._word(self._texts + struct.unpack_from("<I", self._data, at)[0])
        if type_ == GUID:
            return guid(self._data[at:at + 16])
        if type_ == REFERENCE:
            found = guid(self._data[at + 4:at + 20])
            record = self.by_guid.get(found)
            return f"@{record.name}" if record else None if set(found) <= set("0-") else f"@{found}"
        kind, number = TWO.unpack_from(self._data, at)
        if kind == NOBODY or number == NOBODY:
            return None
        if type_ == WEAK:
            return f"-> {self.struct_names[kind]} {number}"
        return {"_kind": self.struct_names[kind], **self.instance(kind, number, depth)}

    def _instance(self, kind, start, depth):
        if depth <= 0:
            return {"...": self.struct_names[kind]}
        out = {}
        for name, type_, inside, array, at in self.fields(kind):
            if not array:
                out[name] = self._one(type_, inside, start + at, depth - 1)
                continue
            many, first = TWO.unpack_from(self._data, start + at)
            if type_ == CLASS:
                base, width = self.first.get(inside, 0), self.structs[inside][4]
            else:
                base, width = self._pool[type_], WIDTH[type_]
            out[name] = [self._one(type_, inside, base + (first + one) * width, depth - 1) for one in range(many)]
        return out

    def instance(self, kind, number, depth=40):
        return self._instance(kind, self.first[kind] + number * self.structs[kind][4], depth)

    def hanging(self, record, field):
        """[(kind, number)] of the pieces that hang from a list of a record, without reading them."""
        _, _, _, _, at = next(one for one in self.fields(record.kind) if one[0] == field)
        many, first = TWO.unpack_from(self._data, self.first[record.kind] + record.number * self.structs[record.kind][4] + at)
        pairs = (TWO.unpack_from(self._data, self._pool[STRONG] + (first + one) * WIDTH[STRONG]) for one in range(many))
        return [(self.struct_names[kind], number) for kind, number in pairs if kind != NOBODY and number != NOBODY]

    def whole(self, record, depth=40):
        return {"_record": record.name, "_file": record.file, "_guid": record.guid, **self.instance(record.kind, record.number, depth)}

    def matching(self, pattern):
        wanted = re.compile(pattern, re.IGNORECASE)
        return [one for one in self.records if wanted.search(one.name) or wanted.search(one.file)]

    def of_kind(self, name):
        number = self.numbers[name]
        return [one for one in self.records if one.kind == number]


def main(place, what, *more):
    core = DataCore(read_tables(place))
    if what == "kinds":
        wanted = re.compile(more[0] if more else "", re.IGNORECASE)
        found = collections.Counter(core.struct_names[one.kind] for one in core.records)
        for name, many in sorted(found.items(), key=lambda item: (-item[1], item[0])):
            if wanted.search(name):
                print(f"{many:>7,}  {name}")
        print(f"{len(core.records):,} records of {len(found):,} kinds, made of {len(core.structs):,} kinds of piece")
    elif what == "structs":
        wanted = re.compile(more[0] if more else "", re.IGNORECASE)
        for number, name in enumerate(core.struct_names):
            if wanted.search(name):
                print(f"{core.many[number]:>9,}  {name}")
    elif what == "fields":
        for name, type_, inside, array, _ in core.fields(core.numbers[more[0]]):
            kind = core.struct_names[inside] if type_ in (CLASS, STRONG, WEAK, REFERENCE) else core.options(inside)[0] if type_ == ENUM else ""
            print(f"{name}: {NAMES.get(type_, 'class')}{' ' + kind if kind else ''}{' []' if array else ''}")
    elif what == "find":
        for one in core.matching(more[0]):
            print(f"{one.name}\t{one.file}\t{one.guid}")
    elif what == "show":
        for one in core.matching(more[0]):
            print(json.dumps(core.whole(one, int(more[1]) if len(more) > 1 else 40), ensure_ascii=False, indent=1))
    elif what == "save":
        with open(more[1], "w", encoding="utf-8", newline="\n") as out:
            for one in core.of_kind(more[0]):
                out.write(json.dumps(core.whole(one), ensure_ascii=False) + "\n")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
