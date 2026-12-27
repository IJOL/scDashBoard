"""A whole recording through the overlay with its map open, on a made-up window: that nothing raises, where the map goes, and
what each redraw costs with the map and without it. It says no names of players, but the game's places: not for git.

usage: play_overlay.py <capture> <install folder> <atlas> [<tree>]      (the atlas that the app has made, atlas/LIVE.json)
"""
import copy
import sys
import tempfile
import time
from pathlib import Path

CAPTURE, INSTALL, ATLAS = sys.argv[1:4]
TREE = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(__file__).resolve().parents[2]
sys.path[:0] = [str(TREE / part) for part in ("packages/wxhud/src", "tests", "src")]
sys.dont_write_bytecode = True

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-play-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

import overlay_fakes  # noqa: E402
from helpers.atlas.atlas import Atlas  # noqa: E402
from helpers.atlas.picture import read_picture  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay import overlay as module  # noqa: E402
from helpers.services.capture import load_capture  # noqa: E402

atlas = Atlas.load(ATLAS)
finder = Finder(atlas)


def overlay(**more):
    return overlay_fakes.overlay(places=lambda: finder, maps=lambda body, width=None: read_picture(INSTALL, atlas, body, width), pilots=0, **more)[0]


def play():
    """The recording at its own time, as fast as this PC can: a tick for every four frames."""
    clock, real = [100.0], module.time.perf_counter
    module.time.perf_counter = lambda: clock[0]
    try:
        made, records = overlay(overlay_map=True), load_capture(Path(CAPTURE))
        began, first, slowest, last = time.monotonic(), records[0][0], 0.0, None
        for number, (at, frame) in enumerate(records):
            clock[0] = 100.0 + at - first
            made._on_frame(frame)
            if number % 4:
                continue
            busy = time.process_time()
            made._on_tick()
            slowest = max(slowest, time.process_time() - busy)
            S = made._state
            shown = getattr(S, "map", None)
            now = shown and (shown.title, shown.note[:40], [mark.name for mark, _km in shown.rows if mark.kind != "pilot"], S.jump and f"{S.jump.origin or '?'} -> {S.jump.to or '?'}")
            if now != last:
                print(f"{at - first:7.0f} s  {now}")
                last = now
        print(f"{len(records)} frames in {time.monotonic() - began:.0f} s, the dearest tick {1000 * slowest:.0f} ms, {len(made._window.presented)} redraws")
    finally:
        module.time.perf_counter = real


def cost(windows, opened, redraws=60):
    """(milliseconds of a redraw, of a tick in which nothing changes) with eight pilots on the planet that has most places."""
    most = max(atlas.bodies, key=lambda body: sum(place.body == body for place in atlas.places))
    places = [Spot(place.body, place.name, place.km) for place in atlas.places if place.body == most]
    frame = copy.deepcopy(overlay_fakes.FRAME)
    frame["actor"]["state"].update(location={"hierarchy": [{"id": most, "display_name": atlas.bodies[most].name}]})
    made = overlay(windows=windows, monitors=((0, 0, 7680, 4320),), overlay_map=opened)
    made.set_participants([dict(overlay_fakes.pilot(n), spot=spot, goal=spot) for n, spot in enumerate(places[::max(1, len(places) // 8)][:8])])
    end = time.monotonic() + 5
    while time.monotonic() < end:
        made._on_frame(overlay_fakes.fresh(frame))
        made._on_tick()
        if not opened or (made._state.map.picture is not None and not made._maps._busy):
            break
        time.sleep(0.01)
    drawn = still = 0.0
    for n in range(redraws):
        frame["vehicle"]["state"].setdefault("flight", {})["instruments"] = {"speed": 100.0 + 7 * n}
        made._on_frame(overlay_fakes.fresh(frame))
        made._changes.held_at = -1e9
        for quiet in (False, True):
            began = time.perf_counter()
            made._on_tick()
            took = time.perf_counter() - began
            drawn, still = (drawn, still + took) if quiet else (drawn + took, still)
    return 1000 * drawn / redraws, 1000 * still / redraws


play()
for windows in (1.0, 1.5, 2.5):
    closed, opened = cost(windows, False), cost(windows, True)
    print(f"at {windows}x a redraw takes {closed[0]:.1f} ms, and {opened[0]:.1f} with the map open; a tick with nothing new, {opened[1]:.2f}")
