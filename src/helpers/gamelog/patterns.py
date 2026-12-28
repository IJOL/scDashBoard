"""Game.log residual patterns: what the telemetry API does not cover.

Scope decision of 2026-12-18 (user): the telemetry API covers almost
everything the panel and the realtime layer need — shard (GameDebugInfo,
with the Debug Info option on), zones and armistice (ActorState.location),
contracts and missions (tracked_contract), performance and network,
events (spawn/dead/respawn/seat) — so the Game.log analyzer is reduced to
the residual patterns only:

- vehicle kills: victim class and killer (name and GEID);
- own ship destroyed: victim class and killer;
- hangar queue and hangar request completed;
- mission objective markers: contract name and position, attributed to
  the local player.

Payments are NOT in the list: no payment line appears in any 5.0 PTU log
available on this machine as of 2026-12-18 (checked by grep over the
current log and the rotated backups), so no verified pattern can be
written for them.

Every pattern below was verified against Star Citizen Alpha 5.0 PTU logs
(builds 13359551 of 2026-12-05 and 13371922/13381898 of 2026-12-08/09),
per the evidence scope rule. SCLogAnalyzer's regexes are deliberately not
reused: none of them match current builds.

User decision of 2026-12-18: the logs that exist on this machine are not
to be used as a basis for decisions — the final patch's log will differ.
Re-verify every pattern against the final patch's log (and re-check the
absence of payments) before relying on the analyzer. The kill path in
particular has never been seen on a real log (review item 21): verify it
on the first real kill; the anonymized capture kept as a test fixture is
KILL_LINE in tests/test_gamelog.py.
"""

import re

# The local player's GEID, taken from the first line that carries it.
GEID = re.compile(r"playerGEID=(\d+)")

# HUD notifications; the text may continue on following lines, so capture
# up to the first quote or newline.
NOTE = re.compile(r'<SHUDEvent_OnNotification> Added notification "([^"\n]*)')

# <Vehicle Destroyed> Vehicle '<name>' [<eid>] class '<cls>' (owner player
# [<geid>], driver [N]) destroyed: reason [...] level [...] -> [...] flags
# [...] killer '<name>' [<geid>] authority [N] [Team_CGP4][Vehicle]
WRECK = re.compile(
    r"<Vehicle Destroyed> Vehicle '[^']*' \[\d+\] class '([^']*)'"
    r" \(owner player \[(\d+)\].*?reason \[([^\]]*)\].*?killer '([^']*)' \[(\d+)\]"
)


def readable_killer(name: str) -> str:
    """A killer name fit for an event line (review item 38).

    Internal entity names never reach the panel: debris collapses to
    "debris" and trailing entity digits are dropped.
    """
    if name.startswith("SCItem_Debris"):
        return "debris"
    return re.sub(r"_\d+$", "", name)

# <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker:
# missionId [...], generator name [...], contract [...], contractDefinitionId
# [...], objectiveId [...], markerEntityId [...], zoneHostId [...],
# position [x: .., y: .., z: ..] [Team_MissionFeatures][Missions]
MARKER = re.compile(
    r"<CLocalMissionPhaseMarker::CreateMarker> Creating objective marker:"
    r" missionId \[([^\]]+)\].*?contract \[([^\]]*)\].*?"
    r"position \[x: ([-\d.eE+]+), y: ([-\d.eE+]+), z: ([-\d.eE+]+)\]"
)

# ... - Added to DataBank of Player: <name>[<geid>] - ZonePos: x: .., y: ..,
# z: .., missionId[...], objectiveId[...] [Team_MissionFeatures][Missions]
MARKER_OWNED = re.compile(
    r"<CObjectiveMarkerComponent::AddToPlayerDataBank>.*?"
    r"Added to DataBank of Player: [^[]*\[(\d+)\].*?missionId\[([^\]]+)\]"
)

HANGAR_QUEUE = "Joined hangar queue"
HANGAR_GRANTED = "Hangar Request Completed"

# Mission notifications, verified against 5.0 PTU logs (builds 13359551 and
# 13371922). The game RE-NOTIFIES the contract and its objectives when
# progress changes (a queue dump repeats contract accepted and objectives
# with the same or new ObjectiveIds), so dedup is by objective text within
# the current mission and by mission id for the contract.
CONTRACT = re.compile(r'Added notification "Contract Accepted:\s*(.+?)\s*:\s*"')
CONTRACT_MISSION = re.compile(r"MissionId: \[([0-9a-fA-F-]+)\]")
OBJECTIVE = re.compile(r'Added notification "New Objective:\s*(.+?)\s*:\s*"')
OBJECTIVE_COMPLETE = re.compile(r'Added notification "Objective Complete:\s*(.+?)\s*$')


