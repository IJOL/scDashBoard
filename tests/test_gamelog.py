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

from helpers.gamelog.patterns import LogParser, MissionTracker, pretty_ship  # noqa: E402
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
# Anonymized copies of the real lines of the first live window (build
# 13461600, 2026-12-18; review item 32): a kill by the local player and
# the own ship destroyed by debris. Names and GEIDs are fake; the shape
# is the real one.
KILL_LINE = ('<2026-12-18T20:48:34.339Z> [Notice] <Vehicle Destroyed> '
             "Vehicle 'AEGS_Retaliator_PU_AI_CRIM_111' [111] "
             "class 'AEGS_Retaliator_PU_AI_CRIM' (owner player [0], driver [0]) "
             "destroyed: reason [Combat] level [0] -> [2] flags [4066] "
             "killer 'TestPilot' [999] authority [0] [Team_CGP4][Vehicle]")
LOST_LINE = ('<2026-12-18T20:48:36.708Z> [Notice] <Vehicle Destroyed> '
             "Vehicle 'MRAI_Guardian_112' [112] class 'MRAI_Guardian' "
             "(owner player [999], driver [0]) destroyed: reason [Collision] "
             "level [0] -> [2] flags [4066] killer 'SCItem_Debris_112' [333] "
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
check("kill when own GEID is the killer", parser.feed(KILL_LINE) == [("kill", "Retaliator")])
check("debris wreck reads as a crash, not an entity name",
      parser.feed(LOST_LINE) == [("ship_destroyed", "Guardian crashed")])
check("collision by a non-debris entity keeps the readable name",
      parser.feed(LOST_LINE.replace("SCItem_Debris_112", "SCItem_Rock_123"))
      == [("ship_destroyed", "Guardian by SCItem_Rock")])
check("collision by a player name keeps the name",
      parser.feed(LOST_LINE.replace("SCItem_Debris_112", "Enemy"))
      == [("ship_destroyed", "Guardian by Enemy")])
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


class FakeEnv:
    """Stands in for GameEnvironment: the Game.log path it resolves."""

    def __init__(self, path):
        self.path = Path(path)

    def game_log_path(self):
        return self.path


class FakeConfig:
    def get(self, key, default=None):
        return default


with tempfile.TemporaryDirectory() as tmp:
    log_path = Path(tmp) / "Game.log"
    bus = FakeBus()
    service = GameLogService(bus, FakeConfig(), FakeEnv(log_path))
    service.poll()  # nothing there yet: no crash
    check("missing file publishes nothing", bus.published == [])

    log_path.write_text(GEID_LINE + "\n", encoding="utf-8")
    service.poll()
    check("startup does not replay the existing log", bus.published == [])
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(KILL_LINE + "\n")
    service.poll()
    check("tail publishes events appended after startup",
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

# 2b. service robustness: bad lines, cp1252 names, restarts ---------------------

with tempfile.TemporaryDirectory() as tmp:
    bus = FakeBus()
    bad_path = Path(tmp) / "Bad.log"
    bad_marker = ('<t> [Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: '
                  'missionId [bbbb], generator name [G], contract [C], contractDefinitionId[d], '
                  'objectiveId [o], markerEntityId [1], zoneHostId [2], '
                  'position [x: 1e, y: 2, z: 3] [Team_MissionFeatures][Missions]')
    bad_path.write_text(GEID_LINE + "\n", encoding="utf-8")
    bad_service = GameLogService(bus, FakeConfig(), FakeEnv(bad_path))
    bad_service.poll()  # prime
    owned_bad = OWNED_LINE.replace("aaaa-1111", "bbbb")  # references the broken marker
    with open(bad_path, "a", encoding="utf-8") as handle:
        handle.write(bad_marker + "\n" + owned_bad + "\n" + GRANTED_LINE + "\n")
    bad_service.poll()
    check("a bad line does not lose the chunk",
          [k["kind"] for _c, k in bus.published] == ["hangar_granted"])

    bus = FakeBus()
    cp_path = Path(tmp) / "Cp1252.log"
    cp_path.write_text(GEID_LINE + "\n", encoding="utf-8")
    cp_service = GameLogService(bus, FakeConfig(), FakeEnv(cp_path))
    cp_service.poll()  # prime: own geid 999
    lost_line = ("<t> [Notice] <Vehicle Destroyed> Vehicle 'X_1' [1] class 'DRAK_Corsair' "
                 "(owner player [999], driver [0]) destroyed: reason [C] level [0] -> [2] "
                 "flags [4066] killer 'Jos\xe9' [333] authority [0] [T][V]").encode("cp1252")
    with open(cp_path, "ab") as handle:
        handle.write(lost_line + b"\n")
    cp_service.poll()
    check("cp1252 names survive decoding",
          [k["text"] for _c, k in bus.published] == ["Corsair by Jos\u00e9"])

    bus = FakeBus()
    restart_path = Path(tmp) / "Restart.log"
    head_a = '<2026-12-09T19:00:00.000Z> session aaa starts here\n'
    head_b = '<2026-12-09T20:00:00.000Z> session bbb starts here\n'
    restart_path.write_text(head_a + GEID_LINE + "\n" + KILL_LINE + "\n", encoding="utf-8")
    restart_service = GameLogService(bus, FakeConfig(), FakeEnv(restart_path))
    restart_service.poll()  # prime session a
    # Restart: a new log, already larger than the old offset.
    restart_path.write_text(
        head_b + GEID_LINE + "\n" + KILL_LINE + "\n" + "x" * 100 + "\n", encoding="utf-8")
    restart_service.poll()
    check("restart detected by the head line even when the log grew",
          [k["kind"] for _c, k in bus.published] == ["kill"])

    # Switching game (PTU -> LIVE) moves the tail to the other install's
    # Game.log and reads it from its start, even when nothing else (head,
    # size) would tell the two files apart.
    bus = FakeBus()
    first = Path(tmp) / "First.log"
    second = Path(tmp) / "Second.log"
    # Same head, and the second log is larger: neither the head check nor
    # the shrinking-size check fires, and its kill sits before the first
    # log's offset, so only an explicit reset on the switch publishes it.
    first.write_text(head_a + GEID_LINE + "\n" + "y" * 400 + "\n", encoding="utf-8")
    second.write_text(head_a + GEID_LINE + "\n" + KILL_LINE + "\n" + "z" * 800 + "\n",
                      encoding="utf-8")
    switch_env = FakeEnv(first)
    switch_service = GameLogService(bus, FakeConfig(), switch_env)
    switch_service.poll()  # prime on the first install
    switch_env.path = second
    switch_service.poll()
    check("switching install tails the other Game.log from its start",
          [k["kind"] for c, k in bus.published if c == "gamelog.event"] == ["kill"])

# 2c. ownership first: a crash is not a kill (review item 19) -------------------

parser = LogParser()
parser.feed(GEID_LINE)
self_line = KILL_LINE.replace("(owner player [0]", "(owner player [999]")
check("own ship destroyed by crash is not a kill",
      parser.feed(self_line) == [("ship_destroyed", "Retaliator by TestPilot")])

# 2d. mission notifications: accurate objective list with dedup -----------------
# Shapes verified against 5.0 PTU logs; the game re-notifies the contract and
# its objectives when progress changes, so dedup must swallow those dumps.

CONTRACT_LINE = ('<t> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  Cease and Desist - (Test Giver): " [40] '
                 'to queue. New queue size: 1, MissionId: [aaaa-1111], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]')
OBJECTIVE_LINE = ('<t> [Notice] <SHUDEvent_OnNotification> Added notification "New Objective: Go to Campsite: " [41] '
                  'to queue. New queue size: 2, MissionId: [aaaa-1111], ObjectiveId: [obj-1] [Team_CoreGameplayFeatures][Missions][Comms]')
OBJECTIVE_LINE_2 = ('<t> [Notice] <SHUDEvent_OnNotification> Added notification "New Objective: Locate and Destroy Supplies: " [45] '
                    'to queue. New queue size: 7, MissionId: [aaaa-1111], ObjectiveId: [obj-2] [Team_CoreGameplayFeatures][Missions][Comms]')
COMPLETE_LINE = '<t> [Notice] <SHUDEvent_OnNotification> Added notification "Objective Complete: Go to Campsite'

missions = MissionTracker()
check("contract accepted sets the mission",
      missions.feed(CONTRACT_LINE) == [("contract_accepted", "Cease and Desist - (Test Giver)")])
check("objective announced", missions.feed(OBJECTIVE_LINE) == [("objective_new", "Go to Campsite")])
check("re-notified objective is ignored", missions.feed(OBJECTIVE_LINE) == [])
check("second objective", missions.feed(OBJECTIVE_LINE_2) == [("objective_new", "Locate and Destroy Supplies")])
check("objective complete marks it", missions.feed(COMPLETE_LINE) == [("objective_complete", "Go to Campsite")])
check("re-notified completion is ignored", missions.feed(COMPLETE_LINE) == [])
check("re-notified contract keeps the mission",
      missions.feed(CONTRACT_LINE) == []
      and missions.snapshot()["objectives"] == [["Go to Campsite", True], ["Locate and Destroy Supplies", False]])

with tempfile.TemporaryDirectory() as tmp:
    mission_path = Path(tmp) / "Mission.log"
    bus = FakeBus()
    mission_path.write_text(CONTRACT_LINE + "\n" + OBJECTIVE_LINE + "\n", encoding="utf-8")
    mission_service = GameLogService(bus, FakeConfig(), FakeEnv(mission_path))
    mission_service.poll()  # prime: no events, but the snapshot is state
    check("prime publishes no events",
          [k for c, k in bus.published if c == "gamelog.event"] == [])
    snapshots = [k for c, k in bus.published if c == "gamelog.mission"]
    check("prime publishes the mission snapshot",
          len(snapshots) == 1 and snapshots[0]["title"] == "Cease and Desist - (Test Giver)")
    bus.published.clear()
    with open(mission_path, "a", encoding="utf-8") as handle:
        handle.write(COMPLETE_LINE + "\n")
    mission_service.poll()
    check("completion publishes its event",
          [k["kind"] for c, k in bus.published if c == "gamelog.event"] == ["objective_complete"])
    snapshots = [k for c, k in bus.published if c == "gamelog.mission"]
    check("completion republishes the snapshot",
          len(snapshots) == 1 and snapshots[0]["objectives"][0] == ["Go to Campsite", True])
    check("whoever asks what the log says gets that snapshot too (2026-12-30)",
          mission_service.seen().get("mission") == snapshots[0], mission_service.seen())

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