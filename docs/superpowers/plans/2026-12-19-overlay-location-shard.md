# Overlay Shard, Location and Combat Signals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The overlay shows my location, shard, armistice, CrimeStat and missile lock, and every participant's on one wider line each.

**Architecture:** `overlay/state.py` reads the new fields from the frame into `PanelState` and formats them (`location_text`, `short_shard`). `realtime/payload.py` broadcasts and parses them. `overlay/panel.py` draws a new own location line and single-line participant rows on a wider panel. The overlay window takes its size from the panel's `W` and `HMAX`.

**Tech Stack:** Python 3.12, the project's GDI+ canvas, dependency-free test scripts.

**Spec:** `docs/superpowers/specs/2026-12-19-overlay-location-shard-design.md`

## Global Constraints

- Location text: the two innermost `display_name`s joined by `" › "`; one level alone; unknown is `""` in state and `-` on screen.
- Shard text: `shard_name` when sent; else `pub_euw1b_13459838_230` → `euw1b-230`; anything else as it comes. Realtime carries the full value.
- `MISSILE` status for participants ranks above `UNDER FIRE`; my own status line says `MISSILE LOCK` (red, blinking), ranked just below dead and disabled.
- Tags: `ARMISTICE` (own line) / `ARM` (rows) in green; `CS n` in amber for 1-2 and red for 3 or more; absent when 0 or false.
- A participant's shard is amber when it differs from mine (both non-empty).
- Geometry (user: a bigger overlay is fine; each participant on one line): `W = 840`, `LOCATION_H = 18`, `ROW_H = 21`; `OWN_H`, `MISSION_H` and `EVENT_H` unchanged; `HMAX = OWN_H + LOCATION_H + MISSION_H + 8 * ROW_H + EVENT_H`.
- Realtime `player_state` adds `location` (str), `crime_stat` (int), `armistice` (bool). Missing or ill-typed fields default to `""`, 0 and False.
- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\location-shard` (branch `location-shard`), absolute paths, `git -C`; English commit messages ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; rebase onto main after each commit; tests run with `<worktree>\.venv\Scripts\python.exe -B tests\<file>.py`, expected last line `FAILURES: none`.

## Review Focus

1. **Actor-less frames mid-session** (26 in the live capture). Location, CrimeStat and armistice keep their last values; a new game session clears them, like the shard.
2. **Payloads from older or broken clients.** No `location`/`crime_stat`/`armistice`, or `"crime_stat": "x"`, give `""`, 0 and False, without crashing.
3. **Very long texts.** A long location, mission or handle is cut with an ellipsis inside its column and never overlaps the next one.
4. **The tallest panel.** 8 participants plus an event line give exactly `HMAX`, and drawing stays inside the window buffer.
5. **Unknown shard forms and a missing own shard.** `""`, `local` and a name with spaces show as they come, and no participant shard turns amber while mine is unknown.

---

### Task 1: State and realtime data

**Files:**
- Modify: `src/helpers/overlay/state.py` (helpers; `Tracker.update` fills `S.location`, `S.crime_stat`, `S.armistice`, `S.missile`)
- Modify: `src/helpers/realtime/payload.py` (`STATUS_MISSILE`, `participant_status`, `player_state_payload`, `participant_from_envelope`)
- Test: `tests/test_overlay.py`, `tests/test_realtime.py` (new sections)

**Interfaces:**
- Produces in `helpers.overlay.state`:
  - `location_text(location: dict | None) -> str` (an `ActorLocation` dict).
  - `short_shard(raw: str) -> str`.
  - `PanelState` gains `location: str`, `crime_stat: int`, `armistice: bool` (cached like `shard`), and `missile: bool` (`S.ship` and the `misl` annunciator at minor or major).
- Produces in `helpers.realtime.payload`:
  - `STATUS_MISSILE = "MISSILE"`.
  - `participant_status` returns it after DISABLED and before UNDER FIRE.
  - `player_state_payload` adds `location`, `crime_stat` and `armistice`.
  - `participant_from_envelope` rows gain `location`, `crime_stat` and `armistice` with safe defaults.

- [ ] **Step 1: Write the failing tests**

```python
LOC = {"hierarchy": [{"name": "nyx", "display_name": "Nyx System"}, {"display_name": "Nyx"},
                     {"display_name": "People's Service Station Alpha"}], "armistice_zone": True}
