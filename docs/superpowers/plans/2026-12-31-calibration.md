# How each planet is turned, learnt once and shared: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a planet that one player has measured is known to all, it gets better by itself, and the app says when it does not fit.

**Architecture:** a new `helpers/atlas/calibration.py` has the measurements and the rule that chooses among them, with no network and no window; its class `Calibration` takes the place of `Turns`, and `turn.py` stays with the geometry. `Whereabouts` makes the measurements from readings, as it does today. A small part, `CalibrationSync`, sends and brings them in the thread that `Locations` has already, and both use one client of the server's tables.

**Tech stack:** Python 3.12; tests as scripts that end `FAILURES: none`; the relay's tables, as they are.

**Spec:** `docs/superpowers/specs/2026-12-31-calibration-design.md`. Branch: `shared-spots`.

## Global constraints

- The table is `calibration`, with the columns `key body place degrees at error hand build`; `key` is `"<body>:<place id, or its name when it has none>"`.
- Errors in km: 0.1 at least; 10 for a poor one. Good is under 300 m off to the north or south and in height, and not in a city. Over 10 km off, or near a pole, it is none.
- Two agree when they are nearer than the sum of their errors, and 20 m more for each day between them.
- Asked for on connecting and every 1,800 s; 1,000 rows at most. A row is sent again after 7 days.
- No name nor id of a player in a measurement; no point nor place in the log.
- What is learnt goes in `atlas/calibration.json`; `atlas/turns.json` is only read.
- UI text, comments and commits in English.

## Review focus

1. The table has rows that are odd or hostile: figures that are none, a body that there is not, 1,000 rows of one planet that agree on a wrong turn. The map does not break; and this PC's own good measurement still makes it say that it does not fit. (Tasks 1 and 3)
2. A planet that does not turn (Fuego), and one with no centre in the atlas. (Task 1)
3. The turn changes while a way back is on the overlay: the arrow goes on, with no jump to another place. (Task 2)
4. A capture that plays teaches nothing and sends nothing. (Task 2)
5. A new version of the game arrives, with the atlas still the old one for some seconds. (Task 3)

---

### Task 1: Measurements, and which one is believed

**Files:**
- Create: `src/helpers/atlas/calibration.py`, `tests/test_calibration.py`
- Modify: `src/helpers/atlas/turn.py` (`Turns` and `KNOWN` go to the new file), and who imports them
- Test: `tests/test_turn.py`, `tests/test_whereabouts.py` (the checks of `Turns`)

**Interfaces:**
- Produces: `class Measure(NamedTuple)`: `body: str, place: str, degrees: float, at: float, error: float, hand: bool, build: str, mine: bool = False, game: bool = True`.
- Produces: `error_of(body, point, km, wide) -> float`, that raises `ValueError` as `measure` does.
- Produces: `believed(body, measures, build) -> tuple[Turn | None, bool]`: the turn, and whether this PC's own does not fit with the others.
- Produces: `BUILT_IN: tuple[Measure]`, the four that come with the app, in the place of `KNOWN`; `Calibration(file=None, old=None)` with `of(body) -> Turn | None`, `ours(body)`, `learn(measure)`, `others(rows)`, `doubtful(body) -> bool`, `to_send(rows, now) -> list[Measure]`, `atlas(atlas)`, that tells it the bodies and the build.

- [ ] **Step 1: Write the failing tests:**

