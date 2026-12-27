"""A creator and some invented pilots in a private group for orders on a server of our own: each with
the app's own bridge, membership, desk and server's clock, and a made-up game that only writes down
when it was asked. Prints no key, password, channel nor address. The group goes when they leave.

usage: ten_pilots.py <tree with src/> <pilots, the creator included> live|<tree with the relay>
`live` is the one on Cloudflare (relay/connection.txt, ignored by git); a tree starts its relay on this PC.
"""
import collections
import json
import logging
import math
import secrets
import sys
import threading
import time
import types
import uuid
from pathlib import Path

TREE = Path(sys.argv[1])
MANY = int(sys.argv[2]) if len(sys.argv) > 2 else 6
sys.path.insert(0, str(TREE / "src"))
logging.basicConfig(level=logging.WARNING, format="%(name)s: %(message)s")

from helpers.core.channels import FRAME_CHANNEL, REALTIME_STATUS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime import bridge as bridge_module  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402
from helpers.realtime.groups import GroupsApi, keep_orders  # noqa: E402
from helpers.realtime.orders import new_keys  # noqa: E402
from helpers.services.orders_desk import OrdersDesk  # noqa: E402

HERE, RELAY = Path(__file__).resolve().parent, None
if sys.argv[3] == "live":
    URL, KEY = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
else:
    import os
    sys.path.insert(0, str(Path(sys.argv[3]) / "relay" / "tests"))
    from local_server import KEY, Server
    RELAY = Server()
    assert RELAY.ready(), RELAY.said()
    URL = RELAY.url
bridge_module.refresh_shared = lambda _config: "defaults"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)


class Config(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value, save=True):
        self[key] = value


class NoKeys:
    def keys(self):
        return False, False

    def key(self, _vk):
        return False


class App:
    """One pilot's app, without its window."""

    captures = types.SimpleNamespace(playing=False)

    def __init__(self, handle, group, on_foot=False, orders=None):
        self.handle, self.on_foot, self.pressed, self.sent = handle, on_foot, [], []
        self.config = Config({"realtime.server_key": KEY, "realtime.server_url": URL, "realtime.member_id": uuid.uuid4().hex, "realtime.username": handle,
                              "realtime.group": group, "realtime.broadcast_interval_s": 1.0, "overlay.orders_key": "off"})
        if orders:
            self.config["realtime.orders"] = orders
        self.bus, self.connected = MessageBus(), []
        self.bus.start()
        self.bus.subscribe(REALTIME_STATUS_CHANNEL, lambda message: self.connected.append(round(time.monotonic(), 1)) if message.content.get("state") == "connected" else None)
        self.desk = OrdersDesk(self.bus, self.config, self, keys=NoKeys())
        self.bridge = RealtimeBridge(self.bus, self.config)
        self.bridge.attach(self.desk)

    def start(self):
        self.desk.accept(self.config["realtime.group"]["id"])
        wire = self.bridge._wire_channel

        def counted(channel):
            send = channel.send_broadcast

            async def sending(event, data):
                self.sent.append((time.monotonic(), data["event_data"].get("type")))
                await send(event, data)

            channel.send_broadcast = sending
            wire(channel)

        self.bridge._wire_channel = counted
        self.bridge.start()

    def trigger_action(self, name, hold_ms=None):
        self.pressed.append((time.perf_counter() * 1000, name, hold_ms, self.desk.state.now()))
        return "OK", ""

    def frame(self, t):
        """In the middle of a fight: something changes all the time."""
        wave = 0.5 + 0.5 * math.sin(t + hash(self.handle) % 7)
        ship = {} if self.on_foot else {"vehicle": {"state": {"class_name": "AEGS_Gladius", "health": round(0.4 + wave / 2, 3), "shields": {"faces": [round(wave, 3), 1.0, 0.5, 1.0]},
                                                              "velocity": {"linear_speed": 200 + 100 * wave}}}}
        self.bus.publish(FRAME_CHANNEL, {"header": {"sequence": str(int(t * 10))}, "game": {"state": "GAME_STATE_IN_GAME"},
                                         "actor": {"vitals": {"health": {"current": 60 + 40 * wave}}, "state": {"player_name": self.handle}}, **ship})

    def close(self):
        self.desk.close()
        self.bridge.stop(leave_group=True)
        self.bus.stop()


