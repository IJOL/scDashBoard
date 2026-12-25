# The ACTIONS tab — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a tab that lists the actions the game lets a client trigger and sends one
for each click, with favourites, a search and the game's answer beside each.

**Architecture:** `TelemetryClient` gains the two action calls on the channel of the
running stream; `TelemetryService` and `AppServices` pass them on. A pure module
(`helpers.core.actions`) turns the game's list into labels, groups and texts.
`ActionsPage` draws them with wxhud, which gains a `Group` that opens and closes.
Calls run off the wx thread through the runner the GROUPS page already uses.

**Tech Stack:** Python 3.12, grpcio, wxPython 4.4, wxhud; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-actions-tab-design.md` (and "ACTIONS" in
`docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md`)

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\actions`, branch `actions`, cut from `zero-setup`; absolute paths, `git -C`. Rebase onto `main` once zero setup is there, and after every commit from then on.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B <file>` from the worktree; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir>`.
- Tests never connect to port 2942, never read `src/config.json` or the game's folders, and never show a window.
- **§4 of the SDK's terms:** a `TriggerGameAction` call starts only in the click handler of PRESS or HOLD, once per click, and is never repeated by the code.
- The passphrase never reaches a log, an exception text or a test's output. Texts that come from the game are cut to one line and 120 characters before they are shown.
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. A key held down, a double click, a click while the answer is on its way, a reconnection or a refresh: none of them sends an action the player did not click. (Tasks 1 and 4.)
2. The game closes, or a capture starts, between the click and the answer: the row says so, its buttons come back, and nothing is sent later. (Tasks 1 and 4.)
3. The game's list changes (another version, on refresh) or repeats a name: favourites that are gone are kept but not shown, and nothing breaks. (Tasks 2 and 4.)
4. The game with actions off: an empty list, or a refusal: the tab says what to do instead of showing nothing. (Task 4.)
5. A list of a few hundred actions with everything open, in the smallest window: it lays out, scrolls and answers. (Task 4.)

---

### Task 1: The two calls

**Files:**
- Modify: `src/helpers/core/telemetry_client.py`, `src/helpers/services/telemetry_service.py`, `src/helpers/core/app_services.py`, `tools/replay_server.py`
- Create: `tools/actions-example.json`
- Test: create `tests/test_action_calls.py`; modify `tests/test_app_services.py`

**Interfaces — produces:**
- `telemetry_client.ActionCallError(Exception)` with `.code`: a gRPC status name (`"UNAVAILABLE"`, …) or `"NOT_CONNECTED"`.
- `telemetry_client.CALL_TIMEOUT_S = 3.0`, `MAX_HOLD_MS = 10000`.
- `TelemetryClient.list_actions() -> list[dict]`: `{"name": str, "category": str, "holdable": bool}`, as the game gives them. Raises `ActionCallError`.
- `TelemetryClient.trigger_action(name, hold_ms=None) -> tuple[str, str]`: the status without its prefix (`"OK"`, `"FILTERED"`, …) and the game's message. Raises `ActionCallError`.
- The same two on `TelemetryService` and `AppServices`; without a running client, `ActionCallError("NOT_CONNECTED")`.
- `replay_server.ReplayServicer(..., actions=())` and `--actions FILE`, a JSON list of `{"action_name", "category", "holdable"}`.

- [ ] **Step 1: failing tests** in `tests/test_action_calls.py`, against a made-up game on a free port that keeps every request it gets
  - before the stream connects, after `stop()` and after the game closes: `NOT_CONNECTED`, and the game gets nothing.
  - connected: `list_actions()` gives the game's list in its order; `trigger_action("v_a")` arrives once, without `hold_ms`; with `hold_ms=1500` it arrives with 1500; 0, a negative and 20000 arrive as absent, absent and 10000.
  - both calls carry the passphrase the stream used.
  - every status of the proto comes back by its short name with its message.
  - the game refuses (`PERMISSION_DENIED`), does not know the call (`UNIMPLEMENTED`) or does not answer (`CALL_TIMEOUT_S` set to 0.2 in the test): `ActionCallError` with that code, one request in the game, no passphrase in the text.
  - calls from four threads at once while frames arrive: each gets its own answer.
  - `TelemetryService` and `AppServices` pass both on; with no client running, `NOT_CONNECTED`.
  - the replay tool serves the example file's list, and without `--actions` an empty one.
