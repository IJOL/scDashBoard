"""The Game.log's lines as events, the way that SCLogAnalyzer reads it: one table of patterns with
a name, whose groups have a name too; one detector that says of each line which one it is; and
readers that hear the events and never see a line (helmet.py, contracts.py).

As there, what tells the state of the game goes first and keeps nothing from the rest: its mode
(`mode_start`, `mode_end`) and who the player is (`player`). Of the others a line is only one, the
first of the table that it fits. Its two patterns of the mode hold in the logs of LIVE 5.0; those of
its events are of other versions, and these are new.

Two things are ours. Each pattern has a word that its lines must have, looked for before the
expression: nearly no line of the log is of interest, and the whole of it is read at the start.
And a notice that the game writes in two lines is put together before it is told.

A patch that changes a line is mended here, in its row of the table.
"""

import calendar
import re
import time

# name: (what the line must have, the expression)
STATE = {
    "mode_start": ("<Context Establisher Done>", re.compile(
        r'<Context Establisher Done> establisher="(?P<establisher>[^"]*)" runningTime=[\d.]+ map="(?P<map>[^"]*)" gamerules="(?P<gamerules>[^"]*)"')),
    "mode_end": ("<Channel Disconnected>", re.compile(
        r'<Channel Disconnected> cause=(?P<cause>\d+) reason=".*?" .*?gamerules="(?P<gamerules>[^"]*)"')),
    "player": ("playerGEID=", re.compile(r'(?:nickname="(?P<nickname>[^"]*)" )?playerGEID=(?P<player_id>\d+)')),
}
PATTERNS = {
    "attachment": ("<AttachmentReceived>", re.compile(
        r"<AttachmentReceived> Player\[(?P<player>[^\]]*)\] Attachment\[[^\]]*, (?P<item>[^,\]]*), (?P<item_id>\d+)\] Status\[(?P<status>\w+)\] Port\[(?P<port>[^\]]+)\]")),
    "item_stored": ("<StoreItem>", re.compile(r"<StoreItem>.*?\[(?P<item_id>\d+)\] by '(?P<player>[^']*)'")),
    "notification": ("<SHUDEvent_OnNotification>", re.compile(
        r'Added notification "(?P<message>.*)" \[\d+\] to queue\..*?MissionId: \[(?P<mission_id>[0-9a-fA-F-]{36})\], ObjectiveId: \[(?P<objective_id>[^\]]*)\]', re.S)),
    "objective_state": ("<ObjectiveUpserted>", re.compile(
        r"mission_id (?P<mission_id>\S+) - objective_id (?P<objective_id>\S+) - state MISSION_OBJECTIVE_STATE_(?P<state>\w+)")),
    "mission_ended": ("<MissionEnded>", re.compile(r"mission_id (?P<mission_id>\S+) - mission_state MISSION_STATE_(?P<state>\w+)")),
    "mission_closed": ("<EndMission>", re.compile(
        r"MissionId\[(?P<mission_id>[^\]]*)\].*?PlayerId\[(?P<player_id>\d+)\] CompletionType\[(?P<state>\w+)\]")),
    "player_left": ("<PlayerLeft>", re.compile(r"mission_id (?P<mission_id>\S+) - player_id (?P<player_id>\d+)")),
    "mission_contract": ("MissionStartCommsNotification>", re.compile(
        r"ContractId: \[(?P<contract_id>[0-9a-fA-F-]{36})\]\. MissionId: (?P<mission_id>[0-9a-fA-F-]{36})")),
}

# Any of those words. They stand after the time and "[Notice] ", but for the player's.
TAGS = tuple(word for word, _pattern in (*STATE.values(), *PATTERNS.values()) if word.startswith("<"))
OTHERS = tuple(word for word, _pattern in (*STATE.values(), *PATTERNS.values()) if not word.startswith("<"))
STAMP = re.compile(r"^<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[^>]*>\s?")
NOTICE_BEGINS, NOTICE_ENDS, NEW_LINE = 'Added notification "', "] to queue.", "[Notice]"
CUT_MOST = 3000  # characters of a notice in pieces; one that goes on is not one


def moment(line) -> float:
    """The line's own time in unix seconds, or now's when it has none."""
    found = STAMP.match(line)
    try:
        return float(calendar.timegm(time.strptime(found[1], "%Y-%m-%dT%H:%M:%S"))) if found else time.time()
    except ValueError:
        return time.time()


def of_interest(line) -> bool:
    """Whether a line can be one of the table: nearly none is, and this is all that they cost."""
    at = line.find("] <", 0, 60)  # <time> [Notice] <Tag>
    return (at >= 0 and line.startswith(TAGS, at + 2)) or any(word in line for word in OTHERS)


class Detector:
    """`detect(line)` gives the events of a line, [(name, data)]: `data` has the groups of its
    pattern and `at`, when it happened."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._cut = None  # a notice that has not ended yet

    def detect(self, line) -> list:
        if self._cut is None and not of_interest(line):
            return []
        line = self._whole(line)
        if not line:
            return []
        events = [event for event in (self._try(name, *row, line) for name, row in STATE.items()) if event]
        for name, row in PATTERNS.items():
            event = self._try(name, *row, line)
            if event:
                events.append(event)
                break
        return events

    @staticmethod
    def _try(name, word, pattern, line):
        found = pattern.search(line) if word in line else None
        return (name, {**found.groupdict(), "at": moment(line)}) if found else None

    def _whole(self, line):
        """The line, or the notice that it ends; None while one goes on."""
        if self._cut is not None:
            if NEW_LINE in line or len(self._cut) > CUT_MOST:
                self._cut = None  # it never ended: what comes is another thing
            else:
                self._cut += " " + STAMP.sub("", line)
                if NOTICE_ENDS not in self._cut:
                    return None
                line, self._cut = self._cut, None
                return line
        if NOTICE_BEGINS in line and NOTICE_ENDS not in line:
            self._cut = line.rstrip("\r")
            return None
        return line