def wait(ready, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.05)
    return ready()


def main():
    api = GroupsApi(URL, KEY)
    name, password = f"zz-test-orders-{secrets.token_hex(3)}", secrets.token_hex(8)
    signs, checks = new_keys()
    first = uuid.uuid4().hex
    group_id, _channel, token = api.create(name, True, password, first, "Demo_Pilot", checks)
    group = {"id": group_id, "name": name, "private": True, "password": password}
    apps, going = [], [True]
    try:
        info = next(g for g in api.list() if g.id == group_id)
        check("the server lists it as a group for orders", info.orders is True and info.private, (info.orders, info.private))
        check("... and gives the key that checks them, and no other", api.orders_key(group_id) == checks and api.orders_key(str(uuid.uuid4())) == "")
        ana = App("Demo_Pilot", group)
        ana.config["realtime.member_id"] = first
        keep_orders(ana.config, group_id, key=signs)
        others = [App(handle, group, on_foot=n == 1) for n, handle in enumerate(("IronKestrel", "Vexa_Nova", "Tamsin_Rook", "Mara_Voss", "Orla_Finch", "Juno_Pax", "Rook_Idle", "Sable_Wren", "Tycho_Lane", "Umber_Fox")[:MANY - 1])]
        apps = [ana, *others]

        def games():
            while going[0]:
                for app in apps:
                    app.frame(time.monotonic())
                time.sleep(0.1)

        threading.Thread(target=games, daemon=True).start()
        began = time.monotonic()
        for app in apps:
            app.start()
        there = wait(lambda: len(ana.desk.state.followers) == len(others) and all(app.desk.state.place is not None and app.desk.state.count == len(apps) for app in apps), 25)
        check("everybody follows, with a number of their own", there and sorted(app.desk.state.place for app in apps) == list(range(len(apps))), f"{time.monotonic() - began:.1f} s; places {[app.desk.state.place for app in apps]}")
        known = wait(lambda: all(app.desk._clock.now_ms() is not None for app in apps), 10)
        now = [app.desk._clock.now_ms() for app in apps]
        check("each knows the server's time on its own", known, f"they say to be wrong by {[round(app.desk._clock.error_ms) for app in apps]} ms at most; they differ by {max(now) - min(now):.0f} ms")

        def do(what, give, seconds, together=True):
            """Give an order and see when each game was asked."""
            for app in apps:
                app.pressed.clear()
            clicked = time.perf_counter() * 1000
            why = give()
            time.sleep(seconds)
            rows = {app.desk.state.place: [(round(at - clicked), action) for at, action, _hold, _now in app.pressed] for app in apps}
            return why, rows

        why, rows = do("salute", lambda: ana.desk.press("emote_salute"), 2.6)
        when = [row[0][0] for row in rows.values() if row]
        check("all at once: every game, 1.5 s after the click, within a blink", why == "" and len(when) == len(apps) and all(len(row) == 1 for row in rows.values()) and max(when) - min(when) <= 50, f"{sorted(when)} ms")
        why, rows = do("one by one", lambda: ana.desk.press("v_invoke_ping", hold_ms=1000, step_ms=500), 2.4 + 0.5 * len(apps))
        away = [rows[place][0][0] - rows[0][0][0] - 500 * place for place in rows if rows[place]]
        check("one by one: each half a second after the one before", len(away) == len(apps) and max(map(abs, away)) <= 50, f"{away} ms from it")
        for kind, step in (("blink", 500), ("turns", 500), ("run", 250)):
            why, rows = do(kind, lambda: ana.desk.lights(kind, step, 5), 7.4)
            start = min(row[0][0] for row in rows.values() if row)
            off = [min((at - start) % step, step - (at - start) % step) for row in rows.values() for at, _action in row]
            ends = [row[-1][1] for place, row in rows.items() if row and not apps[[app.desk.state.place for app in apps].index(place)].on_foot]
            beats = {place: len(row) for place, row in sorted(rows.items())}
            check(f"{kind}: everybody on the beat, and the ships' lights end on", why == "" and max(off) <= 50 and set(ends) == {"v_lights_on"}, f"{max(off)} ms off at most; presses {beats}")
        for app in apps:
            app.pressed.clear()
        ana.desk.lights("blink", 500, 30)
        time.sleep(3.2)
        ana.desk.stop_lights()
        time.sleep(1.0)
        count = [len(app.pressed) for app in apps]
        time.sleep(1.5)
        check("STOP in the middle of a rhythm: everybody ends, and nobody is in the dark", count == [len(app.pressed) for app in apps]
              and all(app.pressed[-1][1] == "v_lights_on" if not app.on_foot else len(app.pressed) % 2 == 0 for app in apps), count)
        ana.desk.press("emote_wave")
        time.sleep(0.4)
        ana.desk.press("emote_salute", step_ms=200)
        got = lambda: [(len(one.answers), {answer for _who, answer in one.answers}) for one in ana.desk.state.sent[:2]]  # noqa: E731
        check("two orders in a row, and the answers of both from everybody", wait(lambda: got() == [(len(others), {"OK"})] * 2, 14), got())
        others[0].desk.follow(False)
        time.sleep(0.2)
        why, rows = do("without one", lambda: ana.desk.press("emote_bow"), 2.6)
        check("one stops: the rest do it, and that one does not", sum(bool(row) for row in rows.values()) == len(apps) - 1 and not others[0].pressed, {place: len(row) for place, row in rows.items()})
        refused = collections.Counter()
        for app in apps:
            refused.update({reason: n for reason, n in app.desk._reader.refused.items() if n})
        check("no good order was refused by anybody", not refused, dict(refused))
        everything = sorted(when for app in apps for when, _kind in app.sent)
        cost = 1  # ours counts what comes in
        worst = max(sum(1 for other in everything if 0 <= other - at < 1.0) for at in everything) * cost
        at = max(everything, key=lambda at: sum(1 for other in everything if 0 <= other - at < 1.0))
        inside = collections.Counter(kind for app in apps for when, kind in app.sent if 0 <= when - at < 1.0)
        rest = [when for when in everything if when > began + 6]
        later = max(sum(1 for other in rest if 0 <= other - one < 1.0) for one in rest) * cost
        print(f"     the worst second begins {at - began:.1f} s after the start: {dict(inside)}; after the first six, the worst is {later}", flush=True)
        settled = [at for at in everything if at > began + 10]
        average = len(settled) * cost / (settled[-1] - settled[0])
        kinds = collections.Counter(kind for app in apps for _at, kind in app.sent)
        ten = max(sum(1 for other in everything if 0 <= other - one < 10.0) for one in everything) * cost / 10
        check("nobody has been cut", all(len(app.connected) == 1 for app in apps), [app.connected for app in apps])
        each = [len([when for when, kind in app.sent if kind == "player_state" and when > began + 10]) / (settled[-1] - settled[0]) for app in apps]
        check("in a fight each one's state goes out about once a second, with ten as with two", all(0.8 <= rate <= 1.35 for rate in each), [round(rate, 2) for rate in each])
        check("... which is little for the server", ten < 20, f"{average:.1f} messages a second between all on average, {ten:.1f} in the worst ten seconds, {worst} in the worst one; {dict(kinds)}")
    finally:
        going[0] = False
        closing = [threading.Thread(target=app.close) for app in apps]
        for one in closing:
            one.start()
        for one in closing:
            one.join(12)
        time.sleep(1)
        left = [g.name for g in api.list() if g.name.startswith("zz-test-")]
        if any(g == name for g in left):
            api.delete(group_id, token)
            left = [g.name for g in api.list() if g.name.startswith("zz-test-")]
            check("the group goes when the last one leaves", False, "deleted by hand")
        else:
            check("the group goes when the last one leaves", left == [], left)


try:
    main()
finally:
    if RELAY is not None:
        RELAY.stop()
failed = [name for name, ok in RESULTS if not ok]
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} passed" + (f"; FAILED: {failed}" if failed else ""))
sys.exit(1 if failed else 0)
