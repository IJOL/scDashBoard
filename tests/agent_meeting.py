r"""The edges of a place to meet the arbiter leaves out: the moment's bounds, a meeting of
only the body, a capture that plays, a meeting taken away and back, a state an older version
made, and the meetings among the messages.

Run from the project root:  .venv\Scripts\python.exe tests\agent_meeting.py

The group's server is not here at all; the atlas is the made-up one (tests/small_atlas.py)
and nothing is shown.
"""

import copy
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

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
from helpers.overlay.panel import chat_lines  # noqa: E402
from helpers.overlay.map_view import marks_of, planet_of  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.pace import differs, urgent  # noqa: E402
from helpers.realtime.payload import Meet, meet_payload, read_meet  # noqa: E402
from helpers.services.meeting import Meeting  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
PADRE = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
NOW = 1_800_000_000.0
SENT = meet_payload(Meet(PADRE, NOW))


def frame(replay=False):
    data = {"game": {"state": "GAME_STATE_IN_GAME"},
            "actor": {"vitals": {"health": {"current": 100.0}},
                      "state": {"player_name": "Demo_Pilot",
                                "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT",
                                "location": {"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}, {"id": "x", "display_name": "Covalex Hub"}]}}}}
    if replay:
        data["_replay"] = True
    return copy.deepcopy(data)


def pilot(handle, meet=None):
    return {"handle": handle, "shard": "", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": "LANDED", "mission": None, "location": "Nyx", "crime_stat": 0,
            "armistice": False, "game_mode": "SC_Default", "combat": None, "follow": "", "did": (), "goal": None, "spot": None, "meet": meet}


# 1. The moment's bounds ------------------------------------------------------------------------------------------------

def moment_checks():
    check("a moment of exactly ten minutes ahead of the clock is taken", read_meet({**SENT, "at": NOW + 600}, NOW) is not None)
    check("... and one a second over it is none", read_meet({**SENT, "at": NOW + 601}, NOW) is None)
    check("one of 2020 itself is none", read_meet({**SENT, "at": 1_577_836_800.0}, 1_577_836_801.0) is None)
    check("one just after 2020 is taken", read_meet({**SENT, "at": 1_577_836_801.0}, 1_577_836_801.0) is not None)
    check("a meeting of only the body travels without km", meet_payload(Meet(Spot("Nyx1", "Nyx I", None), NOW)) == {"body": "Nyx1", "name": "Nyx I", "at": NOW})
    check("... and one of only the body is none", read_meet({"body": "Nyx1", "name": "Nyx I", "at": NOW}, NOW + 5) is None)


# 2. The pace of it ------------------------------------------------------------------------------------------------------

def pace_checks():
    one = {"status": "FLYING", "meet": SENT}
    check("a meeting whose place changed is news to the pace", urgent({"status": "FLYING", "meet": {**SENT, "name": "The Yard"}}, one))
    check("... and the one that stays is not", not urgent(one, {"status": "FLYING", "meet": dict(SENT)}))
    check("taking it away is new but cannot wait", differs(one, {"status": "FLYING"}) and not urgent(one, {"status": "FLYING"}))


# 3. The meeting itself ---------------------------------------------------------------------------------------------

def own_checks():
    none_of_the_clock = []
    mine = Meeting(clock=lambda: none_of_the_clock.append(1) or 42.0)
    mine.set(PADRE)
    check("a refused set takes no moment and says why", none_of_the_clock == [] and "group" in mine.set(PADRE).lower())
    mine.entered(None)
    check("being told of no group is Everyone", not mine.allowed and mine.meet is None)
    mine.entered("g")
    check("... and a good one sets it by the clock it is given", mine.set(PADRE) == "" and mine.meet == Meet(PADRE, 42.0) and none_of_the_clock == [1])


# 4. How it is told ---------------------------------------------------------------------------------------------------

def told_checks():
    def tracker(replay=False):
        t = Tracker(places=lambda: FINDER, meeting=lambda: None)
        t.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW))])
        return t

    live = tracker().update(frame(), 1.0)
    check("a live tracker tells them at once", [line[2] for line in chat_lines(live)] == ["meet at Padre's Storage, Nyx I, 1,571 km from you"])

    plays = tracker()
    first = plays.update(frame(True), 1.0)
    check("a capture that plays says nothing of the ones that there were", chat_lines(first) == [])
    check("... and not again with each state", chat_lines(plays.update(frame(True), 2.0)) == [])
    plays.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW + 60))])
    check("a later moment in a capture is still news", len(chat_lines(plays.update(frame(True), 3.0))) == 1)

    back = tracker()
    back.update(frame(), 1.0)
    back.set_participants([pilot("Vexa_Nova")])
    check("one taken away says nothing", len(chat_lines(back.update(frame(), 2.0))) == 1)
    back.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW))])
    check("... and one that comes back at the same moment says nothing new", len(chat_lines(back.update(frame(), 3.0))) == 1)

    together = Tracker(places=lambda: FINDER, meeting=lambda: None)
    together.add_chat("IronKestrel", "hello", 0.5)
    together.set_participants([pilot("Vexa_Nova", Meet(PADRE, NOW))])
    said = [(line[1], line[2]) for line in chat_lines(together.update(frame(), 2.0))]
    check("the meetings go with the messages, by their time", said == [("IronKestrel", "hello"), ("Vexa_Nova", "meet at Padre's Storage, Nyx I, 1,571 km from you")], said)

    old = SimpleNamespace(participants=(), here=None, places=None)
    check("a state an older version made says nothing of them", marks_of(old, "Nyx1") == () and planet_of(old, "") == "")
    plain = Tracker().update(frame(), 1.0)
    del plain.meet_lines
    check("... and the chat's lines say what they have", chat_lines(plain) == [])


for title, body in (("the moment's bounds", moment_checks), ("the pace of it", pace_checks),
                    ("the meeting itself", own_checks), ("how it is told", told_checks)):
    section(title, body)
finish()