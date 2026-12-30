r"""What only the Game.log says for the web panel: the helmet and every accepted contract.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_log_readers.py

Plan 2026-12-28-web-panel-3. The lines are invented, in the shape of LIVE 5.0's; the log is a
file of ours. After gutiforall's readers.
"""

import calendar
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.gamelog.contracts import Contracts  # noqa: E402
from helpers.gamelog.events import PATTERNS, STATE, Detector  # noqa: E402
from helpers.gamelog.helmet import Helmet  # noqa: E402
from helpers.gamelog.service import GameLogService  # noqa: E402

failures = []
T0 = calendar.timegm((2026, 12, 28, 10, 0, 0))


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
    if not cond:
        failures.append(name)


def same(name, got, wanted):
    check(name, got == wanted, f"{got!r}, not {wanted!r}")


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def at(seconds, text):
    return time.strftime("<%Y-%m-%dT%H:%M:%S.123Z> ", time.gmtime(T0 + seconds)) + text


def piece(seconds, port, ident=700, item="made_helmet_01", status="persistent"):
    return at(seconds, f"[Notice] <AttachmentReceived> Player[Demo_Pilot] Attachment[{item}_{ident}, {item}, {ident}] Status[{status}] Port[{port}] Elapsed[1.0] [Team]")


def store(seconds, ident):
    return at(seconds, f"[Notice] <StoreItem> Request[9] store 'made_{ident}' [{ident}] by 'Demo_Pilot' [555] To Inventory[1] Class[made] [Team]")


class Reads:
    """A reader with the detector before it, as in the service."""

    def __init__(self, reader):
        self.reader, self.detector, self.look = reader, Detector(), reader.look

    def feed(self, line):
        for event in self.detector.detect(line):
            self.reader.hear(*event)

    def reset(self):
        self.reader.reset()
        self.detector.reset()


def mode(seconds, gamerules):
    return at(seconds, f'[Notice] <Context Establisher Done> establisher="CReplicationModel" runningTime=9.5 map="megamap" gamerules="{gamerules}" sessionId="x" [Team]')


def disconnected(seconds, gamerules="SC_Default"):
    return at(seconds, f'[Notice] <Channel Disconnected> cause=30016 reason="User left, "bye"" frame=9 map="megamap" gamerules="{gamerules}" remoteAddr=x nickname="Demo_Pilot" playerGEID=555 uptime_secs=1 [Team]')


ON, OFF = {"on": True, "where": ""}, {"on": False, "where": ""}


def the_events():
    detector = Detector()
    same("a line of nothing", detector.detect(at(0, "[Notice] <Something> else")), [])
    got = detector.detect(piece(1, "Armor_Helmet"))
    same("a line is an event with its data by name", got, [("attachment", {"player": "Demo_Pilot", "item": "made_helmet_01", "item_id": "700", "status": "persistent",
                                                                          "port": "Armor_Helmet", "at": float(T0 + 1)})])
    same("the mode", [(name, data["gamerules"]) for name, data in detector.detect(mode(2, "SC_Default"))], [("mode_start", "SC_Default")])
    got = detector.detect(disconnected(3))
    same("... and who the player is, on the same line", [(name, data.get("player_id")) for name, data in got], [("mode_end", None), ("player", "555")])
    first, second = notice(4, "Objective Complete: x", objective="a", cut=True)
    same("a notice in two lines is one event, when it ends", (detector.detect(first), [name for name, _data in detector.detect(second)]), ([], ["notification"]))
    check("every pattern has its word, and every group a name", all(word and pattern.groups == len(pattern.groupindex) for word, pattern in (*STATE.values(), *PATTERNS.values())))
    detector.detect(first)
    detector.reset()
    same("another log: the half of a notice is forgotten", detector.detect(second), [])


def the_helmet():
    helmet = Reads(Helmet())
    same("nothing read: not known", helmet.look(T0), None)
    for number, (port, wanted) in enumerate((("Armor_Helmet", ON), ("weapon_attach_hand_left", {"on": False, "where": "hand"}),
                                             ("helmethook_attach", {"on": False, "where": "belt"}), ("weapon_attach_hand_right", {"on": False, "where": "hand"}),
                                             ("Armor_Helmet", ON))):
        helmet.feed(piece(number, port))
        same(f"the helmet at {port}", helmet.look(T0 + number), wanted)
    helmet.feed(piece(10, "weapon_attach_hand_right", 9, "made_rifle"))
    helmet.feed(piece(11, "weapon_attach_hand_left", 701))
    helmet.feed(piece(12, "helmethook_attach", 701))
    same("another one in the hand or on the belt: mine is still on", helmet.look(T0 + 12), ON)
    helmet.feed(piece(13, "Armor_Helmet", 701))
    helmet.feed(store(14, 700))
    same("changed for another, and the old one stored: on", helmet.look(T0 + 14), ON)
    helmet.feed(store(15, 701))
    same("the one that was on, stored", helmet.look(T0 + 15), {"on": False, "where": "stored"})
    helmet.feed(piece(16, "Armor_Helmet", 701, status="local"))
    same("what is only local is not to be trusted", helmet.look(T0 + 16), {"on": False, "where": "stored"})
    helmet.feed(piece(20, "Body_ItemPort", 1, "body"))
    same("a new body: not known yet", helmet.look(T0 + 21), None)
    same("... and with none in three seconds, off", helmet.look(T0 + 24), OFF)
    helmet.feed(piece(30, "Body_ItemPort", 2, "body"))
    helmet.feed(piece(30, "Armor_Helmet", 702))
    same("a new body with its helmet", helmet.look(T0 + 90), ON)
    helmet.feed(piece(100, "Body_ItemPort", 3, "body"))
    helmet.feed(piece(104, "helmethook_attach", 702))
    same("one on the belt, and none on", helmet.look(T0 + 104), {"on": False, "where": "belt"})
    helmet.feed(disconnected(150))
    same("out of the game: not known", helmet.look(T0 + 150), None)
    helmet.feed(piece(160, "Armor_Helmet"))
    helmet.reset()
    same("another log: not known", helmet.look(T0 + 200), None)
    for odd in ("", "<AttachmentReceived>", at(1, "[Notice] <AttachmentReceived> Player[x] nothing"), "[Notice] <StoreItem>", piece(1, "")):
        helmet.feed(odd)
    same("odd lines say nothing", helmet.look(T0 + 200), None)


