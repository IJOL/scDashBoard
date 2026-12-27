# The pilot on foot — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the own block says, on foot, what the telemetry already sends: the player's name,
eight figures of the body and of the place, the health's ceiling; and the mission line says
how long the contract has left.

**Architecture:** the tracker keeps one more record, `Person`, read from the actor and kept
over frames without one, as the vitals are. A new module, `foot.py`, draws the block out of
`panel.py`'s pieces, as `pvp.py` and `orders_line.py` do. The overlay's tick puts on the state
what is not in the frame: the time of day and whether the balance shows.

**Tech Stack:** Python 3.12, GDI+ through the overlay's canvas; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-27-maps-and-on-foot-design.md`, section 1; approved
by the user on 2026-12-27 with one change: their own name where it says PILOT.

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\maps`, branch `maps`; absolute paths, `git -C`; rebase onto `main` after every commit.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`. Suite: `tools/dev/run-suite-parallel.sh <worktree> <out dir>`, through `tools/dev/quiet.py` while the user plays.
- Only telemetry: nothing here reads the Game.log.
- In a ship nothing changes but the contract's time left; the heights of the panel stay.
- The balance never leaves the PC: not in the group's state, not in a log.
- UI text in English, exactly as written here. Commit messages in English, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. A field that the game leaves out: proto3 omits a zero, so no gravity is weightlessness and not "unknown", but no vitals at all is unknown. (Task 1.)
2. Figures that are no figures: FLT_MAX, NaN and Infinity as protobuf's JSON writes them, an int64 as text. (Task 1.)
3. A long name, `People's Alliance`, a balance of eleven digits: nothing leaves its column, in both layouts. (Task 2.)
4. A pulse that changes in every frame must not redraw the overlay ten times a second. (Task 2.)
5. A capture played days later: its contract's end is long past. (Task 3.)

---

### Task 1: What the game says of the person

**Files:** modify `src/helpers/overlay/state.py`; test `tests/test_on_foot.py`

**Produces:** `PanelState.handle: str`, `PanelState.person: Person`;
`Person(ceiling=100.0, oxygen=None, heart=None, heat=None, outside=None, pressure=None, gravity=None, radiation=None, drunk=0, law="", lawless=False, balance=None)`;
`read_person(actor: dict, before: Person) -> Person`; `MissionCache.mission["ends"]: float | None` (unix seconds).

- [ ] **Step 1:** the tests: every field from a full actor; `ceiling` and `oxygen` in hundredths of their gauges; a missing zero is 0 when there are vitals, and None when there are none; no environment keeps the last outside and radiation; FLT_MAX, `"NaN"`, `"Infinity"` and text give None; `uec_balance` as `"1204500"`; `lawless` when there is no jurisdiction or its id is `UnclaimedSpace`; the person outlives a frame without the actor and not a change of the game's state; `handle` is the last name heard; `ends` from `ends_at_unix_ms`, None without it.
- [ ] **Step 2:** run them: they fail for want of `Person`.
- [ ] **Step 3:** `Person`, `read_person` and their place in `Tracker.update`.
- [ ] **Step 4:** they pass, and so does `tests/test_overlay.py`.
- [ ] **Step 5:** commit.

### Task 2: The block on foot

**Files:** create `src/helpers/overlay/foot.py`; modify `src/helpers/overlay/panel.py`, `overlay.py`, `src/config.json.template`, `src/helpers/ui/settings_schema.py`, `src/gui.py` (the self-test's list); test `tests/test_on_foot.py`

**Consumes:** `S.handle`, `S.person`. **Produces:** `foot.cells(S) -> [(label, value, color)]`, `foot.own(c, S)`, `foot.compact_own(c, S)`, `foot.figures(S) -> tuple`; `S.show_balance`; `overlay.balance` (bool, true).

- [ ] **Step 1:** the tests, on the canvas that writes down every stroke: the name where PILOT was, cut when it is long, and PILOT only while there is none; the eight cells with their texts (`-12 °C`, `0.31 atm`, `0.90 g`, `0`, `36.5 °C`, `128`, `Ungoverned`, `1,204,500`), `--` for what is unknown, never `-0`; BODY amber under 35.5 or over 38.5 and red under 34 or over 40, RADIATION amber over 0, LAW amber where there is none (`None` as its text); the red end of the bar and of the ring from the ceiling to 100, and none at 100; `ON FOOT - MAX HEALTH 88` in amber, also for EVA and SEATED; chips `O2 64` under 95 and `INTOXICATED`, amber at 1 and red over it; BALANCE left out with the switch off; every text inside its column, with the longest of each; compact: name, bar, chips, pulse, and the three figures of outside; a pulse that moves in every frame redraws at most five times a second, and a still one none; the state for the group has no balance.
- [ ] **Step 2:** run them: they fail for want of `foot`.
- [ ] **Step 3:** `foot.py`; `_own` and `_compact_own` hand it the pilot without a ship; `_compass`, `own_chips`, `status_line` and `Changes` learn the ceiling and the chips.
- [ ] **Step 4:** they pass, with the overlay's other tests.
- [ ] **Step 5:** commit.

### Task 3: The time that the contract has left

**Files:** modify `panel.py`, `overlay.py`; test `tests/test_on_foot.py`

**Produces:** `panel.time_left(S) -> (text, color) | None`, from `S.mission["ends"]` and `S.wall` (unix seconds, None in a replay).

- [ ] **Step 1:** the tests: `42:10` dim, `9:59` amber, `1:59` red, `1:42:10` over an hour; nothing without an end, when it is past, over a hundred hours away, in a replay or in PVP; it stands at the right, after the progress, and the mission's words end before both; without an end the line is as it was, stroke by stroke; it redraws once a second.
- [ ] **Step 2:** they fail. **Step 3:** `time_left`, `_mission_line`, the signature. **Step 4:** they pass.
- [ ] **Step 5:** commit.

### Task 4: The guide, the pictures, and the look of it

**Files:** `docs/GUIDE.md`, `README.md`, `docs/images/overlay-on-foot.png`, `tools/dev/render_shots.py`, the design's pictures, `docs/TODO.md`

- [ ] The guide says each figure and when it warns; the README's picture is the real painter's, with an invented pilot; the design's pictures of the block are replaced with it.
- [ ] Suite, `tools/dev/whole_app.py`, mutants of the three tasks, a fresh review of the branch, one pass of fixes.
