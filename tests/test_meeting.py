r"""Tests for a place to meet: my own (helpers.services.meeting), what goes to the group and comes
from it (helpers.realtime), and how it is told: a line under the pilots, and a mark on the map.

Run from the project root:  .venv\Scripts\python.exe tests\test_meeting.py

The group's server is a made-up one (tests/realtime_fakes.py) and nothing is shown.
"""

import copy
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

try:
    from helpers.realtime.payload import Meet, meet_payload, read_meet
    from helpers.services.meeting import Meeting
except ImportError as error:
    check("helpers.services.meeting is there", False, error)
    finish()

FINDER = Finder(the_atlas())
PADRE, YARD = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0)), Spot("Nyx1", "The Yard", (0.0, 0.0, 1000.0))
LORVILLE = Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0))
NOW = 1_800_000_000.0


# 1. My own -----------------------------------------------------------------------------------------------

def own_checks():
    moments = iter(NOW + n for n in range(99))
    mine = Meeting(clock=lambda: next(moments))
    check("in Everyone there are no meetings, and it is said why", mine.allowed is False and "group" in mine.set(PADRE).lower() and mine.meet is None and mine.told() == {})
    mine.entered("g")
    check("in a group one can", mine.allowed is True and mine.set(PADRE) == "" and mine.meet == Meet(PADRE, NOW), mine.meet)
    check("... and the states carry it, with the moment it was set", mine.told() == {"meet": {"body": "Nyx1", "name": "Padre's Storage", "km": [-600.0, 0.0, -800.0], "at": NOW}}, mine.told())
    mine.entered("g")
    check("being told of the same group again changes nothing", mine.meet == Meet(PADRE, NOW))
    mine.set(YARD)
    check("a new one takes the place of the one before", mine.meet == Meet(YARD, NOW + 1), mine.meet)
    mine.set(Spot("Nyx1", "The Yard", (0.0, 0.0, 1000.0)))
    check("the same place again takes it away", mine.meet is None and mine.told() == {})
    mine.set(PADRE)
    mine.entered("h")
    check("another group starts without it", mine.meet is None and mine.allowed)
    mine.set(PADRE)
    mine.entered("")
    check("... and so does leaving", mine.meet is None and not mine.allowed)
    mine.entered("g")
    mine.set(PADRE)
    mine.clear()
    check("it can be taken away", mine.meet is None)

    # the group ends, in the bridge's thread, just while the button is being pressed in the window's
    asked, go = threading.Event(), threading.Event()

    def slow():
        asked.set()
        go.wait(5)
        return NOW
    for what, then in (("ends", ""), ("is another", "h")):
        asked.clear()
        go.clear()
        mine = Meeting(clock=slow)
        mine.entered("g")
        pressed = threading.Thread(target=mine.set, args=(PADRE,))
        pressed.start()
        asked.wait(5)
        began = time.monotonic()
        mine.entered(then)
        waited = time.monotonic() - began
        go.set()
        pressed.join(5)
        check(f"a group that {what} while the meeting is being set does not get it", mine.meet is None and mine.told() == {} and waited < 1.0, (mine.meet, waited))


# 2. What travels ------------------------------------------------------------------------------------------

