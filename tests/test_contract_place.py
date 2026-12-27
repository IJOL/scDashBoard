r"""Tests for the place of a contract, from the telemetry to the drawing: what the tracker finds
(helpers.overlay.state), what goes to the group and comes from it (helpers.realtime.payload),
who gives the places to whom (helpers.core.app_services), and the mark on my line and on the
pilots' rows (helpers.overlay.panel).

Run from the project root:  .venv\Scripts\python.exe tests\test_contract_place.py

The canvas is the real one with every stroke written down (tests/drawn.py). The pilots are
invented and nothing is shown on the screen.
"""

import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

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


from drawn import Drawn  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, CW, HMAX, LOCATION_H, ROW_H, TEXT, W, Changes, compact_panel, own_block_height, panel,
)
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

try:
    from helpers.atlas.spots import Finder, Spot
except ImportError as error:
    check("helpers.atlas.spots is there", False, error)
    finish()

FINDER = Finder(the_atlas())
PADRE = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
NOW = 1_800_000_000.0
STANTON = [{"id": "StantonSolarSystem", "display_name": "Stanton System"}, {"id": "StantonStar", "display_name": "Stanton"}]
AT_LORVILLE = [*STANTON, {"id": "Stanton1", "display_name": "Hurston"}, {"id": "Stanton1_Lorville", "display_name": "Lorville"}]
ON_NYX = [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "NyxStar", "display_name": "Nyx"}, {"id": "Nyx1", "display_name": "Nyx I"}]
SHIP = {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 0.86, "shields": {"level": 0.9, "faces": [0.9] * 4},
        "power": {"powerplants": True, "shield_generators": True}, "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
        "flight": {"state": {}, "instruments": {"speed": 212.0}}}


def frame(objective="Go to Padre's Storage", title="Put a Stop to Tango Oram", at=ON_NYX, game="GAME_STATE_IN_GAME", vehicle=SHIP, total=2, minutes=None):
    state = {"player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "location": {"hierarchy": at}}
    if title:
        state["tracked_contract"] = {"revision": 1, "details": {"title": title, "current_objective": {"text": objective}, "objectives_total": total}}
        if minutes is not None:
            state["tracked_contract"]["details"]["ends_at_unix_ms"] = str(int((NOW + 60 * minutes) * 1000))
    out = {"game": {"state": game, "debug": {"shard_id": "pub_euw1b_13486822_230"}},
           "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": state}}
    if vehicle:
        out["vehicle"] = {"state": vehicle}
    return copy.deepcopy(out)


def seen(*frames, places=lambda: FINDER, pilots=(), view="pve"):
    """The state after those frames, a tenth of a second apart, as the overlay draws it."""
    tracker = Tracker(places=places)
    tracker.set_participants(list(pilots))
    for n, one in enumerate(frames):
        S = tracker.update(one, 40.0 + n / 10)
    S.wall, S.view = NOW, view
    return S


# 1. What the tracker finds ------------------------------------------------------------------------

def tracker_checks():
    S = seen(frame())
    check("the contract's place, from the words of its objective", S.goal == PADRE, S.goal)
    check("where I am, from the telemetry's place: only the planet, on the ground of Nyx I", S.here == Spot("Nyx1", "Nyx I", None), S.here)
    check("... and the spot itself at a place with an id", seen(frame(at=AT_LORVILLE)).here == Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0)))
    check("the finder rides on the state, for who draws it", S.places is FINDER)
    check("no contract, no place", seen(frame(title="")).goal is None)
    check("the place stays through the objectives that name none", seen(frame(), frame("Neutralize Tango Oram")).goal == PADRE)
    without_actor = {"game": frame()["game"]}
    check("a frame without the pilot keeps where they are, as it keeps the location", seen(frame(at=AT_LORVILLE), without_actor).here.name == "Lorville")
    check("... and another state of the game forgets it", seen(frame(at=AT_LORVILLE), {"game": {"state": "GAME_STATE_LOADING"}}).here is None)
    check("in space one is nowhere of the atlas", seen(frame(at=ON_NYX[:2])).here is None)
    for what, places in (("no atlas yet", lambda: None), ("nobody to ask", None)):
        S = seen(frame(), places=places)
        check(f"{what}: no place of anything", (S.goal, S.here, S.places) == (None, None, None), (S.goal, S.here, S.places))
    plain = Tracker().update(frame(), 1.0)
    check("a tracker made as before has none either", (plain.goal, plain.here, plain.places) == (None, None, None))
    late, atlas = Tracker(places=lambda: atlas[0]), [None]
    late.update(frame(), 1.0)
    atlas[0] = FINDER
    check("an atlas that comes later serves the contract there is", late.update(frame(), 1.1).goal == PADRE)


