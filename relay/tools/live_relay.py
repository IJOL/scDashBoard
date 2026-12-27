"""The relay's own check (relay/tests/check_relay.py), against the one on Cloudflare.

usage: live_relay.py <tree> [case...]      without cases, all of them; nothing else may talk to the relay during `silence`
The address and the key are the two lines of relay/connection.txt (ignored by git). The key is never printed:
whatever is written passes through a filter that takes it out.

Everything but the dead PC, which needs a server of its own with its time cut short. The
topics are the check's, `check-...`, which nobody uses. It ends with how long a message
takes to go to Cloudflare and come back to ten pilots.
"""

import json
import os
import statistics
import sys
import threading
import time
import urllib.request
from pathlib import Path

TREE = Path(sys.argv[1])
BASE, KEY = (Path(__file__).resolve().parents[1] / "connection.txt").read_text(encoding="utf-8").split()
assert BASE.startswith("https://") and BASE.endswith(".workers.dev"), BASE


class Clean:
    """What is written, without the key."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        return self._stream.write(text.replace(KEY, "<key>"))

    def __getattr__(self, name):
        return getattr(self._stream, name)


sys.stdout, sys.stderr = Clean(sys.stdout), Clean(sys.stderr)
opener = urllib.request.build_opener()
opener.addheaders = [("User-Agent", "scDashBoard-check")]  # Cloudflare turns the default one of Python away (1010)
urllib.request.install_opener(opener)

file = TREE / "relay" / "tests" / "check_relay.py"
source = file.read_text(encoding="utf-8")
for old, new in (
    ('RELAY_KEY = "test-key"', "RELAY_KEY = LIVE_KEY"),
    ('urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5)', 'urllib.request.urlopen(f"{LIVE_BASE}{path}", timeout=15)'),
    ('"realtime.server_url": f"http://127.0.0.1:{port}"', '"realtime.server_url": LIVE_BASE'),
    ('f"ws://127.0.0.1:{port}/realtime/v1/websocket"', 'f"{LIVE_BASE.replace(\'https:\', \'wss:\')}/realtime/v1/websocket"'),
):
    assert source.count(old) == 1, old
    source = source.replace(old, new)
assert source.rstrip().endswith("\nmain()")
source = source.rstrip()[:-len("main()")]
space = {"__name__": "live_relay", "__file__": str(file), "LIVE_KEY": KEY, "LIVE_BASE": BASE}
exec(compile(source, str(file), "exec"), space)

print(f"== {BASE}")
for case in sys.argv[2:] or ("two_pilots", "chat", "leave_come", "same_name", "ten_pilots", "silence", "bad_clients",
                             "rejoin_ghost", "close_ref", "odd_names", "meta_bound", "flood_no_answer"):
    try:
        space["case_" + case](0)
    except Exception as exc:  # reported, and the next one runs
        space["check"](f"{case}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def how_long():
    """Ten sockets in one topic; each says three things; when each of the ten gets each."""
    connect, topic = space["ws_sync"].connect, space["unique_topic"]("time")
    sockets = [connect(space["ws_url"](0, topic), open_timeout=15) for _ in range(10)]
    said, took, lock = {}, [], threading.Lock()

    def listen(ws):
        until = time.monotonic() + 9
        while time.monotonic() < until:
            try:
                message = json.loads(ws.recv(timeout=0.5))
            except TimeoutError:
                continue
            except Exception:
                return
            mark = ((message.get("payload") or {}).get("payload") or {}).get("mark") if message.get("event") == "broadcast" else None
            if mark in said:
                with lock:
                    took.append((time.perf_counter() - said[mark]) * 1000)

    for number, ws in enumerate(sockets):
        ws.send(space["join_text"](topic, f"P{number}", ref="1", join_ref="1"))
    time.sleep(1.5)
    threads = [threading.Thread(target=listen, args=(ws,), daemon=True) for ws in sockets]
    for thread in threads:
        thread.start()
    for turn in range(3):
        for number, ws in enumerate(sockets):
            mark = f"{turn}-{number}"
            said[mark] = time.perf_counter()
            ws.send(space["broadcast_text"](topic, {"mark": mark}))
        time.sleep(1.5)
    for thread in threads:
        thread.join()
    for ws in sockets:
        ws.close()
    took.sort()
    space["check"]("ten pilots, thirty messages: each of the ten gets them all", len(took) == 300, len(took))
    if took:
        print(f"     from saying it to having it, there and back: half of them in {statistics.median(took):.0f} ms, "
              f"95 of 100 in {took[int(len(took) * 0.95)]:.0f} ms, the slowest {took[-1]:.0f} ms")


if not sys.argv[2:]:
    print("== how long it takes")
    try:
        how_long()
    except Exception as exc:
        space["check"]("the time of a message: runs without an exception", False, f"{type(exc).__name__}: {exc}")

failures = space["failures"]
print("\nFAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
sys.stdout.flush()
os._exit(bool(failures))