def travel_checks():
    from helpers.realtime.pace import differs, urgent
    from helpers.realtime.payload import participant_from_envelope
    sent = json.loads(json.dumps(meet_payload(Meet(Spot("Nyx1", "Padre's Storage", (-600.1234, 0.0, -799.9876)), NOW + 0.5))))
    check("a meeting travels as a spot does, with its moment", sent == {"body": "Nyx1", "name": "Padre's Storage", "km": [-600.12, 0.0, -799.99], "at": NOW + 0.5}, sent)
    check("it comes back", read_meet(sent, NOW + 5) == Meet(Spot("Nyx1", "Padre's Storage", (-600.12, 0.0, -799.99)), NOW + 0.5), read_meet(sent, NOW + 5))
    check("... though the clock of its author is a few minutes ahead", read_meet(sent, NOW - 200) is not None)
    check("one of this morning holds, and one of yesterday does not", read_meet(sent, NOW + 11 * 3600) is not None and read_meet(sent, NOW + 13 * 3600) is None)
    for what, change in (("no moment", {"at": None}), ("a moment of four hundred digits", {"at": 10 ** 400}), ("one as large, the other way", {"at": -10 ** 400}), ("a moment in text", {"at": "now"}), ("one that is no number", {"at": float("nan")}), ("one without end", {"at": float("inf")}), ("a yes", {"at": True}),
                         ("one of next week", {"at": NOW + 7 * 86400}), ("one of before anybody was born", {"at": -5}), ("no body", {"body": ""}), ("no name", {"name": " "})):
        check(f"with {what} it is none", read_meet({**sent, **change}, NOW + 5) is None, read_meet({**sent, **change}, NOW + 5))
    check("without a spot on the ground too: one meets at a place", read_meet({**sent, "km": None}, NOW + 5) is None)
    for odd in (None, 5, [], "x", {"meet": 1}):
        check(f"{odd!r} is none", read_meet(odd, NOW) is None)
    row = participant_from_envelope("Vexa_Nova", {"type": "player_state", "meet": dict(sent, at=time.time())})
    check("a pilot's row has it", row["meet"] is not None and row["meet"].spot.name == "Padre's Storage", row["meet"])
    check("... and none from an older version", participant_from_envelope("Vexa_Nova", {"type": "player_state"})["meet"] is None)

    plain, one, other = {"status": "FLYING"}, {"status": "FLYING", "meet": sent}, {"status": "FLYING", "meet": {**sent, "at": NOW + 60}}
    check("a new meeting cannot wait", urgent(plain, one) and urgent(one, other) and not urgent(one, dict(one)))
    check("... and taking it away can", differs(one, plain) and not urgent(one, plain))


def bridge_checks():
    from helpers.core.channels import PARTICIPANTS_CHANNEL
    from realtime_fakes import Pilot, Server, wait
    server, mine = Server(), Meeting()
    mine.entered("g")
    ana, bea = Pilot(server, "Ana", interval=10, how={"meeting": mine}), Pilot(server, "Bea", interval=10)
    try:
        ana.join()
        bea.join()
        time.sleep(1.3)  # the first states have gone, and the next ones are far
        rows = lambda: [row for content in bea.bus.on(PARTICIPANTS_CHANNEL)[-1:] for row in content]  # noqa: E731
        began = time.monotonic()
        mine.set(PADRE)
        check("a meeting reaches the others at once, whatever the pace of the states", wait(lambda: any(row["meet"] is not None and row["meet"].spot.name == "Padre's Storage" for row in rows()), 3.0)
              and time.monotonic() - began < 2.0, (round(time.monotonic() - began, 2), [row["meet"] for row in rows()]))
        states = [data for _name, _who, data in server.of_kind("player_state", "Bea")]
        check("who has none says nothing of it", states and all("meet" not in state for state in states))
    finally:
        ana.leave()
        bea.leave()
    check("leaving the group takes it away", mine.meet is None, mine.meet)

    # who tells it of the group: the membership, as it tells the desk of the orders
    from helpers.realtime.bridge import RealtimeBridge
    from helpers.realtime.groups import JoinedGroup
    from realtime_fakes import Bus, Config
    mine = Meeting()
    made = RealtimeBridge(Bus(), Config({"realtime.server_key": "x", "realtime.server_url": "https://server.example.dev"}), meeting=mine)
    made._entered(JoinedGroup("g", "Parade", "grp-g"))
    check("the bridge tells it of the group, with or without a desk for orders", mine.allowed)
    made._entered(JoinedGroup(None, "Everyone", "scdashboard"))
    check("... and of Everyone, which is none", not mine.allowed)
    made.stop()
    made._entered(JoinedGroup("g", "Parade", "grp-g"))
    check("... and stopped, no more: another bridge may be telling it by then", not mine.allowed)
    trying = RealtimeBridge(Bus(), Config({}), channel_override="scdashboard-test", meeting=mine)
    trying.start()
    allowed = mine.allowed
    trying.stop()
    check("a test channel is a group of its own: whoever tries the app alone can say where to meet", allowed and not mine.allowed, (allowed, mine.allowed))