def pretty_ship(class_name: str) -> str:
    """DRAK_Corsair -> Corsair; AVENGER TITAN stays as the schema spells it."""
    cls = re.sub(r"_PU_AI_.*$|_GS$|_\d+$", "", class_name or "")
    return " ".join(cls.split("_")[1:]) if "_" in cls else cls


class MissionTracker:
    """Mission state from the log notifications: the accurate objective list.

    Telemetry only exposes the tracked contract's title, its current
    objective and counts; the log notifications carry every objective text
    and its completion, which is what the main window's mission box shows.
    Mission end is NOT taken from the log (no MissionEnded line existed in
    the PTU's 5.0 logs; LIVE has one, which contracts.py reads): the caller clears the snapshot when telemetry
    says the contract is gone.
    """

    def __init__(self):
        self.mission = None  # {"title": str, "objectives": [[text, done], ...]}
        self._mission_id = None
        self._seen_texts = set()
        self._seen_completed = set()

    def reset(self):
        self.mission = None
        self._mission_id = None
        self._seen_texts = set()
        self._seen_completed = set()

    def feed(self, line: str):
        """Return the list of (kind, text) events this line produces."""
        contract = CONTRACT.search(line)
        if contract:
            mission_id = CONTRACT_MISSION.search(line)
            mission_id = mission_id[1] if mission_id else None
            if mission_id == self._mission_id:
                return []  # re-notification of the contract already tracked
            self._mission_id = mission_id
            self.mission = {"title": contract[1], "objectives": []}
            self._seen_texts = set()
            self._seen_completed = set()
            return [("contract_accepted", contract[1])]

        objective = OBJECTIVE.search(line)
        if objective:
            text = objective[1]
            if text in self._seen_texts:
                return []  # re-notification dump
            self._seen_texts.add(text)
            if self.mission is not None:
                self.mission["objectives"].append([text, False])
            return [("objective_new", text)]

        complete = OBJECTIVE_COMPLETE.search(line)
        if complete:
            text = complete[1]
            key = (self._mission_id, text)
            if key in self._seen_completed:
                return []
            self._seen_completed.add(key)
            if self.mission is not None:
                for entry in self.mission["objectives"]:
                    if entry[0] == text:
                        entry[1] = True
                        break
                else:
                    self.mission["objectives"].append([text, True])
            return [("objective_complete", text)]

        return []

    def snapshot(self):
        """A plain dict for the bus, or None when no mission is tracked."""
        if self.mission is None:
            return None
        return {
            "title": self.mission["title"],
            "objectives": [list(entry) for entry in self.mission["objectives"]],
        }


class LogParser:
    """Stateful line parser: own GEID and seen markers enable attribution."""

    def __init__(self):
        self.geid = None
        self._markers = {}  # missionId -> (contract, x, y, z)

    def reset(self):
        self.geid = None
        self._markers = {}

    def feed(self, line: str):
        """Return the list of (kind, text) events this line produces."""
        if self.geid is None:
            found = GEID.search(line)
            self.geid = found[1] if found else None

        events = []
        note = NOTE.search(line)
        if note:
            text = note[1].strip().rstrip(":").strip()
            if text.startswith(HANGAR_QUEUE):
                events.append(("hangar_queue", "Hangar queue"))
            elif text.startswith(HANGAR_GRANTED):
                events.append(("hangar_granted", "Hangar assigned"))

        wreck = WRECK.search(line)
        if wreck and self.geid:
            victim = pretty_ship(wreck[1])
            reason, killer = wreck[3], wreck[4]
            # Ownership first: a crash where the killer GEID is also the
            # owner GEID must not count as a kill (review item 19).
            if wreck[2] == self.geid:
                killer_text = readable_killer(killer)
                if reason == "Collision" and killer_text == "debris":
                    events.append(("ship_destroyed", f"{victim} crashed"))
                else:
                    events.append(("ship_destroyed", f"{victim} by {killer_text}"))
            elif wreck[5] == self.geid:
                events.append(("kill", victim))

        marker = MARKER.search(line)
        if marker:
            self._markers[marker[1]] = (marker[2], marker[3], marker[4], marker[5])
            if len(self._markers) > 64:
                oldest = next(iter(self._markers))
                del self._markers[oldest]

        owned = MARKER_OWNED.search(line)
        if owned and self.geid and owned[1] == self.geid:
            seen = self._markers.get(owned[2])
            if seen:
                contract, x, y, z = seen
                events.append((
                    "marker",
                    f"{contract} @ {float(x):.0f} {float(y):.0f} {float(z):.0f}",
                ))
        return events