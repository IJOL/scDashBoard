r"""Tests for helpers.core.actions: the game's list of actions as words, groups and
answers.

Run from the project root:  .venv\Scripts\python.exe tests\test_actions.py

Plain functions over plain data: no wx, no game. The names are made up, or the ones
the SDK itself mentions; the real list comes from the game when the app runs.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


try:
    from helpers.core.actions import (
        DEFAULT_HOLD_MS, HOLD_CHOICES_MS, Action, actions_from, answer, favourites, grouped, hold_text, matches, one_line,
    )
except ImportError as exc:
    check("actions imports", False, f"{type(exc).__name__}: {exc}")
    finish()


def named(name, category="", holdable=False):
    return {"name": name, "category": category, "holdable": holdable}


# 1. Words ---------------------------------------------------------------------------------
for name, label in (
    ("v_toggle_landing_system", "Toggle landing system"),
    ("pl_exit", "Exit"),
    ("foip_pushtotalk", "Foip pushtotalk"),
    ("v_attack1_group2", "Attack1 group2"),
    ("MixedCase", "MixedCase"),
    ("v_ATC_request", "ATC request"),
    ("v_", "v_"),
    ("__odd__name__", "Odd name"),
    # names the game gave (5.0 PTU, 2026-11-22), with its shorthand said as the game says it
    ("v_ifcs_toggle_esp", "IFCS toggle ESP"),
    ("v_ifcs_gsafe_off", "IFCS G-safe off"),
    ("v_atc_request", "ATC request"),
    ("v_vtol_on", "VTOL on"),
    ("v_master_mode_set_scm", "Master mode set SCM"),
    ("v_toggle_qdrive_engagement", "Toggle quantum drive engagement"),
    ("v_toggle_all_doorlocks", "Toggle all door locks"),
    ("v_flightready", "Flight ready"),
    ("mobiglas", "MobiGlas"),
    ("emote_salute", "Emote salute"),
):
    got = Action(name, "", False).label
    check(f"{name} reads {label}", got == label, got)
for category, group in (("spaceship_movement", "SPACESHIP MOVEMENT"), ("", "OTHER"), ("  ", "OTHER"),
                        ("Turret Movement", "TURRET MOVEMENT")):
    got = Action("v_a", category, False).group
    check(f"the category {category!r} reads {group}", got == group, got)

check("the search finds an action by the game's shorthand and by its words",
      matches(Action("v_toggle_qdrive_engagement", "", False), "qdrive")
      and matches(Action("v_toggle_qdrive_engagement", "", False), "quantum drive"))

# What cannot be undone: a click on it is not enough.
for name, asks in (("v_self_destruct", True), ("v_eject", True), ("v_emergency_exit", True), ("V_Self_Destruct", True),
                   ("v_eject_all", True), ("v_jettison_volatile_cargo", True), ("v_reject_call", False), ("v_toggle_landing_system", False), ("v_power_set_off", False)):
    got = Action(name, "", False).no_way_back
    check(f"{name} {'has no way back' if asks else 'can be undone'}", got is asks, got)

# In the list that LIVE gave on 2026-12-25 they are four, and no other one looks like them.
import json  # noqa: E402

LIVE = json.loads((Path(__file__).resolve().parents[1] / "tools" / "actions-example.json").read_text(encoding="utf-8"))
got = sorted(entry["action_name"] for entry in LIVE if Action(entry["action_name"], "", False).no_way_back)
check("of LIVE's own, four have no way back", got == ["v_eject", "v_emergency_exit", "v_jettison_volatile_cargo", "v_self_destruct"], got)

odd = Action("v_new\x1bline\n" + "x" * 200, "cat\tegory\n" + "y" * 200, False)
check("a name and a category become one line, cut when they are too long", odd.label.isprintable() and odd.group.isprintable()
      and len(odd.label) <= 60 and len(odd.group) <= 60 and odd.label.startswith("New line x") and odd.group.startswith("CAT EGORY Y"),
      (ascii(odd.label), ascii(odd.group)))

# 2. The game's list -----------------------------------------------------------------------
got = actions_from([named("v_b", "x", True), named("v_a"), named("v_b", "y"), named(""), named("  "), {"name": None},
                    {"category": "x"}, {"name": "v_c"}, {"name": "v_d", "category": None, "holdable": 1}])
check("a repeated name keeps the first, and nameless ones go",
      got == [Action("v_b", "x", True), Action("v_a", "", False), Action("v_c", "", False), Action("v_d", "", True)], got)
check("an empty list is an empty list", actions_from([]) == [])

LANDING = Action("v_toggle_landing_system", "spaceship_movement", False)
PING = Action("v_invoke_ping", "spaceship_scanning", True)
AUTOLAND = Action("v_toggle_autoland", "spaceship_movement", False)
EXIT = Action("pl_exit", "", False)
ALL = [PING, LANDING, EXIT, AUTOLAND]

# 3. The search ----------------------------------------------------------------------------
check("the search takes any words of the label, the game's name or the group, in any case",
      all(matches(LANDING, query) for query in ("land sys", "LANDING", "v_toggle", "spaceship", "system movement", "")))
check("... and needs all of them", not matches(LANDING, "land x") and not matches(LANDING, "ping"))
check("spaces around change nothing", matches(LANDING, "  landing  ") and matches(LANDING, "   "))

# 4. Groups and favourites -----------------------------------------------------------------
got = grouped(ALL)
check("the groups and their actions go in alphabetical order", got == [
    ("OTHER", [EXIT]), ("SPACESHIP MOVEMENT", [AUTOLAND, LANDING]), ("SPACESHIP SCANNING", [PING])], got)
got = grouped(ALL, "land")
check("a search leaves only the groups with a match", got == [("SPACESHIP MOVEMENT", [AUTOLAND, LANDING])], got)
check("... or none", grouped(ALL, "zzz") == [] and grouped([]) == [])
got = favourites(ALL, ["pl_exit", "v_gone", "v_invoke_ping", "pl_exit"])
check("favourites keep the order they were marked in, without the ones the game does not list now",
      got == [EXIT, PING], got)
check("a saved list that is not a list gives none", favourites(ALL, None) == [] and favourites(ALL, "pl_exit") == []
      and favourites(ALL, 5) == [] and favourites(ALL, {"pl_exit": 1}) == [])
check("... nor does something odd inside it stop the others", favourites(ALL, [{"x": 1}, 5, None, "pl_exit"]) == [EXIT])

# 5. Holding -------------------------------------------------------------------------------
check("the lengths of a hold: 1 s to begin with, 10 s at most",
      HOLD_CHOICES_MS == (500, 1000, 2000, 5000, 10000) and DEFAULT_HOLD_MS == 1000)
check("they read in seconds", [hold_text(ms) for ms in HOLD_CHOICES_MS] == ["0.5", "1", "2", "5", "10"],
      [hold_text(ms) for ms in HOLD_CHOICES_MS])

# 6. Answers -------------------------------------------------------------------------------
for status, expected in (
    ("OK", ("sent", "good")),
    ("FILTERED", ("blocked by the game", "wait")),
    ("RATE_LIMITED", ("too soon", "wait")),
    ("MAP_INACTIVE", ("not available now", "wait")),
    ("UNKNOWN_ACTION", ("not allowed", "bad")),
    ("HOLD_NOT_ALLOWED", ("cannot be held", "bad")),
    ("FAILED", ("failed", "bad")),
    ("NOT_CONNECTED", ("not connected", "bad")),
    ("UNAVAILABLE", ("not connected", "bad")),
    ("UNAUTHENTICATED", ("not connected", "bad")),
    ("DEADLINE_EXCEEDED", ("no answer", "bad")),
    ("UNSPECIFIED", ("failed (UNSPECIFIED)", "bad")),
    ("99", ("failed (99)", "bad")),
):
    got = answer(status)
    check(f"{status} reads {expected[0]!r}", got == expected, got)

# 7. Texts of the game ---------------------------------------------------------------------
got = one_line("  a\r\nb\tc\x00d\x1b[0m   e  ")
for code in ("PERMISSION_DENIED", "FAILED_PRECONDITION", "UNIMPLEMENTED"):
    check(f"a press refused with {code}: the actions are off in the game", answer(code) == ("off in the game", "bad"), answer(code))
met = {code: answer(code) for code in ("NOT_IN_GAME", "PLAYING", "LATE", "LOST")}
check("what an order may meet before it gets to the game", met == {"NOT_IN_GAME": ("not in the game", "wait"), "PLAYING": ("playing a capture", "wait"),
                                                                  "LATE": ("too late", "wait"), "LOST": ("did not get to the group", "bad")}, met)
check("a text of the game becomes one line", got == "a b c d [0m e", ascii(got))
got = one_line("x" * 200)
check("... of 120 characters at most", got == "x" * 119 + "\u2026" and one_line("y" * 120) == "y" * 120, len(got))
check("... and nothing is nothing", one_line("") == "" and one_line(None) == "")

finish()
