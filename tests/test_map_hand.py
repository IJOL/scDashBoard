r"""Tests for the hand on the map (helpers.overlay.map_hand): another planet, nearer, moving it, a
place that is picked, and until when what it chose holds.

Run from the project root:  .venv\Scripts\python.exe tests\test_map_hand.py
"""

import math
import sys
import types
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


from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay.map_hand import STEPS, MapHand, ago  # noqa: E402
from helpers.overlay.map_view import Frame, place_in  # noqa: E402
from helpers.overlay.whereabouts import Here  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
PADRE = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
HUB = Spot("Nyx1", "Covalex Hub", (0.0, 1000.0, 0.0))
SIZE = (480, 240)
NOW = 1_800_000_000.0


def state(goal=PADRE, here=HUB, meets=(), exact=None):
    return types.SimpleNamespace(places=FINDER, goal=goal, here=here, meets=tuple(meets), exact=exact, wall=NOW, participants=[], jump=None, arrived=None)


def called(handle, spot, at, own=False):
    return types.SimpleNamespace(handle=handle, own=own, meet=types.SimpleNamespace(spot=spot, at=at))


def view_checks():
    hand, S = MapHand(), state()
    alone = hand.look(S, "")
    check("untouched it is the map's own", (alone.body, [row.mark.kind for row in alone.rows], alone.hint) == ("Nyx1", ["contract", "me"], ""), alone)
    hand.nearer(alone, True)
    near = hand.look(S, "")
    check("nearer is the next step, with the same in the middle", near.frame.zoom == min(s for s in STEPS if s > alone.frame.zoom) and near.frame.longitude == alone.frame.longitude, (alone.frame, near.frame))
    for _ in range(20):
        hand.nearer(hand.look(S, ""), True)
    check("... up to the last", hand.look(S, "").frame.zoom == STEPS[-1])
    for _ in range(20):
        hand.nearer(hand.look(S, ""), False)
    check("... and back to the whole planet", hand.look(S, "").frame.zoom == 1.0 and hand.look(S, "").frame.latitude == 0.0, hand.look(S, "").frame)

    hand.let_go()
    hand.nearer(hand.look(S, ""), True)
    before = hand.look(S, "").frame
    hand.hold(hand.look(S, ""))
    hand.drag(0.25, -0.1)
    after = hand.look(S, "").frame
    check("what is held goes with the mouse", abs((before.longitude - after.longitude) % 360 - 90 / before.zoom) < 1e-6 and abs(before.latitude - after.latitude - 18 / before.zoom) < 1e-6, (before, after))
    hand.drag(0.5, 0.0)
    check("... from where it was held, not from the last look", abs((before.longitude - hand.look(S, "").frame.longitude) % 360 - 180 / before.zoom) < 1e-6)
    hand.drag(0.0, 50.0)
    top = hand.look(S, "").frame
    check("... and the map ends at its poles", abs(top.latitude + 90 / top.zoom - 90) < 1e-6, top)
    hand.drop()
    hand.drag(0.9, 0.0)
    check("dropped, it moves no more", hand.look(S, "").frame == top)

    atlas = FINDER.atlas
    hand.turn(atlas, hand.look(S, ""), 1)
    there = hand.look(S, "")
    check("the next planet, as it is by itself", there.body == sorted(atlas.bodies)[1] and there.frame.zoom == 1.0, there)
    hand.turn(atlas, there, -1)
    hand.turn(atlas, hand.look(S, ""), -1)
    check("... and the one before, round the end", hand.look(S, "").body == sorted(atlas.bodies)[-1])
    hand.let_go()
    check("... and back to the one the map chooses", hand.look(S, "") == alone)