# 2. The group ----------------------------------------------------------------------------------------

def group_checks():
    from helpers.realtime.pace import differs, urgent
    from helpers.realtime.payload import participant_from_envelope, player_state_payload
    sent = json.loads(json.dumps(player_state_payload(seen(frame()), "Ana")))
    check("a state carries the contract's place", sent.get("goal") == {"body": "Nyx1", "name": "Padre's Storage", "km": [-600.0, 0.0, -800.0]}, sent.get("goal"))
    check("... and no key at all without one", "goal" not in player_state_payload(seen(frame("Neutralize Tango Oram")), "Ana"))
    check("where I am does not go: only the names of always", "here" not in sent and "places" not in sent and sent["location"] == "Nyx \u203a Nyx I", sorted(sent))
    row = participant_from_envelope("Ana", sent)
    check("the others read it back", row["goal"] == PADRE, row["goal"])
    check("... and none from an older version, nor from nonsense", [participant_from_envelope("Ana", dict(sent, goal=goal))["goal"] for goal in (None, "Nyx1", [1], {"body": 3})] == [None] * 4
          and participant_from_envelope("Ana", {key: value for key, value in sent.items() if key != "goal"})["goal"] is None)
    other = player_state_payload(seen(frame("Deliver it to Lorville")), "Ana")
    check("another place is news", differs(sent, other) and differs(sent, {key: value for key, value in sent.items() if key != "goal"}))
    check("... that can wait its turn", not urgent(sent, other))
    check("the same one is not", not differs(player_state_payload(seen(frame()), "Ana"), player_state_payload(seen(frame()), "Ana")))


# 3. Who gives the places to whom -----------------------------------------------------------------------

class Settings:
    def __init__(self, **values):
        self.values = values

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


class NoKeys:
    def keys(self):
        return False, False

    def key(self, _vk):
        return False

    def button(self):
        return False

    def cursor(self):
        return 0, 0

    def monitor(self, _point):
        return 0, 0, 2560, 1440

    def bounds(self):
        return 0, 0, 2560, 1440