# 3. How it is told ------------------------------------------------------------------------------------------------

def frame(at=None):
    return copy.deepcopy({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": {"player_name": "Demo_Pilot",
            "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "location": {"hierarchy": at or [{"id": "Nyx1", "display_name": "Nyx I"}, {"id": "x", "display_name": "Covalex Hub"}]}}}})


def pilot(handle, meet=None):
    return {"handle": handle, "shard": "", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": "LANDED", "mission": None, "location": "Nyx", "crime_stat": 0,
            "armistice": False, "game_mode": "SC_Default", "combat": None, "follow": "", "did": (), "goal": None, "spot": None, "meet": meet}


def crowd_checks():
    """Everybody's meetings are not taken as they come: Everyone has none, and a pilot says one now and then."""
    from helpers.core.channels import PARTICIPANTS_CHANNEL
    from realtime_fakes import Member, Pilot, Server, wait
    for what, group, comes in (("a group", ("g", "Parade", "grp-g"), True), ("Everyone", ("", "Everyone", "scdashboard"), False)):
        server, mine = Server(), Meeting()
        mine.entered("g")  # an app that was changed says one wherever it is
        mine.set(PADRE)
        ana, bea = Pilot(server, "Ana", member=Member(*group), how={"meeting": mine}), Pilot(server, "Bea", member=Member(*group))
        try:
            bea.join()
            ana.join()
            rows = lambda: [row for content in bea.bus.on(PARTICIPANTS_CHANNEL)[-1:] for row in content if row["handle"] == "Ana"]  # noqa: E731
            wait(lambda: rows() and server.of_kind("player_state", "Ana"))
            time.sleep(0.3)
            check(f"in {what} a meeting that somebody sends is {'taken' if comes else 'not'}", len(rows()) == 1 and (rows()[0]["meet"] is not None) is comes and "meet" in server.of_kind("player_state", "Ana")[-1][2],
                  [row["meet"] for row in rows()])
        finally:
            ana.leave()
            bea.leave()

    tracker, places = Tracker(places=lambda: FINDER), (PADRE, YARD, LORVILLE)
    S, taken = None, []
    for n in range(200):  # twenty seconds, with a new one every tenth of a second
        tracker.set_participants([pilot("Vexa_Nova", Meet(places[n % 3], NOW + n)), pilot("IronKestrel")])
        S = tracker.update(frame(), 100.0 + n / 10)
        if S.meets[0].meet not in taken:
            taken.append(S.meets[0].meet)
    check("a pilot who calls another meeting all the time calls one each ten seconds", [meet.at - NOW for meet in taken] == [0.0, 100.0] and len(S.meet_lines) == 2, ([meet.at - NOW for meet in taken], len(S.meet_lines)))
    tracker.set_participants([pilot("Vexa_Nova", Meet(YARD, NOW + 500)), pilot("IronKestrel", Meet(LORVILLE, NOW + 501))])
    S = tracker.update(frame(), 121.0)
    check("... and the others' is taken at once", [(one.handle, one.meet.at - NOW) for one in S.meets] == [("IronKestrel", 501.0), ("Vexa_Nova", 500.0)], S.meets)
    blinks, seen = Tracker(places=lambda: FINDER), []
    for n in range(200):  # one that comes and goes
        blinks.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW) if n % 2 else None)])
        seen.append(len(blinks.update(frame(), 100.0 + n / 10).meets))
    check("... nor does one that comes and goes come back before", 1 <= sum(before < after for before, after in zip(seen, seen[1:])) <= 2, sum(before < after for before, after in zip(seen, seen[1:])))
    mine = [Meet(PADRE, NOW)]
    own = Tracker(places=lambda: FINDER, meeting=lambda: mine[0])
    own.update(frame(), 1.0)
    mine[0] = Meet(YARD, NOW + 1)
    check("my own is wherever I say, at once", [one.meet.spot for one in own.update(frame(), 1.1).meets] == [YARD])


