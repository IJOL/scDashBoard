"""Whatever a peer may send as the place where they are, their contract's and a meeting: through the group's own reader, and
drawn with the map open. Nothing may raise, nor leave the panel, nor take long.

usage: fuzz_peers.py [<tree>] [<rounds>]          (this tree, 1500 rounds: some 10 s)
"""
import collections
import copy
import math
import random
import sys
import time
import traceback
from pathlib import Path

TREE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
ROUNDS = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
sys.path[:0] = [str(TREE / part) for part in ("packages/wxhud/src", "tests", "src")]
sys.dont_write_bytecode = True

import overlay_fakes  # noqa: E402
from drawn import Drawn  # noqa: E402
from helpers.atlas.spots import Finder  # noqa: E402
from helpers.overlay.map_hand import MapHand  # noqa: E402
from helpers.overlay.panel import CW, MAP_H, W, compact_panel, map_top, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

SLOWEST_S = 0.25
FRAME = copy.deepcopy(overlay_fakes.FRAME)
FRAME["actor"]["state"].update(location={"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}]})
NUMBERS = [0, -0.0, 1, -1, 1000.0, 1e-320, 1e-200, 5e-324, 99999.99, 100000, 100000.01, 1e308, -1e308, math.nan, math.inf, -math.inf, 10 ** 30, 10 ** 400, True, None, "5", [], {}]
TEXTS = ["Nyx1", "Stanton1", "Pyro5e", "Nyx99", "", " ", "x" * 64, "x" * 65, "a b", "\u202eabc", "\0", "W" * 500, "e\u0301\u0301\u0301\u0301\u0301", "\n\n", 7, None, True, ["Nyx1"], {"a": 1}]
rng = random.Random(11)


def km():
    return rng.choice([[rng.choice(NUMBERS) for _ in range(rng.choice((3, 3, 3, 3, 2, 4, 0)))], [rng.uniform(-1000, 1000) for _ in range(3)], rng.choice(NUMBERS), "abc", None])


def spot():
    if rng.random() < 0.1:
        return rng.choice([*NUMBERS, *TEXTS])
    out = {"body": rng.choice(TEXTS[:3] if rng.random() < 0.7 else TEXTS), "name": rng.choice(TEXTS), "km": km()}
    if rng.random() < 0.1:
        out.pop(rng.choice(list(out)))
    return out


def meet():
    out = spot()
    return {**out, "at": rng.choice([time.time(), time.time() + 599, time.time() + 601, 0, *NUMBERS])} if isinstance(out, dict) else out


def drawn_out(S, width, draw):
    """What is drawn of the map out of the panel."""
    drawn, top = Drawn(draw, S), map_top(S, width == CW)
    out = ["a mark" for x, y, r, *_ in drawn.circles if top < y < top + MAP_H[width] and not (x - r >= 0 and x + r <= width)]
    return out + [f"the words {words[:20]!r}" for left, right, base, words, _color, _size in drawn.texts if base > top + 1 and (left < 0 or right > width - 4)]


def main():
    wrong, slowest, seen = collections.Counter(), 0.0, 0
    finder = Finder(the_atlas())
    hand, tracker = MapHand(), Tracker(places=lambda: finder)
    for number in range(ROUNDS):
        doing = "read"
        try:
            rows = [participant_from_envelope(rng.choice(TEXTS), {"type": "player_state", "status": rng.choice(TEXTS), "location": rng.choice(TEXTS), "spot": spot(), "goal": spot(), "meet": meet()})
                    for _ in range(rng.randint(1, 8))]
            seen += len(rows)
            doing = "tracked"
            tracker.set_participants(rows)
            S = tracker.update(overlay_fakes.fresh(FRAME), 10.0 + number / 10)
            S.wall, S.view, S.orders = None, rng.choice(("pve", "pvp")), None
            S.map = hand.look(S, "Nyx1")
            S.map = S.map._replace(buttons=hand.buttons(S, S.map, None))
            doing = "drawn"
            for draw, width in ((panel, W), (compact_panel, CW)):
                began = time.perf_counter()
                wrong.update(f"out of the panel: {what}" for what in drawn_out(S, width, draw))
                slowest = max(slowest, time.perf_counter() - began)
        except Exception as exc:
            wrong[f"as it was {doing}: {type(exc).__name__} {exc} in {traceback.extract_tb(exc.__traceback__)[-1].name}"] += 1
    print(f"{seen} rows of pilots, the slowest drawing {1000 * slowest:.0f} ms")
    for what, many in wrong.most_common(12):
        print(f"!! {many} times {what}")
    good = not wrong and slowest < SLOWEST_S
    print("all good" if good else "NOT GOOD")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