def pick_checks():
    hand, S = MapHand(), state()
    shown = hand.look(S, "")
    at = place_in(shown.frame, PADRE.km)
    hand.pick(S, shown, at[0] + 8 / 480, at[1], SIZE)
    picked = hand.look(S, "")
    check("a click on a mark takes it, with a ring around it", hand.picked == PADRE and picked.ring == PADRE.km and picked.rows[0].mark.name == "Padre's Storage", picked.rows[0])
    check("... and it heads the list, once", round(picked.rows[0].km) == 1571 and [row.mark.kind for row in picked.rows] == ["contract", "me"], picked.rows)
    crowded = Finder(the_atlas([["", f"Site {n}", "Site", "", "Nyx1", -600.0 + n, 1.0, -800.0, ""] for n in range(-4, 5)]))
    S.places = crowded
    beside = place_in(shown.frame, (-560.0, 1.0, -830.0))
    S.places = Finder(the_atlas([["", "Another Site", "Site", "", "Nyx1", -560.0, 1.0, -830.0, ""]]))
    hand.pick(S, shown, (at[0] + 3 * beside[0]) / 4, (at[1] + 3 * beside[1]) / 4, SIZE)
    check("... though there are places by the dozen around it, and one is nearer", hand.picked == PADRE and math.dist((at[0] * 480, at[1] * 240), (beside[0] * 480, beside[1] * 240)) < 12, hand.picked)
    S.places = crowded
    S.places = FINDER
    hand.pick(S, shown, at[0] + 14 / 480, at[1], SIZE)
    check("... and not one that is farther than twelve pixels", hand.picked is None and hand.look(S, "").ring is None)
    yard = place_in(Frame(180.0, 0.0, 1.0), (0.0, 0.0, 1000.0))
    whole = shown._replace(frame=Frame(180.0, 0.0, 1.0))
    hand.pick(S, whole, yard[0], yard[1] + 0.001, SIZE)
    check("any place of the atlas, with what it is", hand.look(S, "").rows[0].mark.name in ("The Yard", "Survey Site", "Derelict Outpost") and hand.look(S, "").rows[0].mark.note == "Site" and
          [row.mark.kind for row in hand.look(S, "").rows] == ["place", "contract", "me"], hand.look(S, "").rows[0])
    me = Spot("Nyx1", "3.2 km from Padre's Storage", (-601.0, 3.0, -799.0))
    S = state(here=me, exact=Here(me, NOW - 130, True))
    shown = hand.look(S, "")
    zoomed = shown._replace(frame=Frame(180.0, -53.0, 32.0))
    at = place_in(zoomed.frame, me.km)
    hand.pick(S, zoomed, at[0], at[1], SIZE)
    check("my own mark too: to say where I am", hand.picked == me, hand.picked)
    check("my row says how long ago my spot was read", [row.mark.note for row in hand.look(S, "").rows if row.mark.kind == "me"] == ["you, 2 min ago"], hand.look(S, "").rows)
    check("how long ago reads so", [ago(s) for s in (0, 59, 60, 3599, 3600, 90000)] == ["just now", "just now", "1 min ago", "59 min ago", "1 h ago", "25 h ago"], [ago(s) for s in (0, 59, 60, 3599, 3600, 90000)])


def leftover_checks():
    """What was picked may go: the place that it was at stays picked, and says nothing that is no longer so."""
    from helpers.overlay.map_view import Mark
    yard = Spot("Nyx1", "The Yard", (0.0, 0.0, 1000.0))
    hand, S = MapHand(), state(goal=None, here=None, meets=[called("Me", yard, NOW, own=True)])
    shown = hand.look(S, "")
    hand.pick(S, shown, *place_in(shown.frame, yard.km), SIZE)
    check("my meeting, picked, is my meeting", [row.mark.kind for row in hand.look(S, "").rows] == ["meet"] and hand.picked == yard, hand.look(S, "").rows)
    S.meets = ()
    after = hand.look(S, "")
    check("... and taken away it is a place like any other", [row.mark for row in after.rows] == [Mark("place", "The Yard", "", yard)] and after.ring == yard.km and hand.picked == yard, after.rows)

    before, now = Spot("Nyx1", "3.2 km from Padre's Storage", (-601.0, 3.0, -799.0)), Spot("Nyx1", "Covalex Hub", (0.0, 1000.0, 0.0))
    hand, S = MapHand(), state(goal=None, here=before, exact=Here(before, NOW - 600, True))
    shown = hand.look(S, "")
    hand.pick(S, shown, *place_in(shown.frame, before.km), SIZE)
    check("I pick myself", hand.picked == before)
    S.here, S.exact = now, Here(now, NOW, True)
    after = hand.look(S, "")
    check("... and where I am later is what is picked: MEET HERE is said there", hand.picked == now and after.ring == now.km and [row.mark.kind for row in after.rows] == ["me"], (hand.picked, after.rows))
    S.here, S.exact = Spot("Nyx1", "Nyx I", None), None
    after = hand.look(S, "")
    check("... until nobody knows where that is", hand.picked is None and after.ring is None and [row.mark.kind for row in after.rows] == ["me"], (hand.picked, after.rows))


