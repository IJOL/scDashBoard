"""Does Cloudflare's free plan bear the passwords? Its limit is 10 ms of processor for each call, and a password
kept as it should costs more. If it cuts, the object starts again and everybody's connection goes: so some sockets
stay open meanwhile and are looked at, and so is how many times the object woke.

usage: live_passwords.py <tree> [private groups made and joined]
The connection is relay/connection.txt (ignored by git); the key is never printed.
"""
import collections
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE, TREE = Path(__file__).resolve().parent, Path(sys.argv[1])
MANY = int(sys.argv[2]) if len(sys.argv) > 2 else 40
url, key = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
sys.path.insert(0, str(TREE / "src"))

import websockets.sync.client as ws_sync  # noqa: E402

from helpers.realtime.groups import GroupsApi, GroupsError  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print((("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else "")).replace(key, "<key>"), flush=True)
    if not cond:
        failures.append(name)


def life():
    request = urllib.request.Request(url + "/status", headers={"apikey": key, "User-Agent": "scDashBoard-check"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        return json.load(answer)


# -- somebody in the live channels meanwhile
topic, closed, heard, ending = f"check-{uuid.uuid4().hex[:8]}", [], collections.Counter(), threading.Event()


def pilot(number):
    with ws_sync.connect(f"{url.replace('https:', 'wss:')}/realtime/v1/websocket?apikey={key}&vsn=1.0.0", open_timeout=15) as ws:
        ws.send(json.dumps({"topic": topic, "event": "phx_join", "ref": "1", "join_ref": "1",
                            "payload": {"config": {"broadcast": {"self": False}, "presence": {"key": f"P{number}"}}}}))
        said = time.monotonic()
        try:
            while not ending.is_set():
                if time.monotonic() - said > 0.5:
                    said = time.monotonic()
                    ws.send(json.dumps({"topic": topic, "event": "broadcast", "ref": "2", "join_ref": "1",
                                        "payload": {"type": "broadcast", "event": "check", "payload": {"from": number}}}))
                try:
                    if json.loads(ws.recv(timeout=0.1)).get("event") == "broadcast":
                        heard[number] += 1
                except TimeoutError:
                    pass
        except Exception as exc:  # the connection went: what this looks for
            closed.append(f"P{number}: {type(exc).__name__}: {exc}")


pilots = [threading.Thread(target=pilot, args=(number,), daemon=True) for number in range(4)]
for thread in pilots:
    thread.start()
time.sleep(2)
before = life()
refused, started = [], time.monotonic()


def opener(request, timeout):
    """urlopen, that writes down what Cloudflare itself answered when a call fails."""
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        said = exc.read()
        refused.append((round(time.monotonic() - started, 1), request.full_url.rsplit("_", 1)[-1], exc.code,
                        said[:160].decode("utf-8", "replace"), exc.headers.get("cf-ray", ""), exc.headers.get("server", "")))
        raise


api = GroupsApi(url, key, opener=opener)
took, wrong = collections.defaultdict(list), []


def timed(what, call, *args):
    began = time.perf_counter()
    try:
        return call(*args)
    except GroupsError as exc:
        wrong.append(f"{what}: {exc.code}")
    except Exception as exc:
        wrong.append(f"{what}: {type(exc).__name__}: {exc}")
    finally:
        took[what].append((time.perf_counter() - began) * 1000)


def one(number):
    ana, bea = str(uuid.uuid4()), str(uuid.uuid4())
    made = timed("create", api.create, f"Check {uuid.uuid4().hex[:10]}", True, "secret one", ana, "Ana")
    if made:
        channel = timed("join", api.join, made[0], "secret one", bea, "Bea")
        if channel != made[1]:
            wrong.append("join: another channel")
        timed("no password", api.heartbeat, made[0], bea, "Bea")
        timed("no password", api.delete, made[0], made[2])


one(0)
check("a private group is made, joined and deleted", not wrong, wrong[:3])
for number in range(MANY // 2):
    one(number)
check(f"{MANY // 2} more, one after another", not wrong, wrong[:3])
with ThreadPoolExecutor(6) as pool:
    list(pool.map(one, range(MANY // 2)))
check(f"{MANY // 2} more, six at a time", not wrong, (len(wrong), wrong[:3]))
time.sleep(1)
after = life()
check("the object never started again meanwhile", after["life"] == before["life"], (before, after))
ending.set()
for thread in pilots:
    thread.join(timeout=5)
check("nobody lost the connection", not closed, closed)
check("... and they went on hearing each other", len(heard) == 4 and min(heard.values()) > 5, dict(heard))
for one_of_them in refused:
    print("     refused:", str(one_of_them).replace(key, "<key>"))
for what, times in took.items():
    print(f"     {what}: half of them in {statistics.median(times):.0f} ms, the slowest {max(times):.0f} ms, {len(times)} calls")
print("\nFAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
sys.exit(bool(failures))
