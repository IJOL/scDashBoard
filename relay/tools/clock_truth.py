"""Is the time that the relay on Cloudflare gives a true one? Each answer comes between the moment of asking and
that of having it, by one same counter of this PC; so each one says between which two values the difference of both
clocks is. If all the answers are true, some value suits them all. The ones that suit none are late, and by how much.

usage: clock_truth.py <tree> [case...]     alone, crowd, talk, joins
"""
import json
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

HERE, TREE = Path(__file__).resolve().parent, Path(sys.argv[1])
url, key = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
sys.path.insert(0, str(TREE / "src"))
import websockets.sync.client as ws_sync  # noqa: E402

from helpers.realtime.groups import GroupsApi  # noqa: E402

now = lambda: time.perf_counter() * 1000  # noqa: E731


def ask_many(times, out, gap=0.0):
    api = GroupsApi(url, key)
    api.clock()  # the greeting of the connection is not of the measure
    for _ in range(times):
        began = now()
        said = api.clock()
        out.append((began, said, now()))
        time.sleep(gap)


def crowd(clients, times, gap=0.0):
    out = []
    threads = [threading.Thread(target=ask_many, args=(times, out, gap)) for _ in range(clients)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    return out


def verdict(what, samples, floor=None):
    """`floor`: the least that the difference can be, when a cleaner measure knows it better."""
    least = max([said - ended for _began, said, ended in samples] + ([floor] if floor is not None else []))
    late = sorted((least - (said - began) for began, said, _ended in samples), reverse=True)
    wrong = [round(one) for one in late if one > 1]
    trips = [ended - began for began, _said, ended in samples]
    print(f"{what}: {len(samples)} answers, half of them there and back in {statistics.median(trips):.0f} ms | late beyond doubt: {len(wrong)}"
          + (f", the worst by {wrong[:8]} ms" if wrong else ""), flush=True)
    return least


wanted = sys.argv[2:] or ["alone", "crowd", "talk", "joins"]
floor = verdict("one asks, and nobody else", crowd(1, 40))
if "crowd" in wanted:
    floor = max(floor, verdict("ten ask at once", crowd(10, 12), floor))
if "talk" in wanted:
    topic, ending = f"realtime:check-{uuid.uuid4().hex[:8]}", threading.Event()

    def pilot(number):
        with ws_sync.connect(f"{url.replace('https:', 'wss:')}/realtime/v1/websocket?apikey={key}&vsn=1.0.0", open_timeout=15) as ws:
            ws.send(json.dumps({"topic": topic, "event": "phx_join", "ref": "1", "join_ref": "1", "payload": {"config": {"broadcast": {"self": False}, "presence": {"key": f"P{number}"}}}}))
            while not ending.is_set():
                ws.send(json.dumps({"topic": topic, "event": "broadcast", "ref": "2", "join_ref": "1", "payload": {"type": "broadcast", "event": "check", "payload": {"x": "y" * 400}}}))
                until = time.monotonic() + 0.3
                while time.monotonic() < until:
                    try:
                        ws.recv(timeout=0.05)
                    except TimeoutError:
                        pass

    pilots = [threading.Thread(target=pilot, args=(number,), daemon=True) for number in range(8)]
    [thread.start() for thread in pilots]
    time.sleep(2)
    floor = max(floor, verdict("one asks while eight talk", crowd(1, 60), floor))
    ending.set()
    [thread.join(5) for thread in pilots]
if "joins" in wanted:
    api, ana, ending = GroupsApi(url, key), str(uuid.uuid4()), threading.Event()
    group, _channel, token = api.create(f"Check {uuid.uuid4().hex[:8]}", True, "secret one", ana, "Ana")

    def joins():
        mine = GroupsApi(url, key)
        while not ending.is_set():
            mine.join(group, "secret one", str(uuid.uuid4()), "P")

    doors = [threading.Thread(target=joins, daemon=True) for _ in range(3)]
    [thread.start() for thread in doors]
    floor = max(floor, verdict("one asks while others enter a private group", crowd(1, 60), floor))
    ending.set()
    [thread.join(10) for thread in doors]
    api.delete(group, token)
verdict("one asks again, and nobody else", crowd(1, 40), floor)