def until_checks():
    def chosen(S):
        hand = MapHand()
        hand.look(S, "")
        hand.turn(FINDER.atlas, hand.look(S, ""), 2)
        assert hand.look(S, "").body != "Nyx1"
        return hand
    S = state(meets=[called("Vexa_Nova", PADRE, NOW)])
    for what, later, holds in (("nothing new", state(meets=S.meets), True), ("another place of the contract", state(goal=HUB, meets=S.meets), False), ("the contract ends", state(goal=None, meets=S.meets), False),
                               ("somebody else's meeting", state(meets=[called("Vexa_Nova", HUB, NOW + 5), *S.meets]), False), ("a meeting of my own", state(meets=[called("Me", HUB, NOW + 5, own=True), *S.meets]), True),
                               ("a meeting that is taken away", state(), True), ("one of before, of a pilot who comes back", state(meets=[*S.meets, called("Ana", HUB, NOW - 500)]), True),
                               ("I leave the planet", state(here=None, meets=S.meets), True), ("I walk to another place of it", state(here=PADRE, meets=S.meets), True),
                               ("I come to another", state(here=Spot("Stanton1", "Hurston", None), meets=S.meets), False)):
        hand = chosen(S)
        body = hand.look(S, "").body
        check(f"{what}: what was chosen {'holds' if holds else 'is let go'}", (hand.look(later, "").body == body) is holds, hand.look(later, "").body)
    hand = chosen(S)
    body = hand.look(S, "").body
    check("a meeting that comes and goes is nothing new", [hand.look(state(meets=meets), "").body for meets in ((), S.meets, (), S.meets)] == [body] * 4)
    hand = chosen(S)
    hand.look(state(here=None, meets=S.meets), "")
    check("leaving a planet and coming back to it is nothing new", hand.look(S, "").body != "Nyx1")


def button_checks():
    class Meeting:
        def __init__(self, allowed=True, meet=None):
            self.allowed, self.meet = allowed, meet
    hand, S = MapHand(), state()
    def names(shown, meeting):
        return {button.name: (button.says, button.works) for button in hand.buttons(S, shown, meeting)}
    shown = hand.look(S, "")
    got = names(shown, Meeting())
    check("held, the map has its own buttons", got == {"map_prev": ("\u2039", True), "map_auto": ("NYX I", True), "map_next": ("\u203a", True), "map_minus": ("\u2212", True), "map_plus": ("+", True)}, got)
    at = place_in(shown.frame, PADRE.km)
    hand.pick(S, shown, *at, SIZE)
    shown = hand.look(S, "")
    check("with a place picked, MEET HERE", names(shown, Meeting())["map_meet"] == ("MEET HERE", True))
    check("... in Everyone it says what it needs, and does nothing", names(shown, Meeting(allowed=False))["map_meet"] == ("MEET: JOIN A GROUP", False), names(shown, Meeting(allowed=False)))
    mine = Meeting(meet=types.SimpleNamespace(spot=PADRE, at=NOW))
    check("... on my own meeting, it takes it away", names(shown, mine)["map_meet"] == ("CANCEL MEET", True))
    check("... and without a group part there is none", "map_meet" not in names(shown, None))
    S.exact = Here(HUB, NOW, True)
    check("nobody asks where I am when it is known", "map_here" not in names(shown, None) and hand.look(S, "").hint == "")
    S.exact = Here(HUB, NOW, True, ours=True)
    check("... but where it was learnt on this PC it can be said again: it may have been wrong", names(hand.look(S, ""), None)["map_here"] == ("I AM HERE", True) and hand.look(S, "").hint == "",
          (names(hand.look(S, ""), None), hand.look(S, "").hint))
    mine = place_in(Frame(90.0, 0.0, 1.0), HUB.km)
    whole = hand.look(S, "")._replace(frame=Frame(90.0, 0.0, 1.0))
    hand.pick(S, whole, *mine, SIZE)
    check("... not on my own mark, which says nothing new", hand.picked == HUB and "map_here" not in names(hand.look(S, ""), None), hand.picked)
    hand.pick(S, shown, *at, SIZE)
    S.exact = Here(Spot("Nyx1", "Nyx I", None), NOW, False)
    shown = hand.look(S, "")
    check("when the turn of the planet is not, the map says it, and how to say it", "Nyx I" in shown.hint and "I AM HERE" in shown.hint and names(shown, None)["map_here"] == ("I AM HERE", True), (shown.hint, names(shown, None)))
    hand.say("Not there: you typed /showlocation 412 km further north")
    check("when that is not so, the map says why", hand.look(S, "").hint == "Not there: you typed /showlocation 412 km further north", hand.look(S, "").hint)
    hand.pick(S, shown, *at, SIZE)
    check("... until another place is picked", "I AM HERE" in hand.look(S, "").hint, hand.look(S, "").hint)
    S.exact = Here(Spot("Stanton1", "Hurston", None), NOW, False)
    check("... of that planet only", hand.look(S, "").hint == "" and "map_here" not in names(hand.look(S, ""), None))
    S.places = None
    check("without an atlas there is nothing to hold", names(hand.look(S, ""), Meeting()) == {})
    assert math.isfinite(at[0])