def wiring_checks():
    import helpers.overlay.overlay as overlay_module
    import helpers.realtime.bridge as bridge_module
    from helpers.core.app_services import AppServices
    from helpers.core.message_bus import MessageBus
    from helpers.services.capture import REPLAY_KEY
    given = {}

    def fake(part):
        class Part:
            def __init__(self, *_args, **more):
                given[part] = more

            def __getattr__(self, _name):
                return lambda *_args, **_more: None
        return Part

    real = overlay_module.Overlay, bridge_module.RealtimeBridge
    overlay_module.Overlay, bridge_module.RealtimeBridge = fake("overlay"), fake("realtime")
    try:
        class Service:
            is_running = False
        services = AppServices(MessageBus(), Settings(), Service(), None, places=lambda: FINDER, maps=given.get)
        for part in ("overlay", "realtime"):
            services.start(part)
            check(f"the {part} is given the places", given.get(part, {}).get("places", lambda: None)() is FINDER, (given.get(part), services.last_error(part)))
        check("... and the overlay, who reads the maps", given["overlay"].get("maps") == given.get)
        check("both have my own place to meet, the same one", given["overlay"]["meeting"] is given["realtime"]["meeting"] is services.meeting)
        AppServices(MessageBus(), Settings(), Service(), None).start("overlay")
        check("without anybody to give them there are none", given["overlay"]["places"]() is None, given["overlay"])
    finally:
        overlay_module.Overlay, bridge_module.RealtimeBridge = real

    made = real[0](MessageBus(), Settings(), inputs=NoKeys(), places=lambda: FINDER)
    made._on_frame(dict(frame(), header={"sequence": "1"}))
    check("the overlay's state has the contract's place", made._state.goal == PADRE, made._state.goal)
    made._on_frame({**frame(), "header": {"sequence": "2"}, REPLAY_KEY: True})
    check("... in a capture being played too", made._state.replay and made._state.goal == PADRE, made._state.goal)

    bridge = real[1](MessageBus(), Settings(), places=lambda: FINDER)
    bridge._handle, bridge._frame = "Ana", frame()
    check("the state that goes to the group has it", bridge._own_envelope(1.0)["event_data"].get("goal", {}).get("name") == "Padre's Storage", bridge._own_envelope(1.1))
    check("both can be made as before, without places", real[0](MessageBus(), Settings(), inputs=NoKeys()) and real[1](MessageBus(), Settings()))


# 4. The mark on my line ----------------------------------------------------------------------------------

LAYOUTS = (("full", panel, W, 330), ("compact", compact_panel, CW, 200))  # the last: what the mission's words keep, in px
WORDY = dict(title="Orange Lvl. Contract: Protect Fuel Tanks and Escort Employees", objective="Eliminate every hostile that is still on board of the freighter and get clear of it")


def ring_of(drawn, left, y):
    """The amber ring with its dot just before the words that begin at `left`, on the line whose baseline is y."""
    near = [c for c in drawn.circles if left - 20 <= c[0] <= left - 4 and y - 8 <= c[1] <= y]
    return len(near) == 2 and {c[2] > 2.5 for c in near} == {True, False}, near


def my_line(drawn, S, compact):
    y = own_block_height(S, compact=compact) + LOCATION_H + 13.5
    return y, sorted(t for t in drawn.texts if t[2] == y)


def mark_of(line):
    """What the mark says: the last words of the line before the progress."""
    return [t for t in line if "/2" not in t[3] and ":" not in t[3][-6:]][-1]


