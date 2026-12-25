r"""Checks for the relay: a functional clone of Supabase Realtime.

Run from the repository root with the app's own environment:

    .venv\Scripts\python.exe relay\tests\check_relay.py

The script starts the local wrangler server on a free port by itself (no
Docker, no WSL, no account), stops it at the end by its own process id, and
drives it with THE APP'S OWN library (realtime 2.34.3) AND THE APP'S OWN
bridge (src/helpers/realtime/bridge.py), unchanged, with
realtime.supabase_url at the local address. Cases: two pilots that see each
other's state; a chat line that comes back; one that goes and one that comes
back; the same name from two PCs; ten pilots at once with nothing lost; 15 s
of silence and then all of it again, making sure the object had really slept;
and the bad clients (a wrong key, no key, a flood, an oversized message).

Its last line is `FAILURES: none`.
"""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CHECK = Path(__file__).resolve()
RELAY_DIR = CHECK.parents[1]          # <repo>/relay  (wrangler.jsonc, src/, node_modules/)
ROOT = CHECK.parents[2]               # <repo>          (src/, tests/, ...)
sys.path.insert(0, str(ROOT / "src"))

# Never touch the real config.json of whoever runs this.
_TMP = tempfile.TemporaryDirectory(prefix="relay-check-")
from helpers.core import config_utils  # noqa: E402

config_utils.CONFIG_PATH = Path(_TMP.name) / "config.json"

import websockets.sync.client as ws_sync  # noqa: E402
from websockets.exceptions import WebSocketException  # noqa: E402

from helpers.core.channels import (  # noqa: E402
    CHAT_CHANNEL,
    FRAME_CHANNEL,
    PARTICIPANTS_CHANNEL,
    REALTIME_STATUS_CHANNEL,
)
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402

RELAY_KEY = "test-key"
EVENT = "scdashboard-event"
WRANGLER_JS = RELAY_DIR / "node_modules" / "wrangler" / "bin" / "wrangler.js"

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def wait_until(predicate, timeout=20.0, interval=0.1):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# -- the server ---------------------------------------------------------------

def start_server(port):
    import os
    node = shutil.which("node") or "node"
    env = dict(os.environ)
    env["WRANGLER_SEND_METRICS"] = "false"
    env["CI"] = "1"
    log = open(Path(_TMP.name) / "wrangler.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [node, str(WRANGLER_JS), "dev", "--port", str(port), "--ip", "127.0.0.1",
         "--var", f"RELAY_KEY:{RELAY_KEY}", "--show-interactive-dev-session=false"],
        cwd=str(RELAY_DIR), stdout=log, stderr=subprocess.STDOUT, env=env,
    )
    return proc