check("innermost two levels", location_text(LOC) == "Nyx › People's Service Station Alpha")
check("one level alone", location_text({"hierarchy": [{"display_name": "Nyx System"}]}) == "Nyx System")
check("unknown location is empty", location_text(None) == "" and location_text({"hierarchy": []}) == "")
check("shard id shortened", short_shard("pub_euw1b_13459838_230") == "euw1b-230")
check("other shard forms as they come", short_shard("") == "" and short_shard("local") == "local" and short_shard("EU West 230") == "EU West 230")  # RF5
t = Tracker()
S = t.update(frame(actor={"vitals": {"health": {"current": 100.0}}, "state": {"location": LOC, "crime_stat": 2}}), 1.0)
check("location, armistice and crime stat read", S.location == "Nyx › People's Service Station Alpha" and S.armistice and S.crime_stat == 2)
S = t.update({k: v for k, v in frame().items() if k != "actor"}, 1.1)
check("an actor-less frame keeps them", S.location.startswith("Nyx") and S.armistice and S.crime_stat == 2)   # RF1
S = t.update(frame(game={"state": "GAME_STATE_LOADING"}), 1.2)
check("a new session clears them", S.location == "" and not S.armistice and S.crime_stat == 0)
S = t.update(frame(vehicle={"state": {**frame()["vehicle"]["state"], "annunciators": {"misl": "ANNUNCIATOR_STATE_MAJOR_FLASHING"}}}), 2.0)
check("missile lock read from the misl annunciator", S.missile)
# test_realtime.py
check("MISSILE ranks above UNDER FIRE", participant_status(state(ship=True, missile=True, under_fire=True)) == "MISSILE")
check("payload carries location, crime stat and armistice", {"location", "crime_stat", "armistice"} <= set(player_state_payload(S_like, "Me")))
row = participant_from_envelope("Old", {"type": "player_state", "status": "FLYING"})
check("an old client's row gets safe defaults", row["location"] == "" and row["crime_stat"] == 0 and row["armistice"] is False)  # RF2
check("an ill-typed crime stat is 0", participant_from_envelope("X", {"crime_stat": "x"})["crime_stat"] == 0)
```

`state(...)` and `S_like` are the realtime test's existing PanelState-like stand-ins, extended with `missile`, `location`, `crime_stat` and `armistice`.

- [ ] **Step 2: Run and verify they fail**

Run the two test files. Expected: `ImportError` for `location_text`.

- [ ] **Step 3: Implement**

In `Tracker.update`, cache like the shard: reset on a session change, and update from `actor.state` only when the `actor` sub-frame exists. Absent `crime_stat` means 0 and absent `armistice_zone` means False when the actor is present. `short_shard` uses `^[a-z]+_([a-z0-9]+)_\d+_(\d+)$`, giving `"<1>-<2>"`.

- [ ] **Step 4: Run all test files and verify they pass**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/helpers/overlay/state.py src/helpers/realtime/payload.py tests/test_overlay.py tests/test_realtime.py
git -C <worktree> commit -m "Read location, CrimeStat, armistice and missile lock, and share them over realtime"
git -C <worktree> rebase main
```

---

### Task 2: The wider panel with the location line and one-line participants

**Files:**
- Modify: `src/helpers/overlay/panel.py` (geometry, `STATUS_COLORS`, `status_line`, `height`, `Changes.visible`, `_own_location_line`, participant rows)
- Modify: `README.md` (overlay paragraph)
- Test: `tests/test_overlay.py` (geometry section rewritten, new checks)