- [ ] **Step 2: run** it and `tests/test_app_services.py` — Expected: FAIL (no `ActionCallError`).
- [ ] **Step 3: implement.** The client keeps the channel of the running stream (set once the first frame arrives, dropped when the stream ends, both under its lock); a call on a channel closed meanwhile is `NOT_CONNECTED`.
- [ ] **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Ask the game for its actions and trigger one".

### Task 2: Names, groups and answers

**Files:**
- Create: `src/helpers/core/actions.py`
- Test: create `tests/test_actions.py`

**Interfaces — produces:**
- `Action(name: str, category: str, holdable: bool)`, a frozen dataclass with `.label` and `.group` (the words shown).
- `actions_from(items) -> list[Action]`: the game's list, each name once, blank names dropped.
- `matches(action, query) -> bool`: every word of the query is in the label, the game's name or the group, in any case.
- `grouped(actions, query="") -> list[tuple[str, list[Action]]]`: the groups and their actions, both in alphabetical order.
- `favourites(actions, names) -> list[Action]`: those in the list, in the order of `names`.
- `HOLD_CHOICES_MS = (500, 1000, 2000, 5000, 10000)`, `DEFAULT_HOLD_MS = 1000`, `hold_text(ms) -> str` (`"0.5"`, `"1"`, …).
- `answer(status) -> tuple[str, str]`: the text and `"good"`, `"wait"` or `"bad"`, for a status or an `ActionCallError.code`.
- `one_line(text) -> str`: the game's text on one line, 120 characters at most.

- [ ] **Step 1: failing tests**
  - labels: `v_toggle_landing_system` → `Toggle landing system`; `pl_exit` → `Exit`; `foip_pushtotalk` → `Foip pushtotalk`; `v_` → `v_`; `MixedCase` stays; groups: `spaceship_movement` → `SPACESHIP MOVEMENT`, blank → `OTHER`.
  - `actions_from`: a repeated name keeps the first; blank and non-text names go; a missing category or holdable is blank and `False`.
  - `matches`: `land sys`, `LANDING`, `v_toggle` and `spaceship` find it, `land x` does not, a blank query finds all.
  - `grouped`: alphabetical by the words shown, no group without actions; `favourites`: the order of the names, unknown ones left out.
  - `answer`: OK → `("sent", "good")`; FILTERED → `("blocked by the game", "wait")`; RATE_LIMITED → `("too soon", "wait")`; MAP_INACTIVE → `("not available now", "wait")`; UNKNOWN_ACTION → `("not allowed", "bad")`; HOLD_NOT_ALLOWED → `("cannot be held", "bad")`; FAILED → `("failed", "bad")`; NOT_CONNECTED, UNAVAILABLE and UNAUTHENTICATED → `("not connected", "bad")`; DEADLINE_EXCEEDED → `("no answer", "bad")`; anything else → `("failed (<code>)", "bad")`.
  - `one_line`: newlines, tabs and control characters become one space; 200 characters come out as 119 and `…`.
- [ ] **Step 2: run** — Expected: FAIL (no module). **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Turn the game's action list into words and groups".

### Task 3: A group that opens and closes, in wxhud

**Files:**
- Modify: `packages/wxhud/src/wxhud/containers.py`, `packages/wxhud/src/wxhud/__init__.py`, `packages/wxhud/README.md`
- Test: create `packages/wxhud/tests/test_group.py`

**Interfaces — produces:** `Group(title, *children, note="", expanded=False, on_toggle=None)`, a focusable `Widget` with `.expanded`, `set_expanded(on)`, `set_note(text)`, and `add`/`remove` as `Section` has them. `on_toggle(expanded)` runs on the player's click or key, before the new layout, so the page can fill an empty group.