M1, M2, M3 = ("11111111-2222-3333-4444-55555555555" + n for n in "123")
C1 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def notice(seconds, words, mission=M1, objective="", cut=False):
    text = at(seconds, f'[Notice] <SHUDEvent_OnNotification> Added notification "{words}')
    tail = f'" [7] to queue. New queue size: 1, MissionId: [{mission}], ObjectiveId: [{objective}] [Team]'
    return [text, at(seconds, " " + tail)] if cut else [text + ": " + tail]


def feed(reader, *groups):
    for lines in groups:
        for line in [lines] if isinstance(lines, str) else lines:
            reader.feed(line)


def ended(seconds, state="COMPLETED", mission=M1):
    return at(seconds, f"[Notice] <MissionEnded> Received MissionEnded push message for: mission_id {mission} - mission_state MISSION_STATE_{state} [Team]")


def left(seconds, player, mission=M1):
    return at(seconds, f"[Notice] <PlayerLeft> Received PlayerLeft push message for: mission_id {mission} - player_id {player} [Team]")


def states(contract):
    return [(o["text"], o["state"], o["optional"]) for o in contract["objectives"]]


def the_contracts():
    book = Reads(Contracts())
    same("nothing accepted", book.look(T0), {"active": [], "ended": None})
    feed(book, at(0, '<Channel Created> gamerules="SC_Default" nickname="Demo_Pilot" playerGEID=555 uptime'),
         at(1, f"[Notice] <CSCPlayerMissionLog::MissionStartCommsNotification> no comms. ContractId: [{C1}]. MissionId: {M1} [Team]"),
         notice(1, "Contract Accepted:  Stop the Bandit <EM4>[175 Rep]</EM4>"), notice(1, "New Objective: Go to the Cave", objective="a"),
         notice(2, "New Objective: OPTIONAL: Look around", objective="x"))
    got = book.look(T0 + 2)["active"]
    same("accepted: its title without the game's marks", [(c["id"], c["contract"], c["title"]) for c in got], [(M1, C1, "Stop the Bandit [175 Rep]")])
    same("its objectives", states(got[0]), [("Go to the Cave", "pending", False), ("Look around", "pending", True)])
    feed(book, notice(3, "Objective Complete: Go to the Cave", objective="a", cut=True), notice(3, "New Objective: Neutralize the Bandit", objective="b"),
         notice(4, "New Objective: Return to the Cave", objective="c"))
    same("one done, told in two lines", states(book.look(T0 + 4)["active"][0])[0], ("Go to the Cave", "done", False))
    feed(book, notice(5, "Objective Complete: Return to the Cave", objective="c", cut=True))
    same("one that nobody said was done, with a later one that is: passed; an optional one, still open",
         [o[1] for o in states(book.look(T0 + 5)["active"][0])], ["done", "pending", "passed", "done"])
    feed(book, notice(6, "Contract Accepted:  Courier", M2), notice(6, "New Objective: Pick it up", M2, "a"))
    feed(book, at(7, f"[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id {M2} - objective_id a - state MISSION_OBJECTIVE_STATE_FAILED - created 0"),
         at(7, f"[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id {M2} - objective_id hidden - state MISSION_OBJECTIVE_STATE_COMPLETED - created 0"))
    same("two at once, each with its own", [(c["title"], len(c["objectives"])) for c in book.look(T0 + 7)["active"]], [("Stop the Bandit [175 Rep]", 4), ("Courier", 1)])
    same("one failed, and the hidden ones not told", states(book.look(T0 + 7)["active"][1]), [("Pick it up", "failed", False)])
    feed(book, notice(8, "Objective Withdrawn: Pick it up", M2, "a"))
    same("one withdrawn is gone", states(book.look(T0 + 8)["active"][1]), [])
    feed(book, ended(10))
    same("the end", (len(book.look(T0 + 10)["active"]), book.look(T0 + 10)["ended"]), (1, {"title": "Stop the Bandit [175 Rep]", "how": "completed"}))
    feed(book, at(10, f"[Notice] <EndMission> Ending mission for player. MissionId[{M1}] Player[Demo_Pilot] PlayerId[555] CompletionType[Complete] Reason[x]"))
    same("... told twice, once", book.look(T0 + 11)["ended"]["title"], "Stop the Bandit [175 Rep]")
    same("... for two minutes", (book.look(T0 + 129)["ended"] is not None, book.look(T0 + 131)["ended"]), (True, None))
    feed(book, left(140, 777, M2))
    same("another one leaves a shared one: it is still mine", len(book.look(T0 + 140)["active"]), 1)
    feed(book, left(141, 555, M2))
    same("I leave it: gone, with no end to tell", book.look(T0 + 141), {"active": [], "ended": None})
    for number, (line, how) in enumerate(((ended(200, "FAILED"), "failed"), (ended(200, "ABANDONED"), None), (notice(200, "Contract Failed: Stop"), "failed"),
                                          (notice(200, "Contract Complete: Stop"), "completed"), (notice(200, "Contract Withdrawn: Stop"), None))):
        book.reset()
        feed(book, notice(199, "Contract Accepted: Stop"), line)
        got = book.look(T0 + 200)
        same(f"how it ends, {number}: {how}", (got["active"], got["ended"] and got["ended"]["how"]), ([], how))
    book.reset()
    feed(book, notice(1, "Contract Accepted: One"), mode(2, "SC_Default"), disconnected(2))
    same("the game's own mode, and a lost connection: they stay", len(book.look(T0 + 2)["active"]), 1)
    feed(book, mode(2, "SC_Frontend"))
    same("the main menu: none", book.look(T0 + 2), {"active": [], "ended": None})
    for number in range(12):
        feed(book, notice(3, f"Contract Accepted: Number {number}", f"{number:08d}-2222-3333-4444-555555555555"))
    same("the last eight", [c["title"] for c in book.look(T0 + 3)["active"]], [f"Number {n}" for n in range(4, 12)])
    feed(book, notice(4, "Entering Armistice Zone", "00000000-0000-0000-0000-000000000000"), notice(4, "New Objective: Of nobody", M3, "z"))
    same("what is no contract's is left alone", len(book.look(T0 + 4)["active"]), 8)
    book.feed(at(5, '[Notice] <SHUDEvent_OnNotification> Added notification "You have joined channel \'x\'.'))
    book.feed(at(5, "[Notice] <Something> else"))
    feed(book, notice(6, "Contract Accepted: After a notice that never ended"))
    same("a notice cut for ever does not eat the next ones", book.look(T0 + 6)["active"][-1]["title"], "After a notice that never ended")