def line_checks():
    from drawn import Drawn
    from helpers.overlay.panel import CHAT_TEXT_X, CYAN, GREEN, AMBER, CW, W, chat_lines, compact_panel, panel
    mine = [None]
    tracker = Tracker(places=lambda: FINDER, meeting=lambda: mine[0])
    tracker.set_participants([pilot("Vexa_Nova"), pilot("IronKestrel")])
    S = tracker.update(frame(), 10.0)
    check("with no meeting nothing is said", chat_lines(S) == [] and S.meets == ())
    tracker.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW)), pilot("IronKestrel")])
    S = tracker.update(frame(), 10.1)
    lines = chat_lines(S)
    check("a pilot's meeting is told once, like what one says: where, on which planet and how far from me", [(line[1], line[2], line[3]) for line in lines] ==
          [("Vexa_Nova", "meet at Padre's Storage, Nyx I, 1,571 km from you", False)], lines)
    for n in range(20):
        tracker.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW)), pilot("IronKestrel")])
        S = tracker.update(frame(), 10.2 + n / 10)
    check("... and not again with each state", len(chat_lines(S)) == 1)
    tracker.set_participants([pilot("IronKestrel")])
    tracker.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW)), pilot("IronKestrel")])
    check("a pilot who comes back says nothing new", len(chat_lines(tracker.update(frame(), 13.0))) == 1)
    tracker.set_participants([pilot("Vexa_Nova", Meet(YARD, NOW + 60)), pilot("IronKestrel")])
    S = tracker.update(frame(), 20.5)
    check("another place is told", chat_lines(S)[-1][2] == "meet at The Yard, Nyx I, 1,571 km from you" and len(chat_lines(S)) == 2, chat_lines(S))
    mine[0] = Meet(PADRE, NOW + 90)
    S = tracker.update(frame(), 21.0)
    check("mine is told too, as my own words are", chat_lines(S)[-1][1:4] == ("Demo_Pilot", "meet at Padre's Storage, Nyx I, 1,571 km from you", True), chat_lines(S)[-1])
    check("... once", len(chat_lines(tracker.update(frame(), 21.1))) == 3)
    away = Tracker(places=lambda: FINDER)
    away.set_participants([pilot("Vexa_Nova", Meet(LORVILLE, NOW)), pilot("Ghost", Meet(Spot("Pyro99", "Nowhere", (1.0, 2.0, 3.0)), NOW))])
    said = [line[2] for line in chat_lines(away.update(frame(), 1.0))]
    check("on another planet there is no distance; on one that this atlas does not have, only its name", said == ["meet at Lorville, Hurston", "meet at Nowhere"], said)
    from helpers.overlay.state import meet_words
    words = {name: meet_words(None, None, Meet(Spot("Nyx1", name, (0.0, 0.0, 1000.0)), NOW)) for name in ("near Lorville", "3.2 km from The Yard", "about 12 km from The Yard", "530 m from The Yard", "45.6\u00b0 S, 90.0\u00b0 E",
                                                                                                          "Nearby Depot", "12 Mile House")}
    check("a spot that is only near a place reads so", list(words.values()) == ["meet near Lorville", "meet 3.2 km from The Yard", "meet about 12 km from The Yard", "meet 530 m from The Yard", "meet at 45.6\u00b0 S, 90.0\u00b0 E",
                                                                               "meet at Nearby Depot", "meet at 12 Mile House"], words)
    plain = Tracker()
    plain.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW))])
    check("without an atlas it is told as well", [line[2] for line in chat_lines(plain.update(frame(), 1.0))] == ["meet at Padre's Storage"])
    older = pilot("Older")
    del older["meet"]
    plain.set_participants([older])
    check("a row that something older made does no harm", plain.update(frame(), 1.1).meets == ())

    S.view, S.wall = "pve", None
    for name, draw, width in (("full", panel, W), ("compact", compact_panel, CW)):
        drawn = Drawn(draw, S)
        words = next(t for t in drawn.texts if t[3].startswith("meet at The Yard"))
        rings = [c for c in drawn.circles if words[0] - 20 <= c[0] < words[0] and words[2] - 8 <= c[1] <= words[2]]
        check(f"the line has the ring and the green of a meeting ({name})", words[4] == GREEN and len(rings) == 2 and all(tuple((c[3] or c[4])[:3]) == GREEN for c in rings) and rings[0][0] >= CHAT_TEXT_X,
              (words, rings))
        check(f"... after who says it, in the colour of always ({name})", drawn.color("Vexa_Nova") is not None and any(t[3] == "Vexa_Nova" and t[4] == CYAN and t[2] == words[2] for t in drawn.texts) and
              any(t[3] == "Demo_Pilot" and t[4] == AMBER for t in drawn.texts))
        check(f"... inside the panel ({name})", all(t[1] <= width - 8 for t in drawn.texts), [t for t in drawn.texts if t[1] > width - 8])
    crowd = Tracker()
    for n in range(3):
        crowd.add_chat(f"Pilot_{n}", f"words {n}", 1.0 + n / 10)
    crowd.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW)), pilot("IronKestrel", Meet(YARD, NOW))])
    check("three lines are all there is room for: the last ones, whatever they are", [line[1] for line in chat_lines(crowd.update(frame(), 1.5))] == ["Pilot_2", "Vexa_Nova", "IronKestrel"],
          chat_lines(crowd.update(frame(), 1.5)))
    talk = Tracker()
    talk.add_chat("Vexa_Nova", "meet at the bar", 1.0)
    S = talk.update(frame(), 1.1)
    S.view, S.wall = "pve", None
    drawn = Drawn(panel, S)
    check("words that somebody writes are words", drawn.color("meet at the bar") != GREEN and not [c for c in drawn.circles if tuple((c[3] or c[4])[:3]) == GREEN and c[1] > 140], drawn.color("meet at the bar"))


