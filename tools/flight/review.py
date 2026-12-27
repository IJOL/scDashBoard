"""What happened in a recording, as the app understands it, and what the game sent. It only reads.

usage: review.py <capture.jsonl> <out dir>
Writes timeline.txt (every change), lights.txt (the warning lights and what was going on), fight.txt (each time it was
hit), numbers.txt (speed, boost, countermeasures), paths.json (every field the game sent and its range).
"""
import collections
import ctypes
import json
import re
import sys
from pathlib import Path

ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)  # idle: the user is playing
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from helpers.overlay.panel import alarms, status_line  # noqa: E402
from helpers.overlay.state import ANNUNCIATORS, Tracker  # noqa: E402
from helpers.realtime.payload import combat_payload, participant_status  # noqa: E402
from helpers.services.capture import load_capture  # noqa: E402

capture, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
records = load_capture(capture)
start = records[0][0]


def clock(seconds):
    return f"{int(seconds // 60):3d}:{seconds % 60:05.2f}"


def short(value):
    return re.sub(r"^[A-Z_]*(STATE|MODE|ROLE)_", "", str(value)) if isinstance(value, str) else value


paths = {}


def walk(value, path):
    if isinstance(value, dict):
        for key, inner in value.items():
            walk(inner, f"{path}.{key}" if path else key)
        return
    if isinstance(value, list):
        for inner in value:
            walk(inner, path + "[]")
        return
    entry = paths.setdefault(path, {"count": 0, "types": set(), "low": None, "high": None, "texts": collections.Counter()})
    entry["count"] += 1
    entry["types"].add(type(value).__name__)
    if isinstance(value, bool):
        entry["texts"][str(value)] += 1
    elif isinstance(value, (int, float)):
        entry["low"] = value if entry["low"] is None else min(entry["low"], value)
        entry["high"] = value if entry["high"] is None else max(entry["high"], value)
    elif len(entry["texts"]) < 40 or value in entry["texts"]:
        entry["texts"][value] += 1


timeline, lights, fights, numbers = [], [], [], []
tracker, before, light_since = Tracker(), {}, {}
last_t, gaps, per_mode = None, [], collections.defaultdict(lambda: [0, 1e9, -1e9])
hit_run, last_cm, boost_run, locks = None, None, None, []
for index, (t, frame) in enumerate(records):
    at = t - start
    if last_t is not None and at - last_t > 0.5:
        gaps.append((last_t, at - last_t))
    last_t = at
    walk(frame, "")
    S = tracker.update(frame, at)
    raw = ((frame.get("vehicle") or {}).get("state") or {})
    ann = raw.get("annunciators") or {}
    text, _color = status_line(S)
    now = {
        "phase": S.phase, "mode of the game": S.game_mode, "shard": bool(S.shard), "place": S.location, "armistice": S.armistice, "crime": S.crime_stat,
        "ship": S.name if S.ship else "", "crew": S.crew, "seated": S.seated, "on foot": S.loco, "dead": S.dead, "master mode": S.mode,
        "quantum": short((S.qt or {}).get("state")), "in quantum": S.in_quantum, "landed": S.landed, "disabled": S.disabled,
        "status for the group": participant_status(S), "status line": re.sub(r"[\d.:]+", "#", text), "powered": "".join(k[0] if v else "-" for k, v in S.power.items()),
    }
    for key, value in now.items():
        if before.get(key, object()) != value:
            timeline.append(f"{clock(at)}  {key}: {before.get(key, '(nothing)')} -> {value}")
    before = now
    for name in ANNUNCIATORS:
        level = short(ann.get(name)) if S.ship else "(no ship)"
        old = light_since.get(name)
        if old is None or old[0] != level:
            if old is not None:
                lights.append((old[1], f"{clock(old[1])}  for {at - old[1]:7.2f} s  {name:5} {old[0]}"))
            light_since[name] = (level, at)
    combat = combat_payload(S)
    if S.ship:
        mode = "QT" if S.in_quantum else (S.mode or "-")
        entry = per_mode[mode]
        entry[0] += 1
        entry[1], entry[2] = min(entry[1], S.speed), max(entry[2], S.speed)
        cm = (S.decoy, S.noise)
        if cm != last_cm:
            numbers.append(f"{clock(at)}  countermeasures {last_cm} -> {cm}")
            last_cm = cm
        if S.boost_on != (boost_run is not None):
            if S.boost_on:
                boost_run = (at, S.boost, S.speed)
            else:
                numbers.append(f"{clock(boost_run[0])}  boost for {at - boost_run[0]:5.2f} s: reserve {boost_run[1]:.2f} -> {S.boost:.2f}, speed {boost_run[2]:.0f} -> {S.speed:.0f}")
                boost_run = None
        if S.under_fire:
            if hit_run is None:
                hit_run = {"from": at, "faces": list(S.faces), "hull": S.hull, "sides": collections.Counter(), "sent": collections.Counter()}
            hit_run["until"], hit_run["end"], hit_run["hull_end"] = at, list(S.faces), S.hull
            hit_run["sides"][S.hit_face] += 1
            hit_run["sent"][combat["hit"] if combat else None] += 1
        elif hit_run is not None:
            fights.append(hit_run)
            hit_run = None
if hit_run is not None:
    fights.append(hit_run)
for name, (level, since) in light_since.items():
    lights.append((since, f"{clock(since)}  for {last_t - since:7.2f} s  {name:5} {level}"))
lights.sort()

rate = len(records) / max(1e-9, last_t)
head = f"{capture.name}: {len(records)} frames in {clock(last_t).strip()} ({rate:.1f} a second); pauses over half a second: {[(clock(a).strip(), round(b, 2)) for a, b in gaps[:12]]}"
(out / "timeline.txt").write_text(head + "\n" + "\n".join(timeline) + "\n", encoding="utf-8")
(out / "lights.txt").write_text("\n".join(line for _at, line in lights) + "\n", encoding="utf-8")
fmt = lambda faces: "/".join(f"{f * 100:.0f}" for f in faces)  # noqa: E731
(out / "fight.txt").write_text("\n".join(
    f"{clock(f['from'])}  for {f['until'] - f['from']:6.2f} s  shield F/R/L/R {fmt(f['faces'])} -> {fmt(f['end'])}  hull {f['hull'] * 100:.0f} -> {f['hull_end'] * 100:.0f}  "
    f"side said {dict(f['sides'])}  side sent {dict(f['sent'])}" for f in fights) + "\n", encoding="utf-8")
numbers.insert(0, "speed by mode: " + "; ".join(f"{mode}: {low:.0f}-{high:.0f} m/s in {count} frames" for mode, (count, low, high) in per_mode.items()))
(out / "numbers.txt").write_text("\n".join(numbers) + "\n", encoding="utf-8")
(out / "paths.json").write_text(json.dumps({path: {"count": e["count"], "types": sorted(e["types"]), "low": e["low"], "high": e["high"],
                                                   "texts": dict(e["texts"].most_common(40))} for path, e in sorted(paths.items())}, indent=1, ensure_ascii=False), encoding="utf-8")
print(head)
print(f"{len(timeline)} changes, {len(lights)} light changes, {len(fights)} times under fire, {len(paths)} different fields")
