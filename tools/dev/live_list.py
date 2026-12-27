"""Asks the game which actions it offers, and saves the answer. READ ONLY: it never triggers one (the
client's trigger_action is taken away before anything else). No passphrase is printed.

usage: live_list.py <tree with the ACTIONS client> <install or -> [target] [passphrase file, for tests]
"""
import collections
import json
import sys
import time
from datetime import datetime
from pathlib import Path

TREE, INSTALL = Path(sys.argv[1]).resolve(), sys.argv[2]
TARGET = sys.argv[3] if len(sys.argv) > 3 else "127.0.0.1:2942"
sys.path.insert(0, str(TREE / "src"))
from helpers.core import telemetry_client  # noqa: E402
from helpers.core.game_cfg import cfg_passphrase  # noqa: E402


def refuse(*_args, **_kwargs):
    raise RuntimeError("this script only lists")


telemetry_client.TelemetryClient.trigger_action = refuse
if len(sys.argv) > 4:
    passphrase = Path(sys.argv[4]).read_text(encoding="utf-8").strip()
else:
    passphrase = cfg_passphrase(INSTALL)
print("passphrase:", "found" if passphrase else "none in USER.cfg")

states = []
client = telemetry_client.TelemetryClient(TARGET, passphrase, on_status=lambda state, **d: states.append((state, d.get("code"))))
client.start()
actions, why = None, None
deadline = time.monotonic() + 40
while time.monotonic() < deadline and actions is None:
    if ("connected", None) in states:
        try:
            actions = client.list_actions()
        except telemetry_client.ActionCallError as exc:
            why = exc.code
            if why in ("PERMISSION_DENIED", "FAILED_PRECONDITION", "UNIMPLEMENTED"):
                break
    time.sleep(0.5)
client.stop()
print("states:", collections.Counter(states).most_common(4))
if actions is None:
    print("no list:", why)
    sys.exit(1)
out = Path(__file__).resolve().parent / f"live-actions-{datetime.now():%Y%m%d-%H%M%S}.json"
out.write_text(json.dumps(actions, indent=1), encoding="utf-8")
print(len(actions), "actions in", len({a["category"] for a in actions}), "categories,", sum(a["holdable"] for a in actions), "can be held")
for category, count in collections.Counter(a["category"] for a in actions).most_common():
    print(f"  {count:4}  {category}")
names = collections.Counter(a["name"] for a in actions)
print("names given twice:", [name for name, n in names.items() if n > 1][:20])
print("longest name:", max(names, key=len))
print("saved in", out)
