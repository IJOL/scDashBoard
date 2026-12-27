"""The made-up pilots with their places (tools/realtime_tester.py) in a private group on the real server, and an app that hears
them: its bridge, its membership and its overlay on a made-up window, with the map open. It tells what the map marks and which
lines come, and calls a meeting of its own. The group goes when they leave. Prints no key, password, channel nor address.

usage: live_places.py <tree> <atlas> [<seconds>]      (the atlas that the app has made, atlas/LIVE.json; 95 s hold two meetings)
"""
import asyncio
import copy
import secrets
import sys
import tempfile
import threading
import time
import types
import uuid
from pathlib import Path

HERE, TREE, ATLAS, SECONDS = Path(__file__).resolve().parent, Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 95.0
URL, KEY = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
sys.path[:0] = [str(TREE / part) for part in ("tools", "tests", "packages/wxhud/src", "src")]


class Clean:
    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        return self._stream.write(text.replace(KEY, "<key>").replace(URL, "<address>"))

    def __getattr__(self, name):
        return getattr(self._stream, name)


sys.stdout, sys.stderr = Clean(sys.stdout), Clean(sys.stderr)

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-live-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

import overlay_fakes  # noqa: E402
import realtime_tester as tester  # noqa: E402
from helpers.atlas.atlas import Atlas  # noqa: E402
from helpers.atlas.spots import Finder  # noqa: E402
from helpers.core.channels import FRAME_CHANNEL, PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime import bridge as bridge_module  # noqa: E402
from helpers.realtime.groups import GroupsApi  # noqa: E402
from helpers.realtime.orders import new_keys  # noqa: E402
from helpers.services.meeting import Meeting  # noqa: E402

bridge_module.refresh_shared = lambda _config: "defaults"
FRAME = copy.deepcopy(overlay_fakes.FRAME)
FRAME["actor"]["state"].update(player_name="Demo_Pilot", location={"hierarchy": [{"id": "StantonStar", "display_name": "Stanton"}]})
FRAME["actor"]["state"].pop("tracked_contract")


def main():
    finder, api = Finder(Atlas.load(ATLAS)), GroupsApi(URL, KEY)
    name, password, me = f"zz-test-orders-{secrets.token_hex(3)}", secrets.token_hex(8), uuid.uuid4().hex
    group_id, _channel, token = api.create(name, True, password, me, "Demo_Pilot", new_keys()[1])
    bus, mine, rows, states, failed = MessageBus(), Meeting(), [], [], []
    bus.start()
    bus.subscribe(PARTICIPANTS_CHANNEL, lambda message: rows.append(message.content))
    bus.subscribe(REALTIME_STATUS_CHANNEL, lambda message: states.append(message.content.get("state")))
    config = overlay_fakes.Config({"realtime.server_key": KEY, "realtime.server_url": URL, "realtime.member_id": me, "realtime.username": "Demo_Pilot", "realtime.broadcast_interval_s": 1.0,
                                   "realtime.group": {"id": group_id, "name": name, "private": True, "password": password}})
    bridge = bridge_module.RealtimeBridge(bus, config, places=lambda: finder, meeting=mine)
    made, _config, _mouse = overlay_fakes.overlay(places=lambda: finder, meeting=mine, pilots=0, overlay_map=True)
    try:
        bridge.start()
        bus.publish(FRAME_CHANNEL, overlay_fakes.fresh(FRAME))
        end = time.monotonic() + 20
        while "connected" not in states and time.monotonic() < end:
            time.sleep(0.05)
        print("in the group:", "connected" in states, "| it can call a meeting:", mine.allowed, flush=True)
        places, planet = tester.planet_from(ATLAS)
        args = types.SimpleNamespace(pilots=5, shards="mixed", channel="", seconds=SECONDS, malformed=False, talk=False, group=name, print_every=1e9)
        settings = {"url": URL, "key": KEY, "event": "scdashboard-event", "group_channel": "scdashboard", "interval": 1.0, "heartbeat": 20.0, "places": places, "planet": planet,
                    "new_api": lambda: GroupsApi(URL, KEY), "group": tester.find_group(api.list(), name), "password": password}
        stats = {"sent": 0, "received": 0, "odd": 0, "malformed": 0, "orders": 0, "senders": {}, "online": set()}

        def pilots():
            try:
                asyncio.run(tester.run(args, settings, stats))
            except Exception as exc:
                failed.append(f"{type(exc).__name__}: {exc}")

        thread = threading.Thread(target=pilots, daemon=True)
        thread.start()
        began, line, marks = time.monotonic(), None, None
        while thread.is_alive():
            frame = overlay_fakes.fresh(FRAME)
            bus.publish(FRAME_CHANNEL, frame)
            if rows:
                made.set_participants(rows[-1])
            made._on_frame(frame)
            made._on_tick()
            S, t = made._state, time.monotonic() - began
            now = [f"{mark.kind} {mark.name}" for mark, _km in S.map.rows]
            if now != marks:
                marks = now
                print(f"{t:5.1f} s  {S.map.title}: {marks}; not here: {list(S.map.elsewhere)}", flush=True)
            if S.meet_lines and S.meet_lines[-1] != line:
                line = S.meet_lines[-1]
                print(f"{t:5.1f} s  a line: {line.handle}: {line.text}", flush=True)
            if t > SECONDS / 2 and mine.meet is None:
                mine.set(places[-1])
            time.sleep(0.1)
        print("the pilots:", failed or "left by themselves", {key: stats[key] for key in ("sent", "received", "odd")})
    finally:
        bridge.stop(leave_group=True)
        bus.stop()
        time.sleep(1)
        if any(one.name == name for one in api.list()):
            api.delete(group_id, token)
            print("the group had to be deleted by hand")
        else:
            print("the group went with the last one")


main()