def map_checks():
    from helpers.overlay.map_view import Mark, look, marks_of, planet_of
    mine = [Meet(PADRE, NOW + 5)]
    tracker = Tracker(places=lambda: FINDER, meeting=lambda: mine[0])
    tracker.set_participants([pilot("Vexa_Nova", Meet(YARD, NOW)), pilot("IronKestrel", Meet(LORVILLE, NOW + 9))])
    S = tracker.update(frame(), 10.0)
    check("the state has them, the newest first", [(one.handle, one.meet.spot.name, one.own) for one in S.meets] == [("IronKestrel", "Lorville", False), ("Demo_Pilot", "Padre's Storage", True), ("Vexa_Nova", "The Yard", False)], S.meets)
    meets = [mark for mark in marks_of(S, "Nyx1") if mark.kind == "meet"]
    check("each is a mark on its planet, with who says it", meets == [Mark("meet", "Padre's Storage", "Your meeting", PADRE), Mark("meet", "The Yard", "Meet, says Vexa_Nova", YARD)], meets)
    check("the map goes to the newest one's planet before any other", planet_of(S, "Nyx1") == "Stanton1", planet_of(S, "Nyx1"))
    tracker.set_participants([pilot("Vexa_Nova", Meet(YARD, NOW)), pilot("IronKestrel")])
    S = tracker.update(frame(), 10.1)
    check("one that is taken away, or whose pilot has gone, is no longer there", len(S.meets) == 2 and planet_of(S, "") == "Nyx1")
    shown = look(S, "")
    check("the list has them after my contract and before the pilots", [row.mark.kind for row in shown.rows] == ["meet", "meet", "me"], [row.mark for row in shown.rows])
    check("... with how far", [round(row.km) for row in shown.rows[:2]] == [1571, 1571], [row.km for row in shown.rows])
    S.meets = (S.meets[0]._replace(meet=Meet(Spot("Pyro99", "Nowhere", (1.0, 2.0, 3.0)), NOW + 99)), *S.meets)
    check("one on a planet that this atlas does not have is not gone to", planet_of(S, "") == "Nyx1")


for title, body in (("my own", own_checks), ("what travels", travel_checks), ("the bridge", bridge_checks), ("a crowd", crowd_checks), ("the line", line_checks), ("the map", map_checks)):
    section(title, body)
finish()
