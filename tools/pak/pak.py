"""Looks into the whole of the game's Data.p4k: what there is, folder by folder, and any file out of it.

usage: pak.py <install folder> list <file>                    every name, with its sizes, into a tab separated file
       pak.py <install folder> folders [<depth>] [<pattern>]   how many files and how big, folder by folder
       pak.py <install folder> types [<pattern>]               the same by kind of file
       pak.py <install folder> find <pattern>                  the names that match, with their size
       pak.py <install folder> text <pattern>                  the files that match, as text (the engine's XML too)
       pak.py <install folder> get <pattern> <folder>          the files that match, as they are

A pattern is a regular expression, looked for anywhere in the name, whatever its case; names have
forward slashes. Read only. What it prints and saves is the game's: never in git.
"""

import collections
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from helpers.atlas.archive import Archive, read_entry, read_xml  # noqa: E402

NOTHING = re.compile(rb"(?!)")
ENTRY = struct.Struct("<4sHHHHHHIIIHHHHHII")
PIECE = re.compile(r"\.(\d+a?)$")  # a picture is kept in pieces, one for each level of detail


class Entry:
    __slots__ = "name", "method", "packed", "size", "offset", "locked"

    @property
    def place(self):
        return self.method, self.packed, self.size, self.offset


class Pak(Archive):
    """The archive with every one of its entries, in the order of its index."""

    def __init__(self, install):
        super().__init__(Path(install) / "Data.p4k", NOTHING)
        self.entries = list(self._walk(self._index()))

    @staticmethod
    def _walk(index):
        at = 0
        while at < len(index):
            sign, _, _, _, method, _, _, _, packed, size, name_len, extra_len, comment_len, disk, _, _, offset = ENTRY.unpack_from(index, at)
            if sign != b"PK\x01\x02":
                raise ValueError(f"no entry at {at} of the index")
            one = Entry()
            one.name = index[at + 46:at + 46 + name_len].decode("utf-8", "replace").replace("\\", "/")
            q, end = at + 46 + name_len, at + 46 + name_len + extra_len
            one.locked = False
            while q + 4 <= end:
                tag, length = struct.unpack_from("<HH", index, q)
                if tag == 1:
                    inside = q + 4
                    if size == 0xFFFFFFFF:
                        size, inside = struct.unpack_from("<Q", index, inside)[0], inside + 8
                    if packed == 0xFFFFFFFF:
                        packed, inside = struct.unpack_from("<Q", index, inside)[0], inside + 8
                    if offset == 0xFFFFFFFF:
                        offset, inside = struct.unpack_from("<Q", index, inside)[0], inside + 8
                    if disk == 0xFFFF:
                        inside += 4
                    q = inside
                elif 0x5000 <= tag <= 0x5003 and length >= 4:  # the game's own: their length counts these four bytes too
                    if tag == 0x5002:
                        one.locked = struct.unpack_from("<H", index, q + 4)[0] != 0
                    q += length
                else:
                    break
            one.method, one.packed, one.size, one.offset = method, packed, size, offset
            yield one
            at = end + comment_len

    def matching(self, pattern):
        wanted = re.compile(pattern, re.IGNORECASE)
        return [one for one in self.entries if wanted.search(one.name)]

    def bytes_of(self, one) -> bytes:
        return read_entry(self._file, one.place)


def kind_of(name) -> str:
    """The extension; every piece of a picture counts as the picture."""
    last = PIECE.sub("", name.rsplit("/", 1)[-1].lower())
    return "." + last.rsplit(".", 1)[-1] if "." in last else "(none)"


def size_text(number) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if number < 1000 or unit == "GB":
            return f"{number:.0f} {unit}" if unit == "B" else f"{number:.1f} {unit}"
        number /= 1000


def table(groups):
    """{name: [files, packed, size, locked]}, the biggest first."""
    for name, (many, packed, size, locked) in sorted(groups.items(), key=lambda item: -item[1][1]):
        print(f"{many:>9,}  {size_text(packed):>9}  {size_text(size):>9}  {locked or '':>7}  {name}")


def summed(entries, key):
    groups = collections.defaultdict(lambda: [0, 0, 0, 0])
    for one in entries:
        group = groups[key(one.name)]
        group[0] += 1
        group[1] += one.packed
        group[2] += one.size
        group[3] += one.locked
    return groups


def as_text(data) -> str:
    if data[:7] != b"CryXmlB":
        return data.decode("utf-8", "replace")
    lines = []

    def show(node, depth):
        tag, attributes, children = node
        pairs = "".join(f' {key}="{value}"' for key, value in attributes.items())
        lines.append("  " * depth + f"<{tag}{pairs}{'' if children else ' /'}>")
        for child in children:
            show(child, depth + 1)
    show(read_xml(data), 0)
    return "\n".join(lines)


def main(install, what, *more):
    pak = Pak(install)
    if what == "list":
        with open(more[0], "w", encoding="utf-8", newline="\n") as out:
            for one in pak.entries:
                out.write(f"{one.name}\t{one.method}\t{one.packed}\t{one.size}\t{int(one.locked)}\n")
        print(f"{len(pak.entries):,} files")
    elif what == "folders":
        depth, pattern = int(more[0]) if more else 2, more[1] if len(more) > 1 else ""
        table(summed(pak.matching(pattern), lambda name: "/".join(name.split("/")[:-1][:depth]) or "(top)"))
    elif what == "types":
        table(summed(pak.matching(more[0] if more else ""), kind_of))
    elif what == "find":
        for one in pak.matching(more[0]):
            print(f"{size_text(one.size):>9}  {'locked ' if one.locked else ''}{one.name}")
    elif what == "text":
        for one in pak.matching(more[0]):
            print(f"===== {one.name}")
            print(as_text(pak.bytes_of(one)))
    elif what == "get":
        for one in pak.matching(more[0]):
            file = Path(more[1]) / one.name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(pak.bytes_of(one))
            print(file)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
