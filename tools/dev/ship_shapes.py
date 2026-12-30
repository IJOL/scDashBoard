r"""Puts in src/web/ships.png the silhouettes of the ships that the game has no drawing of.

usage: ship_shapes.py <class> [<class>...]        for example  RSI_Zeus_CL MRAI_Guardian

Each one comes from the view from above that FleetYards (https://fleetyards.net) has of that ship,
and only its shape is kept, in a square of the picture, with the nose up. Those that are there already
stay. Run it for the new ships after a patch, and look at the picture.
"""

import io
import json
import struct
import sys
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.atlas.drawings import CELL, COLUMNS, NAMES, OUR_NAMES, OURS, _cut, _file, our_square  # noqa: E402

LIST = "https://api.fleetyards.net/v1/models?perPage=240&page={}"


def ask(address) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as answer:
        return answer.read()


def shape(picture) -> bytes:
    """The square of the ship, out of a picture with its nose at the left and nothing round it."""
    import wx
    image = wx.Image(io.BytesIO(picture))
    if not image.IsOk() or not image.HasAlpha():
        raise ValueError("no picture with a clear background")
    by = (CELL - 8) / max(image.Width, image.Height)
    image = image.Scale(round(image.Width * by), round(image.Height * by), wx.IMAGE_QUALITY_HIGH)
    solid = bytes(min(255, 2 * value) for value in range(256))  # the glass of the cockpits lets the light through
    width, height, alpha = _cut(image.Width, image.Height, bytes(image.GetAlpha()).translate(solid)[::-1], turn=True)
    left, top = (CELL - width) // 2, (CELL - height) // 2
    lines = [bytes(left) + alpha[at:at + width] + bytes(CELL - left - width) for at in range(0, width * height, width)]
    return bytes(CELL * top) + b"".join(lines) + bytes(CELL * (CELL - top - height))


def sheet(squares) -> bytes:
    """The picture of {ship: its square}, with their names in it."""
    names, lines = sorted(squares), bytearray()
    for row in range(0, len(names), COLUMNS):
        cells = [squares[name] for name in names[row:row + COLUMNS]]
        cells += [bytes(CELL * CELL)] * (COLUMNS - len(cells))
        for at in range(0, CELL * CELL, CELL):
            lines += b"\0" + b"".join(cell[at:at + CELL] for cell in cells)
    png, text = _file(CELL * COLUMNS, len(lines) // (CELL * COLUMNS + 1), 0, lines, 9), NAMES + " ".join(names).encode("ascii")
    first = 8 + 12 + 13  # the names go after the first part, the size
    return png[:first] + struct.pack(">I", len(text)) + b"tEXt" + text + struct.pack(">I", zlib.crc32(b"tEXt" + text)) + png[first:]

def main():
    import wx
    app = wx.App(False)  # noqa: F841  (its readers of pictures)
    wx.Log.SetActiveTarget(wx.LogStderr())
    found, page = {}, 1
    while items := json.loads(ask(LIST.format(page)))["items"]:
        found.update({(item.get("scIdentifier") or "").lower(): item["media"].get("topView") for item in items})
        page += 1
    old = OURS.read_bytes() if OUR_NAMES else b""
    squares = {name: our_square(old, number) for name, number in OUR_NAMES.items()}
    for name in map(str.lower, sys.argv[1:]):
        view = found.get(name)
        if view is None:
            print(f"{name}: FleetYards has no view of it from above")
            continue
        squares[name] = shape(ask(view.get("mediumUrl") or view["url"]))
    OURS.write_bytes(sheet(squares))
    print(f"{len(squares)} ships, {OURS.stat().st_size} bytes")


if __name__ == "__main__":
    main()