def saved_checks():
    def names(shown, meeting):
        return {button.name: (button.says, button.works) for button in hand.buttons(S, shown, meeting)}

    class Meeting:
        meet, allowed = None, True

    cave = Spot("Nyx1", "Good cave", (1000.0, 0.0, 0.0))
    hand, S = MapHand(), state(goal=None, exact=Here(HUB, NOW, True, True))
    S.saved, S.back = ((types.SimpleNamespace(ident=7), cave),), None
    shown = hand.look(S, "")
    whole = shown._replace(frame=Frame(180.0, 0.0, 1.0))
    hand.pick(S, whole, *place_in(whole.frame, cave.km), SIZE)
    check("a saved spot is picked as the others", hand.picked == cave and hand.look(S, "").rows[0].mark.kind == "saved", hand.picked)
    check("... with a button to go back to it and one to forget it, and none to tell the group or to learn from it",
          {name: said for name, said in names(hand.look(S, ""), Meeting()).items() if name in ("map_back", "map_forget", "map_meet", "map_here")} == {"map_back": ("GO BACK", True), "map_forget": ("FORGET", True)}, names(hand.look(S, ""), Meeting()))
    S.back = 7
    check("... or to stop", names(hand.look(S, ""), None)["map_back"] == ("STOP", True))
    check("which one it is", hand.saved(S) == 7)
    kept, S.saved = S.saved, ()
    check("in a capture, which has none, the one that was picked has no buttons", hand.saved(S) is None and "map_back" not in names(hand.look(S, ""), None))
    S.saved = kept
    S.here = Spot("Nyx1", "Good cave", cave.km)
    hand.pick(S, whole, *place_in(whole.frame, cave.km), SIZE)
    hand.unpick()
    shown = hand.look(S, "")._replace(frame=whole.frame)
    hand.pick(S, shown, *place_in(whole.frame, cave.km), SIZE)
    first = hand._picked.kind
    hand.pick(S, shown, *place_in(whole.frame, cave.km), SIZE)
    check("one just saved is under my own mark: a click takes it, and another one takes me", (first, hand._picked.kind) == ("saved", "me"), (first, hand._picked.kind))
    # shared, and those of others (the shared spots' design, 2026-12-31)
    from helpers.overlay.map_hand import spot_buttons
    from helpers.services.saved_spots import Saved
    mine = Saved(7, "Good cave", "Nyx1", "Nyx I", 1.0, (0.0, 0.0, 0.0))
    theirs = mine._replace(ident=-1, by="Ana", key="k")
    for name, saved, back, sharing, wanted in (("one's own", mine, None, True, ["GO BACK", "SHARE", "FORGET"]), ("... that is shared", mine._replace(key="k", group=""), 7, True, ["STOP", "UNSHARE", "FORGET"]),
                                               ("... and with nobody to share with", mine, None, False, ["GO BACK", "FORGET"]), ("another's", theirs, None, True, ["GO BACK", "HIDE"])):
        got = [button.says for button in spot_buttons(saved, back, sharing)]
        check(f"the buttons of {name}", got == wanted, got)
    aim = Saved(0, "Padre's Storage", "Nyx1", "Nyx I", 0.0, (), km=(1.0, 2.0, 3.0))
    check("a place of the game that one goes to is nobody's: it can only be stopped", [button.says for button in spot_buttons(aim, 0, True)] == ["STOP"], spot_buttons(aim, 0, True))
    S.sharing, S.saved, S.here = True, ((theirs, cave),), HUB
    hand.unpick()
    hand.pick(S, whole, *place_in(whole.frame, cave.km), SIZE)
    row = hand.look(S, "").rows[0]
    check("the list says whose it is", (row.mark.name, row.mark.note) == ("Good cave", "shared by Ana"), row)
    from helpers.overlay.map_panel import MAP_SIZE, button_rects
    S.saved = ((mine, cave),)
    for width, (_wide, tall) in MAP_SIZE.items():
        shown = hand.look(S, "")
        rects = button_rects(shown._replace(buttons=hand.buttons(S, shown, None)), width)
        boxes = list(rects.values())
        check(f"the buttons fit, and none is over another ({width})", {"map_back", "map_share", "map_forget"} <= set(rects) and not any(
            a is not b and a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3] for a in boxes for b in boxes), rects)
    hand.unpick()
    check("forgotten, nothing is picked", hand.picked is None and hand.saved(S) is None)


def show_checks():
    hand, S = MapHand(), state(goal=PADRE)
    hand.look(S, "")
    S.goal = Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0))  # it changed while the map was the system's
    hand.show("Stanton2b")
    check("the planet that was opened from the system's map is the one that shows", hand.look(S, "").body == "Stanton2b", hand.look(S, "").body)


for title, body in (("from the system", show_checks), ("the saved spots", saved_checks), ("the view", view_checks), ("the places", pick_checks), ("what is left", leftover_checks), ("until when", until_checks), ("the buttons", button_checks)):
    section(title, body)
finish()
