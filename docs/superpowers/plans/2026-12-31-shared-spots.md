# Saved spots that are shared: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a saved spot can be shared with one's group, or with everybody, and the others follow it as their own.

**Architecture:** `SavedSpots` goes on being the only one that the map, the way back and STATUS ask; it learns to hold the spots of others beside one's own. A new part, `SharedSpots`, talks with the server's table from a thread of its own and hands them over. Readings are dated with the game's clock in `PointWatcher`, so all that comes after has it.

**Tech stack:** Python 3.12, urllib, wxPython, the GDI+ overlay; tests as scripts that end `FAILURES: none`.

**Spec:** `docs/superpowers/specs/2026-12-31-shared-spots-design.md`

## Global constraints

- The table is `shared_spots`, with the columns `key body planet name at point group_id owner handle`; `group_id` is `""` for everybody.
- It is asked for every 120 s, and at once on changing group and after sharing, renaming or taking away.
- 200 spots of others at most; names of 60 characters (`NAME_MAX`).
- `owner` is the first 32 hex digits of the SHA-256 of `"spots:" + member_id`. The member id itself never leaves in a spot.
- No call to the server on the window's thread nor on the bus's. No name, point, key nor group in the log.
- With no server, no table or no telemetry, one's own spots work as today.
- UI text, comments and commits in English. Words on the buttons: `SHARE`, `UNSHARE`, `HIDE`.

## Review focus

1. The server cannot be reached while a private group is stored: the app is in Everyone meanwhile, and a `SHARE` must not go to everybody. (Task 3)
2. Two readings of the table that cross with a change of group: what comes from the group of before is not shown in the new one. (Task 3)
3. The spot of another that I follow is taken away, or I change group, or the app is started again: my line goes on. (Task 2)
4. A row with odd figures, a planet that there is not, or a name with line breaks or 10,000 letters: it is left out or cut, and the rest are shown. (Task 2)
5. v0.2.10 opens the `spots.json` that this one wrote, and the other way round: no spot is lost. (Task 2)

---

### Task 1: Readings have the time of the game

**Files:**
- Modify: `src/helpers/services/point_watcher.py`
- Test: `tests/test_point_watcher.py`

**Interfaces:**
- Produces: `POINT_CHANNEL: {"at": unix seconds, "point": (x, y, z), "game": bool}`; `game` says whether `at` is by the game's clock.