def wait_server(port, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                time.sleep(1.5)  # let the worker finish booting
                return True
        except OSError:
            time.sleep(0.5)
    return False


def stop_server(proc):
    if proc is None or proc.poll() is not None:
        return
    if shutil.which("taskkill"):  # Windows: wrangler spawns workerd children
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def http_get(port, path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def read_wakes(port):
    status, body = http_get(port, f"/status?apikey={RELAY_KEY}")
    if status != 200:
        return None
    try:
        return json.loads(body)["wakes"]
    except Exception:
        return None


# -- the app's bridge, driven through a fake config and the real bus ----------

class FakeConfig:
    """The flat dotted-key config the bridge reads; nothing else touches it."""

    def __init__(self, values):
        self._values = dict(values)

    def get(self, path, default=None):
        return self._values.get(path, default)

    def shared_values(self):
        return {}

    def apply_shared(self, values):
        pass

    def set(self, path, value, save=True):
        self._values[path] = value


def make_frame(name):
    return {
        "header": {"sequence": "1"},
        "game": {"state": "GAME_STATE_IN_GAME",
                 "debug": {"shard_name": "Cato", "shard_id": "shard-1"}},
        "actor": {
            "vitals": {"health": {"current": 100.0}},
            "state": {
                "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                "player_name": name,
                "tracked_contract": {
                    "revision": 1,
                    "details": {"title": "A Chance to Impress",
                                "current_objective": {"text": "Go to Glaciem Ring"},
                                "objectives_completed": 0, "objectives_total": 1},
                },
            },
        },
        "vehicle": {
            "state": {
                "name": "RSI Constellation Taurus GS",
                "class_name": "RSI_Constellation_Taurus_GS",
                "health": 0.85,
                "shields": {"level": 0.9, "faces": [0.9, 0.8, 1.0, 1.0]},
                "power": {"powerplants": True, "shield_generators": True},
                "annunciators": {"pwr": "ANNUNCIATOR_STATE_NOMINAL"},
                "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
                "flight": {"state": {"is_landed": False},
                           "instruments": {"speed": 120.0, "hydrogen_fuel": 0.8}},
            },
        },
    }


class Pilot:
    """One app bridge on its own bus, with the recorders the checks read."""

    def __init__(self, name, port, topic, frame=True,
                 broadcast_interval_s=1.0, heartbeat_interval_s=30):
        self.name = name
        self.topic = topic
        self.bus = MessageBus()
        self.bus.start()
        self._lock = threading.Lock()
        self.participants = []
        self.chat = []
        self.statuses = []
        self.bus.subscribe(PARTICIPANTS_CHANNEL, self._rec_p)
        self.bus.subscribe(CHAT_CHANNEL, self._rec_c)
        self.bus.subscribe(REALTIME_STATUS_CHANNEL, self._rec_s)
        self.config = FakeConfig({
            "realtime.supabase_key": RELAY_KEY,
            "realtime.supabase_url": f"http://127.0.0.1:{port}",
            "realtime.channel": topic,
            "realtime.event": EVENT,
            "realtime.username": name,
            "realtime.broadcast_interval_s": broadcast_interval_s,
            "realtime.heartbeat_interval_s": heartbeat_interval_s,
            "realtime.stale_after_s": 120,
        })
        self.bridge = RealtimeBridge(self.bus, config=self.config, channel_override=topic)
        self._feed_frame = frame

    def _rec_p(self, message):
        with self._lock:
            self.participants = list(message.content or [])

    def _rec_c(self, message):
        with self._lock:
            self.chat.append(message.content)

    def _rec_s(self, message):
        with self._lock:
            self.statuses.append(message.content)

    def start(self):
        self.bridge.start()
        if self._feed_frame:
            time.sleep(0.2)
            self.bus.publish(FRAME_CHANNEL, make_frame(self.name))

    def connected(self):
        with self._lock:
            return any(s.get("state") == "connected" for s in self.statuses)

    def peer_handles(self):
        with self._lock:
            return {r.get("handle") for r in self.participants}

    def chat_lines(self):
        with self._lock:
            return list(self.chat)

    def say(self, text):
        return self.bridge.say(text)

    def stop(self):
        thread = self.bridge._thread
        try:
            self.bridge.stop()
        except Exception:
            pass
        if thread is not None:
            thread.join(5)
        try:
            self.bus.stop()
        except Exception:
            pass


# -- raw clients for the sleep and the bad ones -------------------------------

def ws_url(port, topic, key=RELAY_KEY, vsn="1.0.0"):
    return (f"ws://127.0.0.1:{port}/realtime/v1/websocket"
            f"?apikey={key}&vsn={vsn}")


def join_text(topic, presence_key, ref="1"):
    return json.dumps({
        "topic": f"realtime:{topic}", "event": "phx_join", "ref": ref, "join_ref": None,
        "payload": {"config": {"broadcast": {"self": True},
                               "presence": {"key": presence_key, "enabled": True},
                               "private": False, "postgres_changes": []}},
    })


def recv_state(ws, timeout=10.0):
    """The first presence_state that arrives, or None."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            msg = ws.recv(timeout=max(0.2, deadline - time.monotonic()))
        except WebSocketException:
            return None
        except TimeoutError:
            return None
        if msg is None:
            continue
        try:
            data = json.loads(msg)
        except Exception:
            continue
        if data.get("event") == "presence_state":
            return data.get("payload")
    return None


_topic_counter = [0]


def unique_topic(prefix):
    _topic_counter[0] += 1
    return f"check-{prefix}-{_topic_counter[0]}"


# -- the cases ----------------------------------------------------------------

def case_two_pilots(port):
    print("== two pilots that see each other's state")
    topic = unique_topic("two")
    a, b = Pilot("Ana", port, topic), Pilot("Bea", port, topic)
    try:
        a.start(); b.start()
        check("both connect", wait_until(lambda: a.connected() and b.connected(), 25))
        check("Ana sees Bea's state", wait_until(lambda: "Bea" in a.peer_handles(), 25))
        check("Bea sees Ana's state", wait_until(lambda: "Ana" in b.peer_handles(), 25))
    finally:
        a.stop(); b.stop()


def case_chat(port):
    print("== a chat line that comes back")
    topic = unique_topic("chat")
    a, b = Pilot("Ana", port, topic), Pilot("Bea", port, topic)
    try:
        a.start(); b.start()
        wait_until(lambda: a.connected() and b.connected(), 25)
        a.say("hello from Ana")
        check("Bea receives the line",
              wait_until(lambda: any(c.get("text") == "hello from Ana" and not c.get("own")
                                     for c in b.chat_lines()), 20))
        check("Ana's line is confirmed and not lost",
              wait_until(lambda: any(c.get("text") == "hello from Ana" and c.get("own")
                                     and not c.get("lost") for c in a.chat_lines()), 20))
    finally:
        a.stop(); b.stop()


def case_leave_come(port):
    print("== one that goes and one that comes back")
    topic = unique_topic("leave")
    a, b, c = Pilot("Ana", port, topic), Pilot("Bea", port, topic), Pilot("Cleo", port, topic)
    try:
        a.start(); b.start(); c.start()
        wait_until(lambda: a.connected() and b.connected() and c.connected(), 30)
        check("all three see each other",
              wait_until(lambda: {"Bea", "Cleo"} <= a.peer_handles()
                         and {"Ana", "Cleo"} <= b.peer_handles(), 30))
        c.stop()  # Cleo goes
        check("Ana is told Cleo went", wait_until(lambda: "Cleo" not in a.peer_handles(), 25))
        check("Bea is told Cleo went", wait_until(lambda: "Cleo" not in b.peer_handles(), 25))
        d = Pilot("Dan", port, topic)  # Dan comes
        try:
            d.start()
            check("Dan connects", wait_until(lambda: d.connected(), 25))
            check("Ana sees Dan come", wait_until(lambda: "Dan" in a.peer_handles(), 25))
            check("Bea sees Dan come", wait_until(lambda: "Dan" in b.peer_handles(), 25))
        finally:
            d.stop()
    finally:
        a.stop(); b.stop()


def case_same_name(port):
    print("== the same name from two PCs")
    topic = unique_topic("twin")
    a1, a2 = Pilot("Twin", port, topic), Pilot("Twin", port, topic)
    try:
        a1.start(); a2.start()
        check("both same-name PCs connect", wait_until(lambda: a1.connected() and a2.connected(), 25))
        a1.stop()  # one goes; the other must be untouched
        check("the other same-name PC keeps its session",
              wait_until(lambda: a2.bridge._thread is not None and a2.bridge._thread.is_alive(), 10))
        a2.say("still here")
        check("the survivor's line is confirmed",
              wait_until(lambda: any(c.get("text") == "still here" and c.get("own")
                                     and not c.get("lost") for c in a2.chat_lines()), 20))
    finally:
        a2.stop()


def case_ten_pilots(port):
    print("== ten pilots at once with nothing lost")
    topic = unique_topic("ten")
    pilots = [Pilot(f"Pilot{i}", port, topic) for i in range(10)]
    try:
        for p in pilots:
            p.start()
        check("all ten connect", wait_until(lambda: all(p.connected() for p in pilots), 40))

        def all_see():
            for i, p in enumerate(pilots):
                expected = {f"Pilot{j}" for j in range(10) if j != i}
                if not expected <= p.peer_handles():
                    return False
            return True

        check("every pilot sees the other nine, nothing lost", wait_until(all_see, 50))
    finally:
        for p in pilots:
            p.stop()


def case_silence(port):
    print("== 15 s of silence, then all of it again, really slept")
    topic = unique_topic("silence")
    # Quiet pilots: no state broadcast and no track inside the window, so the
    # object is left alone to hibernate.
    a = Pilot("Ana", port, topic, broadcast_interval_s=1000, heartbeat_interval_s=1000)
    b = Pilot("Bea", port, topic, broadcast_interval_s=1000, heartbeat_interval_s=1000)
    try:
        a.start(); b.start()
        check("the quiet pilots connect", wait_until(lambda: a.connected() and b.connected(), 30))
        time.sleep(1.0)  # let the first track land
        w0 = read_wakes(port)
        check("the wake counter is readable", w0 is not None, w0)
        time.sleep(15)  # true silence: nothing from anyone
        # A newcomer joins after the sleep: it must get the presence of all.
        ws = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            ws.send(join_text(topic, "Cleo"))
            state = recv_state(ws, 10)
            check("the newcomer gets the presence of all that are there",
                  state is not None and {"Ana", "Bea"} <= set(state.keys()),
                  state if state is None else sorted(state.keys()))
        finally:
            try:
                ws.close()
            except Exception:
                pass
        w1 = read_wakes(port)
        check("the object really slept (the wake counter rose)",
              w0 is not None and w1 is not None and w1 > w0, (w0, w1))
        # And the relay still works after the sleep: a broadcast reaches all.
        c = Pilot("Cleo", port, topic)
        try:
            c.start()
            check("Cleo connects after the sleep", wait_until(lambda: c.connected(), 25))
            a.say("after the sleep")
            check("a broadcast still reaches everybody after the sleep",
                  wait_until(lambda: any(x.get("text") == "after the sleep" and not x.get("own")
                                         for x in b.chat_lines())
                             and any(x.get("text") == "after the sleep" and not x.get("own")
                                     for x in c.chat_lines()), 25))
        finally:
            c.stop()
    finally:
        a.stop(); b.stop()


def case_bad_clients(port):
    print("== the bad clients")
    # A wrong key is refused with 401 before the socket opens.
    status, body = http_get(port, "/realtime/v1/websocket?apikey=wrong&vsn=1.0.0")
    check("a wrong key is refused with 401", status == 401, status)
    check("... with the recording's body", b"Invalid API key" in body, body[:80])
    # No key at all.
    status, body = http_get(port, "/realtime/v1/websocket?vsn=1.0.0")
    check("no key is refused with 401", status == 401, status)
    check("... with the recording's body", b"No API key found in request" in body, body[:80])

    # A flood from one socket must not stop or slow the others.
    topic = unique_topic("flood")
    good = Pilot("Ana", port, topic)
    try:
        good.start()
        check("a good pilot is up before the flood", wait_until(lambda: good.connected(), 25))
        ws = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            ws.send(join_text(topic, "Flooder"))
            closed = False
            try:
                for i in range(400):
                    ws.send(json.dumps({"topic": f"realtime:{topic}", "event": "dance",
                                        "ref": None, "payload": {"i": i}}))
            except WebSocketException:
                closed = True
            # Give the relay a moment to notice and act.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not closed:
                try:
                    ws.recv(timeout=0.5)
                except WebSocketException:
                    closed = True
                except TimeoutError:
                    break
            check("the flooding socket is bounded (closed by the relay)", closed)
        finally:
            try:
                ws.close()
            except Exception:
                pass
        # The good pilot is untouched: a fresh line still comes back to it.
        other = Pilot("Bea", port, topic)
        try:
            other.start()
            wait_until(lambda: other.connected(), 25)
            other.say("after the flood")
            check("the good pilot still works after the flood",
                  wait_until(lambda: any(c.get("text") == "after the flood" and not c.get("own")
                                         for c in good.chat_lines()), 25))
        finally:
            other.stop()

        # An oversized message is dropped without stopping the relay.
        ws = ws_sync.connect(ws_url(port, topic), open_timeout=10, max_size=4 * 1024 * 1024)
        try:
            ws.send(join_text(topic, "Huge"))
            ws.send("x" * (200 * 1024))  # 200 KB, far past the bound
            # The relay stays healthy: a good join after it still works.
            ws2 = ws_sync.connect(ws_url(port, topic), open_timeout=10)
            try:
                ws2.send(join_text(topic, "After"))
                state = recv_state(ws2, 10)
                check("the relay is untouched by an oversized message", state is not None,
                      "presence_state received" if state is not None else "no presence_state received")
            finally:
                try:
                    ws2.close()
                except Exception:
                    pass
        finally:
            try:
                ws.close()
            except Exception:
                pass
    finally:
        good.stop()


def main():
    port = free_port()
    print(f"starting the local relay server on 127.0.0.1:{port}")
    proc = start_server(port)
    try:
        if not wait_server(port):
            check("the local server starts", False, "wrangler dev never listened")
        else:
            check("the local server starts", True)
            case_two_pilots(port)
            case_chat(port)
            case_leave_come(port)
            case_same_name(port)
            case_ten_pilots(port)
            case_silence(port)
            case_bad_clients(port)
    finally:
        stop_server(proc)
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")


main()