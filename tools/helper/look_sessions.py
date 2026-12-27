"""What the helper's sessions of today say of an item: titles, states, open questions. Read only. usage: look_sessions.py <word>"""
import json
import sys
from pathlib import Path

folder, word = Path.home() / ".dsh" / "storages" / "session_projcache" / "sessions", sys.argv[1]


def walk(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from walk(value, f"{path}.{key}")
    elif isinstance(node, list):
        for number, value in enumerate(node):
            yield from walk(value, f"{path}[{number}]")
    else:
        yield path, node


for file in sorted(folder.glob("*.json"), key=lambda f: f.stat().st_mtime)[-8:]:
    data = json.loads(file.read_text(encoding="utf-8"))
    print("=====", file.stem[:28], file.stat().st_size, "keys:", list(data)[:14])
    for path, value in walk(data):
        text = str(value)
        low = path.lower()
        if word in text or any(k in low for k in ("title", "status", "state", "question", "pending", "approval", "error", "parent")) and text not in ("None", ""):
            print("  ", path[-90:], "=", text[:300].replace("\n", " "))