def line_checks():
    for name, draw, width, keep in LAYOUTS:
        compact = draw is compact_panel
        S = seen(frame())
        drawn = Drawn(draw, S)
        y, line = my_line(drawn, S, compact)
        check(f"an objective that names the place gets its planet, before the progress ({name})", [t[3] for t in line[-2:]] == ["Nyx I", "0/2"], [t[3] for t in line])
        check(f"... with an amber ring before it ({name})", ring_of(drawn, line[-2][0], y)[0] and
              all(tuple((c[3] or c[4])[:3]) == AMBER for c in ring_of(drawn, line[-2][0], y)[1]), ring_of(drawn, line[-2][0], y)[1])
        check(f"... and the objective is still there ({name})", any(t[3].startswith("Go to Padre's") for t in line), [t[3] for t in line])
        S = seen(frame(minutes=42))
        _y, line = my_line(Drawn(draw, S), S, compact)
        check(f"the time that it has left stands after both ({name})", [t[3] for t in line[-3:]] == ["Nyx I", "0/2", "42:00"], [t[3] for t in line])

        S = seen(frame(), frame("Neutralize Tango Oram"))
        _y, line = my_line(Drawn(draw, S), S, compact)
        mark = mark_of(line)
        check(f"an objective that does not name it gets both ({name})", mark[3] == "Padre's Storage, Nyx I" if not compact else
              mark[3].startswith("Padre") and mark[3].endswith(", Nyx I"), mark[3])

        # how far
        there = [*STANTON, {"id": "Stanton1", "display_name": "Hurston"}, {"id": "x", "display_name": "Fetch"}]
        S = seen(frame("Deliver it to Lorville", at=there))
        _y, line = my_line(Drawn(draw, S), S, compact)
        check(f"from a place of the same planet it says how far ({name})", mark_of(line)[3] == "Hurston  927 km", mark_of(line)[3])
        S = seen(frame("Deliver it to Lorville on Hurston", at=there))
        _y, line = my_line(Drawn(draw, S), S, compact)
        check(f"... and only that when the objective says the planet too ({name})", mark_of(line)[3] == "927 km", mark_of(line)[3])
        S = seen(frame("Deliver it to Lorville", at=AT_LORVILLE))
        check(f"at the place itself there is no way to go ({name})", mark_of(my_line(Drawn(draw, S), S, compact)[1])[3] == "Hurston  0 m")

        S = seen(frame("Neutralize Tango Oram"))
        S.goal, S.here = PADRE, Spot("Nyx1", "x", (0.0, 1000.0, 0.0))
        mark = mark_of(my_line(Drawn(draw, S), S, compact)[1])[3]
        check(f"with little room the distance goes before anything else ({name})", mark == ("Padre's Storage, Nyx I" if compact else "Padre's Storage, Nyx I  1,571 km"), mark)

        # when there is nothing to add the line is the one of always, stroke for stroke
        for what, one, other in (("no atlas", seen(frame(), places=lambda: None), seen(frame(), places=None)),
                                 ("no place in the words", seen(frame("Neutralize Tango Oram")), seen(frame("Neutralize Tango Oram"), places=None)),
                                 ("words that say the moon, and it is all there is", seen(frame("Go to a debris field above Euterpe")), seen(frame("Go to a debris field above Euterpe"), places=None)),
                                 ("PVP, that shows no mission", seen(frame(), view="pvp"), seen(frame(), places=None, view="pvp"))):
            check(f"{what}: the line is as it was ({name})", Drawn(draw, one).strokes == Drawn(draw, other).strokes)

        # words that need little leave the rest to the mark, and the mark leaves them what it does not need
        S = seen(frame("Kill him", "Bounty"))
        S.goal = Spot("Stanton2b", "Shubin Mining Facility SCD-1", (0.0, 295.0, 0.0))
        _y, line = my_line(Drawn(draw, S), S, compact)
        check(f"few words of the mission leave their room to the mark ({name})", mark_of(line)[3] == "Shubin Mining Facility SCD-1, Daymar" and "Kill him" in [t[3] for t in line], [t[3] for t in line])
        S = seen(frame(WORDY["objective"], WORDY["title"]))
        S.goal = Spot("Stanton4c", "Euterpe", None)
        _y, line = my_line(Drawn(draw, S), S, compact)
        check(f"... and a short mark leaves its room to them ({name})", line[-3][1] > mark_of(line)[0] - 40, [(round(t[0]), round(t[1]), t[3]) for t in line])

        # everything in its place, however long the words are
        for goal, progress in ((Spot("Stanton2b", "Shubin Mining Facility SCD-1", (0.0, 295.0, 0.0)), 2), (PADRE, 12)):
            for vehicle in (SHIP, None):
                S = seen(frame(WORDY["objective"], WORDY["title"], minutes=102, total=progress, vehicle=vehicle))
                S.goal, S.here = goal, Spot(goal.body, "x", (0.0, 0.0, 200.0))
                drawn = Drawn(draw, S)
                y, line = my_line(drawn, S, compact)
                what = f"{name}, {'ship' if vehicle else 'on foot'}, {goal.name}"
                check(f"no words of the line touch ({what})", all(a[1] <= b[0] for a, b in zip(line, line[1:])), [(round(t[0]), round(t[1]), t[3]) for t in line])
                mark = line[-3]
                planet = {"Nyx1": "Nyx I", "Stanton2b": "Daymar"}[goal.body]
                check(f"the planet is whole ({what})", planet in mark[3], mark[3])
                check(f"... and its ring touches nothing ({what})", ring_of(drawn, mark[0], y)[0] and line[-4][1] <= min(c[0] - c[2] for c in ring_of(drawn, mark[0], y)[1]) - 2,
                      ([t[3] for t in line], ring_of(drawn, mark[0], y)[1]))
                check(f"the mission's own words keep their room ({what})", line[-4][1] - 25 >= keep - 16, (round(line[-4][1] - 25), keep))
                check(f"the time and the progress are where they were ({what})", abs(line[-1][1] - (width - 12)) < 1 and line[-1][3] == "1:42:00" and line[-2][3] == f"0/{progress}", [t[3] for t in line])


