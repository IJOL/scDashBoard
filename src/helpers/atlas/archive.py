"""Single files out of the game's Data.p4k, and out of the containers that are in it.

Data.p4k is a ZIP64 of a million and a half files. Its index is searched as bytes for the
wanted names: an object for each entry would take several times longer and a gigabyte more.
The files are packed with Zstandard, which Python's zipfile does not know.

Everything here is read only, and the file is opened so that the game's launcher can still
write in it, rename it or delete it. Whatever is not as it was in the version this was written for gives a
FormatError: a patch may change any of it.
"""

import ctypes
import functools
import msvcrt
import os
import re
import struct
import zipfile
import zlib
from ctypes import wintypes
from io import BytesIO
from xml.etree import ElementTree

import zstandard

STORED, DEFLATED, ZSTD = 0, 8, 100
END_ROOM = 70000  # the end of a ZIP, with the longest comment it may have

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel32.CreateFileW.restype = wintypes.HANDLE
GENERIC_READ, SHARE_ALL, OPEN_EXISTING = 0x80000000, 0x1 | 0x2 | 0x4, 3


class FormatError(ValueError):
    """The game's file is not what it was: damaged, half written, or of a newer version."""


def formats(call):
    """What breaks while reading somebody's bytes comes out as a FormatError."""
    @functools.wraps(call)
    def checked(*args, **more):
        try:
            return call(*args, **more)
        except FormatError:
            raise
        except (ValueError, IndexError, KeyError, OverflowError, MemoryError, RecursionError, struct.error, zlib.error, zstandard.ZstdError,
                zipfile.BadZipFile, NotImplementedError, ElementTree.ParseError) as exc:
            raise FormatError(f"{call.__qualname__}: {type(exc).__name__}") from exc
    return checked


def open_shared(path):
    """The file, open to read, without keeping anybody from writing, renaming or deleting it."""
    handle = _kernel32.CreateFileW(str(path), GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if handle is None or handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb")


def unpacked(method, data, size, most=None) -> bytes:
    """The file that `data` holds; only its first `most` bytes when that is enough."""
    if method == STORED:
        out = data
    elif method == DEFLATED:
        out = zlib.decompressobj(-15).decompress(data, most or 0)
    elif method == ZSTD:
        with zstandard.ZstdDecompressor().stream_reader(data) as reader:
            out = reader.read(size if most is None else min(size, most))
    else:
        raise FormatError(f"packed in an unknown way ({method})")
    if most is not None:
        return out[:most]
    if len(out) != size:
        raise FormatError("a file of another length")
    return out


@formats
def read_entry(file, entry) -> bytes:
    """One file of the archive, with what its index says of it: (method, packed, size, offset)."""
    method, packed, size, offset = entry
    file.seek(offset)
    head = file.read(30)
    if len(head) != 30 or head[:2] != b"PK":
        raise FormatError("no file where the index says")
    name_length, extra_length = struct.unpack_from("<HH", head, 26)
    file.seek(offset + 30 + name_length + extra_length)
    data = file.read(packed)
    if len(data) != packed:
        raise FormatError("a file cut short")
    return unpacked(method, data, size)


class Archive:
    """The files of Data.p4k whose whole name matches `wanted`, a pattern of bytes. `files` has
    them by name, in lower case and with forward slashes: (method, packed, size, offset)."""

    def __init__(self, path, wanted: re.Pattern):
        self._file = open_shared(path)
        try:
            self.files = self._found(self._index(), wanted)
        except BaseException:
            self._file.close()
            raise

    @formats
    def _index(self) -> bytes:
        self._file.seek(0, 2)
        end = self._file.tell()
        self._file.seek(max(0, end - END_ROOM))
        tail = self._file.read()
        locator = tail.rfind(b"PK\x06\x07")
        if locator < 0:
            raise FormatError("no end of a ZIP64")
        self._file.seek(struct.unpack_from("<Q", tail, locator + 8)[0])
        record = self._file.read(56)
        size, start = struct.unpack_from("<QQ", record, 40)
        if record[:4] != b"PK\x06\x06" or start + size > end:
            raise FormatError("no index where its end says")
        self._file.seek(start)
        return self._file.read(size)

    @staticmethod
    @formats
    def _found(index, wanted) -> dict:
        files = {}
        for found in wanted.finditer(index):
            at = found.start() - 46
            if at < 0 or index[at:at + 4] != b"PK\x01\x02":
                continue  # the same words somewhere else
            method, = struct.unpack_from("<H", index, at + 10)
            packed, size, name_length, extra_length = struct.unpack_from("<IIHH", index, at + 20)
            offset, = struct.unpack_from("<I", index, at + 42)
            name = index[at + 46:at + 46 + name_length]
            if wanted.fullmatch(name) is None:
                continue
            extra, field = index[at + 46 + name_length:at + 46 + name_length + extra_length], 4
            if extra[:2] == b"\x01\x00":  # ZIP64: only what did not fit above, in this order
                if size == 0xFFFFFFFF:
                    size, field = struct.unpack_from("<Q", extra, field)[0], field + 8
                if packed == 0xFFFFFFFF:
                    packed, field = struct.unpack_from("<Q", extra, field)[0], field + 8
                if offset == 0xFFFFFFFF:
                    offset = struct.unpack_from("<Q", extra, field)[0]
            files[name.decode("latin-1").lower().replace("\\", "/")] = method, packed, size, offset
        return files

    def read(self, name) -> bytes:
        entry = self.files.get(name)
        if entry is None:
            raise FormatError(f"no {name.rsplit('/', 1)[-1]} in Data.p4k")
        return read_entry(self._file, entry)

    def close(self):
        self._file.close()


class Container:
    """A .socpak: a ZIP inside the archive. zipfile reads its index and refuses its files, for
    the headers beside them write the names with the other slash."""

    @formats
    def __init__(self, data):
        self._data = data
        self.files = {info.filename.lower().replace("\\", "/"): info for info in zipfile.ZipFile(BytesIO(data)).infolist()}

    @formats
    def read(self, name, most=None) -> bytes:
        info = self.files[name]
        name_length, extra_length = struct.unpack_from("<HH", self._data, info.header_offset + 26)
        start = info.header_offset + 30 + name_length + extra_length
        return unpacked(info.compress_type, self._data[start:start + info.compress_size], info.file_size, most)


@formats
def read_xml(data):
    """(tag, attributes, children) of the engine's binary XML, or of a plain one: a few are."""
    if data[:7] != b"CryXmlB":
        def plain(element):
            return element.tag, dict(element.attrib), [plain(child) for child in element]
        return plain(ElementTree.fromstring(data))
    _, nodes, count, attributes, _, children, _, words, _ = struct.unpack_from("<9I", data, 8)

    def word(offset):
        start = words + offset
        return data[start:data.index(b"\0", start)].decode("utf-8", "replace")

    made = []
    for number in range(count):
        tag, _, n_attributes, n_children, _, first_attribute, first_child, _ = struct.unpack_from("<IIHHIIII", data, nodes + 28 * number)
        pairs = (struct.unpack_from("<II", data, attributes + 8 * (first_attribute + one)) for one in range(n_attributes))
        made.append(((word(tag), {word(key): word(value) for key, value in pairs}, []), n_children, first_child))
    for node, n_children, first_child in made:
        node[2].extend(made[struct.unpack_from("<I", data, children + 4 * (first_child + one))[0]][0] for one in range(n_children))
    return made[0][0]
