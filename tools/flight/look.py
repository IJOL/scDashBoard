"""Some moments of a recording, field by field. usage: look.py <capture> <from s> <to s> [every nth frame]"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.services.capture import load_capture

records = load_capture(sys.argv[1])
low, high, every = float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 1
start, shown = records[0][0], 0
for t, frame in records:
    at = t - start
    if not low <= at <= high:
        continue
    shown += 1
    if (shown - 1) % every:
        continue
    v = (frame.get("vehicle") or {}).get("state") or {}
    f = v.get("flight") or {}
    i = f.get("instruments") or {}
    a = (frame.get("actor") or {}).get("state") or {}
    place = [level.get("display_name") or level.get("name") for level in ((a.get("location") or {}).get("hierarchy") or [])]
    print(f"{at:8.2f} speed {i.get('speed')} boost {(i.get('boost') or {})} mode {(v.get('master_mode') or {})} qt {v.get('quantum_travel')} state {f.get('state')} loco {a.get('locomotion')} role {a.get('crew_role')} place {place} thr {(v.get('annunciators') or {}).get('thr')}"[:900])
