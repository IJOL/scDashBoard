"""List every distinct printable string in the game's executable that mentions telemetry or gRPC settings.

It only reads the file. To see what a new version of the game changes, keep the list of the one
before: the game's update replaces the executable. Then compare both lists.

usage: exe_strings.py <StarCitizen.exe> > out.txt
"""
import mmap
import re
import sys

WORDS = re.compile(rb"(?i)telemetry|grpc|services server|gt_trigger|star engine services|services configured")
pr = re.compile(rb"[\x20-\x7e]{6,}")
seen = {}
with open(sys.argv[1], "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as m:
    for s in pr.finditer(m):
        t = s.group()
        if WORDS.search(t) and not t.startswith((b"/sc.", b"sc.game.telemetry.v1.")) and b"grpcpp" not in t and len(t) < 400:
            seen.setdefault(t.decode("ascii"), s.start())
for t in sorted(seen):
    print(t)
print(f"## {len(seen)} strings", file=sys.stderr)