```python
def m(place, off_km, error=0.1, hand=False, build="9", mine=False, days=0.0):
    """One of Daymar that is `off_km` of ground away from the true turn, 77 degrees at NOW."""
    ...

for name, measures, wanted in (
        ("none", [], (None, None, False)),
        ("one by itself is more or less", [m("a", 0.0)], (0.0, True, False)),
        ("one by hand is exact", [m("a", 0.0, hand=True)], (0.0, False, False)),
        ("two places that agree are exact, and the best is used", [m("a", 0.15, error=0.2), m("b", 0.0)], (0.0, False, False)),
        ("a good one before a poor one", [m("a", 4.0, error=10.0), m("b", 0.0)], (0.0, True, False)),
        ("a poor one when there is nothing else", [m("a", 4.0, error=10.0)], (4.0, True, False)),
        ("a wrong one against two", [m("a", 30.0, hand=True), m("b", 0.0), m("c", 0.05)], (0.0, False, False)),
        ("mine alone against two: mine, and it does not fit", [m("a", 30.0, mine=True), m("b", 0.0), m("c", 0.05)], (30.0, True, True)),
        ("two of a new version against three", [m("a", 0.0, build="8"), m("b", 0.0, build="8"), m("c", 0.0, build="8"), m("d", 30.0), m("e", 30.05)], (30.0, False, False)),
        ("one of a new version against three", [m("a", 0.0, build="8"), m("b", 0.0, build="8"), m("c", 0.0, build="8"), m("d", 30.0)], (0.0, False, False)),
        ("days apart, they still agree", [m("a", 0.0, days=-20.0), m("b", 0.3)], (0.3, False, False))):
    check(name, off(believed(DAYMAR_BODY, measures, "9")) == wanted, ...)
```

  Also: `error_of` for 21 m off north and 9 m in height gives 0.1; 200 m gives 0.4; 301 m, 9 km, and a city, 10; 11 km raises; the user's readings of Pyro IV, Terminus, Fuego and Nyx I give today's turns; Fuego, that does not turn, takes measurements of any moment; an old `turns.json` is read as made by hand, or as poor when it was rough, and is not written; the first two lines of the Review Focus.

- [ ] **Step 2: Run them.** Expected: FAIL, for there is no `Measure`.
- [ ] **Step 3: Write it.** Every measurement goes to the moment of the newest one by the body's day. The checks of today that say that what is learnt goes before all else change with the spec.
- [ ] **Step 4: Run** `test_calibration`, `test_turn`, `test_whereabouts`. Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `The turn of a planet, from all the measurements that there are`

### Task 2: Each Locate me at a place with a name is a measurement

**Files:**
- Modify: `src/helpers/overlay/whereabouts.py`, `overlay.py`, `src/helpers/services/saved_spots.py`, `src/gui.py`
- Test: `tests/test_whereabouts.py`, `test_overlay_map.py`, `test_saved_spots.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `Whereabouts.said -> str`, what a reading taught or that it does not fit, for 8 s; the overlay puts it at the foot of both maps, after what `Locations.said` has.

- [ ] **Step 1: Write the failing tests:** a reading at a place that the game names is learnt also when the turn is known; the second place makes it exact, "near" goes from the name, and it is said `Now it is known how Daymar turns, from Kudre Ore`; a reading 30 km from where what is known puts the place says `How Daymar turns does not fit any more: make another Locate me at a small place`; a reading that is not near the planet that the game names says `The map of the Stanton system does not fit the game's`; a station in orbit still teaches nothing; the last two lines of the Review Focus that are of this task.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write it.**
- [ ] **Step 4: Run them.** Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `Each Locate me at a place with a name says how the planet turns`

### Task 3: Shared through the server

**Files:**
- Create: `src/helpers/services/server_tables.py` (the `_call` of `services/locations.py`, as `class ServerTables(config, opener)` with `call(method, table, query, body=None)` and `NotDone`), `src/helpers/services/calibration_sync.py`, `tests/test_calibration_sync.py`
- Modify: `src/helpers/services/locations.py`, `src/helpers/core/app_services.py`, `relay/tests/check_tables.py`

**Interfaces:**
- Consumes: `Calibration.others`, `Calibration.to_send`.
- Produces: `class CalibrationSync(calibration, tables, clock=time.time)` with `step()`; `Locations(…, beside=())`, whose thread calls `step()` of each after its own while there is a group part.

- [ ] **Step 1: Write the failing tests:** what one app measures the other knows; what is sent has the columns of the constraints and no name of a player; a poor one, one with no game clock, one of an older version of the game, and one no better than the row of its place are not sent; a row of 8 days is sent again; with no table or no server nothing changes, and what was brought before stays, also after starting again; a failure here does not stop the shared locations, nor the other way round.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Write it,** and the section "calibration" of `check_tables.py`, against the relay on this PC.
- [ ] **Step 4: Run them, `test_locations.py` and the whole suite.** Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `What one player measures of a planet, all know`

### Task 4: What is written about it

**Files:** `docs/GUIDE.md`, `docs/TODO.md`, `docs/live-session.md`, `README.md`

- [ ] **Step 1:** the guide says what is learnt, what is shared and what the three messages mean; `live-session.md` gets a planet that nobody has measured, and Stanton. Commit: `The guide of the calibration`

### After the last task

- One fresh review of these tasks, with the Review Focus; its serious findings are mended with a test that failed first.
- **Ask the user** to make the table on the published server, and to merge and publish v0.2.11 with the shared locations.
