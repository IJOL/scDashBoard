# The overlay's PVP mode — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a second mode of the overlay that leaves the missions out and shows how the
group's ships and people are, switched from SETTINGS or from the overlay itself.

**Architecture:** each app adds a `combat` part to the `player_state` it already
broadcasts, checked on arrival like the rest. The overlay puts its mode on the state
it draws (as it does with the install's name); `panel.py` asks it, and a new
`pvp.py` draws the header and the rows with `panel.py`'s own pieces.

**Tech Stack:** Python 3.12, GDI+ through the overlay's canvas, wxPython 4.4; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-overlay-pvp-design.md`, approved by the user
on 2026-12-25 with one line for each pilot, and with more telemetry going to the group.

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\overlay-pvp`, branch `overlay-pvp`; absolute paths, `git -C`; rebase onto `main` before starting and after every commit.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir>`.
- Tests never show a window, never connect to the group's real channel and never read `src/config.json`.
- In PVE nothing changes: the drawings and heights the tests pin today stay as they are.
- Whatever a peer sends can neither raise nor draw outside its column (the rule of `payload.py`).
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. A group with mixed versions: an old app in a PVP overlay, and a new app read by an old one. (Tasks 1 and 2.)
2. A peer that sends nonsense in `combat`: text for numbers, a thousand alarms, unknown names, a face 7. (Task 1.)
3. The switch with Ctrl+Alt held: one click changes one thing, the drag still works, and both buttons stay inside the panel in both layouts and without live data. (Task 3.)
4. A ship with one shield, with none, and with its shield generators off. (Task 2.)
5. The overlay redraws only when something it shows changed, in both modes: speeds change at every message. (Task 2.)

---

### Task 1: The data

**Files:**
- Modify: `src/helpers/overlay/state.py`, `src/helpers/realtime/payload.py`
- Test: `tests/test_combat.py` (new: the state, what is sent, what is accepted), `tests/test_realtime.py`

**Interfaces — produces:**
- On the state: `S.seated: bool` (seated, no vehicle of one's own) and `S.crew: str` (`"Gunner"`, `"Crew"`, `"Pilot"` or `""`, from `ActorState.crew_role`).
- `payload.STATUS_SEATED = "SEATED"`, given by `participant_status` after DOWN and before ON FOOT.
- `payload.combat_payload(S) -> dict | None`: in a ship `{"mode": "SCM"|"NAV"|"QT"|"", "speed": int, "boost": 0..1, "cm": [decoys, noises], "alarms": [[name, "minor"|"major"], …4], "hit": face or None}`; the alarms are those of the seven systems, never `hit`, `misl` or `prox`, which the status already tells; on foot `{"eva": bool, "air": bool, "crew": str}`; `None` outside the game or dead. It goes in `player_state_payload(S, handle)["combat"]`.
- A participant's `"combat"`: the same dict, checked, with `cm` and each alarm as tuples, or `None` when it is missing or not a dict. Whether it is a ship's or a person's follows the row's own ship.

- [ ] **Step 1: failing tests**
  - state: locomotion SEATED without a vehicle is `seated`, with one it is not; crew roles GUNNER, CREW and PILOT give their words; the actor-less frames in game keep the last ones, as the vitals do.
  - status: seated → `SEATED`; dead → `DOWN`; on foot and EVA → `ON FOOT`.
  - sent: a ship under fire gives its mode, speed as an int, boost to 2 decimals, countermeasures, the alarms of `panel.alarms(S)` (red first, four at most) and the face hit in the last second, `None` after; in quantum the mode is `QT`; on foot, air and EVA; at the main menu `None`.
  - received: what was sent comes back equal; `"fast"`, `None`, `NaN` and `1e400` as speed → 0; 99999 → 9999; boost 7 → 1.0; countermeasures `[5]` → `(5, 0)`, `"x"` → `(0, 0)`, 5000 → 999; alarms with unknown names, unknown levels or 1000 entries → the known ones, four at most; hit 7, -1, `True` and `"rear"` → `None`; mode `"WARP"` → `""`; crew as one line of 40 characters; `combat` missing, a list or a text → `None`.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** both files and `tests/test_status_page.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Tell the group how each ship and pilot is holding up".

### Task 2: The drawing

**Files:**
- Create: `src/helpers/overlay/pvp.py`
- Modify: `src/helpers/overlay/panel.py` (`panel`, `compact_panel`, `height`, `compact_height`, `event_line`, `Changes`, `STATUS_COLORS["SEATED"] = DIM`)
- Test: create `tests/test_overlay_pvp.py`

**Interfaces:**
- Consumes: Task 1; `S.view`, `"pve"` or `"pvp"`, read with `getattr(S, "view", "pve")`.
- Produces: `pvp.HEAD_H = 14`, `pvp.head(c, y, width)`, `pvp.row(c, S, p, y)`, `pvp.compact_row(c, S, p, y)`, `pvp.signature(p) -> tuple`.

- [ ] **Step 1: failing tests**, with a canvas that writes down what is drawn, as `tests/test_overlay.py` does
  - PVP: no mission text anywhere, not even the event of an accepted contract; a kill still shows; the panel is `HEAD_H` taller and `MISSION_H` shorter than PVE's.
  - the header, full: `PILOT SHIP SHIELDS · HULL STATUS MODE M/S BOOST CM DAMAGED WHERE`; compact: `PILOT SH · HULL STATUS MODE CM DAMAGED`; not drawn without pilots.
  - a ship: four arcs with the length and colour of each face, the face hit in red, one ring for a single shield, a dim ring for none; the hull's number in `hull_color`; the chip SCM in cyan, NAV in amber, QT in cyan; the speed with thousands (`1,012`); the boost bar, amber under 0.35; `6/2`, amber at 8 decoys or fewer; two chips of damaged systems, red ones first.
  - a person: the health ring and number; `NO AIR` in amber when there is none; `EVA`; `Gunner`.
  - a pilot without `combat`: compass, hull and status, nothing else; MENU and LOADING: neither compass nor numbers.
  - every text and chip stays in its column with the longest handle, ship, status and numbers, in both layouts.
  - `Changes`: a new speed, boost step, chip, hit, air or crew redraws; the same message again does not; in PVE none of them does.
  - PVE: every check of `tests/test_overlay.py` passes unchanged.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement**, with the columns of the approved drawing (`_archive/work/pvp/draw.py` is throwaway: take the numbers, not the code). **Step 4: run** both overlay files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Draw the overlay's PVP mode".

### Task 3: The switch

**Files:**
- Modify: `src/config.json.template` (`"mode": "pve"` after `position` in `overlay`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_page.py` (a choice drawn as two buttons), `src/helpers/overlay/overlay.py`, `src/helpers/overlay/panel.py` (the second button)
- Test: `tests/test_overlay_grab.py`, `tests/test_settings_model.py`, `tests/test_settings_page.py`

**Interfaces — produces:** `panel.view_button_rect(width) -> (x, y, w, h)`, left of `mode_button_rect(width)`; `overlay.mode` in the config; the overlay sets `state.view` before drawing.

- [ ] **Step 1: failing tests**
  - `overlay.mode` is `pve` unless it says `pvp`, in any letter case; anything else is `pve`.
  - SETTINGS > OVERLAY has **Mode** with PVE and PVP, `PVE shows everybody's missions; PVP how their ships and people are holding up. Ctrl+Alt over the overlay shows a button for it.`; changing it saves it and restarts the overlay, as the other keys of its group do.
  - grabbed, the overlay shows two buttons that do not touch, in both layouts, inside the panel, also over the status panel: `PVP` in PVE and `PVE` in PVP; a click on it, by the poll or by the window's messages, changes the mode, saves it and moves nothing; the ½ / 1× button and the drag stay as they are.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Switch the overlay between PVE and PVP".

### Task 4: Trying it without a fight, and the docs

**Files:**
- Modify: `tools/realtime_tester.py` (its invented pilots send `combat`: one under fire, one in NAV, one on foot without air, one gunner, one from an older version), `README.md`, `docs/GUIDE.md`
- Test: `tests/test_realtime_tester.py`

- [ ] **Step 1: failing test**: the tester's pilots cover those five cases, and what they send is accepted whole. **Step 2: run** — Expected: FAIL. **Step 3: implement**, and the docs: README's highlights, its controls table and what goes to the group; the GUIDE's section on the overlay and on the payload. **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Try the PVP overlay with invented pilots, and document it".

### Finish

- [ ] Whole suite; both modes drawn offscreen beside the approved drawings.
- [ ] One fresh reviewer on the whole branch, read-only; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only`, `git worktree remove`, `git branch -d`. No push, no release.
- [ ] With the user: the tester's pilots on the overlay, then a real fight.
