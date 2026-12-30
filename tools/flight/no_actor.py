"""In game with no actor: how long, and what came before. usage: no_actor.py <capture>..."""
import json
import sys
from pathlib import Path

for name in sys.argv[1:]:
    runs, state, seen, start, count = [], None, False, None, 0
    first_t = None
    for line in Path(name).open(encoding="utf-8"):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if "frame" not in entry:
            continue  # what the Game.log said, or a /showlocation
        t, frame = float(entry["t"]), entry["frame"]
        first_t = t if first_t is None else first_t
        now = (frame.get("game") or {}).get("state")
        if now != state:
            print(f"{Path(name).name}: {t - first_t:8.1f} s  {state} -> {now}")
            state, seen = now, False
        bare = now == "GAME_STATE_IN_GAME" and not frame.get("actor")
        if bare and start is None:
            start, count = t, 0
        if bare:
            count += 1
        elif start is not None:
            print(f"{Path(name).name}: {start - first_t:8.1f} s  {count} frames in game with no actor, {t - start:.2f} s, "
                  f"{'an actor had been seen' if seen else 'NOBODY SEEN YET'}; then health {((frame.get('actor') or {}).get('vitals') or {}).get('health')}")
            start = None
        seen = seen or (now == "GAME_STATE_IN_GAME" and bool(frame.get("actor")))
