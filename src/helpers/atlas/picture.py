"""One planet's flat map, read out of the game's Data.p4k when it is needed.

They are not copied to the disk: each takes some 50 ms to read, also while the game runs.
They are DXT1 pictures, and Windows opens them by itself (WIC, called here through its COM
tables). The game's begin at longitude 90; they come out of here turned, with longitude 0 at
their left edge and north above, so a place is at

    x = longitude / 360 * width        with longitude = atan2(y, x) of its km
    y = (0.5 - latitude / 180) * height     and latitude = asin(z / their length)
"""

import ctypes
import logging
import struct
from ctypes import POINTER, byref, c_int, c_uint, c_void_p, wintypes
from pathlib import Path

from .archive import FormatError, open_shared, read_entry
from .build import ARCHIVE, stamp

log = logging.getLogger(__name__)

DDS_HEADER = 128
LEVELS_AT = 28   # how many sizes the file has: only the largest is given to Windows
LARGEST = 8192   # pixels of a side; the game's are 4096 by 2048
BGR = 3          # bytes of a pixel
AVERAGED = 3     # how Windows makes a picture smaller: each pixel is the mean of what it was

_ole32 = ctypes.WinDLL("ole32")


class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        digits = text.replace("-", "")
        self.a, self.b, self.c = int(digits[:8], 16), int(digits[8:12], 16), int(digits[12:16], 16)
        self.d = (ctypes.c_ubyte * 8)(*bytes.fromhex(digits[16:]))


FACTORY = _Guid("cacaf262-9370-4615-a13b-9f5539da4c0a")
IFACTORY = _Guid("ec5ec8a9-c395-4314-9c77-54d7a935ff70")
PIXELS_BGR = _Guid("6fddc324-4e03-4bfe-b185-3d77768dc90c")
PIXELS_BGRA = _Guid("6fddc324-4e03-4bfe-b185-3d77768dc90f")
IN_PROCESS, CHANGED_MODE = 1, 0x80010106


class _Com:
    """The COM objects of one decoding, let go in the opposite order."""

    def __init__(self):
        self._made = []

    def __enter__(self):
        # 0: any thread. A thread that wx has set up otherwise says so, and will do as well.
        self._ours = _ole32.CoInitializeEx(None, 0) & 0xFFFFFFFF != CHANGED_MODE
        return self

    def __exit__(self, *_error):
        for made in reversed(self._made):
            self.call(made, 2)
        if self._ours:
            _ole32.CoUninitialize()

    @staticmethod
    def call(thing, slot, *args, types=()):
        """The method in that slot of the object's table; an error of it is a FormatError."""
        table = ctypes.cast(ctypes.cast(thing, POINTER(c_void_p))[0], POINTER(c_void_p))
        result = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *types)(table[slot])(thing, *args)
        if result < 0:
            raise FormatError(f"Windows does not open the picture ({result & 0xFFFFFFFF:#x})")

    def new(self, thing, slot, *args, types=()):
        made = c_void_p()
        self.call(thing, slot, *args, byref(made), types=(*types, c_void_p))
        self._made.append(made)
        return made

    def factory(self):
        made = c_void_p()
        result = _ole32.CoCreateInstance(byref(FACTORY), None, IN_PROCESS, byref(IFACTORY), byref(made))
        if result < 0 or not made:
            raise FormatError(f"no imaging in this Windows ({result & 0xFFFFFFFF:#x})")
        self._made.append(made)
        return made


def decode(data, width=None) -> tuple:
    """(width, height, pixels) of a picture file, three bytes each: blue, green, red. With a
    `width` it comes out as wide, when it is wider."""
    return _decode(data, width, PIXELS_BGR, BGR)


def decode_alpha(data, width=None) -> tuple:
    """(width, height, the alpha of each pixel) of a picture file."""
    wide, tall, pixels = _decode(data, width, PIXELS_BGRA, 4)
    return wide, tall, pixels[3::4]


def _decode(data, width, layout, each) -> tuple:
    kept = ctypes.create_string_buffer(data, len(data))  # the stream reads from it until the end
    with _Com() as com:
        factory = com.factory()
        stream = com.new(factory, 14)
        com.call(stream, 16, kept, len(data), types=(c_void_p, wintypes.DWORD))
        decoder = com.new(factory, 4, stream, None, 0, types=(c_void_p, c_void_p, c_int))
        frame = com.new(decoder, 13, 0, types=(c_uint,))
        plain = com.new(factory, 10)
        com.call(plain, 8, frame, byref(layout), 0, None, 0.0, 0, types=(c_void_p, c_void_p, c_int, c_void_p, ctypes.c_double, c_int))
        wide, tall = c_uint(), c_uint()
        com.call(plain, 3, byref(wide), byref(tall), types=(c_void_p, c_void_p))
        wide, tall = wide.value, tall.value
        if not (0 < wide <= LARGEST and 0 < tall <= LARGEST):
            raise FormatError("a picture of no known size")
        if width is not None and width < wide:
            small = com.new(factory, 11)
            wide, tall = width, max(1, round(tall * width / wide))
            com.call(small, 8, plain, wide, tall, AVERAGED, types=(c_void_p, c_uint, c_uint, c_int))
            plain = small
        pixels = ctypes.create_string_buffer(wide * tall * each)
        com.call(plain, 7, None, wide * each, len(pixels), pixels, types=(c_void_p, c_uint, c_uint, c_void_p))
        return wide, tall, pixels.raw


def turned(width, height, pixels) -> bytes:
    """The same picture a quarter of a turn further: what was at three quarters is at the left."""
    row, cut = width * BGR, width * 3 // 4 * BGR
    return b"".join(pixels[at + cut:at + row] + pixels[at:at + cut] for at in range(0, height * row, row))


def read_picture(install, atlas, body_id, width=None) -> tuple | None:
    """(width, height, pixels) of that body's flat map, longitude 0 at the left, `width` pixels
    wide (a multiple of four) when that is less than it has; None when there is none, or when
    the game's file is not the one the atlas was made of."""
    body = atlas.bodies.get(body_id)
    if body is None or body.picture is None or not atlas.fits(stamp(install)):
        return None
    try:
        with open_shared(Path(install) / ARCHIVE) as file:
            head, pixels = (read_entry(file, entry) for entry in body.picture)
        one = bytearray(head[:DDS_HEADER])
        struct.pack_into("<I", one, LEVELS_AT, 1)
        width, height, pixels = decode(bytes(one) + pixels, width)
    except (FormatError, OSError, struct.error) as exc:
        log.warning("the map of %s could not be read: %s", body_id, exc if isinstance(exc, FormatError) else type(exc).__name__)
        return None
    return width, height, turned(width, height, pixels)