- [ ] **Step 1: failing tests**: closed, it is one title row tall and its children are hidden (they take no click, focus or space); a click anywhere on the title row, or Space or Enter on it, opens it, calls `on_toggle(True)` once, lays the tree out again and moves a sibling below; a click on a child does not close it; `set_expanded` changes it without calling back; children added in the callback show at once; the note is drawn at the right and a long title gives way to it; the chevron points right when closed and down when open; a focused group shows the ring; disabled, it ignores the click.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** the new file and `packages/wxhud/tests/test_containers.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Add a group that opens and closes to wxhud".

### Task 4: The tab

**Files:**
- Create: `src/helpers/ui/actions_page.py`
- Modify: `src/helpers/ui/hud_parts.py` (`run_in_thread(work, done)`, moved from `groups_page._thread_runner`), `src/helpers/ui/groups_page.py`, `src/config.json.template` (`"actions": {"favourites": [], "hold_ms": null}`), `src/helpers/ui/settings_schema.py` (both hidden)
- Test: create `tests/test_actions_page.py`; modify `tests/test_settings_model.py` if its template checks need the new keys

**Interfaces:**
- Consumes: Tasks 1 to 3; `STATUS_CHANNEL`; `services.running("telemetry")`, `services.list_actions()`, `services.trigger_action(name, hold_ms)`; `captures.playing`.
- Produces: `ActionsPage(bus, config, services, captures, runner=None, clock=time.monotonic, now=datetime.datetime.now)` with `.widget`, `show()`, `tick()` and `close()`.

- [ ] **Step 1: failing tests**, with a runner the test plays by hand
  - the list is asked for once when telemetry connects and once for each REFRESH; not on a frame, a tick, `show()` or a second `connected`; a list on its way is not asked for twice.
  - the groups show closed with their counts, `112 actions` (`1 action`) beside the search, FAVOURITES first and hidden while there is none.
  - a star adds the action to `actions.favourites` and to FAVOURITES at once, and takes it out; both rows of an action show the same star, length and answer; a favourite the game no longer lists stays saved and is not shown.
  - the search opens the groups with a match and hides the rest, says `No action matches` when there is none, and once cleared leaves the groups as the player had them.
  - PRESS: one call with the name and no length; the buttons of that action are off until the answer; then the answer shows in its colour for 2.5 s and in LAST SENT, newest first, four at most, with the game's message after a refusal.
  - HOLD: only on holdable actions; sends the length chosen beside it, 1000 ms at first; a length chosen is saved in `actions.hold_ms` and comes back at the next start; an unknown saved length counts as 1000.
  - §4: Space and Enter on the page, a second click with the answer on its way, `connected`, `error`, a refresh, a tick, and an answer that failed: no call.
  - nothing to do without the game: telemetry off or not connected → `Not connected to the game: its actions show here when telemetry connects.`; a capture playing → `A capture is playing: actions wait until it stops.`; the rows stay, their buttons off. An empty list or a refusal → `The game gives no actions. scDashBoard switches them on in its USER.cfg: start the game again once.`, or with `telemetry.auto_enable` off `The game gives no actions. Switch them on in the game: Options > Comms, FOIP, VR & Head Tracking > Game Telemetry Actions.`; another failure → `Could not read the actions: <answer>.`
  - 400 actions in 20 groups, all open, at 560 × 420 and 820 × 640: it lays out, no row's button leaves the page, and it scrolls to the last one.
  - after `close()` a late answer changes nothing, and no subscription is left.
- [ ] **Step 2: run** — Expected: FAIL (no module). **Step 3: implement**: PRESS and HOLD are Buttons with `focusable = False`. **Step 4: run** it, `tests/test_settings_model.py`, `tests/test_settings_page.py` and the GROUPS page's tests — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Add the ACTIONS tab: one click, one action in the game".

### Task 5: In the window, and the docs

**Files:**
- Modify: `src/helpers/ui/main_window.py`, `src/gui.py` (the self-test's imports), `README.md`, `docs/GUIDE.md`
- Test: `tests/test_main_window.py`

- [ ] **Step 1: failing tests**: the tabs are Status, Groups, Actions, Settings, Captures; showing each one still does what it did (GROUPS polls only while shown, SETTINGS and CAPTURES refresh when shown); the window's tick reaches the page; quitting closes it; the README names ACTIONS and says that one click sends one action.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement**, and the docs: README's highlights and Fair play, the GUIDE's section on the tab and the replay tool's `--actions`. **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Put ACTIONS in the window".

### Finish

- [ ] Whole suite; a look at the tab drawn offscreen, with made-up data, at both sizes.
- [ ] One fresh reviewer on the whole branch, read-only; one fix pass, each fix RED → GREEN; suite again.
- [ ] Not merged: the user sees the design and this plan first, and tries the tab in the game.
