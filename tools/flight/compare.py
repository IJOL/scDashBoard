"""What one recording has that another has not: fields and values. usage: compare.py <paths.json new> <paths.json old>"""
import json
import sys

new, old = (json.load(open(path, encoding="utf-8")) for path in sys.argv[1:3])
print("FIELDS ONLY IN THE NEW ONE")
for path, e in new.items():
    if path not in old:
        print(f"  {path}: {e['count']} times, {e['types']}, {e['low']}..{e['high']}, {dict(list(e['texts'].items())[:6])}")
print("FIELDS ONLY IN THE OLD ONE")
for path, e in old.items():
    if path not in new:
        print(f"  {path}: {e['count']} times, {dict(list(e['texts'].items())[:4])}")
print("VALUES (words) ONLY IN THE NEW ONE")
for path, e in new.items():
    fresh = {text: n for text, n in e["texts"].items() if path in old and text not in old[path]["texts"]}
    if fresh and len(old[path]["texts"]) < 40 and not path.endswith(("sequence", "timestamp")):
        print(f"  {path}: {dict(list(fresh.items())[:12])}")