**Interfaces:**
- Consumes: `S.location`, `S.shard`, `S.crime_stat`, `S.armistice`, `S.missile`, `short_shard`, and the participant rows' `location`, `shard`, `crime_stat`, `armistice` (Task 1).
- Produces: `W = 840`, `LOCATION_H = 18`, `ROW_H = 21`, `HMAX` as in Global Constraints. `height(S) = OWN_H + LOCATION_H + MISSION_H + ROW_H * len(S.participants) + (EVENT_H if event_line(S) else 3)`.

- [ ] **Step 1: Write the failing tests** (replacing the old 372-wide geometry checks)

```python
check("wider panel", W == 840 and ROW_H == 21 and LOCATION_H == 18)
check("height with four participants, no event line", height(S10) == OWN_H + LOCATION_H + MISSION_H + 4 * ROW_H + 3 == 208)
check("tallest panel is HMAX", height(eight_with_event) == HMAX == 307)                                   # RF4
check("missile lock tops the own status line", status_line(missile_state)[0] == "MISSILE LOCK" and status_line(missile_state)[1] == RED)
check("location, shard and tags change the signature", Changes().visible(S) and changed_after_location_edit)
check("a long location is fitted within its column", canvas.text_width(fit(canvas, "X" * 200, 11, 130), 11) <= 130)  # RF3
canvas = GdipCanvas(W, HMAX)
canvas.begin(); panel(canvas, eight_with_event)                                                           # RF4: draws, no exception
check("eight participants and an event line draw", any(bytes(canvas.buffer)[i] for i in range(0, W * HMAX * 4, 97)))
check("no amber participant shard while mine is unknown", participant_shard_color(own_shard="", other="pub_euw1b_1_2") == DIM)  # RF5
check("a different shard is amber", participant_shard_color(own_shard="pub_euw1b_1_2", other="pub_euw1b_1_3") == AMBER)
```

`participant_shard_color(own_shard: str, other: str) -> tuple` is a small helper in `panel.py` that the row drawing uses. The `eight_with_event` and `missile_state` fixtures are built from `t3.update(frame(...))` like the existing ones, with 8 `participant(...)` rows that carry `location`, `shard`, `crime_stat` and `armistice`.

- [ ] **Step 2: Run and verify they fail**

Expected: FAIL on the geometry checks and an `ImportError` for `LOCATION_H` or `participant_shard_color`.

- [ ] **Step 3: Implement**

- Own location line at `y = OWN_H`:
  - the location (or `-`) at x 25, size 12, color TEXT, cut to fit;
  - then `ARMISTICE` (GREEN) and `CS n`, size 10, bold;
  - the short shard right-aligned at `W - 12`, size 11, DIM.
  - The mission line moves down by `LOCATION_H`.
- Participant row, one line, text baseline at `y + 14.5`. Columns:
  - dot at 14;
  - handle at 25 (cut to 96);
  - ship at 126 (cut to 70);
  - shield and hull bars at 200–270;
  - status at 278 (cut to 70);
  - mission at 354 (`_mission_text`, width 220);
  - location at 582 (cut to 130, size 11, DIM);
  - tags at 716;
  - shard right-aligned at `W - 12` (cut to 64), colored by `participant_shard_color`.
- `MISSILE` blinks red like `UNDER FIRE`.
- `Changes.visible` adds `S.location, S.shard, S.crime_stat, S.armistice, S.missile` and, per participant, `location, shard, crime_stat, armistice`.

- [ ] **Step 4: Run all test files and verify they pass**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Document and commit**

README overlay paragraph: the location and shard line, the tags, missile lock, one line per participant, and the wider panel.

```bash
git -C <worktree> add src/helpers/overlay/panel.py tests/test_overlay.py README.md
git -C <worktree> commit -m "Draw location, shard and combat tags, and one line per participant on a wider overlay"
git -C <worktree> rebase main
```

---

### Finish

- [ ] Run the whole suite. Do a final review with a fresh reviewer, fix what matters, merge `--ff-only` into main, then remove the worktree and branch.
- [ ] Do not push or release without the user's OK.
