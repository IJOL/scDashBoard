r"""Regression tests for the realtime tester and the app's test-channel switch.

Run from the project root:  .venv\Scripts\python.exe tests\test_realtime_tester.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. the app's test-channel switch -------------------------------------------------
# 2026-12-19 (user): test the real realtime with fake pilots without involving
# anyone else ("sin liar a nadie más"). The group's channel comes from the
# shared settings and wins over local values, so a test run needs a switch
# that beats it for that run only.
import gui  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402


class FakeConfig:
    def __init__(self, values):
        self._values = values

    def get(self, path, default=None):
        return self._values.get(path, default)


check("no switch, no test channel", gui.realtime_channel_override(["gui.py"]) is None)
check("--realtime-channel names the test channel",
      gui.realtime_channel_override(["gui.py", "--realtime-channel", "scdashboard-test"]) == "scdashboard-test")
check("the switch without a name is ignored",
      gui.realtime_channel_override(["gui.py", "--realtime-channel"]) is None
      and gui.realtime_channel_override(["gui.py", "--realtime-channel", "--other"]) is None)
group = FakeConfig({"realtime.channel": "scdashboard"})
switched = RealtimeBridge(MessageBus(), group, channel_override="scdashboard-test")
check("the test channel wins over the group's channel", switched._channel_name == "scdashboard-test")
switched._load_settings()  # every session start re-reads the settings
check("and keeps winning when the settings are re-read", switched._channel_name == "scdashboard-test")
check("without the switch the group's channel stays",
      RealtimeBridge(MessageBus(), group)._channel_name == "scdashboard")

# 2. the tester keeps any number of fake pilots changing ---------------------------
# 2026-12-19 (user): "un script que mantenga la ilusión de 2 pilotos (cualquier
# número de pilotos) conectados en shards iguales o diferentes haciendo
# cambios fake que se vean en nuestro cliente".
import realtime_tester  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402

APP_SHARD = "ptu_use1b_13459838_010"
VOCABULARY = {"FLYING", "QUANTUM", "UNDER FIRE", "MISSILE", "LANDED", "ON FOOT", "DISABLED", "DOWN"}
five = realtime_tester.pilot_states(5, t=0.0, shard_mode="mixed", app_shard=APP_SHARD)
check("any number of pilots, each with a handle of its own",
      len(five) == 5 and len({handle for handle, _ in five}) == 5)
rows = [participant_from_envelope(handle, state) for handle, state in five]
accepted = (all(row["status"] in VOCABULARY and row["location"] and row["shard"] for row in rows)
            and all(row["status"] == state["status"] and row["location"] == state["location"]
                    for row, (_, state) in zip(rows, five)))
check("every pilot sends a row the app takes as sent", accepted, "" if accepted else rows)
later = realtime_tester.pilot_states(5, t=37.0, shard_mode="mixed", app_shard=APP_SHARD)
check("the pilots keep changing over time", five != later)
statuses = {state["status"] for t in range(0, 120, 3)
            for _, state in realtime_tester.pilot_states(4, t=float(t), shard_mode="mixed", app_shard=APP_SHARD)}
check("over two minutes they go through combat, quantum, landing and on foot",
      {"UNDER FIRE", "MISSILE", "QUANTUM", "LANDED", "ON FOOT", "FLYING"} <= statuses)
same = realtime_tester.pilot_states(3, t=0.0, shard_mode="same", app_shard=APP_SHARD)
different = realtime_tester.pilot_states(3, t=0.0, shard_mode="different", app_shard=APP_SHARD)
mixed = realtime_tester.pilot_states(4, t=0.0, shard_mode="mixed", app_shard=APP_SHARD)
check("same: every pilot on the app's shard", {state["shard"] for _, state in same} == {APP_SHARD})
check("different: each pilot on a shard of its own, none the app's",
      len({state["shard"] for _, state in different}) == 3
      and APP_SHARD not in {state["shard"] for _, state in different})
check("mixed: some on the app's shard, some elsewhere",
      APP_SHARD in {state["shard"] for _, state in mixed} and len({state["shard"] for _, state in mixed}) > 1)
check("before the app is heard, 'same' uses a LIVE-style shard",
      realtime_tester.pilot_states(1, t=0.0, shard_mode="same", app_shard="")[0][1]["shard"].startswith("pub_"))

# 3. the tester never runs on the group's channel ----------------------------------
check("the group's channel is refused", realtime_tester.refuse_channel("scdashboard", "scdashboard") != "")
check("a renamed group channel is refused too", realtime_tester.refuse_channel("wing-ops", "wing-ops") != "")
check("the template's default channel is refused whatever the group uses",
      realtime_tester.refuse_channel("scdashboard", "wing-ops") != "")
check("a private test channel is allowed", realtime_tester.refuse_channel("scdashboard-test", "scdashboard") == "")

# 4. what the tester reports about the app never fails on odd messages -------------
heard = realtime_tester.parse_broadcast({"payload": {"username": "Nachito", "event_data": {
    "type": "player_state", "status": "FLYING", "location": "Nyx", "shard": APP_SHARD, "hull": 0.9}}})
check("a broadcast from the app is read",
      heard == {"sender": "Nachito", "type": "player_state", "status": "FLYING", "location": "Nyx",
                "shard": APP_SHARD, "hull": 0.9})
check("odd messages read as None, never raise",
      all(realtime_tester.parse_broadcast(odd) is None
          for odd in ("x", {"payload": "x"}, {"payload": {"event_data": []}}, {"payload": {"username": ["x"]}})))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
