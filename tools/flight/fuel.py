"""When the quantum fuel goes down, and what the drive says then. usage: fuel.py <capture>..."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.services.capture import load_capture

for name in sys.argv[1:]:
    records = load_capture(name)
    start, last, runs = records[0][0], None, []
    seen = set()
    for t, frame in records:
        at = t - start
        v = (frame.get("vehicle") or {}).get("state") or {}
        if not v:
            last = None
            continue
        i = (v.get("flight") or {}).get("instruments") or {}
        fuel, state = i.get("quantum_fuel"), str((v.get("quantum_travel") or {}).get("state")).replace("QUANTUM_TRAVEL_STATE_", "")
        seen.add(fuel is not None)
        if fuel is not None and last is not None and fuel < last:
            if runs and at - runs[-1][1] < 2.0 and runs[-1][4] == state:
                runs[-1][1], runs[-1][3] = at, fuel
                runs[-1][5] += 1
            else:
                runs.append([at, at, last, fuel, state, 1])
        last = fuel
    print(Path(name).name, "fuel is sent:", seen)
    for a, b, high, low, state, n in runs:
        print(f"  {int(a // 60)}:{a % 60:05.2f} for {b - a:6.1f} s: {high:.4f} -> {low:.4f} in {n} steps, the drive {state}")
