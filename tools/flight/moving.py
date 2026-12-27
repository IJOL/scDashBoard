"""Which fields of the ship and the player change in a stretch of a recording. usage: moving.py <capture> <from> <to>"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.services.capture import load_capture

records = load_capture(sys.argv[1])
low, high, start = float(sys.argv[2]), float(sys.argv[3]), records[0][0]
seen = {}


def walk(value, path):
    if isinstance(value, dict):
        for key, inner in value.items():
            walk(inner, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for i, inner in enumerate(value[:4]):
            walk(inner, f"{path}[{i}]")
    else:
        entry = seen.setdefault(path, [value, value, 0, None])
        if entry[3] is not None and value != entry[3]:
            entry[2] += 1
        entry[3] = value
        if isinstance(value, (int, float)) and not isinstance(value, bool) and isinstance(entry[0], (int, float)):
            entry[0], entry[1] = min(entry[0], value), max(entry[1], value)


count = 0
for t, frame in records:
    if low <= t - start <= high:
        count += 1
        walk(frame, "")
print(count, "frames; what changes:")
for path, (a, b, changes, last) in sorted(seen.items(), key=lambda item: -item[1][2]):
    if changes and "sequence" not in path and "balance" not in path:
        print(f"  {path}: {changes} changes, {a} .. {b}")
