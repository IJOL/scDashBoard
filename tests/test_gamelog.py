r"""Regression tests for the Game.log residual analyzer.

Run from the project root:  .venv\Scripts\python.exe tests\test_gamelog.py

The sample lines keep the exact shape verified against 5.0 PTU logs
(builds 13359551 and 13371922/13381898, see patterns.py) with fake names
and GEIDs, so no game data lands in the repository. Covers the parser
(kill, own ship destroyed, hangar queue and request, markers attributed
to the local player), the tailing service (offsets, new lines, rotation)
and the tracker merge of external events.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.gamelog.patterns import LogParser, pretty_ship  # noqa: E402
from helpers.gamelog.service import GameLogService  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


GEID_LINE = ('<2026-12-05T08:00:00.000Z> [Notice] <Expect Incoming Connection> '
             'session=abc node_id=00 nickname="TestPilot" playerGEID=999 '
             '[Team_Network][Network][Gateway]')
KILL_LINE = ('<2026-12-09T19:19:07.168Z> [Notice] <Vehicle Destroyed> '
             "Vehicle 'DRAK_Corsair_111' [111] class 'DRAK_Corsair' "
             "(owner player [222], driver [0]) destroyed: reason [Collision] "
             "level [0] -> [2] flags [4066] killer 'TestPilot' [999] "
             "authority [0] [Team_CGP4][Vehicle]")
LOST_LINE = ('<2026-12-09T19:19:07.168Z> [Notice] <Vehicle Destroyed> '
             "Vehicle 'DRAK_Corsair_111' [111] class 'DRAK_Corsair' "
             "(owner player [999], driver [0]) destroyed: reason [Collision] "
             "level [0] -> [2] flags [4066] killer 'Enemy' [333] "
             "authority [0] [Team_CGP4][Vehicle]")
QUEUE_LINE = ('<2026-12-05T08:01:11.762Z> [Notice] <SHUDEvent_OnNotification> '
              'Added notification "Joined hangar queue.')
QUEUE_CONT = '<2026-12-05T08:01:11.763Z>    "Joined hangar queue.'
GRANTED_LINE = ('<2026-12-05T08:02:40.478Z> [Notice] <SHUDEvent_OnNotification> '
                'Added notification "Hangar Request Completed: " [28] to queue. '
                'New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], '
                'ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]')
MARKER_LINE = ('<2026-12-05T08:18:52.162Z> [Notice] <CLocalMissionPhaseMarker::CreateMarker> '
               'Creating objective marker: missionId [aaaa-1111], generator name [Gen], '
               'contract [CB_Test_Contract], contractDefinitionId[def], objectiveId [obj1], '
               'markerEntityId [15278], zoneHostId [900], '
               'position [x: 789554.431765, y: 72959.589510, z: 610664.995814] '
               '[Team_MissionFeatures][Missions]')
OWNED_LINE = ('<2026-12-05T08:18:52.180Z> [Notice] <CObjectiveMarkerComponent::AddToPlayerDataBank> '
              'MissionObjectiveMarker_15278[15278] - Added to DataBank of Player: TestPilot[999] '
              '- ZonePos: x: 789554.431765, y: 72959.589510, z: 610664.995814, '
              'missionId[aaaa-1111], objectiveId[obj1] [Team_MissionFeatures][Missions]')
OTHER_LINE = OWNED_LINE.replace("TestPilot[999]", "Other[333]")

# 1. the parser on verified shapes ------------------------------------------------

parser = LogParser()
check("geid line yields nothing", parser.feed(GEID_LINE) == [])
check("kill when own GEID is the killer", parser.feed(KILL_LINE) == [("kill", "Corsair")])
check("own ship destroyed names the killer", parser.feed(LOST_LINE) == [("ship_destroyed", "Corsair by Enemy")])
check("hangar queue", parser.feed(QUEUE_LINE) == [("hangar_queue", "Hangar queue")])
check("notification continuation line yields nothing", parser.feed(QUEUE_CONT) == [])
check("hangar request completed", parser.feed(GRANTED_LINE) == [("hangar_granted", "Hangar assigned")])
check("marker create stores the mission", parser.feed(MARKER_LINE) == [])
check("own marker publishes contract and position",
      parser.feed(OWNED_LINE) == [("marker", "CB_Test_Contract @ 789554 72960 610665")])
check("someone else's marker yields nothing", parser.feed(OTHER_LINE) == [])
check("pretty ship", pretty_ship("DRAK_Corsair") == "Corsair" and pretty_ship("AEGS_Avenger_Titan") == "Avenger Titan")

# 2. the tailing service ----------------------------------------------------------

class FakeBus:
    def __init__(self):
        self.published = []

    def publish(self, channel, content, *args, **kwargs):
        self.published.append((channel, content))


class FakeConfig:
    def __init__(self, path):
        self._path = str(path)

    def get(self, key, default=None):
        return self._path if key == "gamelog.path" else default


with tempfile.TemporaryDirectory() as tmp:
    log_path = Path(tmp) / "Game.log"
    bus = FakeBus()
    service = GameLogService(bus, FakeConfig(log_path))
    service.poll()  # nothing there yet: no crash
    check("missing file publishes nothing", bus.published == [])

    log_path.write_text(GEID_LINE + "\n" + KILL_LINE + "\n", encoding="utf-8")
    service.poll()
    check("tail publishes the kill",
          [(c, k["kind"]) for c, k in bus.published] == [("gamelog.event", "kill")])

    bus.published.clear()
    service.poll()
    check("no new lines, no new events", bus.published == [])

    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(GRANTED_LINE + "\n")
    service.poll()
    check("appended line publishes only its event",
          [k["kind"] for _c, k in bus.published] == ["hangar_granted"])

    bus.published.clear()
    log_path.write_text(GEID_LINE + "\n", encoding="utf-8")  # rotation: smaller size
    service.poll()
    check("rotation re-reads from the start without publishing", bus.published == [])
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(KILL_LINE + "\n")
    service.poll()
    check("after rotation the tail keeps working",
          [k["kind"] for _c, k in bus.published] == ["kill"])

# 3. the tracker merges external events -------------------------------------------

tracker = Tracker()
frame = {
    "header": {"sequence": "1"},
    "game": {"state": "GAME_STATE_IN_GAME"},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "TestPilot"}},
    "vehicle": {"state": {"class_name": "DRAK_Corsair", "health": 1.0,
                          "shields": {"faces": [1.0]}, "power": {"powerplants": True}}},
}
tracker.add_event("kill", "Corsair", 0.5)
state = tracker.update(frame, 1.0)
check("external event shows up newest-first", state.events and state.events[0][1] == "kill")
tracker.add_event("kill", "Old", 0.0)
state = tracker.update(frame, 10.0)
check("external events age out", all(e[1] != "Old" for e in state.events))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")