- [ ] **Step 1: Write the failing tests:** with frames whose `header.game_time_unix_ms` is 60 s ahead of the PC's clock, `at` is 60 s ahead (within 0.2 s) and `game` is true; with no header, `"x"`, `0`, `-1` or `True` in it, `at` is the PC's and `game` is false; a frame of a capture that plays does not count; the smallest delay of the last 20 frames is taken, so that one frame that came 2 s late does not move it; after a frame that says 300 s more (the PC's clock was put right), it follows within 20 frames.
- [ ] **Step 2: Run** `tests/test_point_watcher.py`. Expected: FAIL, for `at` is the PC's.
- [ ] **Step 3: Write it.** `_on_frame` keeps `clock() - game_time` of the last 20 frames; `look` takes `clock() - min(those)`.
- [ ] **Step 4: Run it, and** `test_whereabouts`, `test_saved_spots`, `test_capture*`. Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `A reading has the time of the game, not of this PC`

### Task 2: The spots of others, beside one's own

**Files:**
- Modify: `src/helpers/services/saved_spots.py`
- Test: `tests/test_saved_spots.py`

**Interfaces:**
- Consumes: `game` of Task 1.
- Produces: `Saved` with four more fields, at the end and with defaults: `key: str = ""` (of the table, once shared), `group: str | None = None` (where it is shared: `""` everybody, None nowhere), `by: str = ""` (whose, `""` one's own), `game: bool = False`.
- Produces: `SavedSpots.others(rows)`, that takes the rows of the table; `SavedSpots.shared(ident, key, group)` and `SavedSpots.unshared(ident)`, that note it on one's own; `SavedSpots.find(ident) -> Saved | None`; `SavedSpots.hidden -> set` of keys.
- Produces: `all`, `marks` and `in_space` give one's own first and then the others'. The others have an `ident` under 0, the same one for the same key while the app runs.

- [ ] **Step 1: Write the failing tests:**

```python
spots.others([{"key": "k1", "name": "Water", "body": "Pyro4", "planet": "Pyro IV", "at": 1798668216.77, "point": [-3704318225.2, -43071623047.7, 265326.3], "handle": "Ana"}])
other = spots.all[-1]
check("the spot of another comes after one's own", (other.name, other.by, other.key) == ("Water", "Ana", "k1") and other.ident < 0, spots.all)
spots.go(other.ident)
check("... and one goes back to it as to one's own", spots.chosen == other and spots.line("Pyro4") is not None)
spots.others([])
check("... also when it is taken away meanwhile", spots.chosen is not None and spots.chosen.name == "Water" and other not in spots.all)
again = SavedSpots(bus, config, places, turns, locate, file=file)
check("... and after starting again", again.chosen is not None and again.chosen.name == "Water")
again.halt()
check("STOP ends it", again.chosen is None and SavedSpots(bus, config, places, turns, locate, file=file).chosen is None)
```

  Also: `forget` of another's hides its key, and it does not come back with the next `others`, nor after starting again; `rename` of another's does nothing; each odd row of the Review Focus; the 201st is left out; the same row twice is one; a file of v0.2.10 is read whole, and `_read` of v0.2.10 (its fields only) reads what this writes; keys that nobody has any more go from `hidden` when they pass 500.

- [ ] **Step 2: Run them.** Expected: FAIL, for there is no `others`.
- [ ] **Step 3: Write it.** The file gets two more things beside `chosen` and `spots`: `followed` (the chosen spot of another, whole, or null) and `hidden`. `chosen` stays null with another's, so that v0.2.10 does not look for a number that it has not.
- [ ] **Step 4: Run them.** Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `The saved spots hold those of others too`

### Task 3: Sharing, and hearing what others share

**Files:**
- Create: `src/helpers/services/shared_spots.py`, `tests/test_shared_spots.py`
- Modify: `src/helpers/realtime/bridge.py` (`_entered` tells it, and `stop` too), `src/helpers/core/app_services.py`, `relay/tests/check_tables.py`

**Interfaces:**
- Consumes: Task 2; `server(config)`, `member_id(config)`, `current_group(config)`, `GroupsApi.list()`.
- Produces: `class SharedSpots(config, spots, handle, opener=urlopen, clock=time.monotonic)` with `start()`, `stop()`, `entered(group)` (`""` Everyone, None none), `toggle(ident)` (shares, or takes away), `renamed(ident)`, `forgotten(saved)`, and `said`, the last thing to tell, or `""`.
- Produces: `RealtimeBridge(…, shared=None)`; `AppServices.shared`.

- [ ] **Step 1: Write the failing tests,** with an `opener` of a made-up table:
  - `toggle` sends one `POST /rest/v1/shared_spots?on_conflict=key` with the columns of the constraints, and `spots.find(ident).group` is the group; again, one `DELETE ?key=eq.<key>&owner=eq.<owner>`
  - in a group, the `GET` asks for `group_id=in.("",<id>)`; in Everyone, `group_id=eq.`; one's own rows (by `owner`) are not given to `others`
  - each line of the Review Focus that is of this task: with a stored group and `entered("")`, `toggle` sends nothing and says `Not shared: your group is not reached yet`; an answer that was asked for in the group of before is thrown away
  - a spot whose reading has not the game's clock: `Not shared: saved with no telemetry. Save it again`
  - what it says when it fails: `Not shared: the server cannot be reached`; for `no_table`, `Not shared: this server keeps no spots`. The spot stays as it was
  - before a `POST`, those of groups that are not in `GroupsApi.list()` are deleted, and with that list failing none is
  - on leaving a group, one's own that were shared in it are noted as not shared, for they went with it or are out of reach; those of Everyone stay
  - `renamed` and `forgotten` do nothing with a spot that is not shared
  - the member id is in no request; nothing of a spot is in the log
- [ ] **Step 2: Run them.** Expected: FAIL, for there is no such module.
- [ ] **Step 3: Write it.** One thread with a queue of what is to be done, that wakes for it or after 120 s. Then, in `check_tables.py`, a section "shared spots": the table made by `tables.py`, and two `SharedSpots` against the relay on this PC, as the first line of the spec's "Done when".
- [ ] **Step 4: Run them, and** `test_app_services`, `test_orders_bridge`, `relay/tests/check_tables.py`. Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `Share a saved spot with the group, or with everybody`

### Task 4: On the map and in STATUS

**Files:**
- Modify: `src/helpers/overlay/map_hand.py`, `system_view.py`, `map_view.py`, `map_panel.py`, `system_panel.py`, `overlay.py`, `src/helpers/ui/status_page.py`, `src/gui.py`
- Modify: `docs/GUIDE.md`, `README.md`, `docs/TODO.md`, `docs/live-session.md`, `tools/dev/render_shots.py`
- Test: `tests/test_map_hand.py`, `test_system_view.py`, `test_overlay_map.py`, `test_status_page.py`

**Interfaces:**
- Consumes: `Saved.by`, `Saved.group`, `SharedSpots.toggle`, `renamed`, `forgotten`, `said`.
- Produces: `spot_buttons(saved, back, sharing) -> tuple[Button]` in `map_hand.py`, that both maps use.

- [ ] **Step 1: Write the failing tests:**

```python
check("one's own", [b.says for b in spot_buttons(mine, None, True)] == ["GO BACK", "SHARE", "FORGET"])
check("one's own that is shared", [b.says for b in spot_buttons(mine._replace(key="k", group=""), mine.ident, True)] == ["STOP", "UNSHARE", "FORGET"])
check("another's", [b.says for b in spot_buttons(theirs, None, True)] == ["GO BACK", "HIDE"])
check("with no group part there is no SHARE", [b.says for b in spot_buttons(mine, None, False)] == ["GO BACK", "FORGET"])
```

  Also: a click on `SHARE` calls `toggle` with that spot, and what `said` has is at the foot of the map; the list of the map says `Water · Ana`, and long names are cut without losing whose; in STATUS another's has its handle, one's own says `group` or `everybody` in a column "Shared", and the actions `share` and `delete` do what the map's do; the buttons fit in the map's smallest size in both maps.

- [ ] **Step 2: Run them.** Expected: FAIL, for there is no `spot_buttons`.
- [ ] **Step 3: Write it,** and look at both maps and at STATUS with `render_shots.py`.
- [ ] **Step 4: Run the whole suite and the four files of `relay/tests`.** Expected: `FAILURES: none` in all.
- [ ] **Step 5: Commit:** `SHARE on the map and in STATUS, and the spots of others`

### After the last task

- One fresh review of the branch, with the Review Focus; its serious findings are mended with a test that failed first.
- **With the user:** make the table on the published server (`relay/tools/tables.py`, which takes the owner's key), try the app from source with somebody else, and only then ask about merging and publishing a version.
