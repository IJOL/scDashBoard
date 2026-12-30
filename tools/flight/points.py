"""Writes down each `/showlocation` of a flight with its moment, for a capture has only the telemetry.
usage: points.py <folder>; it goes on until it is stopped. Only what is copied with the game in front is
opened, and only a `/showlocation` is read (helpers.services.point_watcher)."""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.atlas.turn import read_point
from helpers.core.game_finder import GAME_EXE
from helpers.core.game_process import in_front
from helpers.services.point_watcher import EVERY_S, WindowsClipboard


def readings(clipboard, playing, clock=time.time, sleep=time.sleep):
    """Each reading as it comes: (unix seconds, point)."""
    number = clipboard.number()
    while True:
        sleep(EVERY_S)
        now = clipboard.number()
        if now == number:
            continue
        at, number = clock(), now
        point = read_point(clipboard.text()) if playing() else None
        if point is not None:
            yield at, point


if __name__ == "__main__":
    out = Path(sys.argv[1]) / f"{datetime.now():%Y%m%d-%H%M%S}.points.jsonl"
    print("writing the readings to", out, flush=True)
    for many, (at, point) in enumerate(readings(WindowsClipboard(), lambda: in_front(GAME_EXE)), 1):
        with out.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"t": at, "point": point}) + "\n")
        print(f"{datetime.fromtimestamp(at):%H:%M:%S} reading {many}", flush=True)
