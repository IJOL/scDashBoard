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
    r" \(owner player \[(\d+)\].*?killer '([^']*)' \[(\d+)\]"
)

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


def pretty_ship(class_name: str) -> str:
    """DRAK_Corsair -> Corsair; AVENGER TITAN stays as the schema spells it."""
    cls = re.sub(r"_PU_AI_.*$|_GS$|_\d+$", "", class_name or "")
    return " ".join(cls.split("_")[1:]) if "_" in cls else cls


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
            # Ownership first: a crash where the killer GEID is also the
            # owner GEID must not count as a kill (review item 19).
            if wreck[2] == self.geid:
                events.append(("ship_destroyed", f"{victim} by {wreck[3]}"))
            elif wreck[4] == self.geid:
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