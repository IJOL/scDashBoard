r"""Edge cases of the invented pilots (item 299) that the reviewer's
test_realtime_tester.py leaves out — protocol "Before coding a task item",
step 3:

- the fighter hits a different side in each fight, not always the same one;
- the speeds and the countermeasures are whole numbers, and the boost carries
  at most two decimals, as the shape payload.combat_payload sends;
- the fighter's mode is SCM whenever it is not in quantum, not only QT in it.

The tester itself is never run (it connects to the real server); only its pure
functions are called. Run from the project root:

    .venv\Scripts\python.exe -B tests\agent_tester.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import realtime_tester  # noqa: E402

APP_SHARD = "ptu_use1b_13459838_010"


def fighter_states():
    """Every state the fighter (profile 0) sends over two minutes."""
    out = []
    for t in [i / 2 for i in range(240)]:
        for handle, state in realtime_tester.pilot_states(5, t=t, shard_mode="same", app_shard=APP_SHARD):
            if handle == realtime_tester.PILOT_PREFIX + "1":
                out.append(state)
    return out


def hit_side_varies():
    sides = {state["combat"]["hit"] for state in fighter_states()
             if state["status"] in ("UNDER FIRE", "MISSILE")}
    check("299: the fighter is hit on a different side in each fight, not the same one",
          len(sides) > 1 and sides <= {0, 1, 2, 3}, sorted(sides))


def whole_numbers():
    ships = [state["combat"] for state in fighter_states() if state.get("combat")]
    speeds = {combat["speed"] for combat in ships}
    cm = {value for combat in ships for value in combat["cm"]}
    check("299: the speed and the countermeasures are whole numbers",
          all(isinstance(value, int) for value in speeds | cm),
          (sorted(speeds)[:4], sorted(cm)[:4]))


def two_decimals():
    boosts = {combat["boost"] for state in fighter_states() if state.get("combat")
              for combat in [state["combat"]]}
    check("299: the boost carries at most two decimals",
          all(round(value, 2) == value for value in boosts), sorted(boosts)[:5])


def mode_when_not_quantum():
    modes = {state["status"]: state["combat"]["mode"] for state in fighter_states() if state.get("combat")}
    check("299: the fighter is SCM whenever it is not in quantum",
          all(mode == "QT" if status == "QUANTUM" else mode == "SCM"
              for status, mode in modes.items()), modes)


hit_side_varies()
whole_numbers()
two_decimals()
mode_when_not_quantum()

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