def through_the_service():
    folder = Path(tempfile.mkdtemp(prefix="scdash-log-"))
    log = folder / "Game.log"
    story = [at(0, "Log started"), at(0, '<Channel Created> gamerules="SC_Default" playerGEID=555 x'), piece(1, "Body_ItemPort", 1, "body"), piece(1, "Armor_Helmet"),
             *notice(2, "Contract Accepted:  Courier"), *notice(2, "New Objective: Pick it up", objective="a"), *notice(3, "Objective Complete: Pick it up", objective="a", cut=True)]
    said = []

    def service():
        return GameLogService(types.SimpleNamespace(publish=lambda channel, content: said.append(channel)), config=types.SimpleNamespace(get=lambda key, default=None: default),
                              env=types.SimpleNamespace(game_log_path=lambda: log))
    one = service()
    same("before anything is read", one.seen(T0), {"helmet": None, "active": [], "ended": None, "mission": None})
    log.write_bytes(("\r\n".join(story) + "\r\n").encode("utf-8"))
    one.poll()
    whole = one.seen(T0 + 5)
    same("the whole log at once", (whole["helmet"], whole["active"][0]["title"], whole["active"][0]["objectives"][0]["state"]), (ON, "Courier", "done"))
    log.unlink()
    two = service()
    for number in range(1, len(story) + 1):
        log.write_bytes(("\r\n".join(story[:number]) + "\r\n").encode("utf-8"))
        two.poll()
    same("... the same as line by line", two.seen(T0 + 5), whole)
    real, two._helmet.hear = two._helmet.hear, lambda name, data: 1 / 0
    log.write_bytes(("\r\n".join([*story, *notice(6, "Contract Accepted:  Another", M2)]) + "\r\n").encode("utf-8"))
    two.poll()
    same("a reader that raises keeps nothing from the others", [c["title"] for c in two.seen(T0 + 6)["active"]], ["Courier", "Another"])
    two._helmet.hear = real
    log.write_bytes((at(500, "Another log") + "\r\n").encode("utf-8"))
    two.poll()
    same("the game starts again: nothing of the last one", two.seen(T0 + 500), {"helmet": None, "active": [], "ended": None, "mission": None})


for title, body in (("the events", the_events), ("the helmet", the_helmet), ("the contracts", the_contracts), ("through the service", through_the_service)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
