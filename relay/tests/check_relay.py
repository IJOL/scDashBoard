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
and the bad clients (a wrong key, no key, a flood, an oversized message);
and the ghosts a client can leave: a topic joined twice on one socket, the
close's ref, odd names (__proto__, constructor, toString) as key and as
topic, a flood that never answers the close, a PC that dies without closing
(a Worker variable shortens the stale bound for that case alone), and the
bound of 64 metas in one topic.

Its last line is `FAILURES: none`.
"""

import json
import asyncio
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

def start_server(port, extra_vars=None):
    import os
    node = shutil.which("node") or "node"
    env = dict(os.environ)
    env["WRANGLER_SEND_METRICS"] = "false"
    env["CI"] = "1"
    log = open(Path(_TMP.name) / f"wrangler-{port}.log", "w", encoding="utf-8")
    cmd = [node, str(WRANGLER_JS), "dev", "--port", str(port), "--ip", "127.0.0.1",
           "--var", f"RELAY_KEY:{RELAY_KEY}", "--show-interactive-dev-session=false"]
    for v in extra_vars or []:
        cmd += ["--var", v]
    proc = subprocess.Popen(cmd, cwd=str(RELAY_DIR),
                            stdout=log, stderr=subprocess.STDOUT, env=env)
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


def join_text(topic, presence_key, ref="1", join_ref=None):
    return json.dumps({
        "topic": f"realtime:{topic}", "event": "phx_join", "ref": ref, "join_ref": join_ref,
        "payload": {"config": {"broadcast": {"self": True},
                               "presence": {"key": presence_key, "enabled": True},
                               "private": False, "postgres_changes": []}},
    })


def track_text(topic, handle, ref="2"):
    return json.dumps({
        "topic": f"realtime:{topic}", "event": "presence", "ref": ref, "join_ref": None,
        "payload": {"type": "presence", "event": "track",
                    "payload": {"handle": handle, "status": "online"}},
    })


def broadcast_text(topic, inner, ref="9"):
    return json.dumps({
        "topic": f"realtime:{topic}", "event": "broadcast", "ref": ref, "join_ref": None,
        "payload": {"type": "broadcast", "event": "e", "payload": inner},
    })


def leave_text(topic, ref="3"):
    return json.dumps({
        "topic": f"realtime:{topic}", "event": "phx_leave", "ref": ref, "join_ref": None,
        "payload": {},
    })


def drain(ws, seconds):
    """Everything that arrives within `seconds`, parsed; [] when none or closed."""
    msgs = []
    deadline = time.monotonic() + seconds
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return msgs
        try:
            raw = ws.recv(timeout=max(0.2, left))
        except WebSocketException:
            return msgs
        except TimeoutError:
            return msgs
        try:
            msgs.append(json.loads(raw))
        except Exception:
            pass


def events_of(msgs, event):
    return [m for m in msgs if m.get("event") == event]


def leaves_of(msgs):
    out = []
    for m in msgs:
        if m.get("event") == "presence_diff":
            for key in (m.get("payload") or {}).get("leaves") or {}:
                out.append(key)
    return out


def joins_of(msgs):
    out = []
    for m in msgs:
        if m.get("event") == "presence_diff":
            for key in (m.get("payload") or {}).get("joins") or {}:
                out.append(key)
    return out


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
            # Give the relay a moment to notice and act. The close can take a
            # moment to arrive — the runtime writes it after the flood it is
            # bounding has gone through — so keep looking until the deadline
            # instead of giving up on the first silence.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not closed:
                try:
                    ws.recv(timeout=0.5)
                except WebSocketException:
                    closed = True
                except TimeoutError:
                    pass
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


def case_rejoin_ghost(port):
    print("== joining the same topic twice on one socket leaves no ghost")
    topic = unique_topic("rejoin")
    w = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    a = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    try:
        w.send(join_text(topic, "Witness", ref="1", join_ref="1"))
        w.send(track_text(topic, "Witness"))
        w_seen = drain(w, 1.0)
        check("the witness is up", "Witness" in joins_of(w_seen), w_seen)
        a.send(join_text(topic, "OldJoin", ref="1", join_ref="7"))
        a.send(track_text(topic, "OldJoin"))
        a_seen = drain(a, 1.0)
        check("the joiner is answered and its track goes",
              "OldJoin" in joins_of(a_seen), a_seen)
        w_seen += drain(w, 1.0)
        check("the rest see the join", "OldJoin" in joins_of(w_seen))

        # The same topic joined again on the same socket, with another join_ref.
        a.send(join_text(topic, "NewJoin", ref="2", join_ref="8"))
        got = drain(a, 1.5)
        closes = [m.get("ref") for m in events_of(got, "phx_close")]
        check("the rejoining socket is told the old join ends, with its join_ref",
              closes == ["7"], closes)
        check("... and the new join is answered ok",
              any((m.get("payload") or {}).get("status") == "ok"
                  for m in events_of(got, "phx_reply") if m.get("ref") == "2"),
              got)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and "OldJoin" not in leaves_of(w_seen):
            w_seen += drain(w, 0.5)
        check("the rest are told the old join leaves",
              "OldJoin" in leaves_of(w_seen), leaves_of(w_seen))

        # The witness's own view of the topic: what it joined, less what left.
        view = set()
        for m in w_seen:
            if m.get("event") == "presence_diff":
                payload = m.get("payload") or {}
                for k in payload.get("joins") or {}:
                    view.add(k)
                for k in payload.get("leaves") or {}:
                    view.discard(k)
        check("the witness keeps no ghost of the old join", "OldJoin" not in view,
              sorted(view))

        # And when the socket closes for good, nobody is told twice.
        a.close()
        got = drain(w, 2.0)
        w_seen += got
        check("the socket closing for good tells nobody twice",
              "OldJoin" not in leaves_of(got), leaves_of(got))
        c = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            c.send(join_text(topic, "Newcomer", ref="1", join_ref="1"))
            state = recv_state(c, 8)
            check("... and no ghost is left in the presence of a newcomer",
                  state is not None and "OldJoin" not in state and "Witness" in state,
                  sorted(state) if state is not None else None)
        finally:
            try:
                c.close()
            except Exception:
                pass
    finally:
        for x in (w, a):
            try:
                x.close()
            except Exception:
                pass


def case_close_ref(port):
    print("== the close of a join carries the join's join_ref")
    topic = unique_topic("closeref")
    a = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    try:
        a.send(join_text(topic, "Lear", ref="1", join_ref="11"))
        a.send(track_text(topic, "Lear"))
        drain(a, 1.0)
        a.send(leave_text(topic, ref="2"))
        got = drain(a, 1.5)
        replies = [m.get("ref") for m in events_of(got, "phx_reply")]
        closes = [m.get("ref") for m in events_of(got, "phx_close")]
        check("the leave is answered with its own ref", replies == ["2"], replies)
        check("... and the close carries the join's join_ref, not null",
              closes == ["11"], closes)
    finally:
        try:
            a.close()
        except Exception:
            pass


def case_odd_names(port):
    print("== odd names as key and as topic: __proto__, constructor, toString")
    # A presence key that is a prototype property must not break the state,
    # for the ones that come later.
    for odd in ("__proto__", "constructor", "toString"):
        topic = unique_topic("oddkey")
        eve = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            eve.send(join_text(topic, odd, ref="1", join_ref="1"))
            eve.send(track_text(topic, f"{odd}-handle"))
            drain(eve, 1.0)
            fay = ws_sync.connect(ws_url(port, topic), open_timeout=10)
            try:
                fay.send(join_text(topic, "Fay", ref="1", join_ref="1"))
                got = drain(fay, 2.0)
                state = next((m.get("payload") for m in events_of(got, "presence_state")),
                             None)
                metas = (state or {}).get(odd, {}).get("metas", []) if isinstance(state, dict) else []
                check(f"a presence key {odd} is there for the ones that come later",
                      isinstance(state, dict) and odd in state
                      and any(x.get("handle") == f"{odd}-handle" for x in metas),
                      sorted(state) if isinstance(state, dict) else None)
                fay.send(track_text(topic, "Fay"))
                got = drain(fay, 1.0)
                check(f"... and the one that came later can track beside it",
                      any((m.get("payload") or {}).get("status") == "ok"
                          for m in events_of(got, "phx_reply")), got)
            finally:
                try:
                    fay.close()
                except Exception:
                    pass
        finally:
            try:
                eve.close()
            except Exception:
                pass

    # A topic called "constructor" that nobody joined must deliver to nobody.
    topic = unique_topic("oddtopic")
    moe = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    sender = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    try:
        moe.send(join_text(topic, "Moe", ref="1", join_ref="1"))
        moe.send(track_text(topic, "Moe"))
        drain(moe, 1.0)
        # The topic is the literal "constructor", without the realtime: prefix.
        sender.send(json.dumps({"topic": "constructor", "event": "broadcast", "ref": "9",
                                "join_ref": None,
                                "payload": {"type": "broadcast", "event": "e",
                                            "payload": {"n": 1}}}))
        got_s = drain(sender, 1.0)
        got_m = drain(moe, 1.0)
        check("a broadcast on a topic called constructor that nobody joined is refused",
              any((m.get("payload") or {}).get("status") == "error"
                  for m in events_of(got_s, "phx_reply")), got_s)
        check("... and it reaches nobody, whoever is on which topic",
              not events_of(got_m, "broadcast"), got_m)
    finally:
        for x in (moe, sender):
            try:
                x.close()
            except Exception:
                pass

    # A topic called "__proto__" works like any other: the topic is the
    # literal "__proto__", without the realtime: prefix.
    proto_topic = "__proto__"

    def raw_join(topic, key, ref="1", join_ref="1"):
        return json.dumps({"topic": topic, "event": "phx_join", "ref": ref, "join_ref": join_ref,
                           "payload": {"config": {"broadcast": {"self": True},
                                                  "presence": {"key": key, "enabled": True},
                                                  "private": False, "postgres_changes": []}}})

    def raw_leave(topic, ref="2"):
        return json.dumps({"topic": topic, "event": "phx_leave", "ref": ref, "join_ref": None,
                           "payload": {}})

    ode = ws_sync.connect(ws_url(port, proto_topic), open_timeout=10)
    try:
        ode.send(raw_join(proto_topic, "Ode"))
        ode.send(track_text(proto_topic, "Ode").replace("realtime:__proto__", proto_topic))
        drain(ode, 1.0)
        pen = ws_sync.connect(ws_url(port, proto_topic), open_timeout=10)
        try:
            pen.send(raw_join(proto_topic, "Pen"))
            got = drain(pen, 2.0)
            state = next((m.get("payload") for m in events_of(got, "presence_state")),
                         None)
            check("a topic called __proto__ works like any other",
                  isinstance(state, dict) and "Ode" in state,
                  sorted(state) if isinstance(state, dict) else None)
            ode.send(raw_leave(proto_topic))
            got_o = drain(ode, 1.5)
            check("... and its join can still be left",
                  any((m.get("payload") or {}).get("status") == "ok"
                      for m in events_of(got_o, "phx_reply"))
                  and [m.get("ref") for m in events_of(got_o, "phx_close")] == ["1"],
                  got_o)
        finally:
            try:
                pen.close()
            except Exception:
                pass
    finally:
        try:
            ode.close()
        except Exception:
            pass


def case_meta_bound(port):
    print("== at most 64 metas in one topic")
    topic = unique_topic("bound")
    socks = []
    try:
        for i in range(1, 65):
            s = ws_sync.connect(ws_url(port, topic), open_timeout=10, max_queue=None)
            socks.append(s)
            s.send(join_text(topic, f"bound-{i}", ref="1", join_ref="1"))
            s.send(track_text(topic, f"Bound{i}", ref="2"))
            ok = False
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not ok:
                for m in drain(s, 0.5):
                    if (m.get("event") == "phx_reply" and m.get("ref") == "2"
                            and (m.get("payload") or {}).get("status") == "ok"):
                        ok = True
            if not ok:
                check(f"socket {i} joins and tracks within the bound", False)
                return
        check("sixty-four join and track", True)
        # The sixty-fifth is answered, but its meta does not get in. It stays
        # connected: a later newcomer must not see its meta.
        s65 = ws_sync.connect(ws_url(port, topic), open_timeout=10, max_queue=None)
        socks.append(s65)
        s65.send(join_text(topic, "bound-65", ref="1", join_ref="1"))
        state65 = recv_state(s65, 10)
        check("the bound holds at sixty-four: a newcomer sees sixty-four",
              state65 is not None and len(state65) == 64,
              len(state65) if state65 is not None else None)
        s65.send(track_text(topic, "Bound65", ref="2"))
        got = drain(s65, 2.0)
        check("... and the sixty-fifth track is answered ok",
              any((m.get("payload") or {}).get("status") == "ok"
                  for m in events_of(got, "phx_reply")), got)
        # A later newcomer, while the sixty-fifth is still connected: its meta
        # is not there.
        s66 = ws_sync.connect(ws_url(port, topic), open_timeout=10, max_queue=None)
        socks.append(s66)
        s66.send(join_text(topic, "bound-66", ref="1", join_ref="1"))
        state66 = recv_state(s66, 10)
        check("the sixty-fifth meta is not in the presence of a later newcomer",
              state66 is not None and "bound-65" not in state66 and len(state66) == 64,
              len(state66) if state66 is not None else None)
    finally:
        for s in socks:
            try:
                s.close()
            except Exception:
                pass


class NonAnsweringFlooder(threading.Thread):
    """A client that floods and never answers the close: its transport never
    reads, so the close the relay sends is never acknowledged — the connection
    stays open while the relay must have already decided it is gone."""

    def __init__(self, port, topic):
        super().__init__(daemon=True)
        self.port = port
        self.topic = topic
        self.flooded = threading.Event()
        self.go_on = threading.Event()
        self.extra_sent = threading.Event()
        self.error = None

    def run(self):
        import websockets

        async def go():
            ws = await websockets.connect(ws_url(self.port, self.topic),
                                          open_timeout=10)
            ws.transport.pause_reading()  # never answer the close
            try:
                await ws.send(join_text(self.topic, "Flooder", ref="1"))
                await ws.send(track_text(self.topic, "Flooder"))
                await asyncio.sleep(0.5)  # let the join and the track land
                for i in range(60):
                    await ws.send(broadcast_text(self.topic, {"n": i}))
                self.flooded.set()
                # The witness is told meanwhile; then this last broadcast must
                # be listened to by nobody.
                deadline = time.monotonic() + 25
                while not self.go_on.is_set() and time.monotonic() < deadline:
                    await asyncio.sleep(0.05)
                if self.go_on.is_set():
                    await ws.send(broadcast_text(self.topic, {"n": "after"}))
                    self.extra_sent.set()
                await asyncio.sleep(0.3)
            except Exception as exc:  # noqa: BLE001 - the check reads it
                self.error = f"{type(exc).__name__}: {exc}"

        asyncio.run(go())


def case_flood_no_answer(port):
    print("== one that floods and does not answer the close")
    topic = unique_topic("noflood")
    w = ws_sync.connect(ws_url(port, topic), open_timeout=10)
    try:
        w.send(join_text(topic, "Witness", ref="1", join_ref="1"))
        w.send(track_text(topic, "Witness"))
        w_seen = drain(w, 1.0)
        check("the witness is up", "Witness" in joins_of(w_seen), w_seen)
        f = NonAnsweringFlooder(port, topic)
        f.start()
        flooded = f.flooded.wait(10)
        check("the flood was sent", flooded, f.error)
        # The relay bounds the flood and decides the flooder is gone — and the
        # witness is told at once, while the flooder's connection is still open
        # and it has not answered anything.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and "Flooder" not in leaves_of(w_seen):
            w_seen += drain(w, 0.5)
        check("the going is told when the relay decides it, not when the socket agrees",
              "Flooder" in leaves_of(w_seen), leaves_of(w_seen))
        # A newcomer now: the ghost must not be in the presence.
        g = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            g.send(join_text(topic, "Newcomer", ref="1", join_ref="1"))
            state = recv_state(g, 8)
            check("... and the ghost is not in the presence of a newcomer",
                  state is not None and "Flooder" not in state and "Witness" in state,
                  sorted(state) if state is not None else None)
        finally:
            try:
                g.close()
            except Exception:
                pass
        # The flooder, still connected and still not answering, sends one more:
        # nothing of it may be listened to anymore.
        f.go_on.set()
        extra = f.extra_sent.wait(5)
        got = drain(w, 1.5)
        check("nothing more of it is listened to",
              not events_of(got, "broadcast"), got)
        check("... its connection was never answered and stayed open",
              extra and f.error is None, f.error)
        f.join(10)
    finally:
        try:
            w.close()
        except Exception:
            pass


def case_dead_pc():
    print("== a PC that dies without closing")
    port = free_port()
    # A variable of the Worker shortens the stale bound for the check; the
    # production configuration does not have it.
    proc = start_server(port, extra_vars=["RELAY_STALE_MS:2000"])
    try:
        if not wait_server(port):
            check("the short-stale server starts", False, "wrangler dev never listened")
            return
        check("the short-stale server starts", True)
        topic = unique_topic("deadpc")
        a = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        b = ws_sync.connect(ws_url(port, topic), open_timeout=10)
        try:
            a.send(join_text(topic, "Keeper", ref="1", join_ref="1"))
            a.send(track_text(topic, "Keeper"))
            b.send(join_text(topic, "Ghost", ref="1", join_ref="1"))
            b.send(track_text(topic, "Ghost"))
            # A sees the Ghost while it is there.
            a_seen = drain(a, 2.0)
            check("the Ghost is seen while it is there",
                  "Ghost" in joins_of(a_seen), a_seen)
            # B dies for good: it never sends again (no heartbeat, no state).
            # A keeps its own sign of life (a track every second) while the
            # relay looks at the sockets when something wakes the object —
            # no timers, and not at every message.
            told = False
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline and not told:
                time.sleep(1.0)
                a.send(track_text(topic, "Keeper"))
                got = drain(a, 0.3)
                told = "Ghost" in leaves_of(got)
            check("the ghost is gone when the relay decides it: no sign of life "
                  "in the stale window", told)
            # B's socket is closed by the relay. B still holds the answers of
            # its join and track: they go first, then the close.
            closed = False
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not closed:
                try:
                    b.recv(timeout=1.0)
                except WebSocketException:
                    closed = True
                except TimeoutError:
                    break
            check("... and the ghost's socket is closed by the relay", closed)
            # A newcomer: the presence has the Keeper, not the Ghost.
            c = ws_sync.connect(ws_url(port, topic), open_timeout=10)
            try:
                c.send(join_text(topic, "Newcomer", ref="1", join_ref="1"))
                state = recv_state(c, 8)
                check("a newcomer is told the truth: the Keeper, not the Ghost",
                      state is not None and "Keeper" in state and "Ghost" not in state,
                      sorted(state) if state is not None else None)
            finally:
                try:
                    c.close()
                except Exception:
                    pass
            # The Keeper was not mistaken for a ghost: it still works.
            ok = False
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not ok:
                a.send(track_text(topic, "Keeper"))
                for m in drain(a, 0.5):
                    if (m.get("event") == "phx_reply"
                            and (m.get("payload") or {}).get("status") == "ok"):
                        ok = True
            check("the keeper was not mistaken for a ghost", ok)
        finally:
            for x in (a, b):
                try:
                    x.close()
                except Exception:
                    pass
    finally:
        stop_server(proc)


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
            case_rejoin_ghost(port)
            case_close_ref(port)
            case_odd_names(port)
            case_meta_bound(port)
            case_flood_no_answer(port)
            case_dead_pc()
    finally:
        stop_server(proc)
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")


main()