# 5. The mark on the pilots' rows -----------------------------------------------------------------------------

def pilot(goal="none", mission=("Put a Stop to Tango Oram", "Neutralize Tango Oram"), handle="Vexa_Nova"):
    row = {"handle": handle, "shard": "pub_euw1b_13486822_230", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": "LANDED",
           "mission": mission, "location": "Nyx \u203a Nyx I", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default", "combat": None, "follow": "", "did": ()}
    if goal != "none":  # a row that something older made has no such key
        row["goal"] = goal
    return row


def row_checks():
    def row_of(one, **more):
        S = seen(frame(title=""), pilots=[one], **more)
        drawn = Drawn(panel, S)
        y = own_block_height(S) + LOCATION_H + 19 + 14.5
        return drawn, sorted(t for t in drawn.texts if t[2] == y), y

    drawn, line, y = row_of(pilot(PADRE))
    words = [t[3] for t in line]
    check("a pilot's row says the place where the objective was", "Padre's Storage, Nyx I" in words and "Neutralize Tango Oram" not in words and "  >  " not in words, words)
    place = next(t for t in line if t[3] == "Padre's Storage, Nyx I")
    check("... after the contract's title and a ring", ring_of(drawn, place[0], y)[0] and any(t[3].startswith("Put a Stop") and t[1] < place[0] - 12 for t in line), words)
    check("... though the objective says it: the place says more in less", "Padre's Storage, Nyx I" in [t[3] for t in row_of(pilot(PADRE, ("Put a Stop", "Go to Padre's Storage")))[1]])
    moon = Spot("Stanton4c", "Euterpe", None)
    check("of a moon alone, the moon", "Euterpe" in [t[3] for t in row_of(pilot(moon))[1]])
    kept = [t[3] for t in row_of(pilot(moon, ("Clear it", "Go to a field above Euterpe")))[1]]
    check("... unless the objective says it, which says more", "Go to a field above Euterpe" in kept and "Euterpe" not in kept, kept)
    for what, one, more in (("no place", pilot(None), {}), ("an older app", pilot(), {}), ("a body of a newer game", pilot(Spot("Pyro9", "Somewhere", None)), {}),
                            ("no atlas here", pilot(PADRE), dict(places=lambda: None)), ("no contract", pilot(PADRE, None), {})):
        plain = pilot(mission=one["mission"])
        check(f"{what}: the row is as it was", row_of(one, **more)[0].strokes == row_of(plain, places=None)[0].strokes)
    check("... in the letters of the design: white and strong, for it is what one looks for", place[4] == TEXT and
          ("text", place[0], y, "Padre's Storage, Nyx I", 11.5, (*TEXT, 0.9), "l", 600) in drawn.strokes, place)

    class Asked(Finder):
        """How many sentences are looked into."""
        sentences = 0

        def in_text(self, text):
            Asked.sentences += 1
            return super().in_text(text)

        @staticmethod
        def _said(text):
            Asked.sentences += 1
            return Finder._said(text)
    asked = Asked(the_atlas())
    S = seen(frame(), places=lambda: asked, pilots=[pilot(moon, ("Clear it", "Go to a field above Euterpe")), pilot(PADRE)])
    changes = Changes()
    changes.visible(S)
    Drawn(panel, S)
    Asked.sentences = 0
    for _ in range(30):
        changes.visible(S)
        Drawn(panel, S)
    check("a second of redraws looks into no sentence again", Asked.sentences == 0, Asked.sentences)
    for goal in (Spot("Stanton2b", "Shubin Mining Facility SCD-1 and all that is around it", (0.0, 295.0, 0.0)), Spot("Nyx1", "X" * 120, None), PADRE):
        for title in ("Bounty", WORDY["title"]):
            drawn, line, y = row_of(pilot(goal, (title, WORDY["objective"])))
            planet = {"Nyx1": ", Nyx I", "Stanton2b": ", Daymar"}[goal.body]
            mark = next((t for t in line if t[3].endswith(planet)), None)
            check(f"in its column, with the planet whole ({goal.name[:12]}, {title[:8]})", mark is not None and 354 <= mark[0] and mark[1] <= 354 + 220, mark)
            check(f"... and nothing touches ({goal.name[:12]}, {title[:8]})", all(a[1] <= b[0] for a, b in zip(line, line[1:])) and
                  mark and ring_of(drawn, mark[0], y)[0] and [t for t in line if 354 <= t[0] < mark[0]][-1][1] <= mark[0] - 12, [(round(t[0]), round(t[1]), t[3]) for t in line])
    names = [f"Facility {'x' * n} S1-{n}" for n in range(1, 30)]
    cut = [mark for title in ("Put a Stop to Tango Oram", "Orange Lvl. Contract", "WWWWWWWWWW") for name in names
           for line in [row_of(pilot(Spot("Nyx1", name, None), (title, "Go")))[1]] for mark in [next(t for t in line if t[3].endswith(", Nyx I"))]
           if "..." in mark[3] and mark[1] - mark[0] + drawn.text_width(name, 11.5, 600) - drawn.text_width(mark[3].removesuffix(", Nyx I"), 11.5, 600) <= 354 + 220 - mark[0]]
    check("no place is cut that would have fitted", cut == [], cut[:3])
    S, T = seen(frame(title=""), pilots=[pilot(PADRE)]), seen(frame(title=""), pilots=[pilot()], places=None)
    check("the compact rows, that have no mission, are as they were", Drawn(compact_panel, S).strokes == Drawn(compact_panel, T).strokes)


# 6. When it draws ------------------------------------------------------------------------------------------------

def redraw_checks():
    def draws(before, after, compact=False):
        changes = Changes(compact)
        changes.visible(before)
        after.t = before.t + 1
        return changes.visible(after)

    nowhere = frame("Neutralize Tango Oram")
    check("nothing new, nothing drawn", not draws(seen(frame()), seen(frame())))
    check("the atlas that comes draws the mark", draws(seen(frame(), places=lambda: None), seen(frame())))
    moved = seen(frame("Deliver it to Lorville", at=AT_LORVILLE))
    away = seen(frame("Deliver it to Lorville", at=AT_LORVILLE))
    away.here = Spot("Stanton1", "Lorville", (1000.0, 0.0, 0.0))
    check("another distance is drawn", draws(moved, away))
    for compact in (False, True):
        check(f"a pilot's new place is drawn where it shows ({'compact' if compact else 'full'})", draws(
            seen(nowhere, pilots=[pilot()]), seen(nowhere, pilots=[pilot(PADRE)]), compact) is not compact)
    check("in PVP, where none shows, none draws", not draws(seen(nowhere, pilots=[pilot()], view="pvp"), seen(nowhere, pilots=[pilot(PADRE)], view="pvp")))
    S = seen(frame(), pilots=[pilot(PADRE, handle=f"Pilot_{n}") for n in range(8)])
    check("the panel is no taller for it", max(t[2] for t in Drawn(panel, S).texts) < HMAX and ROW_H == 21)


for title, body in (("the tracker", tracker_checks), ("the group", group_checks), ("who gives them", wiring_checks), ("my line", line_checks), ("the rows", row_checks),
                    ("the redraws", redraw_checks)):
    section(title, body)
finish()
