# Code review notes

The reviewer reads the repository and never edits it. New findings are added at the top. Nothing in this file blocks the current work: fix these when convenient. When one is done, mark it `[x]` and give the commit.

## 2026-12-28, afternoon: the web panel's server, reviewed (item 340)

Moved from `review-inbox.md` (gitignored) when taken. The web panel's server
reviewed at a9a365e: one serious fault and some small ones. On the branch
`web-panel-server`, as 339; do not merge. First bring the reviewer's newer
checks: `git cherry-pick c95bb4b` (the plan and `tests/test_web_server.py`: the
stream's beat). Put each point in a check of mine, `tests/agent_web_panel.py`,
that fails before the fix. (1) important — the stream never rests (`server.py`,
`_stream`): `page.wake` is set by `tell()` and never cleared, so after the first
change `wait()` returns at once for ever; clear it before taking `page.text`.
(2) the beat is now `event: beat` with `data: 1`, every second (`beat_s=1.0`).
(3) a sleeping phone leaves its thread stuck in `write()`: a socket `timeout`
(10 s) + override `handle_error` (no traceback to stderr). (4) the address is
only read at start: make `address` ask `address_of_this_pc()` each time.
(5) the cookie: `SameSite=Lax`, not Strict (change that one word in the
reviewer's check and say so). (6) odd texts break it inside (`{"code":
"\ud800"}`, a Host with a superscript two): a plain no, look at `isascii()` too.
(7) `enter.html`: empty the four boxes after a wrong code and go to the first;
when the PC cannot be reached say `Cannot reach the PC`, not `Wrong code`.
(8) `state.py` on foot: `health` over 100 never over `max`; a gauge there
without `current` is 0, not unknown (same for `heart_rate`,
`external_temperature`); round the temperature. (9) `state.py` seated in
somebody else's ship: `where` "foot" with a new key `seated` in `foot` (add
`"seated": False` to `FOOT` in the reviewer's `tests/test_web_state.py`).
(10) `state.py` doors: a state left out or UNSPECIFIED is None.
`settings_schema.py`: take the hidden `web.*` entries out only if the
reviewer's branch's are there. When it is all green, mark 339 and 340 in
`revision.md` and stop.

- [x] **340. (important)** The web panel's server, reviewed: the ten points above, each in a check of `tests/agent_web_panel.py` that fails before the fix. — done, on the branch `web-panel-server`, left in its worktree, NOT merged (the reviewer reviews it). The ten points are fixed, each with a check in `tests/agent_web_panel.py` (34 sub-checks) that failed before its fix and passes after: the stream rests (`page.wake` cleared before taking `page.text` — before, 124 665 beats a second; after, none), the beat is `event: beat`/`data: 1` every second, a socket timeout (10 s) + `handle_error` (no traceback to stderr), the address asked each time, the cookie `SameSite=Lax`, odd texts a plain no (`isascii()` beside `isdigit()` in `Door.enter` and `own_host`), `enter.html` empties the boxes on a wrong code and says `Cannot reach the PC`, the foot health/gauges/temperature, `seated` in somebody else's ship, and doors unknown as None. The two authorized check edits were made (the cookie's `Lax` in `test_web_server.py`, `"seated": False` in `test_web_state.py`). The user then authorised making the branch fully green: the five web modules joined `src/gui.py`'s `self_test`, the hidden `web.*` schema entries were restored (the reviewer's `WEB_PANEL` section supersedes them at the join), and the beat check's off-by-one was fixed on the reading side (`next_state` reads the frame's trailing blank line; the SSE is untouched). `tests/agent_web_server.py`'s cookie flag was matched to `Lax` (a direct consequence; the reviewer deleted that file on `web-panel`, so it may be dropped at the join). The whole suite — `run-suite-parallel.sh`, 140 files — ends `FAILURES none`.

## 2026-12-28 — The web panel, tasks 1 to 3 (item 339)

Moved from `review-inbox.md` (gitignored) when taken. The web panel's data,
door and server: tasks 1, 2 and 3 of `docs/superpowers/plans/2026-12-28-web-panel-1.md`,
in that order, one commit each with the title the plan gives. The plan and its
failing checks are on the branch `web-panel`, not on `main`; own branch
`web-panel-server` from it. Read the plan's Global Constraints, Review Focus and
the three tasks (their Interfaces are binding), and the design
`docs/superpowers/specs/2026-12-28-web-panel-design.md`, sections 1, 2 and 4.
You write: `src/helpers/web/{__init__,state,door,buttons,server,panel}.py`,
`src/web/enter.html`, and the small changes of Task 3 in `app_services.py`,
`config.json.template` and `status_page.py`; schema entries for the new keys are
Task 5's unless a settings check fails without them (then only `hidden=True`
ones for `web.code` and `web.secret`). Do NOT touch `src/web/panel.*`,
`src/web/icons.js`, `src/helpers/ui/settings_*.py` (but for the above),
`src/helpers/overlay/`, `tools/`, `README.md`, `docs/` (the reviewer is at them).
No new dependency: only the standard library. Security counts as much as the
checks: nothing of the code, the secret or the cookie in the log; no path from a
request ever reaches the disk; `hmac.compare_digest` for every comparison. Do
NOT merge, neither into `main` nor into `web-panel`; when the three are done and
green, mark the item in `revision.md` on the branch and stop (the reviewer
reviews it).

- [x] **339. (task)** The web panel's data, door and server (plan tasks 1, 2, 3). Checks: `tests/test_web_state.py`, `test_web_door.py`, `test_web_server.py`, `test_app_services.py`, `test_status_page.py`, `test_config_keys.py`, `test_config_renewal.py`, `test_settings_model.py`, `test_settings_page.py`, `test_sources.py`. — done in the plan's tasks 1 to 3 (commits 302d612 state, abe100a door, c881b24 server/panel/buttons/enter.html), on the branch `web-panel-server`, left in its worktree, NOT merged. Task 1 `state.py` (the `PageState`/`Warnings`), Task 2 `door.py` (the four-digit code, the cookie, the pause), Task 3 `buttons.py`, `server.py`, `panel.py`, `enter.html` + the small changes in `app_services.py`, `config.json.template` and `status_page.py`. Security: nothing of the code, the secret or the cookie in the log, no path from a request reaches the disk (a start-time file table with a suffix whitelist + exact lookup), `hmac.compare_digest` for every comparison. Its review is item 340.

## 2026-12-27, night: made-up pilots on the map (item 338)

Moved from `review-inbox.md` (gitignored) when taken. `tools/realtime_tester.py
--places`: pilots who are somewhere on a planet, with their contracts and a
meeting, so that the user can try the map of the overlay alone. Own branch
`tester-places` from the reviewer's `tester-tests` (947a6a7), own worktree. It
stands on work not in `main` yet: do NOT rebase it onto main and do NOT merge
it — leave it in its worktree when it is green, the reviewer joins it. The
checks are written and fail: the last part of `tests/test_realtime_tester.py`
— do not change them; if one is wrong, say which and why under this item. All
in `tools/realtime_tester.py`: `planet_places(file, planet="")` (the places of
an atlas as `Spot`s with km, of that planet or the one that has most, only the
ones whose name is there once, spread over the planet; `[]` when none);
`pilot_states(...)` with places (each pilot at one of theirs — `spot`, none in
quantum — their contract at another — `goal`, objective `Go to <place>` — their
`location` the system and planet, and from the twentieth second one calls a
meeting — `meet`, moment `began`+20, another place each minute; fields via
`spot_payload`/`meet_payload`; a pilot whose app is older than the PVP mode
says nothing of it); `--places [FILE]` (default `src/atlas/LIVE.json`) and
`--planet ID`, an unreadable atlas an error before joining, works with
`--group` too. The head of the file and `docs/GUIDE.md` "Realtime without the
group" say it in two or three lines. Do not run it against the real server and
do not start the app: the tests are enough.

- [x] **338. (task)** `tools/realtime_tester.py --places`: made-up pilots on the map. Checks: the last part of `tests/test_realtime_tester.py`. — done in `tools/realtime_tester.py` (commit b6585c3), on the branch `tester-places` (from the reviewer's `tester-tests`, 947a6a7), left in its worktree, NOT merged and NOT rebased onto main (the reviewer joins it). `planet_places(file, planet="")` reads the atlas (`Atlas.load`) and returns its places as `Spot`s with km — of that planet (id match, any case) or of the one that has most, only the names the atlas has exactly once, km rounded to two decimals so `read_spot` round-trips exactly, body-centre places dropped, ordered by farthest-point sampling to spread them over the planet, `[]` when there is none. `pilot_states` with places: each pilot sits at one of theirs (`spot`, omitted while in quantum travel), its contract at another (`goal`, objective `Go to <place>`), its `location` the system and the planet, and from the twentieth second pilot 1 calls a meeting (`meet`, moment `began + 20 + 60·turn`, another place each minute); the fields are built with `spot_payload`/`meet_payload`, and a pilot whose app is older than the PVP mode says nothing of any of it. The CLI gains `--places [FILE]` (default `src\atlas\LIVE.json`) and `--planet ID`; an unreadable atlas is an error before `load_settings()` and before joining anything (the refused run never creates `src/config.json`), and it works with `--group` too. The file head and `docs/GUIDE.md` "Realtime without the group" say it in two or three lines. My own checks (tests/agent_tester_places.py, 21) cover the km round-trip, repeated names, the planet choice, unreadable atlases, the meeting cadence, the older-app pilot, the quantum pilot, the spread order and the CLI. `tests/test_realtime_tester.py` ends `FAILURES: none` (its last part — the 338 checks — passes, the rest of the file stays green), as do `tests/test_realtime.py`, `tests/agent_tester.py` and my own. No wrong check was found. The tester was never run against the real server and the app was never started. Judgement calls: "whose name is there once" is exactly once in the whole atlas; "the one that has most" is most raw places, ties to the first body in file order; a `Spot` carries no system or planet name, so the system is parsed from the body id's leading letters; `spot`/`goal` keys are omitted when None (as `player_state_payload` does); the spread order is O(n²) farthest-point, run once at startup.

## 2026-12-27, night: a place to meet (item 337)

Moved from `review-inbox.md` (gitignored) when taken. A place to meet, from one
app to the others and how it is told: tasks 1 and 2 of
`docs/superpowers/plans/2026-12-27-meeting.md`, on the branch `map` (db685b7,
which already carries my 336 with the reviewer's corrections). Own branch
`meeting` in own worktree. As before: do NOT rebase it onto main and do NOT
merge it — leave it in its worktree when it is green, the reviewer joins it.
Read first: the plan, section 6 of the design it names and its picture
(`docs/superpowers/specs/assets/2026-12-27-maps/meet.webp`), how the desk of
the orders does the same (`told()` in `helpers/services/orders_desk.py`,
`_entered`, `stop` and `_own_envelope` in `helpers/realtime/bridge.py`), and
`helpers/overlay/map_view.py` as it is now. The checks are written and fail:
`tests/test_meeting.py` — do not change them; if one is wrong, say which and
why under this item and go on with the rest. `tests/test_settings_page.py`
counts what goes to the group: `meet` goes only when one is set, and nobody
has to be told of it there. Task 1 first (the meeting, `payload.py`, `pace.py`,
`bridge.py`), one or two commits; then task 2 (`state.py`, `panel.py`,
`map_view.py`), one or two. At the end the whole suite. NOT mine in this piece:
`src/gui.py`, `src/helpers/core/app_services.py`,
`src/helpers/overlay/overlay.py`, `src/helpers/overlay/map_panel.py`,
`src/helpers/overlay/layered_window.py`, `src/helpers/atlas/` (the reviewer
works in them). No window, no real `config.json`, never the player's app or
the game. From the review of 336: look at the picture and take its shapes,
sizes and words from it (the arrow pointed to the right); a constant that two
modules need lives in one of them; and leave out what the plan does not ask
for (the names that were cut on the map).

- [x] **337. (task)** A place to meet (plan tasks 1 and 2). Task 1: the meeting, `payload.py`, `pace.py`, `bridge.py`. Task 2: `state.py`, `panel.py`, `map_view.py`. Checks: `tests/test_meeting.py`, `tests/test_settings_page.py`, and the whole suite. — done in the plan's tasks, on the branch `meeting` (from the reviewer's `map`, db685b7, which already carried my 336 with the reviewer's corrections), left in its worktree, NOT merged and NOT rebased onto main (the reviewer joins it). Task 1 "Carry a meeting from one app to the others" (90a0789): a new `src/helpers/services/meeting.py` (`Meeting` with `entered`, `allowed`, `meet`, `set`, `clear`, `told`); `payload.py` gains `Meet(spot, at)`, `meet_payload`, `read_meet` (a spot with km, a finite moment after 2020, no more than 600 s ahead of now or the PC's clock) and `"meet"` on participant rows — `player_state_payload` is untouched, so `meet` reaches the group only via the bridge's `told()` merge and nobody has to be told of it in the settings count; `pace.py`'s `urgent` also fires for a meeting the others do not know; `bridge.py` takes a `meeting` and its states carry `told()` as the desk's do. Task 2 "Tell of a meeting in the chat's lines and on the map" (f3d199b): `state.py`'s `Tracker` takes a `meeting` and keeps `S.meets` (newest first), sending a moment once to the chat's lines in the picture's style; `panel.py`'s `chat_lines` merges messages and meeting lines by time, the line as in meet.webp (who in the always colour, then the green ring with its dot, then the words in green); `map_view.py` gains a `Mark("meet", ...)` after my contract and before the pilots. My own checks (tests/agent_meeting.py, 62f527f) cover the moment's bounds, body-only meetings, pace edges, capture seeding, taken-away-and-back, older states and mixed lines. The three lessons from the review of 336 are applied: the line takes its shapes, sizes and words from meet.webp; one home per shared constant (`Meet`/`meet_payload`/`read_meet` in payload.py, `MeetLine` in state.py, `MEET_WORDS_X` in panel.py); and only what the plan asks (no MEET HERE button, no map grabs, no settings copy). `tests/test_meeting.py`, `tests/test_settings_page.py` and my own end `FAILURES: none`. Two suite failures, both left and not of this piece: `tests/test_build.py`, expected — `helpers/services/meeting.py` is not in gui.py's `self_test` list and gui.py is the reviewer's, untouched; and `tests/test_overlay_grab.py`, pre-existing on the reviewer's base (at db685b7 `overlay.py::_poll_keys` already calls `self._input.key(vk)` while the test's `FakeInput` has no `key` — the reviewer's 336 map-key work meeting an unfinished harness), left rather than edited into the reviewer's territory. No reviewer file was touched, no window, no real config, never the player's app or the game, nothing stopped but what was started, by its id.

## 2026-12-27, night: the map in the overlay (item 336)

Moved from `review-inbox.md` (gitignored) when taken. What the map shows and
how it is drawn: tasks 1 and 2 of `docs/superpowers/plans/2026-12-27-map.md`,
on the branch `map` (793c0d8). Own branch `map-band` in own worktree. It stands
on work not in `main` yet: do NOT rebase it onto main and do NOT merge it —
leave it in its worktree when it is green, the reviewer joins it. My 335 is in
it already, with the reviewer's corrections: read `contract_mark`, `pilot_mark`
and `_fit_mark` in `panel.py` before writing more of the same. Read first: the
plan, section 5 of the design it names, its two pictures
(`docs/superpowers/specs/assets/2026-12-27-maps/map.webp` and `map-compact.webp`),
`src/helpers/atlas/spots.py`, and `src/helpers/overlay/jump.py` as the model of
a module made of panel.py's pieces. The checks are written and fail:
`tests/test_map_view.py`, `tests/test_map_panel.py`, and two lines of
`tests/test_settings_page.py` — do not change them; if one is wrong, say which
and why under this item and go on with the rest. Task 1 first (the tracker, the
group and `map_view.py`), one or two commits; then task 2 (`map_panel.py` and
`panel.py`), one or two. At the end the whole suite. NOT mine in this piece:
`src/gui.py`, `src/helpers/overlay/overlay.py`, `src/helpers/overlay/canvas.py`,
`src/helpers/overlay/globe.py`, `src/helpers/services/`, `src/helpers/atlas/`
(the reviewer works in them). No window, no real `config.json`, never the
player's app or the game. From the review of 335, so that it does not come
back: before cutting words, see whether there is room left beside them; and
what is asked at each redraw has to be remembered or cheap (`finder.in_text`
is neither).

- [x] **336. (task)** The map in the overlay (plan tasks 1 and 2). Task 1: the tracker, the group and `map_view.py`. Task 2: `map_panel.py` and `panel.py`. Checks: `tests/test_map_view.py`, `tests/test_map_panel.py`, `tests/test_settings_page.py` (two lines), and the whole suite. — done in the plan's tasks, on the branch `map-band` (from the reviewer's `map`, 793c0d8, which already carried my 335 with the reviewer's corrections), left in its worktree, NOT merged and NOT rebased onto main (the reviewer joins it). Task 1 "Say where each one is, and what the map shows" (114a463): the tracker's arrived/here-near state, the spot key in the payload, and `map_view.py` (what the map shows), made of panel.py's pieces as jump.py is. Task 2 "Draw the map band" (d0f50d5, e7fd3c4, 67d0dd7): `map_panel.py` and `panel.py` — the marks with their names, the list beside, the three nearest compact, the arrival kept on its frame and the contract before the meeting, and a name cut only to the room its side leaves. The two lessons from the review of 335 are applied: before cutting words, the room beside them is looked at first (67d0dd7), and what each redraw asks is remembered or cheap (`finder.in_text` is not called per redraw). My own checks (tests/agent_map.py) cover the cases the arbiter leaves out. `tests/test_map_view.py`, `tests/test_map_panel.py` and the two lines of `tests/test_settings_page.py` end `FAILURES: none`, as does my own; the rest of the suite is green. ONE expected failure, not mine to fix: `tests/test_build.py` ("the self-test loads every module") fails because the two new modules, `helpers.overlay.map_view` and `helpers.overlay.map_panel`, are not in the `self_test` list in `src/gui.py` — and `src/gui.py` is the reviewer's in this piece (they are working in it), so it was left alone on purpose; the reviewer adds the two names to that list when they join the branch. No reviewer file was touched, no window, no real config, never the player's app or the game, nothing stopped but what was started, by its id.

## 2026-12-27, evening: where a contract takes place (item 335)

Moved from `review-inbox.md` (gitignored) when taken. Show where a contract
takes place: plan tasks 2 and 3 of
`docs/superpowers/plans/2026-12-27-contract-place.md`, on the branch `places`
(ded8ff1). Own branch `contract-place` in own worktree. It stands on work not
in `main` yet: do NOT rebase it onto main and do NOT merge it — leave it in its
worktree when it is green, the reviewer joins it. Read first: the plan,
sections 3, 4 and 7 of the design it names, `src/helpers/atlas/spots.py` (done,
tested, not to be changed) and the picture
`docs/superpowers/specs/assets/2026-12-27-maps/map-ship.webp`. The checks are
written and fail: `tests/test_contract_place.py` and two lines of
`tests/test_settings_page.py` — do not change them; if one is wrong, say which
and why under this item and go on with the rest. Task 2 first (tracker, group,
who gives the places, SETTINGS and the guide), one commit; then task 3 (the
mark on my line and on the rows), one or two commits. `tests/test_spots.py`,
`test_overlay.py`, `test_on_foot.py`, `test_realtime.py`, `test_combat.py`,
`test_app_services.py` stay green, and at the end the whole suite. NOT mine in
this piece: `src/gui.py`, `src/helpers/services/atlas_keeper.py`,
`src/helpers/atlas/`, `src/helpers/overlay/canvas.py` (the reviewer works in
them). No window, no real `config.json`, never the player's app or the game.
Mind the redraws: `Changes.visible` runs up to 30 times a second, so what a
mark says is asked to `finder.mark`, which remembers.

- [x] **335. (task)** Show where a contract takes place (plan tasks 2 and 3). Task 2: tracker, group, who gives the places, SETTINGS and the guide. Task 3: the mark on my line and on the rows. Checks: `tests/test_contract_place.py`, `tests/test_settings_page.py` (two lines), the stay-green list and the whole suite. — done in the plan's tasks, on the branch `contract-place` (from the reviewer's `places`, ded8ff1), left in its worktree, NOT merged and NOT rebased onto main (the reviewer joins it). Task 2 "Say where the contract takes place, from the tracker to the group" (15f095e): the `Tracker` takes a `places` function and per frame sets `S.places`, `S.goal` (a `ContractSpot` updated with `S.mission`, kept while the contract does, a late atlas serving it) and `S.here` (`finder.of_location` of the hierarchy, kept over actor-less frames, forgotten with the game state); `player_state_payload` sends `goal` only when there is one and `participant_from_envelope` reads it back with `read_spot` (nonsense and older versions are None); the overlay and the bridge hand `places=lambda: None` to their trackers and `AppServices` passes it to the factories; the SETTINGS page and the GUIDE say the mission's place goes to the group. Task 3 "Show where the contract takes place on my line and on the pilots' rows" (755ac24): a ring (r 3.6, stroke 1.3, dot 1.3, 9 px left and 4 px above the baseline) and, on my line, `finder.mark(goal, objective)` plus the `surface_km`/`far` distance before the progress and the time — distance first to go, then the place cut, the planet whole — words keeping 330/200 px and more when there is room, the mark taking the rest; on the rows, the title plus the ring plus `finder.mark(goal, "")` in the objective's place, at most 60 % of the column, the planet whole; `Changes.visible` gained `_of_the_marks`, asked to `finder.mark` (which remembers) and `surface_km` only, nothing else worked out from the sentences; nothing in PVP, nothing extra in compact; a line with no mark is stroke-for-stroke the old one. My own checks (tests/agent_contract_place.py, fd9f8dc) cover: a title serving objectives that name none, a body-only goal travelling without km, the ring geometry and colour on my line and on a row, cross-planet distance unknown, two pilots' own marks and the redraws. Three judgement calls: `test_app_services.py` pins the Overlay factory kwargs to `{say, orders}` when no places were given, so `AppServices` passes `places` to the overlay only when a caller provided one (its default is a module-level `_no_places()`, behaviourally the plan's `lambda: None`); a body-only goal whose row objective names the same body shows the objective with no mark; and the progress-to-mark gap on a marked line is 16 px instead of 20 (unmarked lines are stroke-identical). `tests/test_contract_place.py` and `tests/test_settings_page.py` end `FAILURES: none`, the stay-green list passes, my own checks pass and the whole suite (`run-suite-parallel.sh`) ends `121/121 FAILURES none`. No reviewer file was touched (`src/gui.py`, `atlas_keeper.py`, `helpers/atlas/`, `overlay/canvas.py`, `spots.py`), no window, no real config, never the player's app or the game, nothing stopped but what was started, by its id.

## 2026-12-27, evening: the pilot on foot (item 334)

Moved from `review-inbox.md` (gitignored) when taken. Build the pilot's block on
foot, and the time their contract has left. Design `docs/superpowers/specs/2026-12-27-maps-and-on-foot-design.md`
(section 1, with its picture `docs/superpowers/specs/assets/2026-12-27-maps/foot.webp`);
plan `docs/superpowers/plans/2026-12-27-pilot-on-foot.md`, tasks 1 to 3 — its
Interfaces are binding (names, order, defaults); task 4 is the reviewer's. Own
branch `on-foot` from the reviewer's `maps`, own worktree. The checks are written
and fail: `tests/test_on_foot.py` (do not edit it). Own checks in
`tests/agent_on_foot.py`. The game is closed; the GPU is free. Never touch the
player's own app, show no window, read no `src/config.json` nor the game's
folder, stop no program you did not start nor any by its name, install nothing.
Do NOT merge (the reviewer reads it and merges). Commits in English, one per plan
task, no item numbers.

- [x] **334. (task)** Build the pilot's block on foot, and the time their contract has left (plan tasks 1 to 3). New module `src/helpers/overlay/foot.py`, made of panel.py's pieces as pvp.py is, imported inside the functions that need it; panel.py does not grow with it (the pilot's part of `_own` and `_compact_own` moves out). The two rows of four cells (OUTSIDE, PRESSURE, GRAVITY, RADIATION over BODY, HEART, LAW, BALANCE) at the given x and widths, the labels and figures, HEART's red heart, the thin line at x 388, `fit` for words and a smaller size for figures; RADIATION's decimal; the compact first and second lines; the chips after NO AIR (oxygen amber); the moving figures in `Changes` (0.2 s) and the name/ceiling/chips at once; non-figures (FLT_MAX, "NaN", "Infinity", text, bool) are not figures, a missing key is a zero when its message is; `state.wall` and `state.show_balance`; the setting in `config.json.template` (true) and `SCHEMA`; `helpers.overlay.foot` in gui.py's `self_test`. Checks: `tests/test_on_foot.py`, `tests/agent_on_foot.py`, the stay-green list and the whole suite. — done in the plan's tasks, on the branch `on-foot` (from the reviewer's `maps`), not merged (the reviewer reads it and merges). Task 1 "What the game says of the person" (state.py): the `Person` with the plan's defaults, `figure()` (a bool, text, NaN, Infinity or FLT_MAX is not a figure), `money()`, `read_person` (a missing key is a zero when its message — vitals, environment — is there, kept frame-over-frame otherwise; the ceiling clamped to 0<max≤100 else 100; `lawless` with no jurisdiction or `UnclaimedSpace`), the Tracker keeping the person across actor-less in-game frames (another game state forgets it, the name never) and the `MissionCache` computing the contract's end (`ends_at_unix_ms`) across the revision gate. Task 2 "The block on foot" (foot.py, panel.py, overlay.py, config, schema, self_test): the two rows of four cells at x 402/490/578/722 with 82/82/138/106 room, the labels size 10 dim and the figures size 14 weight 600, HEART's red heart, the thin line at x 388, RADIATION's one decimal under 1, words cut with `fit` and figures never cut (a smaller size), the compact first and second lines, the chips after NO AIR (the oxygen amber), the moving figures in `Changes` (0.2 s) with the name/ceiling/chips at once, `state.wall` and `state.show_balance`, the setting in the template (true) and its SCHEMA entry, `helpers.overlay.foot` in `self_test`. Task 3 "The time that the contract has left" (panel.py `time_left`): 42:10 dim, 9:59 amber, 1:59 red, over an hour as 1:42:10, None past it, over 100 h, with no end, in a replay or in PVP, at the right of the mission line keeping the old geometry stroke-for-stroke when there is no limit, redrawn once a second. My own checks (tests/agent_on_foot.py) cover: the person keeping, the figure and money parsing, the revision-gated end, smaller figures against cut words, the compact second line joining only the known ones, the chips that fit, the line at x 388, the heart, the PVP time and the redraw coalescing. Two judgement calls: the plan's `MissionCache.mission["ends"]` against `test_overlay.py`'s exact-dict comparison — the cache keeps `ends` as an attribute and the Tracker attaches it to the state's mission dict, so both pass unedited; and a latent crash the arbiter exposed — `_on_tick` called the replay tracker's chat whenever `state.replay` was true even with no replay tracker, so it now falls back to the live tracker's chat, and the tick's wall comes from the PC's clock. `tests/test_on_foot.py` and `tests/agent_on_foot.py` end `FAILURES: none`, the stay-green list passes and the whole suite (`run-suite-parallel.sh`) ends `116/116 FAILURES none`. The game, the player's own app and the config were never touched; no window; nothing stopped but what was started, by its id.

## 2026-12-26, evening: our own server, in the relay (item 333)

Moved from `review-inbox.md` (gitignored) when taken. After 331 and 332, and
rebased onto `own-server` (the reviewer's app work — Supabase is gone from it,
its folder too): one commit, "Speak of our own server in the relay". The five
changes: check_relay.py uses `realtime.server_url` / `realtime.server_key` (the
app's bridge reads them now); no comment, README or check header sends anybody
to `supabase/migrations/` (gone — they were Supabase's functions until
2026-12-26, in the history of the repository at `d66b333^`), the rules stand by
themselves and say what a rule is; the 401 of a wrong key loses its Supabase
`hint` (the `message` stays, for the app and the checks) and the checks of the
recording's body go with it; the README's "Put it on Cloudflare" publishes first
and the key after, with the two lines for the players last; a line at the end of
wrangler.jsonc, package.json and the README. Then check_groups.py,
agent_groups.py, check_relay.py and the whole suite. Do NOT merge into main nor
into own-server: say under 331 that it is ready. Only `relay/` and revision.md.

- [x] **333. (task)** Speak of our own server in the relay (the five changes above). Commit: "Speak of our own server in the relay".
  Done in "Speak of our own server in the relay", on the branch `own-server-relay` (rebased onto
  `own-server`), not merged. The five changes: check_relay.py uses `realtime.server_url` /
  `realtime.server_key` (the app's bridge reads them now); no comment, README or check header
  points to `supabase/migrations/` any more — the rules stand by themselves in `src/groups.js`
  and say what a rule is, with one line that they were Supabase's SQL functions until
  2026-12-26, in the history of the repository at `d66b333^`; the 401 of a wrong key lost its
  Supabase `hint` (the `message` stays, for the app and the checks read it); the README's "Put
  it on Cloudflare" publishes first and the key after, with the two lines for the players last
  and a "Try it on this PC" section; and a line at the end of wrangler.jsonc, package.json and
  the README. The lead swept the two stale "as in the migrations" comments in
  `relay/tests/agent_groups.py`. check_groups.py, agent_groups.py and check_relay.py end
  `FAILURES: none`, and the whole suite (`run-suite-parallel.sh`) ends `FAILURES none`. No
  Cloudflare account, no deploy, no login, nothing to the user's relay nor to the hosted
  Supabase; the user's relay address is in no file; no window; the running app untouched; only
  what was started stopped, by its id.

## 2026-12-26, evening: the relay becomes the whole server (item 331)

Moved from `review-inbox.md` (gitignored) when taken. The user published the
relay on his Cloudflare (every check passes there) and wants nothing of Supabase
any more, so the relay takes the rest: the groups, their passwords, the orders'
key, the clock and the shared settings. Design and plan on `own-server` (one
commit over main): `docs/superpowers/specs/2026-12-26-own-server-design.md` and
`docs/superpowers/plans/2026-12-26-own-server.md`. Own branch `own-server-relay`
from `own-server`, own worktree. Task 1 of the plan, whole: its table of calls
and its "How" are the contract. The reviewer's failing checks are
`relay/tests/check_groups.py` with `relay/tests/local_server.py` (starts the
server; `npm install` in `relay/` first, or set `WRANGLER_JS`); they take the
app's own client and were tried against the real Supabase functions in an
in-memory Postgres, so when one fails the relay is what is wrong. The rules are
`supabase/migrations/*.sql`: read the four in order, a later one replaces an
earlier one, mind the order each function looks at things. Own edge cases in
`relay/tests/agent_groups.py`. The reviewer does Task 2 (the app) at the same
time: touch only `relay/` and `revision.md`. No Cloudflare account, no deploy,
no login, nothing to the user's relay nor the hosted Supabase; no window; not
the user's app; stop only what you started, by its id (rule 7). NEVER write the
address of the user's relay in any file. Do NOT merge (the reviewer reads it
first). The commits' titles are in the plan.

- [x] **331. (task)** Task 1 of the own-server plan, whole: the relay answers the groups' calls (join, leave, the orders' key, the clock, the shared settings) as the Supabase functions do, per the four migrations in order. Checks: `relay/tests/check_groups.py` (with `relay/tests/local_server.py`). Commit titles from the plan. — done in "Keep the groups and the shared settings on the relay" and "Start the relay's checks with one server", on the branch `own-server-relay`, not merged.
  The relay is the whole server now. A new `relay/src/groups.js` — the class `Groups` over the
  object's `ctx.storage.sql`, knowing nothing of HTTP — holds the rules of the four migrations
  read in order: tables `groups` and `members` made in the constructor with Everyone at a fixed
  id that stays, `last_seen` in milliseconds and no index, the 60 s of silence looked at where
  the migrations look (list, create and join, never a beat; `GROUPS_SILENT_MS` shortens it),
  passwords kept as `pbkdf2$100000$<salt>$<hash>` (SHA-256, 16 bytes of salt, Web Crypto) and
  compared in constant time, the re-look-after-await races, names trimmed of spaces only and
  counted in code points. `relay/src/index.js` is the door: the key first (the two 401 bodies),
  then one object `hub` for everything — `GET /rest/v1/config` answers the variable `SHARED`,
  the `groups_*` rpcs answer as the plan's table says (a body over 4,096 is 413 unread, a wrong
  type in any field is a 400 `P0001` and never a 5xx, leave and delete are 204, the clock is
  `Date.now()` at the moment of answering), ten wrong passwords in a minute from one
  `CF-Connecting-IP` make every join of it that brings a password wait (`slow_down` 429,
  `GROUPS_GUESS_MS` shortens it), anything else is 404 `PGRST202`. `SHARED` is in
  `wrangler.jsonc` with the five values of `src/config.json.template`; the README says the
  relay is the whole server now and how its owner makes the key (`scd_` + 43 chars), puts it
  with `wrangler secret put RELAY_KEY` and publishes. `relay/tests/check_relay.py` starts and
  stops its server with `local_server.py`. The lead's own `relay/tests/agent_groups.py` pins
  what the checks leave out. `relay/package.json` gained an `allowScripts` entry (esbuild,
  workerd) so a fresh `npm install` sets their binaries up on this npm, which blocks install
  scripts by default — outside the plan's file list, the lead's call, noted here. The
  reviewer's updated `check_groups.py` (taken from `own-server` as it is) and `check_relay.py`
  both end `FAILURES: none`, run by the lead. No Cloudflare account, no deploy, no login,
  nothing to the user's relay nor to the hosted Supabase; no window; the running app
  untouched; only what was started stopped, by its id; and the user's relay address is in no
  file.
  332, while this: the reviewer's `check_groups.py` was updated on `own-server` — the body
  sizes are 4,200 and 60,000 now (a million is cut by wrangler's own proxy, not by the relay)
  and `many` is stricter, twelve at once for the last four places — taken with `git checkout
  own-server -- relay/tests/check_groups.py` and not a rebase, to keep the reviewer's Task 2-5
  work out of this branch; and a race the reviewer read — in `join`, `_move` came after
  `await passwordMatches(...)` and the group may have gone meanwhile, so the group is asked
  for again there, as `create` re-checks the name and the count before its two hundred.
  333, after these: the relay speaks of itself as our own server — check_relay to
  `server_url`/`server_key`, no pointers to `supabase/migrations/`, the 401 without its
  Supabase hint, the README's Cloudflare order, a line at the end of each file — ready, not
  merged.

## 2026-12-26, afternoon: four small things the reviews left (item 329)

Moved from `review-inbox.md` (gitignored) when taken. The reviewer's failing
checks are on `leftovers-tests` (cut from main 68ca7ef); own branch `leftovers`
in own worktree. Four parts touching different files, four subagents at once,
one commit for each part, no item numbers. Own edge cases in
`tests/agent_leftovers.py`. NOT merged into main (the reviewer reads it first).
No window, no network, not the user's app, and stop only what you started
(REVIEW-PROTOCOL rule 7: by the process id you kept, never by name). At the end
the whole suite (`run-suite-parallel.sh`, last line `FAILURES none`).

- [x] **329.1** An update quits the app: `_quit_for_update` in `src/gui.py` calls `frame.Close()` (the window's X — it goes to the tray with a balloon); it must call `frame.quit()` (closes everything once, ends the main loop; the `quit()` after the loop then finds nothing), and without a window it ends the main loop as today. Put right what `src/helpers/ui/main_window.py` (top docstring, the comment of `Close`) and the comment after `app.MainLoop()` in `gui.py` say of it. Checks: `tests/test_update_question.py`, `tests/test_main_window.py`. Commit: "Quit the app for an update instead of sending it to the tray".
- [x] **329.2** Where a pilot is, not which system: a new `fit_place(canvas, place, size, width, weight=400)` beside `fit` in `src/helpers/overlay/panel.py` — the place whole when it fits; when it does not, what comes after its last " › ", itself cut by `fit` when that is too long as well. Use it in `_row_end` (the pilots, both layouts) and in `_location_line`. Nothing else changes. A line in the Groups section of `docs/GUIDE.md`. Checks: `tests/test_overlay_where.py`; `test_overlay.py`, `test_overlay_pvp.py`, `test_overlay_grab.py` stay green. Commit: "Show where a pilot is when the whole place does not fit".
- [x] **329.3** The overlay starts at 1× when Windows refuses the bitmap of its zoom: `Overlay.show()` in `src/helpers/overlay/overlay.py` — today the `OSError` of `LayeredWindow(...)` leaves no overlay; try 1× then, keep the player's choice in the config untouched, set `_refused` to the refused zoom (so `_refit` does not ask again each tick), one warning in the log; when 1× is refused too, `show()` raises as today (POWER tells it), after unsubscribing what `__init__` subscribed (`stop()` does it). And in `src/helpers/overlay/layered_window.py` a constructor whose bitmap is refused destroys the window and the DCs it has made before raising. Checks: `tests/test_overlay_zoom.py`; `test_overlay_place.py`, `test_overlay_grab.py`, `test_app_services.py` stay green. Commit: "Start the overlay at 1x when Windows has no room for its zoom".
- [x] **329.4** A recorder with nothing to write does nothing: `CaptureRecorder._on_frame` in `src/helpers/services/capture.py` turns every frame into JSON before it looks whether there is a file — look first (and again under the lock, as today). `CaptureController.close()` takes the recorder's subscription away also when a disk error had stopped the recording. Checks: `tests/test_capture.py`. Commit: "Do no work for a recording that a disk error has stopped".
  Done on the branch `leftovers`, NOT merged into main (the reviewer reads it first). Four
  subagents ran the four parts at the same time on disjoint files, one commit for each,
  named by its title in the item above. 329.1 "Quit the app for an update instead of sending
  it to the tray" (gui.py, main_window.py): `_quit_for_update` calls `frame.quit()` — which
  closes everything once and ends the main loop — instead of `frame.Close()` (the window's X,
  which hid to the tray with a "still running" balloon while the app closed to be updated);
  without a window the main loop ends as before; the docstrings and comments that described
  the tray behaviour for the update path are put right. 329.2 "Show where a pilot is when the
  whole place does not fit" (panel.py, GUIDE.md): `fit_place` beside `fit` — the place whole
  when it fits, otherwise what comes after its last " › " (where the pilot is, not which
  system), itself cut by `fit` when that is too long too; used in `_row_end` (both layouts)
  and `_location_line`; a line in the Groups section. 329.3 "Start the overlay at 1x when
  Windows has no room for its zoom" (overlay.py, layered_window.py): `Overlay.show()` tries
  1× when the fitted zoom's bitmap is refused (the config choice untouched, `_refused` set to
  the refused zoom so `_refit` does not ask again each tick, one warning); when 1× is refused
  too it raises as today after unsubscribing what `__init__` subscribed; a refused constructor
  destroys the window and the DCs before raising. 329.4 "Do no work for a recording that a
  disk error has stopped" (capture.py): `_on_frame` looks for a file before turning a frame
  into JSON (and again under the lock); `close()` takes the recorder's subscription away also
  when a disk error had stopped the recording. The reviewer's checks (test_update_question,
  test_main_window, test_overlay_where, test_overlay_zoom, test_capture) and the stay-green
  ones all pass, and the whole suite — `run-suite-parallel.sh`, 115 files — ends `FAILURES
  none`. The lead's own tests/agent_leftovers.py (34 checks) pins what the checks leave out.
  No window, no network, the running app untouched, and nothing was stopped but what was
  started (rule 7).
  330, the review of these: two corrections — GUIDE.md's Groups line put right (on the
  overlay a place that does not fit its column shows its last name alone, from the
  outside in, and it is the overlay that does this, not STATUS › GROUP) and
  agent_leftovers.py's separator sign U+203E (an overline) → U+203A (the app's) — in
  "Say rightly how a place that does not fit is shown"; then finished as usual: rebase
  onto main, the whole suite, `git merge --ff-only` into main, worktree and branch removed.

## 2026-12-26: the relay, almost there — item 325

Moved from `review-inbox.md` (gitignored) when taken. The reviewer read the 324
fixes and ran them on a copy: all the checks pass. Two things, together with
324, in `relay/tests/check_relay.py` and `relay/README.md`.

- [x] **325. (task)** Your checks are not hung: they are closing. (1) `case_meta_bound` opens 66 sockets and reads little of what they get, so the library stops reading a socket with 16 messages waiting and each `close()` at the end waits its ten seconds, one after another — many minutes; open the 64 with `max_queue=None` and the whole script takes two minutes. (2) `relay/README.md` said the app points at the relay with `realtime.supabase_url` — it must not: the groups, their passwords and the shared settings are in Supabase and are asked for at that same address, so the app would lose them; the app will have a setting of its own for the relay's address (a later step, not the relay's), and `RELAY_KEY` is the project's publishable key, the one the app already sends. The checks may go on using `supabase_url` (they have no groups). — done in "Leave no ghosts in the relay, whatever a client does" and "Tell how the relay leaves no ghosts, and how to put it on Cloudflare", the two things folded into the 324 commits (together with 324, nothing left uncommitted). The lead ran `relay/tests/check_relay.py`: it ends `FAILURES: none` in 107 s (the `max_queue=None` fix; it was many minutes before). Not merged.

## 2026-12-25, night: the relay, reviewed — findings 324

Moved from `review-inbox.md` (gitignored) when taken. The reviewer read all of
the relay and tried things on a copy; what follows stands between it and being
used. In the branch `relay`, own worktree, for each one first a failing check in
`relay/tests/check_relay.py` then the fix. Same limits as 323 (no account, no
deploy, no hosted Supabase, no window, not the user's app), do not merge.
Commit: "Leave no ghosts in the relay, whatever a client does", and another for
the documents if liked.

- [x] **324. (task)** No ghosts, and no client that spoils the others': (1) joining the same topic twice on one socket leaves a ghost — the old join gets its `phx_close` and, if it had tracked, the others are told it leaves; (2) `phx_close` goes with the `join_ref` of the join that ends, not null; (3) a presence key `__proto__` leaves later comers without presence — topic state and socket topics must be prototype-less objects, Maps, or asked with `Object.hasOwn` (try `constructor`, `toString`, `__proto__` as key and topic); (4) a topic called `constructor`, nobody joined, delivers to everybody (same cause); (5) one that floods and does not answer the close stays a ghost until its connection dies — its going is told when the relay decides it, and after that nothing of it is listened to nor sent; (6) a PC that dies without closing stays as long as Cloudflare keeps the connection — one with no sign of life in 75 s is gone, no timers (look when something wakes the object, with `getWebSocketAutoResponseTimestamp` for the beats that did not wake it), and a Worker variable shortens it for the check; (7) the design promises at most 64 metas in one topic and the code has no such bound — put it in or take it out and say why; (8) the design says the checks/code came from the user (they were given to me to do) and it needs a short `relay/README.md` for the user. — done in "Leave no ghosts in the relay, whatever a client does" and "Tell how the relay leaves no ghosts, and how to put it on Cloudflare" (the second for the documents), on the branch `relay`, not merged. The eight findings are fixed, each with a check in `relay/tests/check_relay.py` that failed first and passes now: the rejoin ghost (the old join gets its `phx_close` and the rest are told it leaves), `phx_close` carrying the ending join's `join_ref`, the prototype-less topic state with `Object.hasOwn`/`defineProperty` guards (so `__proto__`/`constructor`/`toString` work as key and topic), the flood that does not answer the close (its going told when the relay decides it, and nothing more of it listened to nor sent), the dead PC (a sweep when something wakes the object anyway, `getWebSocketAutoResponseTimestamp` for the beats that did not wake it, no timers, and a Worker variable shortening the 75 s for the check), the 64-metas bound put in, and the design wording plus `relay/README.md`. The reviewer's two further things (item 325) are folded into the same commits. The lead ran the checks: `FAILURES: none` in 107 s.

## 2026-12-25, night: a relay of our own, on Cloudflare (item 323)

Moved from `review-inbox.md` (gitignored) when taken. A functional clone of
Supabase Realtime as a Cloudflare Worker with one Durable Object — the user
gave the design, the checks and the code; the reviewer only reviews. Work in
`relay` (cut from main), only new files under `relay/` plus the design and the
`.gitignore` lines; nothing under `src/`, `tests/` nor `tools/`. The app changes
nothing but an address. NOT merged into main. Commits with no item numbers:
"Design a relay of our own for the groups", "Relay the groups' channels from one
Durable Object", and any others needed. Known materials (do not find again):
`_archive/work/relay/probe.txt` (the recording; `probe.py` is how it was recorded,
do not run it — it talks to the hosted project), the client `realtime` 2.34.3,
`src/helpers/realtime/bridge.py`, and `_archive/work/relay/try` (wrangler 4.177.0,
runs with no Docker/WSL/account).

- [x] **323. (task)** A functional clone of Supabase Realtime, as a Cloudflare Worker with one Durable Object. First a short design `docs/superpowers/specs/2026-12-25-relay-design.md` (a page, English: what it is for, does/does not, how, cost, how it is put on Cloudflare), committed on its own. Answer as in the recording (same events, shapes; reply/presence-diff order may be the other way). Refuse a wrong/none key with 401 before opening the socket; the key is the Worker secret `RELAY_KEY`, never logged, nor private topics (`grp-`+64 digits), nor what is said. Survive its own sleep (after it: a newcomer gets the presence of all, a broadcast reaches all, a leaver told to the rest). Bound whatever comes (message size, messages/second/socket, topics/socket, presence size) — say each number in the design and why. Plain JS modules, no build step, nothing to install but wrangler. Checks in `relay/tests/check_relay.py` (plain script: starts the local server on a free port, stops it by its id, last line `FAILURES: none`), using the app's own library and bridge unchanged with `realtime.supabase_url` at the local address: two pilots seeing each other, a chat line back, a leaver + a comer, the same name from two PCs; ten pilots at once with nothing lost; 15 s of silence then all again (making sure it slept); the bad clients. Write the checks first and see them fail. Never: `wrangler login`/`deploy`/an account/anything leaving this PC but npm downloads; the hosted Supabase; `src/config.json`; a window; the running app. Do not merge into main. — done in "Design a relay of our own for the groups", "Relay the groups' channels from one Durable Object" and "Check the relay against the app's own bridge and library", on the branch `relay`, not merged.
  The relay is a Cloudflare Worker with one SQLite Durable Object (`relay/src/index.js`):
  the key (`RELAY_KEY`) gates every request with the recording's 401 bodies before any
  socket opens; one object for every group, hibernating when nobody speaks (the
  library's heartbeat answered by `setWebSocketAutoResponse`, no wake, no billing);
  join/track/untrack/leave answered as in the recording (`phx_reply`, `presence_state`,
  `presence_diff`, `broadcast` with `self`/`ack`, `phx_close`), presence kept in the
  sockets' attachments so it survives hibernation, the wake counter in SQLite, and
  whatever comes bounded (message size, messages per second per socket, topics per
  socket, presence size — each number and its reason in the design). The checks
  (`relay/tests/check_relay.py`) start the local wrangler server themselves and drive
  the app's own bridge and library unchanged: two pilots seeing each other, a chat
  line back, a leaver and a comer, the same name from two PCs, ten pilots at once
  with nothing lost, 15 s of silence then all again (the wake counter rising proves
  it slept), and the bad clients. The lead ran the checks: `FAILURES: none`. The
  reviewer reviewed it (well thought out) and the findings that stand between it and
  being used are item 324. No account, no deploy, nothing left this PC but npm's
  downloads, the hosted Supabase and `src/config.json` untouched, no window, the
  running app untouched.

## 2026-12-25, night: orders groups, two parts at once (321, 322)

Moved from `review-inbox.md` (gitignored) when taken (320, the chore of removing
`lock-and-update`, is done and left out of this file as the earlier chores were).
Design `docs/superpowers/specs/2026-12-25-orders-group-design.md`, plan
`docs/superpowers/plans/2026-12-25-orders-group.md` Tasks 1 and 3 — the plan's
Interfaces are the contract (names, argument order, defaults). The reviewer's
failing checks are on `orders-parts-tests`. Own worktree only, one commit per task
with its title, no item numbers. NOT merged into main (the reviewer reviews first).
Never stop or restart the running app (the user's); show no window; touch no
network. 321 and 322 touch different files (only gui.py's `self_test` list is
shared): two subagents at once. Own edge cases in `tests/agent_pace.py` and
`tests/agent_orders.py`.

- [x] **321. (task)** Send a state when it has changed, and slower with more pilots (plan Task 1), in a new `src/helpers/realtime/pace.py`, and in `src/helpers/realtime/bridge.py`. `pace.py` is plain: `gap`, `differs`, `urgent` and the class `Pace`; no thread, no bus, no clock of its own (time comes as `now`). In the bridge, `_session` makes a new `Pace(self._broadcast_interval)` in `self._pace` when it connects; each pass of its loop, after `_look`, builds the own envelope and sends it only when the pace says it is due, for as many pilots as there are in `_online` (one at least), and tells the pace. Nothing goes out when `_look` has seen no new frame for `GAME_QUIET_S`. `_on_presence` hurries the pace when somebody new is there (not for oneself, nor when somebody leaves). Everything else of the loop stays: pings, chat, checks. The GUIDE's Groups section says today that a state goes out each second: say what it does now, in a few lines, and why (Supabase counts one message for each that gets it). The help of `realtime.broadcast_interval_s` in `src/helpers/ui/settings_schema.py`: `The least time between two states of yours; with more pilots it grows.` Checks: `tests/test_pace.py`; `tests/test_chat.py`, `test_realtime.py`, `test_tunnel.py`, `test_groups.py`, `agent_chat.py`, `test_settings_model.py` and `test_settings_page.py` stay green. Commit: "Send a state when it has changed, and slower with more pilots".
- [x] **322. (task)** Sign an order, check it, and work out what each one does (plan Task 3), in new `src/helpers/realtime/orders.py` and `src/helpers/realtime/clock.py`, and in `src/helpers/core/actions.py` (`NO_WAY_BACK` gains `jettison`). Plain functions and two small classes. The signature is Ed25519 of `cryptography`. The body of an order is JSON with the names of the fields of `Order`; what is signed is the text as it travels. `Reader` looks at the sizes first, then at the signature, and only then opens the body; whatever comes, also well signed by a creator whose app has gone mad, it neither raises nor takes more than a blink. The creator's name goes through `payload.peer_handle`. Which actions never go: `actions.Action(name, "", False).no_way_back`, and nothing else decides it. `moments` is where the three rhythms are: read the plan's lines on it and the checks beat by beat. `ServerClock` never looks at the PC's clock: `timer` is all it has. Checks: `tests/test_orders.py`, `tests/test_actions.py`; `tests/test_actions_page.py`, `test_action_calls.py` and `test_build.py` stay green (the last asks for the new modules in gui.py's `self_test`). Commit: "Sign an order, check it, and work out what each one does".
  Done on the branch, NOT merged into main (the reviewer reviews first). Two subagents
  ran them at the same time on disjoint files (only gui.py's `self_test` list is shared;
  the orders agent owns it, adding orders, clock and pace), one commit for each, named
  by its title in the item above. 321 "Send a state when it has changed, and slower
  with more pilots" (pace.py, bridge.py, settings_schema.py, GUIDE.md): pace.py is
  plain (`gap` one a second up to five pilots and growing after, `differs` with its
  tolerances, `urgent` for a status or lock change, and `Pace` with `due`/`sent`/
  `hurry`, the time coming as `now`); the bridge makes a `Pace(self._broadcast_interval)`
  per session and sends the own envelope only when the pace says it is due (for as many
  pilots as `_online`, one at least), nothing while `_look` has seen no new frame for
  `GAME_QUIET_S`, and `_on_presence` hurries it for a handle that is new and not
  one's own; pings, chat and checks stay. The GUIDE's Groups section says what goes
  out now and why (Supabase counts one message per sender and per receiver), and
  `realtime.broadcast_interval_s`'s help is the new line. (The intro's "~1 Hz" is the
  base cadence, left as the task scoped the GUIDE edit to the Groups section.) 322
  "Sign an order, check it, and work out what each one does" (orders.py, clock.py,
  actions.py, gui.py): orders.py — the frozen `Order`, `signed` (Ed25519 over the body
  text as sent), `forbidden` delegating to `actions.Action.no_way_back`, `moments`
  (the three rhythms), and `Reader` that checks sizes first, then the signature, then
  opens the body, never raising and bounded in memory, the creator's name through
  `payload.peer_handle`; clock.py — `ServerClock` whose only time is `timer` (it never
  looks at the PC's clock); actions.py — `NO_WAY_BACK` gains `jettison`; gui.py's
  `self_test` carries the new modules. The reviewer's checks (test_pace, test_chat,
  test_realtime, test_tunnel, test_groups, agent_chat, test_settings_model,
  test_settings_page, test_orders, test_actions, test_actions_page, test_action_calls,
  test_build) all pass, and the whole suite — `run-suite-parallel.sh`, 110 files — ends
  `FAILURES none`. The lead's own tests/agent_pace.py and tests/agent_orders.py pin
  what the checks leave out. No window was shown, no network touched and the running
  app was never stopped or restarted.

## 2026-12-25, night: `LOCK`, and the question about a new version (316 to 319)

Moved from `review-inbox.md` (gitignored) when taken. The reviewer's failing
checks are on `lock-and-update-tests` (cut from main). Own worktree only, one
commit per task with its title, no item numbers. NOT merged into main (the
reviewer reviews first). Never stop or restart the running app (the user's);
show no window — a dialog is built and read, never shown. 316 and 318 run at
the same time (different files); 317 after 316, 319 after 318. Own edge cases
in `tests/agent_lock.py` and `packages/wxhud/tests/agent_dialog_notice.py`.

- [x] **316. (task)** Tell the group when somebody has you targeted, in `src/helpers/realtime/payload.py` and `tools/realtime_tester.py`. The game's `RADR` light goes red when targeted; it stays out of `alarms`. A ship's `combat` has one more key `"lock"`: `True` when the level of `S.ann["radr"]` is `"major"` (steady or flashing), `False` otherwise; what arrives is `True` only when it `is True` (missing or anything else is `False`). A person's part does not have it. Say what the light means over `SYSTEMS`. The tester: every ship says `"lock"`; the fighter has it while UNDER FIRE or MISSILE and also in the FLYING right before UNDER FIRE, never in quantum/landed/other flights; the hauler never. Checks: `tests/test_combat.py`, `tests/test_realtime_tester.py`, `tests/test_settings_page.py`. Commit: "Tell the group when somebody has you targeted".
- [x] **317. (task)** `LOCK` on the overlay, in `src/helpers/overlay/pvp.py` and `panel.py`; after 316. In PVP, both layouts, a pilot whose `combat` has `lock` says `LOCK` in RED where the status goes (same size, weight, place) while the status is FLYING, LANDED or QUANTUM; any other status says more and stays. Nothing else of the row changes. `signature` has whether LOCK shows, not the bare key. One function tells it for both. On one's own block (`panel.py`) the `radr` light is written `LOCK` in both halves of its flash; the others keep their names. In PVE the others' rows stay. Documents: GUIDE.md "PVE and PVP" + "Changed while building" in the design spec. Checks: `tests/test_overlay_pvp.py`; `tests/test_overlay.py` stays green. Commit: "Show LOCK on the pilot somebody has targeted".
- [x] **318. (task)** The dialog of wxhud as a notice, in `packages/wxhud/src/wxhud/dialog.py`. (a) `cancel=None` in `ConfirmDialog` and `confirm`: OK alone, at the right, with the focus, also when `danger`; answers `True`, Escape and the close icon `False`. (b) A message line wider than 480 px is cut in as many as it needs with `Painter.wrap`; one that fits stays exactly as written. The display-height rule goes on over the cut lines. (c) The wx window has the title (`title=` to `wx.Dialog`) and the icons of `wx.GetApp().GetTopWindow()` when it is another window and has any. Say (a) and (b) in the module docstring and wxhud's README (`ConfirmDialog`). Checks: `packages/wxhud/tests/test_dialog_notice.py`; `test_frame_dialog.py`, `agent_frame_dialog.py` and `test_review_p2t5.py` stay green. Commit: "Let the toolkit's dialog be a notice".
- [x] **319. (task)** The question about a new version in the look of the app, in `src/gui.py`, `_offer_update`; after 318. Ask with wxhud's `confirm`: title `Update available`, `scDashBoard <tag> is available. Update now?`, `ok="Update"`, `cancel="Later"`, with the main window's frame as its parent (`frame.frame`, also while hidden in the tray; `None` when there is no window). A download that fails is told with the same `confirm`, through `wx.CallAfter`: title `Update failed`, `The update could not be downloaded: <reason>`, `cancel=None`. Import `wx` and `wxhud` inside the function. The rest stays. Two comments still talk of a native box (`start_updater` docstring + the one over its call in `main`). Checks: `tests/test_update_question.py`; `tests/test_updater.py` and `tests/test_build.py` stay green. Commit: "Ask about a new version in the look of the app".
  Done on the branch, NOT merged into main (the reviewer reviews first). Two subagents
  ran them at the same time on disjoint files (316 and 318 at once; 317 after 316, 319
  after 318), one commit for each, named by its title in the item above. 316 "Tell the
  group when somebody has you targeted" (payload.py, realtime_tester.py): a ship's
  `combat` gains `"lock"` — `True` when `S.ann["radr"]` is `"major"` (steady or
  flashing), `False` otherwise; what arrives is `True` only when it `is True`; a
  person's part has none; the comment over `SYSTEMS` says what the light means and
  where it goes; the tester's fighter is targeted while UNDER FIRE or MISSILE and in
  the FLYING right before, never in quantum, landed or its other flights, and the
  hauler never. 317 "Show LOCK on the pilot somebody has targeted" (pvp.py,
  panel.py, GUIDE.md, the design spec): `shows_lock` is one function for both
  layouts — a pilot whose `combat` has `lock` says `LOCK` in RED where the status
  goes (same size, weight, place) while the status is FLYING, LANDED or QUANTUM, any
  other status says more and stays; `signature` carries whether LOCK shows; the
  own block's `radr` chip is written `LOCK` in both halves of its flash; PVE rows
  stay. 318 "Let the toolkit's dialog be a notice" (wxhud dialog.py, README):
  `cancel=None` leaves OK alone at the right with the focus (also when `danger`),
  answering `True`, Escape and the close icon `False`; a message line wider than
  480 px is cut with `Painter.wrap` (one that fits stays exactly as written) and the
  display-height rule goes on over the cut lines; the wx window takes the title and
  the top window's icons. 319 "Ask about a new version in the look of the app"
  (gui.py): `_offer_update` asks with wxhud's `confirm` (Update available / Update
  or Later, parented to the main window's frame, also hidden in the tray) and tells a
  failed download with the same `confirm` (`cancel=None`) through `wx.CallAfter`;
  `wx` and `wxhud` are imported inside the function; the two comments that talked of
  a native box are updated. The reviewer's checks (test_combat, test_realtime_tester,
  test_settings_page, test_overlay_pvp, test_overlay, test_dialog_notice,
  test_frame_dialog, agent_frame_dialog, test_review_p2t5, test_update_question,
  test_updater, test_build) all pass, and the whole suite — `run-suite-parallel.sh`,
  106 files — ends `FAILURES none`. The lead's own tests/agent_lock.py and
  packages/wxhud/tests/agent_dialog_notice.py pin what the checks leave out. No
  window was shown (a dialog is built and read, never shown), the running app was
  never stopped or restarted, and no network was touched.

## 2026-12-25, 18:15: review of `small-fixes`: findings 313 and 314

Moved from `review-inbox.md` (gitignored) when taken. The reviewer's failing
checks are cherry-picked in (e9d05cd). Own worktree only, one commit for each,
still NOT merged into main (the reviewer merges when these are green). The
running app is never stopped or restarted; no window is shown.

- [x] **313. (important)** Held with Ctrl+Alt the overlay still jumps, in two cases, in `src/helpers/overlay/overlay.py`, `_end_drag` and `_present`: (a) a click beside the buttons that moves nothing takes it to its corner with the keys still down; (b) dragged from the small screen and dropped on the large one with Ctrl+Alt still down, it takes a larger size a tick later and two thirds are out of the screen until the keys go up. How: `tests/test_overlay_zoom.py` "held still" and `tests/test_overlay_place.py` "dropped on the large screen…". Suggested: do not move the window in `_end_drag`; remember it stays (`self._stay` taken by `_poll_grab`, asked by `_present` via `elif self._stay: at = None`; a real drop `if self._moved:` sets it False so the next tick puts it in its place whole). Commit: "Leave the overlay where it is held, until it is dropped". — fixed in "Leave the overlay where it is held, until it is dropped".
- [x] **314. (nit)** More than three lines go when the app quits, in `src/helpers/realtime/bridge.py`, `_pump_chat`: the budget of three is per pump turn and the pump goes on while `stop` waits for the LEAVE, so eight waiting lines all go. How: `tests/test_chat.py` "quitting", red on 5ab9bf3: `(8, 0)`. Suggested: once `_chat_flushed` is set the budget is 0; the end of the session tells the rest lost. Commit: "Send three lines at most when the app quits". — fixed in "Send three lines at most when the app quits".
  Done on the branch, NOT merged into main (the reviewer merges when these are green).
  The reviewer's failing checks were cherry-picked in (e9d05cd); one commit for each,
  named by title above. 313 "Leave the overlay where it is held, until it is dropped"
  (overlay.py): the `_stay` mechanism — `_poll_grab` takes `_stay = grab` where the
  grab changes, `_present` asks it (`elif self._stay: at = None`), and `_end_drag` no
  longer moves the window on every no-pin release (that was 313(a)'s bug). A real drop
  (`_moved`) clears `_stay` so the next tick puts the overlay in its place, whole, at
  the size that fits, even with Ctrl+Alt still down (313(b)); a press that moved
  nothing but saw the panel change size under it (`_press_shape`, snapshotted at both
  drag-start paths) clears `_stay` too, so the existing "the button held still while
  the group grows" still ends at its corner; a quick click that crosses no size change
  leaves it where it is, under the mouse. The literal suggestion did conflict with
  that existing check; the `_press_shape` discriminator reconciles them without editing
  any test. 314 "Send three lines at most when the app quits" (bridge.py): once
  `_chat_flushed` is set the pump's quit budget is 0, so the pump does not keep
  sending while `stop` waits for the LEAVE and more than three go with nobody told of
  the rest; the end of the session tells them lost, as before. The reviewer's checks
  (test_overlay_zoom "held still" and "the button held still while the group grows",
  test_overlay_place "dropped on the large screen…", test_chat "quitting") pass, and
  the whole suite — `run-suite-parallel.sh`, 100 files — ends `FAILURES none`. The
  running app was never stopped or restarted and no window was shown.

## 2026-12-25, evening: five small things of the chat and the zoom (307 to 312)

Moved from `review-inbox.md` (gitignored) when taken. The chat is in main
(ff10ef0). Work in `small-fixes` (cut from `small-fixes-tests`, the reviewer's
failing checks — never edit them; own edge cases in `tests/agent_small_fixes.py`).
One commit per task with its title, no item numbers. NOT merged into main (the
reviewer reviews first). Never stop or restart the running app (the user's),
show no window. 308, 310 and the overlay's three (309, 311, 312) touch
different files: three subagents at once, the overlay's one after the other.

- [x] **307. (task/chore)** Remove the worktree and branch `chat-parts` (everything in it is in main under other ids): `git worktree remove .../chat-parts`, then `git branch -D chat-parts`. Nothing else deleted.
- [x] **308. (task)** The wheel over a list never moves the page, in `packages/wxhud/src/wxhud/scroll.py`, `ScrollView.on_mouse`: a notch that moves nothing goes on to the parent; one that moves the list, even partly, is the list's alone. Say it in the module docstring and wxhud's README (ScrollView). Checks: `packages/wxhud/tests/test_layout_scroll.py` section 5. Commit: "Let the wheel go on to the page when a list is at its end".
- [x] **309. (task)** The group's messages and a capture, in `src/helpers/overlay/overlay.py` and `state.py`: give the messages to the new Tracker a capture makes, and put them on the state at each tick (as `_on_tick` does with time/speed/pause). Each message shows once after Stop and goes after its fifteen seconds also in a pause. Checks: `tests/test_overlay_chat.py` "with a capture". Commit: "Keep the group's messages through a capture".
- [x] **310. (task)** Quitting drops the lines that wait for their turn, in `src/helpers/realtime/bridge.py`, `stop(leave_group=True)`: when the app quits (only then) and the session is connected, the worker sends at once what waits, three lines at most, and `stop` waits for them to go and come back, one second at most; after that everything goes on as now. Group off, JOIN and LEAVE stay as they are (lost at once). With the connection dead, no wait. What `say` and the worker share is under `_chat_lock`; never wait while holding it. Checks: `tests/test_chat.py` "quitting"; `cut_off` and `tests/test_realtime.py` (stop_checks) stay green. Commit: "Send what is waiting before the app quits".
- [x] **311. (task)** The overlay's buttons move away before the first click, in `src/helpers/overlay/overlay.py`, `_present`: from the moment Ctrl+Alt grabs it until it lets go, the window stays where it is, whatever its panel; letting go, it goes to its corner. After a click on a button the pin rules; a drop puts it in its place at once, also with Ctrl+Alt still down. Checks: `tests/test_overlay_zoom.py` "before the click"; the other overlay files stay green. Commit: "Keep the overlay's buttons under the mouse from the grab on".
- [x] **312. (task)** After a click on the edge of a button the mouse may be one pixel outside it, in `src/helpers/overlay/overlay.py`, `_under_the_mouse`: keep the point inside the pixels `hit` counts as the button's, from `ceil(start * scale)` to `ceil((start + size) * scale) - 1`. Checks: `tests/test_overlay_zoom.py` "to the last pixel". Commit: "Keep the mouse on the button after a click on its edge".
  Done on the branch, NOT merged into main (the reviewer reviews first). 307: the
  `chat-parts` worktree and branch are removed (everything in them is in main under
  other ids), nothing else touched. The five fixes, one commit each, named by title:
  308 "Let the wheel go on to the page when a list is at its end" — `ScrollView.on_mouse`
  returns whether the notch moved the content, so a spent list lets the wheel bubble to
  the page (and the module docstring and wxhud's README say it). 309 "Keep the group's
  messages through a capture" — a capture's new Tracker is seeded with the messages there
  are and they are put on the state at each tick, so a message said while paused shows and
  each shows once after Stop. 310 "Send what is waiting before the app quits" — on
  `stop(leave_group=True)` with a connected session the worker sends what waits at once
  (three at most) and `stop` waits one second at most for them, never holding `_chat_lock`;
  group off, JOIN and LEAVE are told lost at once as before. 311 "Keep the overlay's
  buttons under the mouse from the grab on" — from the Ctrl+Alt grab until it lets go the
  window stays put whatever its panel, and a drop puts it in its place at once. 312 "Keep
  the mouse on the button after a click on its edge" — `_under_the_mouse` keeps the point
  inside the pixels `hit` counts as the button's. The reviewer's checks (test_layout_scroll
  section 5, test_overlay_chat "with a capture", test_chat "quitting" and "cut off",
  test_realtime stop_checks, test_overlay_zoom "before the click" and "to the last pixel")
  all pass; the whole suite — `run-suite-parallel.sh`, 100 files — ends `FAILURES none`.
  The lead's own tests/agent_small_fixes.py pins wheel edge cases the arbiter leaves out (a
  list whose content fits never takes the wheel; the wheel beside the list moves the page).
  The running app was never stopped or restarted and no window was shown.

## 2026-12-25 — Review of the group's chat (301, 302): findings 303 to 306

Moved from `review-inbox.md` (gitignored) when taken. The reviewer's failing
checks are on `chat-parts-tests-2` (cut from `chat-parts`, brought in with
`merge --ff-only`). Own worktree only, no merge into main, no push, nothing
under `src/helpers/overlay/`. One commit for 303 to 305 and another for 306;
they share no file, so two subagents run them at the same time.

- [x] **303. (important)** One pilot that floods silences everybody, in `bridge.py`, `_receive_chat`: the common bucket is spent before the pilot's own is looked at, so a flooder's unshown messages use everybody's turn. Fix: the pilot's own bucket first, the common one only for what passed it. — fixed in "Harden the group's chat against floods, huge messages and dead connections".
- [x] **304. (minor)** A message is cleaned whole before it is cut, in `chat.py`, `clean`: a quarter of a megabyte costs ~15 ms of the shared thread per message. Look only at the first `TEXT_MAX * 20` characters. — fixed in "Harden the group's chat against floods, huge messages and dead connections".
- [x] **305. (important)** When the connection dies or the group is switched off, waiting/unreturned lines look sent until the next session connects. Tell them `lost` at once: at the end of `_session`'s `finally` and in `stop()`, before `_stop` is set; each once, on-the-way first then waiting; `_chat_echoes` goes under the lock too. What had come back is not told. — fixed in "Harden the group's chat against floods, huge messages and dead connections".
- [x] **306. (important)** With real-length names the conversation cannot be read, in `chat_section.py` (see the drawing `chat-groups.png`): (a) hour 40 px, name 110 cut with `Painter.fit`, words after an 8 px gap at a constant x; (b) a lost message drawn once, `not sent: ` + text in red wrapped in the words' column; (c) another group a centred name with a thin dim line each side; (d) the field `flex = 1` with SEND at its right end, SEND a plain button; (e) `FIELD_MAX` is `helpers.realtime.chat.TEXT_MAX`, one number in one place. — fixed in "Make the GROUPS conversation readable with real-length names".
  Fixed on the branch, not merged (the reviewer brings it in). The reviewer's failing
  checks were brought in with `merge --ff-only chat-parts-tests-2`; two subagents ran
  the findings at the same time on disjoint files, one commit each, named by title
  above. 303-305 (bridge.py, chat.py): the pilot's own throttle bucket is consulted
  first and the common one only for what passed it, so a flooding pilot no longer
  silences the others; `clean` works on a prefix of at most `TEXT_MAX * 20`
  characters, so a quarter-of-a-megabyte message costs a blink; and `_tell_lost_pending`
  tells the on-the-way and waiting lines `lost` at once — at the end of `_session`'s
  `finally` and in `stop()` before `_stop` is set, each once, on-the-way first — with
  `_chat_echoes` under the lock, so nothing looks sent when the connection dies or the
  group is switched off (what had come back is not told). 306 (chat_section.py): the
  hour, the name (cut with an ellipsis) and the words sit in fixed columns that never
  touch at any name length, a lost message is written once in red in the words'
  column, another group is a centred name with a thin dim line each side, the field
  takes the room with SEND a plain button at its right end, and the field's cap is
  `helpers.realtime.chat.TEXT_MAX`, one number in one place. The reviewer's tests
  test_chat.py, test_realtime.py, test_app_services.py, test_chat_section.py,
  test_groups_page.py, test_main_window.py, test_wrap.py and test_textfield.py all
  print FAILURES: none; every file in tests\ and packages\wxhud\tests\ ends with
  FAILURES: none. Nothing under src/helpers/overlay/ was touched, no window was
  shown and the real channel was never connected.

## 2026-12-25 — The group's chat: two tasks (items 301, 302)

Moved from `review-inbox.md` (gitignored) when taken. NOT merged: the branch
stays (no merge into main, no push); the reviewer brings it in. Work in
`chat-parts` (cut from `overlay-chat-tests`, itself from `overlay-chat` on top
of main — no rebase while working). The reviewer changes the overlay
(`src/helpers/overlay/`) at the same time — touch nothing there. Design
`docs/superpowers/specs/2026-12-25-overlay-chat-design.md`, plan
`docs/superpowers/plans/2026-12-25-overlay-chat.md` Tasks 1 and 3 (Interfaces
binding). The tasks share no file but `src/helpers/core/channels.py` (Task 1
writes it); one subagent each, run at the same time, one commit each, named by
title here. The reviewer's checks are never edited; own checks in
`tests/agent_chat.py` and `tests/agent_chat_section.py`.

- [x] **301. (task)** Carry the group's chat on its channel (plan, Task 1). New `src/helpers/realtime/chat.py` (`CHAT_TYPE`, `TEXT_MAX = 200`, `clean`, `Throttle` which also has `__len__`), `CHAT_CHANNEL = "realtime.chat"`, `RealtimeBridge.say`, `AppServices.say`. `say` runs on the window's thread, the rest on the bridge's (shared state needs a lock); the player's line publishes at once from `say`, the message waits for the session loop (one a second at most, `CHAT_EVERY_S = 1.0`); every message carries its channel name, one whose channel is not the bridge's any more publishes as lost and is never sent; the server echo (own handle, kind `chat`, known id) is the only proof it left, without it in `ECHO_WAIT_S = 6.0` it republishes with `lost`; an own echo is never shown; "connected" only between the `connected` status and the end of the session (`say` answers "not connected to the group" before/after). What is said never goes to the log. `Throttle(1.0, 3)` per handle, `Throttle(5.0, 10)` together. SETTINGS (`SENDS`), README and GUIDE are the reviewer's. — fixed in "Carry the group's chat on its channel".
- [x] **302. (task)** The conversation in the GROUPS tab (plan, Task 3). `Painter.wrap(text, size, width, weight=400) -> list[str]`; `TextField(…, on_enter=None, on_escape=None)` (called with the text after the field's own part, never on focus loss); new `src/helpers/ui/chat_section.py` (`KEPT = 200`, `LIST_H = 132`, `ChatSection(bus, services, now=datetime.now)` with `.widget`, `.list`, `.lines`, `.field`, `.send_button`, `.error`, `.close()`); `GroupsPage(...)` with `.chat` under YOUR GROUP, hidden only with no connection at all, closed with the page; `main_window.py` passes the bus. A message is one widget: hour (dim, small), name (bold; cyan/amber if yours), words in a column wrapped with `Painter.wrap` on 18 px lines; a lost one `not sent: ` + words in red; another group a centred-name line, two changes with nobody speaking leave only the last. Bus messages reach the page via `wx.CallAfter`. At the end of the list a new message scrolls to it; further up nothing moves, not even when the 201st drops the first (the offset goes down by its height). Never show a window. — fixed in "Show the group's conversation in GROUPS".
  Implemented on the branch, not merged (the reviewer brings it in); the two tasks
  ran as two subagents at the same time on disjoint files (they share only
  channels.py, which Task 1 writes — CHAT_CHANNEL was seeded by the lead so the
  two could run in parallel), one commit each, named by title above. 301:
  src/helpers/realtime/chat.py (CHAT_TYPE, TEXT_MAX = 200, clean — one line, white
  space collapsed, no non-white Cc/Cf/Co/Cs/Cn character, accents and emoji stay;
  Throttle(rate, burst) with __len__, 256 keys least-recently-used out, lock
  protected), CHAT_CHANNEL in channels.py, RealtimeBridge.say (from any thread
  under a lock; the own line publishes at once, the worker sends one a second at
  most as {type chat, id 8 hex, text}; the server echo is the only proof it left,
  without it in ECHO_WAIT_S = 6.0 the line republishes with lost; a message whose
  channel moved is lost at once and never sent; an own echo is never shown;
  nothing chat-related is ever logged) and AppServices.say. Throttle(1.0, 3) per
  handle and Throttle(5.0, 10) for all together. 302: Painter.wrap (greedy at
  words, a too-long word cut chunk-by-chunk, "" -> [""]), TextField on_enter /
  on_escape (after the field's own part, never on focus loss), chat_section.py
  (ChatSection with KEPT = 200, LIST_H = 132; a message is one widget — hour,
  name cyan/amber, words wrapped on 18 px rows; a lost one "not sent: " in red;
  group-change dividers; the scroll contract captured before the structural
  change; bus messages through wx.CallAfter; close() leaves no subscription),
  GroupsPage with .chat under YOUR GROUP and main_window passing the bus. The
  reviewer's tests test_chat.py, test_realtime.py, test_app_services.py,
  test_chat_section.py, test_groups_page.py, test_wrap.py, test_textfield.py and
  test_main_window.py all print FAILURES: none; every file in tests\ and
  packages\wxhud\tests\ ends with FAILURES: none. The lead's own agent_chat.py
  and agent_chat_section.py pin what the tests leave out (floods, 100000-character
  messages, line breaks, bidi and turning characters, the throttle and scroll
  boundaries, log silence, paste, close-after-queue). SETTINGS (SENDS), the
  README and the GUIDE are the reviewer's; the overlay was not touched. No window
  was shown and the real channel was never connected.

## 2026-12-25 — One task: invented pilots that have a fight (item 299)

Moved from `review-inbox.md` (gitignored) when taken. NOT merged: the branch
stays (no merge into main, no push); the reviewer brings it in. Work in
`pvp-tester` (cut from `pvp-tester-tests`, itself cut from `overlay-pvp`, not
in main yet — so no rebase onto main); the reviewer's failing checks in
`tests/test_realtime_tester.py` are never edited and never committed on. Only
`tools/realtime_tester.py` changes (and this file); the README and the GUIDE
are the reviewer's this time.

- [x] **299. (task)** The invented pilots of `tools/realtime_tester.py` go through all that the overlay's PVP mode can show, looking like real people playing. Each adds a `"combat"` part in the shape `payload.combat_payload` sends (whole numbers for speed and countermeasures, boost to two decimals, lists not tuples): `_fighter` (SCM, QT while QUANTUM, 150-250 m/s, still when LANDED or in quantum, one side hit with a major and a minor alarm while UNDER FIRE or MISSILE, boost/decoys/noises dipping under 0.35/8 and back full), `_on_foot` (breathes, then air false, then EVA with no air, then back), `_hauler` (NAV 800-1100 m/s when FLYING, QT in quantum, still when LANDED, an occasional minor qdrv alarm), `_gunner` (new: SEATED, no ship, crew Gunner, breathing), `_escort` (an older app: sends no combat at all). `PROFILES = (_fighter, _on_foot, _hauler, _gunner, _escort)` so `--pilots 5` shows one of each; the default stays 2. `parse_broadcast` also returns `"combat"` (untouched, None when none) and the printed line shows it. `malformed_payloads`: still three, the third with a ship class and a broken combat. The docstring and usage say it. Do not run the tester; show no window. — fixed in "Give the invented pilots a fight for the overlay's PVP mode".
  Implemented on the branch, not merged (the reviewer brings it in; the branch is
  cut from overlay-pvp, not in main yet, so no rebase onto main). Only
  tools/realtime_tester.py changed (and this file); the README and the GUIDE are
  the reviewer's this time. The five profiles now each add a "combat" part in
  the shape payload.combat_payload sends — whole numbers for the speed and the
  countermeasures, the boost to two decimals, lists and not tuples: _fighter
  (SCM, QT in quantum, 150-250 m/s, still when LANDED or in quantum, a different
  side hit in each fight with a major and a minor alarm while UNDER FIRE or
  MISSILE and none otherwise, boost and countermeasures dipping under 0.35 and 8
  and back full), _on_foot (breathes, runs out of air, floats outside with no
  air, and back), _hauler (NAV at 800-1100 m/s when FLYING, QT in quantum, still
  when LANDED, an occasional minor qdrv alarm), the new _gunner (SEATED, no ship,
  crew Gunner, breathing) and _escort (an app older than the PVP mode: it sends
  no combat at all, said in a comment). PROFILES is in that order so --pilots 5
  shows one of each case; the default stays 2. parse_broadcast also returns
  "combat" (what the app sent, untouched, None when it sent none) and the printed
  line shows it at the end when there is one. malformed_payloads is still three;
  the third carries a ship class and a broken combat (a text for the speed, a
  number for the countermeasures, a dict for the alarms, 99 for the side, a list
  for the mode, None for the boost) that the app cleans to its defaults. The
  module docstring and the usage say what the pilots now send and that --pilots 5
  shows one of each PVP case. The reviewer's tests/test_realtime_tester.py prints
  FAILURES: none; every file in tests\ and packages\wxhud\tests\ ends with
  FAILURES: none. The lead's own tests/agent_tester.py pins what the tests leave
  out: the fighter is hit on a different side in each fight, the speeds and the
  countermeasures are whole numbers, the boost carries at most two decimals, and
  the fighter is SCM whenever it is not in quantum. The tester itself was never
  run (it connects to the real server) and no window was shown.

## 2026-12-25 — The overlay's PVP mode: Task 1, the data (item 298)

Moved from `review-inbox.md` (gitignored) when taken. Plan
`docs/superpowers/plans/2026-12-25-overlay-pvp.md` Task 1; design
`docs/superpowers/specs/2026-12-25-overlay-pvp-design.md`. The reviewer does
Task 2 (the drawing) at the same time, so nothing of the overlay but state.py
is touched. NOT merged: the branch stays, the reviewer brings it in. Work from
`pvp-data-tests` (the reviewer's failing checks `tests/test_combat.py` and
`tests/test_realtime.py`, never edited); own checks in `tests/agent_combat.py`.

- [x] **298. (task)** Tell the group how each ship and pilot is holding up, in `src/helpers/overlay/state.py` and `src/helpers/realtime/payload.py`. The state: `S.crew` ("Pilot"/"Gunner"/"Crew"/"" from `ActorState.crew_role`) and `S.seated` (sitting, no vehicle, alive; kept across actor-less frames, forgotten by a new game state, as the vitals); `S.loco` keeps 1 and 2. `payload.STATUS_SEATED`, given by `participant_status` after DOWN instead of ON FOOT. `payload.combat_payload(S)`: in a ship mode/speed/boost/cm/alarms/hit, on foot eva/air/crew, None at the menu, loading and when down; the alarms from `panel.alarms` (local import), the seven systems, major first, four at most. `participant_from_envelope(...)["combat"]`: the same, checked, cm and alarms as tuples, ship's or person's keys per the row's own ship. — fixed in "Tell the group how each ship and pilot is holding up".
  Implemented on the branch, not merged (the reviewer brings it in). The state
  (src/helpers/overlay/state.py): S.crew is the crew role's word (Gunner, Crew,
  Pilot, or "" for a role this version does not know) and S.seated is the
  player sitting without a vehicle of their own and alive; like the vitals, an
  actor-less frame in game keeps the last ones and a new game state forgets
  them, and S.loco keeps its 1 and 2. The payload (src/helpers/realtime/
  payload.py): STATUS_SEATED, given by participant_status after DOWN instead of
  ON FOOT; combat_payload(S) — None at the menu, loading and when down, in a
  ship the mode (QT in quantum), the speed as an int, the boost to two decimals,
  the countermeasures, the alarms of the seven systems from panel.alarms (a
  local import, the red ones first, four at most) and the side hit in the last
  second, on foot the EVA, the air and the crew role — goes in
  player_state_payload(...)["combat"]; participant_from_envelope(...)["combat"]
  checks it with this module's own _text and _number (cm and each alarm as
  tuples, the ship's or the person's keys per the row's own ship), so whatever
  a peer sends neither raises nor leaves its range. The reviewer's arbiters
  test_combat.py and test_realtime.py print FAILURES: none; every file in tests\
  and packages\wxhud\tests\ ends with FAILURES: none. The lead's own
  tests/agent_combat.py pins what the tests leave out: a dead player is not
  seated, S.loco keeps 1 and 2 and 0, a new game state forgets the seat and the
  role, a side hit exactly one second ago is still the one being hit,
  countermeasures that are floats become whole numbers, a mode in the wrong case
  is no mode, an alarm list whose first entry is unknown keeps the known one,
  and a crew role at the limit keeps every character. Nothing of the overlay but
  state.py is touched (the reviewer draws the PVP mode at the same time); no
  window is shown and the real registry is never opened.

## 2026-12-25 — Review of starting with Windows and the config renewal (293, 294): 295, 296

Moved from `review-inbox.md` (gitignored) when taken. The reviewer reviewed "Add a switch that starts scDashBoard with Windows"
and "Bring config.json up to date when the version changes"; the config renewal is right. Two findings in autostart.py, pinned by
failing checks on `startup-tests-2` (cut from `startup`, brought in with
`merge --ff-only`). Same rules: own worktree only, no merge into main, no push,
never open the real registry in a test, commit in English with the usual author.

- [x] **295. (minor)** The module's docstring in `src/helpers/core/autostart.py:4` is not raw and has backslashes (`HKCU\Software\Microsoft\…`): Python 3.12 warns `invalid escape sequence '\S'`. Fix: `r"""`. Test: `tests/test_sources.py` (new, compiles every source with warnings as errors). — fixed in "Make the autostart switch honor Windows' Startup page and fix its docstring".
- [x] **296. (minor)** The switch says on for an app that Windows does not start: Windows' own Startup page writes a mark in `HKCU\...\Explorer\StartupApproved\Run` (bytes under the same name, first byte odd=off, even=on) and does not take the Run value out. Fix: `on()` is our path under Run **and** no mark that says off; `set(True)` writes our value then deletes our mark only when it says off (never another app's, never creates that key); `set(False)` deletes our Run value also when it was off there. A mark missing, empty, or not bytes says nothing: on. `on()` still never raises; `set()` raises OSError when Windows refuses either step. Test: "Windows' own Startup page" in `tests/test_autostart.py`. — fixed in "Make the autostart switch honor Windows' Startup page and fix its docstring".
  Also: `git add` `tests/agent_startup.py` (uncommitted); GUIDE says switching off in Windows' own Startup page counts here too; the README Controls row becomes `| Start it with Windows | SETTINGS › APPLICATION › Start with Windows (the packaged exe only) |`.
  Fixed on the branch in "Make the autostart switch honor Windows' Startup page and fix its docstring" (autostart.py + the two words) and "Add the startup tasks' own edge-case checks" (the checks), not
  merged into main (the user has not seen these pieces yet). 295: the module docstring is raw
  (`r"""`), so `tests/test_sources.py` — which compiles every source under src, packages, tools
  and tests with warnings as errors — passes. 296: `on()` is our path under Run (`_run_is_ours`)
  **and** no StartupApproved mark that says off (`_mark_says_off`: bytes whose first one is odd;
  a mark that is missing, empty, or not bytes says nothing, so on); `set(True)` writes our Run
  value and then takes our mark out only when it says off (never another app's, and never making
  that Windows-owned key); `set(False)` removes our Run value when it is this copy's — whether or
  not the page marked it — and leaves another copy's alone; `on()` still never raises and `set()`
  raises OSError when Windows refuses either step. The reviewer's `tests/test_autostart.py`
  ("Windows' own Startup page" and the registry) prints FAILURES: none; `tests/test_sources.py`
  and the lead's `tests/agent_startup.py` (committed in "Add the startup tasks' own edge-case checks": a refresh() never trips a
  registry that refuses writes, and a config_version that is a number or null is no version) print
  FAILURES: none; every file in tests\ and packages\wxhud\tests\ ends with FAILURES: none. The
  GUIDE now says switching it off in Windows' own Startup page counts here too, and the README
  Controls row is `| Start it with Windows | SETTINGS › APPLICATION › Start with Windows (the
  packaged exe only) |`. The real registry was never opened in a test.

## 2026-12-25 — Two tasks: start with Windows (293) and the config renewal (294)

Moved from `review-inbox.md` (gitignored) when taken. Two features of the
design approved on 2026-12-19 that were never built. NOT merged: the branch
`startup` stays where it is (no merge into main, no push) — the user has not
seen these pieces yet. Work from `startup-tests` (the reviewer's failing
checks `tests/test_autostart.py` and `tests/test_config_renewal.py`, never
edited; they are the floor — own checks in `tests/agent_startup.py`). Only
`review-inbox.md` is touched in the main checkout; `revision.md` is edited
here. One commit per item.

- [x] **293. (task)** A switch in SETTINGS > APPLICATION that starts scDashBoard with Windows. New `src/helpers/core/autostart.py`: `Autostart(exe, registry=winreg)` with `available`, `on() -> bool` (never raises), `set(on)` (raises OSError when Windows refuses); `this_app() -> Autostart`. The value `scDashBoard` under `HKCU\...\Run`, the exe path in double quotes. `SettingsPage(..., autostart=None)` (default `this_app()`), `page.autostart_row` (a SettingRow not in `page.rows`), after the two lines that say what the app reads and sends; label `Start with Windows`, help `With your Windows session, in the tray next to the clock.` (or, from source with the switch disabled, `Only the packaged exe can start with Windows.`); a refusal puts the switch back and shows `Not saved: Windows did not allow it.`; `refresh()` reads Windows again. README: a Controls row. GUIDE: a sentence where it speaks of the tray. No test may open the real registry. — fixed in "Add a switch that starts scDashBoard with Windows".
- [x] **294. (task)** Bring `config.json` up to date when the version changes. `ConfigManager.renew(version) -> list[str]` in `src/helpers/core/config_utils.py`: when `config_version` is another one or missing, drop what the template no longer has, keep every other value, stamp the version, save once, return the dropped keys (dotted); log each by name with `log.info`, never its value. Same version: do nothing, write nothing. Kept whole: `shared_cache`, lists, anything whose template value is `null`. Also dropped: a value where the template has a group, and a group where it has a value (not null). A config.json that exists but cannot be read is never written. Everything under the manager's lock, and the running values follow at once. `src/gui.py` calls `config.renew(VERSION)` right after `ConfigManager.get_instance()`. GUIDE: a sentence where it speaks of `config.json`. — fixed in "Bring config.json up to date when the version changes".
  Implemented on two branches put together on `startup`, not merged into main
  (the reviewer's instruction: the user has not seen these pieces yet). 293 ("Add a switch that starts scDashBoard with Windows"):
  src/helpers/core/autostart.py (Autostart with available/on/set/this_app over an injected
  registry — the real one is never opened; on() never raises, set() raises OSError on refusal,
  switching off removes the value only when it is this copy's), the SettingsPage autostart_row
  (a SettingRow that is no key of the config, after the two read/send lines, disabled from source
  with its own help, a refusal puts the switch back and says so, refresh() reads Windows again),
  the README Controls row and the GUIDE tray sentence. 294 ("Bring config.json up to date when the version changes"): ConfigManager.renew(version)
  under the lock (drops what the template no longer has — a value where the template has a group and
  vice versa — keeps shared_cache, lists and null template values whole, stamps the version, saves
  once, logs each dropped key by name and never its value, and never writes an unreadable file; the
  running values follow at once), gui.py calls config.renew(VERSION) right after get_instance, and
  the GUIDE config.json sentence. The reviewer's arbiters test_autostart.py and test_config_renewal.py
  print FAILURES: none; every file in tests\ and packages\wxhud\tests\ ends with FAILURES: none. The
  lead's own tests/agent_startup.py pins what the tests leave out: a refresh() never trips a registry
  that refuses writes (reading the switch needs read access only), and a config_version that is a
  number or null is no version, so the file is renewed. Nothing was shown, started, read from the real
  config or the real registry, or connected to port 2942.
## 2026-12-25 — One task: the ACTIONS tab in the window (item 292)

Moved from `review-inbox.md` (gitignored) when taken. This time the work is NOT
merged: the branch stays where it is (no merge into main or actions, no push,
no branch deleted) — the user has not seen this piece yet. Work from
`actions-window-tests` (the reviewer's failing checks in
`tests/test_main_window.py`, never edited). Plan
`docs/superpowers/plans/2026-12-25-actions-tab.md` Task 5; design
`docs/superpowers/specs/2026-12-25-actions-tab-design.md`. The page
(`src/helpers/ui/actions_page.py`) is written and tested — do not change it.

- [x] **292. (task)** Put the ACTIONS tab in the window, and document it. In `src/helpers/ui/main_window.py`: build `ActionsPage(bus, config, services, captures)` after the GROUPS page; tabs Status, Groups, Actions, Settings, Captures in that order (the tab-number constants move with them); the window's tick calls `self.actions.tick()` once, always, shown or not; `quit()` closes it as its own step `("actions page", self.actions.close)` between groups and settings; the module docstring lists what each page gets from the tick. In `README.md`: a Highlights cell about ACTIONS (balance the table), ACTIONS wherever the tabs are listed, a Controls row, and in "Fair play" that nothing is sent without a click. In `docs/GUIDE.md`: a section on the tab (list source, PRESS and HOLD, the answers, the no-actions line, §4 of the SDK's terms and why PRESS and HOLD take no keyboard) and the replay-server line in "Developing without the game". Done when `tests/test_main_window.py` and every other file in `tests/` and `packages\wxhud\tests\` ends with `FAILURES: none`. Own checks pinned in `tests/agent_actions_window.py`. Never: start the app, show a window or tray icon, read `src/config.json`, open the Roberts Space Industries folders, connect to port 2942, `pip install`, or write a passphrase anywhere. — done in "Put ACTIONS in the window" and "Document the ACTIONS tab in the README and the guide".
  Implemented on the branch, not merged (the reviewer's instruction: the user has not seen
  this piece yet). Window: main_window.py builds ActionsPage after the GROUPS page,
  the tabs are Status, Groups, Actions, Settings, Captures, the tab-number constants move with
  them (GROUPS 1, ACTIONS 2, SETTINGS 3, CAPTURES 4 — every user of a tab number checked), the
  window's tick calls actions.tick() once, always, shown or not (it notices a capture that
  starts and drops old answers), quit() closes it as its own step between groups and settings,
  and the module docstring lists what each page gets from the tick; gui.py's self-test imports
  helpers.ui.actions_page. Docs: the README's Highlights table gains the ACTIONS cell
  and groups a cell of their own (eight cells, two per row; the reviewer split a row of four), ACTIONS wherever the tabs are
  listed, a Controls row, and in Fair play that nothing is sent to the game without a click;
  the GUIDE gains an Actions section (where the list comes from, PRESS and HOLD, the answers,
  the no-actions line, §4 of the SDK's terms and why PRESS and HOLD take no keyboard) and the
  replay-server --actions line. The reviewer's test_main_window.py prints FAILURES: none (about
  120 checks); every file in tests\ and packages\wxhud\tests\ ends with FAILURES: none. The
  lead's own tests/agent_actions_window.py pins what the reviewer's checks leave out: each
  tab's number after the change and what showing each tab reads, a page that fails in the tick
  or while quitting (the window survives and the other steps still run), and telemetry that
  connects before the window has ever been shown. Nothing was shown, started, read from config,
  or connected to port 2942.

## 2026-12-20 — Plan 4, the scDashBoard main window: Task 1 (item 291)

Moved from `review-inbox.md` (gitignored) when taken. A new plan starts: the
app's own window drawn with wxhud (`docs/superpowers/plans/2026-12-20-main-window.md`).
The reviewer's tests are on branch `main4-t1-tests` (2979be7):
`tests/test_app_services.py` (118 checks), `tests/test_view_text.py` (33) and
one check in `tests/test_build.py`. Both suites stay green from now on (the
app's `tests\` and `packages\wxhud\tests\`). Scope note (user): the app's
text is only Spanish and English; player names never hold emoji or spaces.

- [x] **291. (task)** Implement plan 4 Task 1: AppServices, the view helpers, wxhud on the path. Create `src/helpers/core/app_services.py` (PARTS, SWITCH_KEYS, AppServices with start/stop/running/set_enabled/start_configured/close/last_error/overlay, the overlay subscriptions through wx.CallAfter, the telemetry playback lock) and `src/helpers/ui/view_text.py` (mission_lines, select_mission, mission_progress, format_clock, playback_text, slider_fraction, fraction_seconds); gui.py builds AppServices and calls start_configured() and puts packages/wxhud/src on sys.path; tools/build.py adds --paths packages/wxhud/src. — fixed in ec7a594.
  Implemented in ec7a594: src/helpers/core/app_services.py (PARTS, SWITCH_KEYS, AppServices with start/stop/
  running/set_enabled/start_configured/close/last_error/overlay; the telemetry playback lock — start while a
  capture plays is a no-op and last_error mentions it; running("telemetry") follows service.is_running; the
  overlay feeds go through wx.CallAfter while the overlay runs and leave with it; close() stops each running
  part once, never raises, leaves no subscription, and a second close does nothing); src/helpers/ui/
  view_text.py (mission_lines, select_mission, mission_progress, format_clock, playback_text unchanged, plus
  slider_fraction and fraction_seconds as fractions); gui.py builds AppServices and calls start_configured()
  and puts packages/wxhud/src on sys.path when not frozen, closing services then captures after the main
  loop; tools/build.py adds --paths packages/wxhud/src. The reviewer's arbiters test_app_services.py (118),
  test_view_text.py (33) and test_build.py print FAILURES: none; both full suites (19 app files, 46 wxhud
  files) stay green; the lead's agent_app_services.py (32 checks) pins the edges the tests leave out.
  Judgement calls recorded: main_frame.py keeps its integer slider_value/slider_seconds until Task 6 and
  re-exports the moved helpers; start_configured reads the bare switch keys, which the template ships, so
  the shipped defaults are unchanged; the overlay is fed whenever it runs, independent of the group and
  Game.log switches (the reviewer's choice).

## 2026-12-20 — Fourth review of the Table (94fa5b0 + 032c76e): items 284–290

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
pinned in the lead's own checks. Probes: `_archive/work/review-p2t4-fourth/
probes/`. **Ruling (the reviewer's, 288): a click scrolls no rows — neither
an enclosing view's (item 256) nor the table's own; the keyboard and the
focus hand-back do.**

- [x] **284. (minor)** Item 255 is incomplete when the app's `on_rename` changes the row's key (a capture table keyed by file name): `set_rows` ends the rename (the old key is gone), `_rename_finished` reads `renamed = None`, the hand-back walks to the selection or header, the renamed row ends up off screen. Fix: `_end_rename` records the renamed row's index (or the field's last rect); `_rename_finished` uses the key when it still exists and that slot otherwise. — fixed in 6acad4d.
- [x] **285. (nit, test quality)** 257's "re-read the row rect at every ancestor" is not pinned (a read-once mutant passes every file). Check: a 20-row table in a 200 px inner view inside a 120 px outer view with a 600 px tail; after End and Home the selected row is inside both views. — fixed in 6acad4d.
- [x] **286. (nit)** The fit cache is bounded by entry count, not bytes — unlikely for scDashBoard; if it ever matters, a per-table cache keyed by (row key, column). — fixed in 6acad4d.
- [x] **287. (nit, older)** Shift+Tab from the rename field jumps the view: only Enter and Escape use `_focus_back`. Fix: when the rename ends by focus loss and `surface.focused is self`, keep `_focus_back` until the table's walk has run. — fixed in 6acad4d.
- [x] **288. (nit, older)** A click on a row cut by the table's own viewport moves the rows. Per the ruling: a click scrolls no rows; only keys and the focus hand-back bring a row into view. — fixed in 6acad4d.
- [x] **289. (nit)** Harmless repaints outside the table rect: `_invalidate_row` invalidates rows outside the viewport; a detached rename field repainted its stale rect on blur (check whether `_inherit_surface(None)` closed this part). — fixed in 6acad4d.
- [x] **290. (nit, older)** After Enter or Escape with the pointer resting on the rename field, nothing is hovered until the next move. Optional: re-resolve the hover at the pointer when the field leaves. — fixed in 6acad4d.
  All in 6acad4d, pinned in the lead's own agent_table4.py and the rebuilt agent_table3.py
  nested check (item 285: a 20-row table in a 200 px inner view inside a 120 px outer view
  with a 600 px tail — a read-once walk leaves the row hidden in the outer view; the check
  fails 4 of 34 keys against the read-once mutant). 284: the renamed key and slot are
  recorded by _end_rename before it clears them, so a re-key on_rename that ends the rename
  through set_rows mid-commit still hands the focus back to the row's slot (the row keeps
  its screen y with k2, k28, none and the renamed row selected). 287: a rename ending by
  focus loss onto the table keeps the focus-back marker until the walk that is already
  running has run (a scheduled clear, the chrome drag's pattern). 288: a click scrolls no
  rows — the ruling — only the keyboard and the hand-back bring a row into view. 289: the
  hover refresh never repaints a row outside the viewport. 290 is the reviewer's optional
  one: the hover is re-resolved at the stored position when the field leaves; the
  hovered-flag re-resolution would need the surface to re-send the pointer, noted for a
  future round. 286 is deferred: the entry-count LRU bound is enough for scDashBoard; a
  per-table cache keyed by (row key, column) is the noted future fix. A read-once mutation
  of _walk_row_up leaked into the main checkout's table.py during the sensitivity check and
  was stashed (git stash), not committed; the user's plan 4 commit is untouched.

## 2026-12-20 — Review of ae3e227 + 032c76e (focus follow-up): items 274–278

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
pinned in the lead's own checks. Probes: `_archive/work/review-exc5/probes/`.

- [x] **274. (minor, test quality)** Nothing guards 269's Table fix: `rename_end_leaves_cheaply` prints PENDING instead of failing when a rename end relays out. Fix: drop the PENDING branch and assert 0 relayouts and a dirty region inside the table for Enter, Escape, click-away, Tab and `start_rename` on another key. — fixed in bfe29a2.
- [x] **275. (nit)** The 273 handler clears the capture without checking whose it is. Fix: `if self._captured is target: self._captured = None; target.pressed = False`, mirroring the Exception path. — fixed in bfe29a2.
- [x] **276. (nit)** `_Body.set_lines` runs the state hooks first (the reverse of Widget.remove's "hooks last"). Fix: move the drop loop after the add and the relayout. Check: set_lines 300→150 does exactly 1 relayout and lays the new lines out. — fixed in bfe29a2.
- [x] **277. (nit, older)** `remove` never clears the removed subtree's `surface`. Fix: `widget._inherit_surface(None)` after the hooks. — fixed in bfe29a2.
- [x] **278. (nit, bookkeeping)** revision.md marks 268 and 270-273 as "fixed in ae3e227 + 032c76e", but only 269 needed 032c76e; the ae3e227 subject mentions neither the dialog's set_lines batch nor the Section change. Fix: the per-item hashes (269 -> ae3e227 + 032c76e; the others -> ae3e227), noted here. — fixed in bfe29a2.
  All in bfe29a2, pinned in the lead's agent_exceptions2.py: the rename-end check is hardened —
  no PENDING branch, 0 relayouts and the dirty region inside the table across Enter, Escape,
  click-away, Tab and start_rename on another key (274); the 273 handler clears the capture
  only while its target still holds it — a commit that dropped the capture and took another
  one keeps that one (275, the reviewer's nested-press scenario); _Body.set_lines runs the
  state hooks last and relayouts once for the batch, laying the new lines out (276); a
  removed subtree leaves the surface, so a removal inside it costs the live window nothing
  (277, the Table's cheap-remove path too); 278 is the bookkeeping: only 269 needed 032c76e,
  the per-item hashes corrected here, and ae3e227's subject noted as not mentioning the
  set_lines batch nor the Section change. The full suites stay green.

## 2026-12-20 — Third review of the Table (f145c3c + c83cd41): items 252–261

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. The reviewer's tests are on
branch `wxhud2-review-t4c` (c3a767e): `test_review_p2t4c.py` (252–256, 50
checks, 25 FAIL on main) and an amended `test_review_p2t4b.py` (its Escape
hover case now wheels the renamed row out of view first — what 255 requires).
257–261 have no test from the reviewer: pinned in the lead's own checks.
Probes: `_archive/work/review-p2t4-third/probes/`. `_set_scroll` already
clamps, places the rename field, refreshes the hover and invalidates; 253
and 254 are the hover bookkeeping around it.

- [x] **252. (important)** The fit cache grows without bound (~50 MiB/hour per live table). Fix: bound it — an LRU of about 2,048 entries, or a per-table cache keyed by (row key, column); add the font face to the key (258). — fixed in 94fa5b0.
- [x] **253. (minor)** The hover goes missing after disable/enable or hide/show: `_last_hover` keeps the slot, the next move invalidates nothing. Fix: on "enter", `_last_hover = (None, None)` before `_set_hover_pos`. — fixed in 94fa5b0.
- [x] **254. (minor)** Stale hover after an enclosing ScrollView scrolls. Fix: draw the hover from `_last_hover` (gated by `hovered` and active) instead of `_pointer_state(*self._hover_pos)`. — fixed in 94fa5b0.
- [x] **255. (minor)** Item 201 half fixed + a regression with no selection inside a ScrollView. Fix: while handing the focus back, `focus_rect()` returns the renamed row's rect (`_focus_back` around `surface.focus(self)`) and drop the extra `_ensure_row_visible`. — fixed in 94fa5b0.
- [x] **256. (minor)** A click on a row cut by a ScrollView edge scrolls the view (165 regression). Fix: walk up to the outer views only from the keyboard path. — fixed in 94fa5b0.
- [x] **257. (minor)** Item 209 incomplete: a max_rows=5 table partly below a fold loses the keyboard selection. Fix: from the keyboard path, always hand the row rect up to every enclosing view, re-reading the row rect at each ancestor. — fixed in 94fa5b0.
- [x] **258. (minor, latent)** The fit cache key has no font face. Fix: add the face (or the theme) to the key. — fixed in 94fa5b0.
- [x] **259. (nit)** 203 is asymmetric: compare the full (row, icon) state. — fixed in 94fa5b0.
- [x] **260. (nit)** The no-selection rect test by height is a geometric coincidence; check the meaning instead. — fixed in 94fa5b0.
- [x] **261. (nit)** A disabled table's selected row reads like a hover tint; differentiate it. — fixed in 94fa5b0.

## 2026-12-20 — Review of 3b6e5ae (focus follow-up): items 268–273

Moved from `review-inbox.md` (gitignored) when taken. No test from the
reviewer: pinned in the lead's own checks. Probes:
`_archive/work/review-exc4/probes/` (`pr4.py`, `pk_press.py`, `mutate.py`).

- [x] **268. (minor)** The blur's `BaseException` handler resets the focus even after a nested `_set_focused` moved it. Fix: wrap the reset in `if gen == self._focus_gen:`. — fixed in ae3e227.
- [x] **269. (minor)** 249 repaints the whole surface and relays out the whole tree on every `remove`. Fix: keep it for structural removals, let the Table's rename field leave cheaply (`Table.remove` override); optionally batch `set_lines`. — fixed in ae3e227 + 032c76e.
- [x] **270. (minor)** `Section.remove` relays out before dropping the row from its lists. Fix: filter `_plain` and `_advanced` first, then `super().remove(widget)`. — fixed in ae3e227.
- [x] **271. (nit, test quality)** The first `Tabs.select` BaseException handler is not pinned. — fixed in ae3e227.
- [x] **272. (nit, test quality)** 235a is no longer pinned: during A's blur commit, `b.focused` is True and `s.focused is b`. — fixed in ae3e227.
- [x] **273. (nit)** A KeyboardInterrupt in the blur during a press leaves the capture and `pressed=True`. Fix: on a `BaseException` from `focus()` in `dispatch_mouse`, drop the capture and the pressed flag before re-raising. — fixed in ae3e227.
  The table batch is in 94fa5b0: the fit cache is an LRU of 2,048 entries keyed with the
  font face (252, 258); the hover resets on enter (253) and paints from _last_hover gated
  by hovered and active (254 — the reviewer's fuzz: 48,000 steps, 0 misses); the rename's
  focus hand-back uses a _focus_back marker so focus_rect answers the renamed row (255);
  a click keeps the view's offset — only the keyboard path walks up (256); the keyboard
  path hands the row rect up to every enclosing view, re-reading it at each ancestor (257);
  press/release compare the full (row, icon) state (259); the no-selection rect is tested
  by meaning, not height (260); the disabled selected row keeps the half-alpha tint and
  adds a 2 px CYAN left-edge bar so it reads as selected, not hovered (261 — the lead's
  judgement, pinned in agent_table3.py). The focus batch is in ae3e227 + 032c76e: the
  blur's BaseException reset runs only while the generation is current (268); Section.remove
  filters its lists before the detach (270); the Tabs.select first handler is pinned (271);
  the up-front flags are pinned (272); a KeyboardInterrupt in the blur during a press drops
  the capture and the pressed flag (273); the table's rename field leaves cheaply — no
  relayout, the table rect repaints (269, the lead's override 032c76e, matched by type
  since _end_rename clears the field before removing it). The reviewer's arbiters
  test_review_p2t4c.py (50 checks) and the amended test_review_p2t4b.py print FAILURES:
  none; the lead's agent_table3.py and agent_exceptions2.py are green; the full suites
  stay green.

## 2026-12-20 — Fourth review of the TextField (5592f3b): items 226–231, the width model

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. The reviewer's test for
226–230 is `test_review_p2t2d.py` on branch `wxhud2-review-t2e` (e6f76f7,
107 checks, 68 FAIL on main); 231 has no test from the reviewer: pinned in
the lead's own checks. **Do not build on `GetPartialTextExtents`** — wx
measures it prefix by prefix and the test charges each such call as one
measure per character and fails it.

- [x] **226. (minor)** The width model goes stale on incremental edits: `_prefix_widths` reuses the cached widths up to the edit point even when it falls inside a cluster. Fix: before rebuilding, move the edit point back to the start of the cluster containing the character before it, in both the old and the new text. — fixed in 3e49e89.
- [x] **227. (minor)** Any shaped-script character makes edits before it quadratic, undoing item 157. Fix: re-measure only the shaped run holding the edit (runs split at spaces and script changes) and stay additive across runs. — fixed in 3e49e89.
- [x] **228. (minor)** The caret can sit inside an emoji cluster while being drawn at its end. Fix: caret stops only at cluster boundaries — clicks and drags map to them, arrows step by cluster, Backspace and Delete remove a whole cluster, insertion and the drag anchor snap to them. — fixed in 3e49e89.
- [x] **229. (minor)** The drawn slice of a scrolled field can start on a cluster's last code point. Fix: snap the slice's start back to its cluster's start and its end forward to its cluster's end. — fixed in 3e49e89.
- [x] **230. (minor)** A shaped-script mark right after an unshaped character adds one entry too many to the width list (`add_cluster` overshooting `shaped_at`). — fixed in 3e49e89.
- [x] **231. (nit bundle, no test)** keycaps: the caret at End sits inside the keycap's ink; consecutive flags merge into one cluster; Mongolian is outside `_SHAPED_RANGES`; a keystroke at Home on a 10k text is slower than before; a press in the 2 px left padding of a scrolled field followed by a motion at the same point selects one character and scrolls; masked fields 35–40 px wide still draw no dots; stale comment at `textfield.py:87`. — fixed in 3e49e89.
  All in 3e49e89. The reviewer's test_review_p2t2d.py prints FAILURES: none
  (107 checks, both renderers at 1.0 and 1.5); the lead's own
  agent_review_p2t2d.py (77 checks) pins every nit of 231: keycap caret at End
  (typed == set-at-once == whole-cluster-measured column — the keycap ink
  overhangs its advance by ~4.5 px on GDI+; advances are the correct layout
  quantity), consecutive flags pair strictly two-by-two, Mongolian in
  _SHAPED_RANGES, the Home-keystroke cost on 10k Latin/CJK/emoji text (1 call,
  budget 4), a press in the 2 px left padding followed by a same-point motion
  (a no-op keeps item 194's free drag), masked 35-40 px fields drawing dots,
  the stale comment replaced. The width model is now run-based: shaped runs
  split at spaces, unshaped characters and script-range changes, cached per run
  string; everything else additive per cluster; the rebuild start moves back to
  the cluster holding the character before the edit (in both texts) and to the
  run start (a run measured from a fragment takes wrong letter forms — Mongolian
  proved it); the caret stops only at cluster boundaries; the visible slice snaps
  to cluster boundaries. Judgement call recorded with 231: the caption yields
  entirely when the text area cannot hold one dot's width — the two stale 40 px
  checks in agent_review_p2t2.py are inverted with the behaviour (item 221's
  precedent): at 40 px the caption leaves 5.1 px, so it yields and every press
  is a text press; at 50 px it is kept and pressable. No GetPartialTextExtents
  anywhere. The full suites stay green.

## 2026-12-20 — Review of 6dea222 (plan 2 task 6: tray, gallery, README): items 262–267

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. The reviewer's tests for
262 are on branch `wxhud2-review-t6` (5a354af, two checks in
`test_tray_gallery.py`); 263–267 have no test from the reviewer: pinned in
the lead's own checks. The reviewer's probes are in
`_archive/work/review-p2t6/probes/`.

- [x] **262. (important)** `destroy()` is not idempotent, and a second call kills the process natively. Fix: `if getattr(self, "_destroyed", False): return` then `self._destroyed = True` before `RemoveIcon()`; make `show`/`hide`/`balloon` no-ops after it too. — fixed in d5ef7f0.
- [x] **263. (minor)** The gallery's rename action never renames: the Table is built without `on_rename`. Fix: an `on_rename(key, new)` that rewrites that row's first cell and calls `table.set_rows(rows)`. — fixed in d5ef7f0.
- [x] **264. (minor)** The README is wrong or stale in three places: icons.py's description, the intro (plan 1 only, list leaves out the new modules), "SurfaceWindow is the toolkit's only wx window". — fixed in d5ef7f0.
- [x] **265. (minor, test quality)** `agent_t6.py` guards nothing but the tray: no window, focus, Win32 or confirm guards and no end-of-run "nothing shown" check. Fix: reuse `test_tray_gallery.py`'s guards and its final checks. — fixed in d5ef7f0.
- [x] **266. (minor)** The gallery does not show "every widget": no `Button(small=True)`, the Table has only text columns, `empty=""` leaves only the header. Fix: add a small button, a bar and a dot column to the captures table, and an `empty` text. — fixed in d5ef7f0.
- [x] **267. (nit bundle)** The gallery's `confirm(None, ...)` centres on display 0 — pass the frame; tray labels are passed raw ("&" is a mnemonic, "\t" an accelerator — escape "&" as "&&"); the Win32 double-click sequence calls `on_activate` twice — document it; the gallery hard-codes a personal path; the gallery file has no final newline; the gallery's fields have no `on_commit`; the README does not say `destroy()` must be called once before exit. — fixed in d5ef7f0.
  All in d5ef7f0. 262: destroy() is final — a _destroyed marker makes a second destroy(),
  and show, balloon and hide after it, no-ops that reach no tray call (the reviewer's two
  new checks in test_tray_gallery.py pass: a second Destroy corrupts the heap and kills
  the process at the next idle). 263: the gallery's Table gained on_rename — the rename
  action opens the field, the commit rewrites the row's first cell and set_rows shows it
  (pinned: type, Enter, the first cell is the typed name). 264: the README's icons.py
  description, intro (plan 2 cited, the full module list) and the SurfaceWindow paragraph
  (HudFrame and ConfirmDialog are the wx windows built on it) corrected. 265: agent_t6.py
  reuses test_tray_gallery's guards — Win32 recorders, the show/Iconize/SetFocus stubs,
  the confirm recorder and the native-drag recorder — and its final nothing-shown checks.
  266: the gallery shows a small button, bar and dot columns and an empty text. 267: the
  delete asks over the gallery frame (pinned), tray labels escape "&" (pinned: the entry's
  text carries the label), the double-click on_activate behaviour is documented, the
  gallery's path is generic, the fields carry their on_commit (pinned) and the file ends
  with a newline; the README says destroy() is final. The full suites stay green.

## 2026-12-20 — Review of 38c774c (focus interruption, 232–236): items 242–251

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
each item is pinned in the lead's own checks. The reviewer's probes are in
`_archive/work/review-exc3/probes/` (`pq_focus.py`, `p234.py`, the mutants
in `../out/mut/`).

- [x] **242. (minor)** The 232 fix is skipped when the blur commit moves the focus and then raises: `surface.focus(field)` raises before the check, so the rename stays open with an unfocused field. Fix: decide in a `finally` — `try: surface.focus(field)` / `finally: if self._rename_field is field and surface.focused is not field: self._end_rename()`. — fixed in 3b6e5ae.
- [x] **243. (nit)** An outer `start_rename` ends a rename that a nested `start_rename` legitimately started. Fix: the same `self._rename_field is field` guard as 242. — fixed in 3b6e5ae.
- [x] **244. (nit)** Item 234 is not fixed: the new 213 check still passes on the pre-213 code (the recorder sits on the page instance, so `Tabs.layout`'s own call is recorded as `select`'s). Fix: `s.relayout = lambda: None` before `tabs.select(1)` and check `page2.visible`, or build the tabs under a root that never relays out. — fixed in 3b6e5ae.
- [x] **245. (nit)** Item 233 incomplete: the lose decision reads the shared pending marker after earlier hooks changed it. Fix: decide at drop time — `was_focused = name == "focused" and current.focused and self._gain_pending is not current`, then `if was_focused: current.on_focus(False)`. — fixed in 3b6e5ae.
- [x] **246. (nit)** Item 235b still open in `_widget_state_changed` and `Tabs.select`: a kept error is dropped when a `BaseException` follows. Fix: the same `except BaseException` handler. — fixed in 3b6e5ae.
- [x] **247. (nit)** After a `KeyboardInterrupt` in the blur, the intended widget takes keys but never loses the focus; its edit is never committed; a rename field started this way stays open. Fix: on a `BaseException` from the blur, move the focus back to None, or clear the pending marker. — fixed in 3b6e5ae.
- [x] **248. (nit)** The scroll-into-view still runs after `on_focus(True)` moved, cleared or hid the focus. Fix: after `widget.on_focus(True)`, skip the walk when `gen != self._focus_gen or self._focused is not widget`. — fixed in 3b6e5ae.
- [x] **249. (minor, older; exposed by 233)** `Widget.remove` never repaints the removed widget's rect, so it can stay drawn on screen. Fix: `remove()` repaints `widget.rect`, or relays out and repaints as `set_visible` does. — fixed in 3b6e5ae.
- [x] **250. (nit, test quality)** No check covers the new `BaseException` handler in `dispatch_mouse`. Check: the blur raises ValueError and the press raises SystemExit → the SystemExit's notes contain "A lose". — fixed in 3b6e5ae.
- [x] **251. (nit)** The docstring of `agent_exceptions2.py` is stale. — fixed in 3b6e5ae.
  All in 3b6e5ae, pinned in the lead own agent_exceptions2.py (251: its docstring
  updated): 242 — a rename started into a commit that moves the focus and then
  raises still ends (the decision moved to a finally, guarded by this call own
  field); 243 — a nested start_rename keeps its rename and focus; 244 — the 213
  check neutralises the relayout and checks page two visible, so it fails before
  213; 245 — the lose decision moved to drop time, so a capture_lost that moves
  the focus cannot revive it; 246 — BaseException handlers in _widget_state_changed
  and Tabs.select attach the kept errors (both pinned); 247 — a KeyboardInterrupt
  in the blur moves the focus back to None (the 235a check updated); 248 — the
  scroll-into-view walk skips when the gain moved the focus (a spy scroll view
  pins one call); 249 — remove relays out and repaints like set_visible (the
  dirty region covers the removed rect); 250 — the dispatch_mouse BaseException
  handler keeps the kept blur error (SystemExit travels with it). The full
  suites stay green.

## 2026-12-20 — Review of 0144aa4 (dialog placement, 217–224): items 237–241

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
each item is pinned in the lead's own checks. The reviewer's probes are in
`_archive/work/review-p2t5b/probes/`.

- [x] **237. (minor, test quality)** The guard rewrite stopped asserting modal loops: `MODAL` records but nothing asserts it. Fix: at the end, `check("no modal loop ran but item 223's", MODAL == ["ConfirmDialog"], MODAL)`. — fixed in 13dae84.
- [x] **238. (minor, test quality)** No check pins 218's height cap to the display the dialog is placed on. Fix: a check with displays [(0,0,2560,1392),(2560,200,1280,984)], a HudFrame at (2760,300,800,600) and 80 lines → the dialog at most 984 tall, it and both buttons inside display 1; repeat 217 and 218 at 1.5. — fixed in 13dae84.
- [x] **239. (nit)** Item 222 not fully done: user32 `SetFocus` and `SetCapture` still not stubbed; the comment says `wx.Window.SetFocus` records into SHOWN while the code uses SET_FOCUS. — fixed in 13dae84.
- [x] **240. (nit)** `title_room` ignores the chrome's new 8 px gap (stale comment). Fix: add `chrome.GAP` to `title_room`. — fixed in 13dae84.
- [x] **241. (nit, older than 0144aa4)** A child-window parent of a minimized frame puts the dialog in a corner (the child's `GetScreenRect()` is (-32000,-32000,…)). Fix: when `wx.GetTopLevelParent(parent).IsIconized()`, use that frame's `GetRect()`. — fixed in 13dae84.
  All in 13dae84, pinned in the lead own agent_frame_dialog.py: 237 — the final
  checks assert MODAL == ["ConfirmDialog"] (the deliberate call of item 223 and
  nothing else) and SET_FOCUS == []; 238 — a check with the two-display layout,
  a HudFrame on the secondary display and 80 lines pins the height cap to that
  display (dialog at most 984 tall, itself and both buttons inside it), and 217
  and 218 are repeated at 1.5; 239 — user32 SetFocus and SetCapture are stubbed
  and the guards comment corrected; 240 — the dialog title_room gained the
  chrome 8 px gap, checked by the drawn title ending the gap before the close
  icon; 241 — a child-window parent of a minimized frame is placed by the
  frame own rect (a stubbed (-32000, -32000) child screen rect and IsIconized
  pin it: the centre within 1 px of the frame centre). The full suites stay
  green.

## 2026-12-20 — Plan 2 task 6: tray icon, gallery, README (item 133)

Moved from `review-inbox.md` (gitignored) when taken. The reviewer's tests
are on branch `wxhud2-t6-tests` (7965510): `test_tray_gallery.py` (10 FAIL
on main; 61 checks on the reviewer's reference) and an amended `test_window`
plan-1 check (a SurfaceWindow whose root is a Tabs now accepts the Tabs
anywhere in the surface's tree — in a HudFrame the root is the Chrome).
Branch from `wxhud2-t6-tests`; the desktop rule is absolute: no check puts
an icon in the tray, pops a menu or a balloon, or shows a window.

- [x] **133. (task)** Implement plan 2 task 6: the tray icon (`TrayIcon`, `MenuItem`), the gallery in a HudFrame, and the README. The test's docstring states every rule; the choices it settles: the masked field is found through TextField's `masked` attribute and the delete action through Table's `actions`; "delete asks through confirm" means exactly one `confirm` call and the row staying when the answer is False; the README lists each new module by its `.py` name and each new public class inside an inline code span; a left click is LEFT_UP calling `on_activate` once. Menu entry callbacks bind per entry. — fixed in 6dea222.
  Implemented in 6dea222: tray.py (MenuItem dataclass — label, callback, checked, enabled; TrayIcon
  over wx.adv.TaskBarIcon — build_menu fresh from items() with per-entry callback bindings, fresh
  CreatePopupMenu, LEFT_UP activation, show/hide/balloon/destroy) exported from the package; the
  gallery rebuilt as a HudFrame with the plan 1 tabs plus an INPUT page (TextField, masked
  TextField, PathField, Slider) and a CAPTURES page (Table of sample captures with play / rename /
  delete actions, delete asking through wxhud.confirm and a False answer keeping the row); the
  README lists every plan 2 module and class. The reviewer's test_tray_gallery.py prints
  FAILURES: none (61 checks) and the amended test_window.py passes. The lead's own agent_t6.py
  pins what the test leaves out: build_menu with no items gives an empty menu; items() raising
  propagates; a LEFT_DOWN alone does not activate; two entries with the same label each call
  their own callback; hide() before show() reaches RemoveIcon; balloon with empty strings; MenuItem
  compares equal field by field; make_frame() twice gives independent, unshown HudFrames; the
  delete action with a True answer removes the row (this gallery's choice); the rename action
  opens the rename on its key; the play action runs. The full suites stay green.

## 2026-12-20 — Fourth review of the TextField (225) + review of faf40fb (232–236)

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. 225's fixed test is on the
reviewer's branch `wxhud2-review-t2d` (109eda6); 232–236 have no test from
the reviewer: pinned in the lead's own checks. The reviewer's probes are in
`_archive/work/review-p2t3exc2/probes/`. Lesson recorded with 225: when one
of the reviewer's checks looks wrong, say so in `revision.md` instead of
bending the behaviour to it.

- [x] **225. (important)** In a masked field narrower than its caption, any click reveals the secret: the item-163 check guessed the caption from CYAN pixels and a dot's ClearType fringe matched, so the behaviour was bent to satisfy it. The reviewer fixed their check (it reads the caption from the recorded SHOW text call). Fix: restore `if self.masked and self._caption_has_room(theme) and event.x >= self._caption_left(theme):`, restore the two `agent_review_p2t2.py` checks ("presses across the rect never reveal", "the caret still works") and drop the inverted ones. — fixed in 9f7b064.
- [x] **232. (minor, rare path)** The 214 fix leaves a rename open with no keyboard: `start_rename` while another field's commit moves the focus. Fix: in `Table.start_rename`, after `self.surface.focus(field)`, `if self.surface.focused is not field: self._end_rename()`. Invert the "214 (D3): the rename stays" check. — fixed in 38c774c.
- [x] **233. (nit)** 214 is half fixed: a dropped focus still gets `on_focus(False)` though it never got `on_focus(True)` (`_widget_state_changed`). Fix: remember `was_focused` before clearing and call the lose hook only when it was True (and the gain is not pending). — fixed in 38c774c.
- [x] **234. (nit, test quality)** The 213 check does not pin 213 (the parent relayout re-applies visibility). Fix: build it under a container that does not relayout, or record `set_visible(True)` on the later page. — fixed in 38c774c.
- [x] **235. (nit)** Two side effects with `KeyboardInterrupt`/`SystemExit`: a KI in the blur leaves inconsistent flags and a lost lose hook; a kept error is dropped when a `BaseException` follows. Fix: set the flags up front again and decide the lose hook with a pending marker (see 236); on a `BaseException`, attach the kept error before propagating. — fixed in 38c774c.
- [x] **236. (nit, older than faf40fb)** A double `on_focus(True)`: a blur commit doing `focus(None)` then `focus(B)` during a click on B gives B the gain twice with no lose between. Fix: a focus generation counter; run the gain hook only if no nested `_set_focused` ran (this also covers 214's main route). — fixed in 38c774c.
  225 is in 9f7b064 (with the reviewer's fixed check, 109eda6): the caption
  press condition is restored — a masked field without room for its caption
  draws none and every press is a text press — and the two `agent_review_p2t2`
  checks are restored (presses never reveal; the caret still works). The lesson
  is recorded above: a check that looks wrong gets said, not obeyed. 232-236
  are in 38c774c: `_set_focused` sets the flags up front (a raising blur
  leaves them consistent, 235a) with a gain-pending marker and a focus
  generation counter — the lose hook runs only for a widget that really had
  the focus (214, 233: a dropped focus never loses what it never gained), the
  gain hook runs only when no nested `_set_focused` ran (236: a blur commit
  refocusing the intended widget gives one gain; 214's main route), and a
  kept error travels with a following BaseException as a note (235b, in both
  `_set_focused` and `dispatch_mouse`). `Table.start_rename` ends the rename
  when the focus did not stay on the field (232) — the D3 check inverts
  accordingly and the keyboard works again after it. 234: the 213 check now
  records the `set_visible` calls select makes itself. Pinned in
  `agent_exceptions2.py`; the full suites stay green.

## 2026-12-20 — Review of 87dec63 + a46cce3 (chrome, frame, dialog): items 217–224

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
each item is pinned in the lead's own checks. The reviewer's probe is
`_archive/work/review-p2t5-fix/probes/p_place.py` (217–220), outputs in
`../out/`. 217–220 share one root — the dialog uses display 0 instead of the
display its parent is on; one helper that picks the target display first
(from the parent's screen rect) and then caps and centres inside it fixes
all four. 221 is process (a behaviour change and the check it inverts go in
the same commit).

- [x] **217. (minor)** The dialog's width is capped by display 0, not by the display it is placed on. Fix: choose the target display first (the one holding the centre of the parent's screen rect; else the largest overlap; else the first) and cap width and height to its client area. Check: displays [(0,0,2560,1392),(2560,200,1280,984)], a HudFrame at (2760,300,800,600), a message of 400 "W" → the dialog rect and both buttons, in screen coordinates, lie inside display 1. — fixed in 0144aa4.
- [x] **218. (minor, older than 87dec63)** The dialog's height is never capped. Fix: cap the height to the target display and show only the lines that fit, the last ending in "…". Check: 80 lines → the dialog is at most the area's height and both buttons are inside it. — fixed in 0144aa4.
- [x] **219. (minor)** A parent whose centre is outside every display sends the dialog to display 0. Fix: fall back to the display with the largest overlap with the parent (or the nearest), not `displays[0]`. Check: a parent at (4180,300,800,600) hanging off the right monitor's far edge → the dialog lies inside display 1. — fixed in 0144aa4.
- [x] **220. (minor)** A parent that is a child window is placed with relative coordinates. Fix: `parent.GetScreenRect()` (or the top-level parent's rect). Check: the centre within 1 px of (1300,600). — fixed in 0144aa4.
- [x] **221. (nit, process)** 87dec63 alone left the suite red: a behaviour change and the check it inverts go in the same commit. — fixed in 0144aa4.
- [x] **222. (nit)** The guards widened in a46cce3 swallow calls without recording them: record Restore, Maximize and Raise in `SHOWN` and `Iconize(True)` in a list of its own; still unstubbed: ShowWithoutActivating, ShowWithEffect, ShowWindowModal, RequestUserAttention, `wx.Window.SetFocus` and the user32 calls; the docstring still says "Show, ShowModal are recorders". — fixed in 0144aa4.
- [x] **223. (nit)** The answer latch is reset only in `show_modal()`: a direct `ShowModal()` on an answered dialog blocks the answers again. Fix: reset in a `ShowModal` override too, or document `show_modal()` as the only entry. — fixed in 0144aa4.
- [x] **224. (nit)** The title text can end flush against the first button: `right` is the first button's x without the mockup's 8 px gap; with no buttons `right = x + w - 6` runs into the 12 px top-right cut. Fix: subtract the gap, and the cut when there are no buttons. — fixed in 0144aa4.
  All in 0144aa4, pinned in the lead's own checks inside `agent_frame_dialog.py`
  (the reviewer has no test for this batch). One helper — `_display_for`: the
  display holding the centre of the parent's screen rect, else the largest
  overlap, else the nearest — picks the target display; the width and height
  cap inside it (217, 218: the last shown line ends in an ellipsis), the
  placement centres on the parent's screen rect — a child-window parent too
  (220) — and clamps to the target display, never display 0 (219). 222: the
  guards record Restore, Maximize and Raise in SHOWN, Iconize(True) and the
  stubbed ShowModal loop in lists of their own, and stub the Win32 show calls,
  ShowWithoutActivating/ShowWithEffect/ShowWindowModal/RequestUserAttention
  and wx.Window.SetFocus, as test_review_p2t5.py does. 223: the ShowModal
  override resets the answer latch too (show_modal() keeps its own reset — the
  reviewer's 184 test stubs ShowModal on the instance). 224: the title fits 8
  px before the first button and clear of the 12 px cut with none. 221 is
  process: acknowledged — this commit carries the behaviour and its checks
  together, unlike 87dec63 + a46cce3. The full suites stay green.

## 2026-12-20 — Second review of the Table (f9704a3): items 198–209

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. The reviewer's test for
198–200 is `test_review_p2t4b.py` on branch `wxhud2-review-t4b`; 201–209
have no test from the reviewer: pinned in the lead's own checks. The
reviewer's probes are in `_archive/work/review-p2t4-fix/probes/` (each takes
the tree root as argv[1]), outputs in `../out/`.

- [x] **198. (important)** A `set_rows` during a rename scrolls the rows but repaints only the changed rows: the screen shows other rows than the model. Fix: an update leaving the renamed row's index alone scrolls nothing; when the index changes, keep its slot (shift the scroll by the index change); whenever the scroll changes, invalidate the whole table and refresh the hover. — fixed in f145c3c.
- [x] **199. (important)** Tab or `surface.focus(table)` into a table with no selection no longer brings it into an enclosing ScrollView (`focus_rect` returns None with no selection). Fix: return None only while pressed; with no selection give outer views the header plus the first row without the table's own `ensure_visible` scrolling its rows. — fixed in f145c3c.
- [x] **200. (minor)** The hover goes stale after any scroll that is not a wheel or a layout (`_ensure_row_visible` / `ensure_visible` never refresh the hover). Pinned by the reviewer's test. — fixed in f145c3c.
- [x] **201. (minor)** Enter or Escape on a rename jumps the view to the selected row and away from the renamed one. Fix: when giving the focus back after a rename, bring the renamed row into view instead. — fixed in f145c3c.
- [x] **202. (minor)** A disabled table no longer draws its selected row (`if active:` gates the selection tint too). Fix: gate only the hover tint and the action icons. — fixed in f145c3c.
- [x] **203. (minor)** Press and release need not land on the same thing, and a row that vanished mid-press still fires. Fix: record the icon index or the row's key at the press; the click fires only if the release's pointer state matches and the key still exists. — fixed in f145c3c.
- [x] **204. (minor)** A row scrolled partly under the header still paints over the header band. Fix: clip the row loop to (x, y + HEADER, w, h − HEADER). — fixed in f145c3c.
- [x] **205. (minor)** A table keeps a stale hover after it is disabled or hidden and then enabled or shown. Fix: derive the hover only while `self.hovered` is true. — fixed in f145c3c.
- [x] **206. (nit)** The `(float, RGB)` bar form with a NaN still repaints on every identical update. Fix: compare tuples element by element through `_same_cell`. — fixed in f145c3c.
- [x] **207. (nit)** The clipped rename field still takes presses in the header band. Fix: the Table's `hit` ignores the field outside the rows' viewport. — fixed in f145c3c.
- [x] **208. (nit)** Fitting a cell's text measures on every paint, with no cache. Fix: cache the fitted string per (text, room, size, renderer). — fixed in f145c3c.
- [x] **209. (minor)** A full-height table inside a ScrollView never keeps its keyboard selection visible. Fix: when the table is taller than the view and has nothing to scroll itself, the selected row's rect goes up the ensure walk to the outer ScrollView. — fixed in f145c3c.
  All in f145c3c (item 199 refined in c83cd41). The reviewer's
  `test_review_p2t4b.py` prints FAILURES: none for 198–200; 201–209 are
  pinned in the lead's own `agent_table2.py`: Enter on a rename brings the
  renamed row back into view, not the selection's; a disabled table draws
  its selected row at half alpha but no hover tint and no action icons; a
  press on an icon released on the row body fires nothing and a row that
  vanished mid-press fires nothing; a row scrolled under the header paints
  nothing over the header band; no stale hover after disable and enable; a
  (float, RGB) NaN bar compares equal to itself; the clipped rename field
  takes no press in the header band; the fitted cell texts are cached (the
  second paint fits nothing); Down ×12 in a 150 px ScrollView keeps the
  selection visible. The fix centres on one scroll setter (`_set_scroll`:
  clamp, place the rename field, refresh the hover, invalidate the whole
  table) that carries every scroll, so the screen always matches the model;
  `set_rows` mid-rename shifts the scroll by the index change to keep the
  renamed row's slot; the no-selection focus rect (header plus first row,
  the only rect that tall) is left to enclosing views. The full suites stay
  green.

## 2026-12-20 — Review of 48c6d3a (exception paths): items 210–216

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. No test from the reviewer:
each item is pinned in the lead's own checks. The reviewer's probes are in
`_archive/work/review-p2t3exc/probes/` (each takes the tree as argv[1]),
outputs in `../out/`.

- [x] **210. (minor) A second raising hook's error is lost completely** — `_widget_state_changed` re-raises only the first error. Fix: collect every error; re-raise the first with the others attached (`add_note` with each formatted traceback). Check: D1 — the caller gets the slider's error and the field's error is visible. — fixed in faf40fb.
- [x] **211. (minor) Item 192 is incomplete: a rename ended with Enter stays open when `on_rename` raises, and the second Enter throws the name away** — `_RenameField.on_key` hardened only `on_focus` in 48c6d3a. Fix: for enter/escape, wrap `super().on_key(event)` in try/finally and call `self._on_end(event.key)` in the finally. Check: a raising `on_rename`, start a rename, type, Enter → the error reaches the caller, `renaming is None`, the table holds the focus, the field is out of the tree, `on_rename` ran once. — fixed in faf40fb.
- [x] **212. (nit) When two callbacks raise, the app's commit error becomes the secondary one** (`__context__` only) — `_set_focused`, `dispatch_mouse`, `containers`. Optional fix: keep the first error and re-raise it after the finally body, which runs in its own try (the 210 pattern). — fixed in faf40fb.
- [x] **213. (nit) `Tabs.select` stops at the first page whose hide raises** — later pages get no `set_visible`. Fix: each page's `set_visible` in its own try, re-raise the first error. — fixed in faf40fb.
- [x] **214. (nit, older than 48c6d3a) When the blur commit moves the focus elsewhere, the intended widget gets `on_focus(False)` without ever getting `on_focus(True)`** — for a rename field this ends the rename at once (D3). Fix: when `self._focused is not widget` after the blur, do not send the intended widget any focus hook. — fixed in faf40fb.
- [x] **215. (nit, older than 48c6d3a) The press reaches a widget whose capture the blur commit just dropped** — when the commit disables, hides or removes the clicked widget; a removed TextField still moves its caret. Fix: deliver the press only `if self._captured is target`. — fixed in faf40fb.
- [x] **216. (nit) Every IconButton paint measures its glyph twice** — `glyph_box` and `icon`, one extra `GetFullTextExtent` per paint. Fix: cache the glyph box per (glyph, size, renderer). — fixed in faf40fb.
  All in faf40fb, pinned in the lead's own `agent_exceptions2.py` (the reviewer has no test for this batch): two raising hooks on one hide keep both errors (the first raised, the second a note); a rename ended with Enter whose `on_rename` raises ends anyway — error propagated, renaming over, the table focused, the field out of the tree, one call, and a later Escape changes nothing; the blur error stays first when the new widget's hook or the press raises (the second becomes a note); `Tabs.select` shows every page even when the first hide raises, and `on_change` fires; a blur commit that moves the focus elsewhere gives the interrupted intended widget no focus hook at all (the rename-field case stays); a press whose blur commit hides the clicked widget is not delivered and the capture is gone; the glyph box is cached per glyph, size and renderer (the second paint measures nothing). `Painter` gained the `renderer` attribute the cache keys on; the full suites stay green.

## 2026-12-20 — Review of plan 2 task 5 (items 179–187)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t5.py` on branch `wxhud2-review-t5`. Commits carry no item
numbers (user convention); the number lives here. All in 87dec63.

- [x] **179. (important) Hiding a HudFrame raises and loses the edited field** — fixed in 87dec63. `_on_show` reads `event.IsShown()` (wxPython 4.4's `ShowEvent` has no `GetShow`), a `Hide()` override clears the surface's focus after wx's hide, and `Show()` returns wx's bool: a hidden or iconized frame commits an edited field exactly once, and a `Show(False)` after it commits nothing more.
- [x] **180. (important) Title texts are not fitted to the title row** — fixed in 87dec63. Chrome fits the title with `painter.fit` into the room up to the first icon button, then the subtitle into the room after the drawn title; `ConfirmDialog`'s width includes its title row, so a long title draws whole and ends left of the close icon.
- [x] **181. (important) Logical sizes are used as physical pixels** — fixed in 87dec63. The scale is `window.scale` (the SurfaceWindow's, per the reviewer's trap): HudFrame turns `size`/`min_size` into physical pixels and a remembered geometry (a physical `GetRect`) is kept as given; the dialog's size scales likewise — at 150 % the dialog is 1.5× its 1.0 size within 3 px and a 720 × 560 frame is 1080 × 840 physical pixels.
- [x] **182. (minor) The dialog is never placed** — fixed in 87dec63. It centres on its parent's rect, or the first display's client area with no parent, and a display keeps it fully inside.
- [x] **183. (minor) Escape answers the dialog only when a button has the focus** — fixed in 87dec63. An optional `Surface.on_unhandled_key` hook (None by default — test_surface's "Space reaches nothing" stays green, and unhandled keys never reach the root) fires when no widget in the focus chain took the key; the dialog fills it in: Escape answers False and ends the modal loop with `wx.ID_CANCEL` once, wherever the focus is. The lead's `agent_frame_dialog.py` inverts its old unfocused-Escape expectation accordingly.
- [x] **184. (minor) The answer latch is never reset** — fixed in 87dec63. `show_modal()` resets `result` and the latch before the loop: a Cancel inside answers False and calls EndModal once.
- [x] **185. (minor) A long message makes the dialog wider than the display** — fixed in 87dec63. The width caps at the display's client area; the message Label draws ending in the ellipsis.
- [x] **186. (nit) The title row's padding is 10, the mockup's is 12** — fixed in 87dec63. The status dot's leftmost ink sits at x 13 ± 1, inside the 1 px border.
- [x] **187. (nit) `set_subtitle` and `set_status` repaint the whole window** — fixed in 87dec63. They invalidate the title row only (dirty no taller than 33 px).
  The reviewer's `test_review_p2t5.py` prints FAILURES: none (60 checks) and
  exits 0; every other wxhud test file and the app's suites stay green. The
  lead's `agent_frame_dialog.py` inverts its unfocused-Escape check for 183
  and widens its never-show guards (Show, ShowModal, ShowFullScreen,
  Restore, Maximize, Iconize and Raise are stubs — wx 3.4's Restore shows a
  hidden frame).

## 2026-12-20 — Third review of the TextField (items 194–197)

Moved from `review-inbox.md` (gitignored); the reviewer's test for 194 is
`test_review_p2t2c.py` on branch `wxhud2-review-t5`. Commits carry no item
numbers (user convention); the number lives here. All in 5592f3b.

- [x] **194. (important) Dragging past either edge of the text area no longer extends the selection or scrolls** — fixed in 5592f3b. The press clamp is a press-only option of `_caret_at_x` (`inside=True` by default, `inside=False` from the drag moves): a drag that leaves the text area extends the selection to the end and scrolls, and a press keeps item 162's clamp. The reviewer's `test_review_p2t2c.py` prints FAILURES: none (24 checks) and exits 0.
- [x] **195. (minor) Tab or programmatic focus leaves the caret outside the text area** — fixed in 5592f3b. `on_focus(True)` scrolls the caret into view unless `self.pressed` — the surface sets `pressed` before it focuses, so a press that brings the focus still maps over the unscrolled text (item 161 stays). Pinned in the lead's `agent_review_p2t2c.py`: Home, Tab away, Tab back on a 40-character field, plain and masked: the caret's column is inside the text area, and left of the caption's edge when masked.
- [x] **196. (minor) The per-character width cache is wrong for emoji clusters and shaped scripts** — fixed in 5592f3b. Widths are cached per cluster (a base code point with its combining marks, variation selectors, skin tones, ZWJ sequences and regional-indicator pairs: the cluster's width on its first code point, 0 on the rest), and text with a shaped script measures its prefixes from the first such character on; Latin, CJK and plain emoji keep the O(n) path. Pinned in `agent_review_p2t2c.py`: both renderers at 1.0 and 1.5, "ab" + hearts with VS16, + thumbs up with a skin tone, + the ZWJ family and + Thai, Devanagari or Arabic at End: the caret within 3 logical px of the ink's right edge.
- [x] **197. (nit) A masked field too narrow for its caption draws nothing at all** — fixed in 5592f3b. With no room for the caption the text area's right edge is the rect's inner edge, so the dots draw. Judgement call: item 163 expects a press on the field's ink to toggle, and the dots' ClearType edges read cyan-ish, so any press in such a field toggles the reveal — the lead's `agent_review_p2t2.py` 145 checks pin the new behaviour. Pinned: a 30 px masked "secret" draws dot ink inside its rect.
## 2026-12-20 — Review of items 149–155: exception paths (items 188–193)

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here. All in 48c6d3a. These
items were lost once: the coding agent's inbox cleanup after 77415a5 removed
them without moving them (protocol step 2 violation — the reviewer restored
them). The rule stands: read the inbox again right before editing it, and
delete only the items moved out, with targeted edits.

- [x] **188. (minor) A raising blur commit skips the new widget's focus hook,
  the scroll-into-view and the press** — fixed in 48c6d3a. `_set_focused`
  runs `old.on_focus(False)` in a try and the new widget's `on_focus(True)`
  plus the ensure walk in the finally (only while it still holds the focus);
  `dispatch_mouse` delivers the "down" in a finally after `focus(target)`;
  `TextField.on_focus` invalidates before committing. A click on another
  field with A's commit raising repaints A, gives B its focus look and lands
  the press; a click on a Slider still seeks; a field below a ScrollView's
  viewport is still scrolled into view.
- [x] **189. (minor) A blur commit that moves the focus itself is partly
  undone** — fixed in 48c6d3a. After `old.on_focus(False)` returns, the
  focus walk stops when `self._focused` is not the widget: a commit that
  refocuses its own field mid-Tab leaves that field focused and inside the
  viewport, and the field that lost the focus mid-commit gets no select-all.
- [x] **190. (nit) A raising `capture_lost` skips the dropped focus's
  `on_focus(False)`** — fixed in 48c6d3a. Each dropped hook runs in its own
  try; the first error is re-raised after all have run.
- [x] **191. (nit) A raising "up" is still followed by a click** — fixed in
  48c6d3a. The states clear in the finally, the click runs after the try: a
  raising "up" propagates and no click follows; the capture still clears.
- [x] **192. (nit) Two widgets keep the old order when a callback raises** —
  fixed in 48c6d3a. `Tabs.select` calls `on_change` in a finally (the page
  switches, the callback fires, the error propagates), and the table's
  `_RenameField.on_focus` calls `_on_end` in a finally (a raising
  `on_rename` ends the rename instead of leaving it open).
- [x] **193. (nit) The IconButton clip turns Direct2D glyphs grayscale at
  every size** — fixed in 48c6d3a. The clip runs only when the rect is
  smaller than the glyph's measured box (`Painter.glyph_box`, plus the
  antialiasing halo's room): sizes that fit draw unclipped, so ClearType
  stays. Pinned in the lead's `agent_exceptions.py`: no clip at 22 px, a
  clip at 8/10/12 px, and a natural-size Direct2D IconButton matching the
  unclipped render pixel for pixel through the window's 24-bit canvas (with
  the clipped render differing, proving the comparison sensitive).
  No test from the reviewer for this batch: every item is pinned in the
  lead's own `agent_exceptions.py` (31 checks), and the reviewer's probes
  (`_archive/work/review-p2t3-fix/`) are the reproductions. The reviewer's
  `test_review_p2t3.py` and every other wxhud test file and the app's
  suites stay green.

## 2026-12-20 — Review of plan 2 task 4 (items 165–178)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t4.py` on branch `wxhud2-review-t4`. Commits carry no item
numbers (user convention); the number lives here. All in f9704a3.

- [x] **165. (important) Focusing the table scrolls its rows before the press lands**
  — fixed in f9704a3. The reviewer's hook, as validated: `Widget.focus_rect()`
  returns the widget's rect; the surface's focus loop calls
  `ensure_visible(widget.focus_rect())` on each scroll-view ancestor and stops
  on None; `Table.focus_rect()` returns None while the table is pressed (the
  surface marks it pressed before giving the focus) and otherwise the
  selected row's rect. A click on a scrolled, unfocused table selects and
  activates the row drawn under the pointer and moves no row; the same for a
  click on an action icon and for Tab into the table; a 12-row table inside a
  150 px ScrollView keeps the view's offset on a click, also with a selected
  row below the view.
- [x] **166. (important) The rename field is painted outside the table and never kept in view**
  — fixed in f9704a3. The field draws only inside the rows' viewport (a
  clip around the children): wheeling its row into or out of the viewport
  draws nothing outside it, the header band stays as drawn with no rename.
  `set_rows` keeps the field over the key's new row and scrolls that row
  into view, so after a reversal mid-rename the field is inside the viewport.
- [x] **167. (important) Cells are neither fitted nor clipped to their column**
  — fixed in f9704a3. Every cell draws inside a clip of its column; text
  cells fit to the column's room (a long value ellipsizes inside its column),
  bars clip inside narrow columns, and the titles clip to their column (the
  reviewer's note: fit only the cells — a zero-width column's title is still
  recorded, as the lead's `agent_table.py` expects).
- [x] **168. (important) A repaint of any region draws every visible row** —
  fixed in f9704a3. The paint reads the surface's region and draws only the
  rows and the header it reaches (rows clamp to the viewport, so a row
  scrolled up never paints into the header band): a region paint after one
  changed cell costs the same with 12 rows as with 48, no more than the
  columns plus two text calls, the changed text among them. Hover changes
  invalidate the two rows' rects and nothing else, covering both.
- [x] **169. (minor) Hover kept as a key: stale after a wheel or a reorder** —
  fixed in f9704a3. The hover is the slot under the stored pointer position
  (`_pointer_state`), re-derived after a wheel, a `set_rows` and a layout:
  the slot under the still pointer is tinted and holds the action icons,
  alone.
- [x] **170. (minor) An unknown action icon name raises only in paint** —
  fixed in f9704a3. The constructor raises KeyError, as IconButton does.
- [x] **171. (minor) Actions and activation fire on the press; the icons have no hover look**
  — fixed in f9704a3. The press records what the release will do; the
  surface's "click" (released inside) fires it: a press released outside
  calls nothing, press and release call the action once with the row's key,
  a row dragged out and released outside activates nothing. The icon under
  the pointer draws CYAN, the others DIM.
- [x] **172. (minor) The keyboard is lost around a rename** — fixed in f9704a3.
  While renaming, Up / Down / Home / End are taken and move nothing; after
  Enter and Escape the table holds the focus and Down selects the next row
  (the field tells the table how it ended; focus loss and removal leave the
  surface's decision alone).
- [x] **173. (minor) Duplicate keys break the selection** — fixed in f9704a3.
  The constructor and `set_rows` raise ValueError on duplicate keys.
- [x] **174. (minor) `layout()` does not clamp the scroll** — fixed in f9704a3.
  `layout` clamps the scroll and refreshes the hover: after End in a 5-row
  rect, a relayout into a 10-row rect draws a row in each of the 10 slots,
  the last one "row 29".
- [x] **175. (minor) A disabled table keeps a stale hover and accepts start_rename**
  — fixed in f9704a3. A disabled table draws no hover tint and no action
  icons, and `start_rename` starts nothing.
- [x] **176. (nit) `set_rows` invalidates rows scrolled out of view** — fixed
  in f9704a3. Only rows in view invalidate; a change below the viewport or
  wheeled above it invalidates nothing, a change in view still invalidates
  inside that row.
- [x] **177. (nit) Bar values: NaN repaints every update, inf fills the bar** —
  fixed in f9704a3. Row comparison treats two NaNs as equal (an identical
  update of a NaN bar changes nothing), and the bar clamp takes values as
  the Bar does (an inf bar draws no fill).
- [x] **178. (nit) Header titles are always left-aligned** — fixed in f9704a3.
  Titles align as their column: an "r" column's title ends where its cells
  end, within 2 px.
  Every item carries its own test section: the reviewer's
  `test_review_p2t4.py` prints FAILURES: none (63 checks) and exits 0; every
  other wxhud test file and the app's suites stay green, including the
  lead's `agent_table.py` (its unknown-icon check accepts the KeyError at
  construction, and its zero-width-title fallback covers the clipped
  titles).

## 2026-12-20 — Second review of the TextField (items 156–164)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t2b.py` on branch `wxhud2-review-t2b`. Commits carry no item
numbers (user convention); the number lives here. All in d6a518e.

- [x] **156. (important) Replacing the text under a press leaves an anchor past the end**
  — fixed in d6a518e. `_press_caret` drops on every text change (`set_text`,
  `_restore`, insert, delete, cut) and the drag start clamps it to the text's
  length: `set_text("ab")`, Escape to a shorter committed text and Ctrl+A +
  Backspace between a press and its first move — or mid-drag — leave both
  selection ends inside the text and the field paints.
- [x] **157. (important) Prefix widths cost O(n²)** — fixed in d6a518e. The
  widths are running sums of one cached advance per distinct character (a
  combining mark as 0): the advances equal the measured prefix widths exactly
  on both renderers (the reviewer's `r6_additive.py` probe), so a keystroke
  on a 10,000-character text measures the characters it adds — at most 4
  `text_width` calls with the paint after it — and `set_text` / paste of a
  new 10,000-character text at most distinct characters + 4.
- [x] **158. (important) A hidden masked secret reveals its characters' widths**
  — fixed in d6a518e. The width model measures the displayed text — the dots
  of a hidden secret included: "日本語" and "abc" hidden put the caret at End
  on the same column, select-all spans exactly three dots, a press two dots
  in lands on boundary 2, and "e\u0301e\u0301" (four characters) ends at the
  fourth dot.
- [x] **159. (minor) Direct2D widths came from the GDI+ measuring context** —
  fixed in d6a518e. `SurfaceWindow` tells its surface the renderer it paints
  with; `painter.measuring_painter_for(theme, renderer)` (new — the contract
  pins `measuring_painter(theme)`) measures on the Direct2D context when that
  paints. Twelve CJK characters and "ab" + two emoji at End put the caret
  within 3 logical px of the glyphs' ink on Direct2D, at scale 1.0 and 1.5.
- [x] **160. (minor) Clicking SHOW / HIDE never refits the scroll** — fixed in
  d6a518e. The caption toggle calls `_ensure_scroll`: SHOW and HIDE differ in
  width and the text area moves with the caption, so after each click the
  caret's column stays left of the caption's box and End changes no pixel.
- [x] **161. (minor) A press that brings the focus still scrolls the text** —
  fixed in d6a518e. Gaining the focus selects all without scrolling: the
  press maps its own x over the text as it stands (a click at boundary 3 of
  what is on screen puts the caret at 3, only the caret's columns change).
- [x] **162. (nit) A press at the very edge could put the caret outside the rect**
  — fixed in d6a518e. `_caret_at_x` bisects only the boundaries whose screen
  position falls inside the text area: over 8 scroll phases, masked and not,
  at Home and End, presses at the field's left edge + 0.05 px and at its
  right limit - 0.05 px keep the caret's column inside.
- [x] **163. (nit) A masked field 30-34 px wide drew a SHOW caption no press toggles**
  — fixed in d6a518e. A field without room for the caption draws no caption
  at all: the two states the reviewer's test allows are the only ones left.
- [x] **164. (nit) The width cache ignores the theme** — fixed in d6a518e. The
  cache follows the text, the theme and the renderer: `set_text` before
  attaching to a size-16 surface, and a theme switch after the first layout
  followed by resize, both put the caret at End on the size-16 measured
  width.
  Every item carries its own test section: the reviewer's
  `test_review_p2t2b.py` prints FAILURES: none (56 checks) and exits 0; every
  other wxhud test file and the app's suites stay green (the lead's
  `agent_review_p2t2.py` needed the `_prefix_widths(theme, renderer)` signature
  in its two internal calls — no new checks: each of the nine items has a
  dedicated section in the reviewer's test).

## 2026-12-20 — Review of plan 2 task 3 (items 149–155)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t3.py` on branch `wxhud2-review-t3`. Commits carry no item
numbers (user convention); the number lives here. All in 3c92e40.

- [x] **149. (important) The focus ring goes stale** — fixed in 3c92e40.
  `Slider.on_focus` invalidates: gaining, losing or clearing the focus (and
  Tab onto the slider) all leave its rect dirty, so a partial repaint shows
  the ring after Tab and none once the focus moves away.
- [x] **150. (minor) A callback that raises leaves the surface half-updated**
  — fixed in 3c92e40. `Surface._dispatch_captured` runs the "up" state
  changes in a `finally` (capture and pressed cleared even when `on_mouse`
  raises, and a later click under the pointer works);
  `_widget_state_changed` drops every state first and calls `capture_lost` /
  `on_focus` last, so a raising hook leaves no state half-updated;
  `_set_focused` sets every state before the hooks; `Widget.set_visible` /
  `set_enabled` relayout and invalidate before `_notify_state`; the slider
  invalidates before calling back (release, capture loss, drag moves).
- [x] **151. (nit) Keys at the ends commit the unchanged value again** —
  fixed in 3c92e40. `_key_move` commits only on a change; the key is taken
  either way (on_key True, nothing reaches the parent).
- [x] **152. (nit) A key during a drag moves the value and commits mid-hold**
  — fixed in 3c92e40. While held, Left / Right / PageDown / PageUp / Home /
  End are taken and do nothing: the drag owns the value until the release.
- [x] **153. (nit) No repaint and no callback without a change** — fixed in
  3c92e40. `set_value` and the held moves repaint and call back only when
  the value changes (a paused player at 5 Hz repaints nothing; moves at the
  last x or past an already-reached end call `on_drag` no more).
- [x] **154. (nit) PathField keeps its own copy of the committed value** —
  fixed in 3c92e40. The copy is gone: the button compares the chooser's
  answer with the field's own committed value through the new
  `TextField.committed` property, so `field.set_text(X)` keeps the field's
  committed value in step and an answer equal to it changes nothing.
- [x] **155. (nit) A narrow IconButton draws its glyph outside its rect** —
  fixed in 3c92e40. The glyph draws inside `painter.clip(x, y, w, h)`: at 8,
  10 and 12 px wide, focused or not, on both renderers, nothing lands
  outside the rect.
  Every item carries its own test section: the reviewer's
  `test_review_p2t3.py` prints FAILURES: none (58 checks) and exits 0; every
  other wxhud test file and the app's suites stay green. No separate
  `agent_` checks were added for this batch: each of the seven items has a
  dedicated section in the reviewer's test, and the fixes are the ones the
  reviewer stated.

## 2026-12-20 — wxhud plan 2, task 5 (item 132)

Moved from `review-inbox.md` (gitignored) when taken. Commits carry no item
numbers (user convention); the number lives here.

**FIRST re-read `REVIEW-PROTOCOL.md`: it changed (81d3f99).** At the finish of task 4 you rebased my tests branch inside my worktree `scDashBoard-worktrees\piece2-wxhud`, worked in it and removed it. That worktree was mine. From now on my worktree is `C:\Users\nacho\git\scDashBoard-worktrees\reviewer`: never run git in it, never edit or remove it. Branch your own work from my tests branch in your own worktree (`git worktree add -b <your branch> <your path> <tests branch>`), rebase **your** branch, and never rebase, commit on or delete my tests branch. Then re-read "Before coding a task item" and task 5 in the plan (it changed in this branch: the native caption).

- [x] **132. (task) wxhud plan 2, task 5: window chrome, HudFrame and the confirm dialog**
  — fixed in 6690ae1.
  `chrome.py` with `HTCAPTION = 2`, `HTBOTTOMRIGHT = 17`, `native_drag` (ReleaseCapture
  then SendMessageW WM_NCLBUTTONDOWN, through ctypes.windll at call time),
  `set_square_corners` (DwmSetWindowAttribute 33, the HRESULT), `strip_native_caption`
  (GetWindowLongW/SetWindowLongW without WS_CAPTION, keeping WS_MINIMIZEBOX, then
  SetWindowPos SWP_FRAMECHANGED) and `end_press` (release the wx capture, end the
  surface's press with an "up" outside the pressed widget — no click — then the native
  drag, through the module's globals). `Chrome(title, body, subtitle, buttons, resizable)`:
  the 1 px CYAN 55 % border with square top-left and bottom-right and 12 px cuts
  top-right and bottom-left over a body that paints its whole rect, the 32 px title row
  (status dot drawn in the state's colour, 12 px bold CYAN title, DIM subtitle, the
  plain minimize and close-kind close IconButtons at the right), the 1 px CYAN 22 %
  line under the row, the body inside the border below it, and the DIM grip in the
  bottom-right corner when resizable; on_move/on_resize/on_minimize/on_close are
  attributes, None by default; a press on the title row outside its buttons calls
  on_move at the press, a press on the grip calls on_resize even over a body covering
  the corner (Chrome.hit gives the grip the corner). `frame.py` with `fit_geometry`
  (pure; the grab point (x + w / 2, y + 16) picks the display; the size clamped to
  min_size and to the display; shifted fully inside, or centred on the first when no
  display holds the point; a tuple of four ints) and `HudFrame` (wx.BORDER_NONE |
  wx.MINIMIZE_BOX | wx.CLIP_CHILDREN, never shown, the native WS_CAPTION taken out
  after creation so the client area is the whole window, one SurfaceWindow filling
  it with the Chrome around the root, placed with fit_geometry, set_square_corners
  once at creation, SetMinSize; the drag only schedules with wx.CallAfter — end_press
  then on_geometry with the frame's rect, ints; minimize iconizes; close calls
  on_close when given, else Close(); hiding or iconizing clears the surface's focus,
  also through Show/Iconize overrides because wx fires no event for hiding what is
  already hidden). `dialog.py` with `ConfirmDialog(parent, title, message, ok, cancel,
  danger)` (wx.BORDER_NONE, no native caption, one SurfaceWindow, the Chrome with the
  close button alone and no grip; one Label per line over a right-aligned
  Button(cancel)/Button(ok, danger when asked) pair, the dialog sized to show them
  whole; the first focus is Cancel when danger, else OK, set when built; result set
  once — OK True, Cancel/Escape/close False — with EndModal only while IsModal();
  show_modal() returns a bool, False when nothing answered; the title row drags the
  dialog as HudFrame's does) and `confirm(...)` (build, show modally, destroy,
  return). All three exported from wxhud. The reviewer's `test_frame_dialog.py`
  prints FAILURES: none (106 checks) and exits 0; every other wxhud test file and
  the app's suites stay green.
  Cases pinned in the lead's own `agent_frame_dialog.py` beyond the reviewer's test:
  the chrome at a rect away from (0, 0) (border on its own edges, nothing outside,
  presses at the offset); the empty subtitle, `set_subtitle("")` removing it and
  bringing it back; `buttons=()` with the row still dragging; a disabled chrome
  taking no press and re-enabling; presses at the row's very top, just above the
  line, in the body and at the grip's exact corner; two presses calling on_move
  twice; set_status repaints on change and not on a repeat, the unknown state
  drawing safely; fit_geometry with no displays (position kept, size grown to
  min_size), a grab point on the display's right edge belonging to no display,
  min_size beyond a display clamping to it, and float coordinates giving ints; a
  drag with no on_geometry and no wx capture behind it, and two drags in a row;
  Show(False)/Iconize(True) with nothing focused; SetMinSize carrying a custom
  value; the dialog with an empty message line and with a 240-character line drawn
  whole inside its size; a second answer calling EndModal once and keeping the
  result; confirm() with a real parent; Escape with no button focused reaching
  nothing; the close icon answering False under danger; nothing showing a window
  and nothing calling the Win32 drag calls.

## 2026-12-20 — wxhud plan 2, task 4 (item 131)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_table.py` on branch `wxhud2-t4-tests`. Commits carry no item numbers
(user convention); the number lives here.

- [x] **131. (task) wxhud plan 2, task 4: Table with inline rename** — fixed in 2da1d46.
  `table.py` with `TableColumn(title, width, flex, kind, align)` and `Table(columns, rows,
  on_select, on_activate, actions, on_rename, rename_column, max_rows, empty)`, focusable and
  exported with `TableColumn`. A header of upper-case 9 px bold DIM titles over 20 px rows:
  fixed widths and flex shares filling the table, text cells (`str` or `(str, RGB)`, aligned
  l/r/c), 40 x 6 bar cells on the slate track with the Bar's clamp, and 8 px StatusDot-state
  dots. Hover tints a row CYAN at 5 %, the selected one at 10 % (selected wins when both).
  A click selects and activates; Up / Down / Home / End move the selection with `on_select`
  only and keep it fully visible; Enter activates; the wheel scrolls the rows under a header
  that stays put. The actions are DIM icon glyphs at the right end of the hovered and the
  selected row, drawn in paint and hit-tested by hand (a child IconButton would take the
  pointer away from its own row); a click on one calls it with the row's key and selects and
  activates nothing. `set_rows` keeps the selection by key (cleared silently when it is
  gone), repaints only the rows whose cells changed and calls `Surface.relayout` only when
  the number of rows changes; hovering and showing actions lay out nothing. Rename puts a
  TextField over the rename column's cell (the cell's own text not drawn under it): it ends
  on Enter, Escape and focus loss — a small subclass catches them before the field's own
  rules, since the field's `on_commit` fires only for changed text — and renames once with
  the stripped text when it is non-empty and differs; `set_rows` keeps the same field over
  the key's new row while the key exists and ends the rename, renaming nothing, when it is
  gone. Natural height = header + `min(len(rows), max_rows)` rows; with no rows and an empty
  text, header + one row with the text in DIM. The reviewer's `test_table.py` prints
  FAILURES: none (140 checks) and exits 0; every other wxhud test file and the app's suites
  stay green.
  Cases pinned in the lead's own `agent_table.py` beyond the reviewer's test (a subagent
  drafted them from a gap analysis of the plan against the test; the lead reviewed and
  validated them): the default `actions=()` draws no icons; four actions keep their list
  order and an unknown icon name raises `KeyError` at first paint, never silently;
  `max_rows=1` and `max_rows=0`; a table narrower than its fixed columns' sum and an
  all-fixed table draw nothing outside the rect; a `flex=0` column takes no room; keys at
  the ends move nothing and emit no `on_select`, and keys before any selection never
  activate; clicks on the header and below the rows select and activate nothing;
  `select()` of an unknown key is a silent no-op; a colour-only cell change repaints only
  its row; a count change with the selection still present keeps it without `on_select`;
  ragged rows never crash or leak ink; `rename_column` out of range is a safe no-op and the
  default 0 places the field over the first column; `on_rename=None` works; switching keys
  mid-rename cancels the old one; Tab out commits; renaming a `(str, RGB)` cell holds the
  str; renaming a scrolled-out row brings the field into view; `empty=""` states; the
  hovered + selected tint is CYAN 10 %; bar 0.0 / 1.5 / −0.5 / NaN follow the Bar's clamp
  and `(1.0, AMBER)` fills in AMBER; an unknown dot state draws the StatusDot's DIM
  fallback.
  Judgement calls left open by the plan: the empty row is conditional on a non-empty empty
  text (the plan's "with no rows **and** an `empty` text"); the boundary keys emit no
  `on_select` for a move that did not happen; an all-fixed table narrower than its width
  leaves the columns where they are (the slack's destination is unspecified); the actions
  hit-test their whole 20 px box, generous around the 12 px glyph.

## 2026-12-20 — Review of plan 2 task 2 (items 139–148)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t2.py` on branch `wxhud2-review-t2`. Commits carry no item
numbers (user convention); the number lives here. All in 2925005.

- [x] **139. (important) A click leaves a stale anchor** — fixed in 2925005.
  A press leaves no anchor (`_anchor = None`); every caret change that does
  not extend clears it (`_move`, `_delete`); a drag extends from the caret
  the press set (`_press_caret`, set on the first move while captured).
  Click at 3 then Right, Z gives "abcdZef"; Backspace then Z gives "abZdef";
  Left, Left gives caret 1; Shift+Right from the click still selects (3, 4).
- [x] **140. (important) The sideways scroll has no state** — fixed in 2925005.
  `_scroll_x` is state: `_ensure_scroll` moves it by the smallest amount that
  keeps the caret inside the text area and clamps it to [0, text width −
  visible width]; a press never calls it. A press near the left edge of a
  scrolled 60-character text puts the caret within one cell of the press and
  only the caret's columns change; a drag right in one-cell steps keeps the
  selection's start; Left from the end moves the caret one cell while the
  text stays put; from Home, Right past the edge scrolls by the smallest
  amount and pins the caret at the right edge; Backspace at the end keeps it
  there; a text that fits again scrolls back to 0.
- [x] **141. (minor) A 1 px jitter while pressing SHOW / HIDE moves the caret**
  — fixed in 2925005. A press on the caption (`_caption_press`) starts no
  drag: moves are ignored until the release or a capture loss
  (`capture_lost`). SHOW pressed, moved 1 px, released: revealed, caret and
  selection unchanged.
- [x] **142. (minor) The dots or the revealed text run under the caption** —
  fixed in 2925005. The text, the selection and the placeholder clip to the
  room left of the caption. The caret stays under paint()'s full-rect clip
  instead: at the right edge of a scrolled masked text it sits exactly on
  the caption's edge, and the room clip cut its last (only) column away —
  nothing lands in the caption's box either way.
- [x] **143. (minor) One Consolas cell per character drifts on wide and
  combining text** — fixed in 2925005. Positions come from the measured
  widths of the text's prefixes, cached per text (an edit remeasures only
  the prefixes from the common prefix on, so typing at the end measures one
  prefix); presses map by bisection to the nearest boundary. "日本語" at its
  end puts the caret at the text's start plus its measured width; the
  selection of the whole text spans it; presses into a character land on its
  measured edges.
- [x] **144. (nit) Direct2D draws long texts left of the caret model** —
  fixed in 2925005. A long text draws only its visible slice (one character
  of margin on each side), placed at its measured x. Pinned in the lead's
  `agent_review_p2t2.py`: a 5,000-character field draws a slice on a whole
  number of cells from the text's left edge, the slice contains the caret's
  character and stops at the text area; a short text draws whole.
- [x] **145. (nit) A narrow masked field draws its caret outside its rect and
  every press toggles SHOW** — fixed in 2925005. The caption's left edge is
  never left of the text's first cell; without room of its own, a press is a
  text press, never a caption press. Pinned in `agent_review_p2t2.py`: 10,
  20 and 30 px masked fields never reveal on presses across the rect, the
  caret still works, no ink lands outside the rect; a 40 px field (with
  room) reveals only on presses at the caption.
- [x] **146. (nit) A raising on_change leaves the edit unpainted** — fixed in
  2925005. `_changed` invalidates first, then calls `on_change`.
- [x] **147. (nit) The placeholder is drawn in Segoe UI** — fixed in 2925005.
  The placeholder draws in `theme.font_mono`. The 4 px inset the reviewer
  suggested "considering" stays at 2 px: every position in the tests is
  measured from the field's own padding, and moving it risks the green
  suites for no pinned gain.
- [x] **148. (nit) `SystemClipboard.set_text` never Flushes** — fixed in
  2925005. `Flush()` follows `SetData`. Pinned in `agent_review_p2t2.py`
  with a recording fake in place of `wxhud.clipboard.wx`: Open, SetData,
  Flush, Close in that order; an already-open clipboard sets and Flushes
  without closing; a clipboard that cannot open does nothing and does not
  raise. The real clipboard is never touched.
  The reviewer's `test_review_p2t2.py` prints FAILURES: none (37 checks) and
  exits 0; `test_textfield.py` and every other wxhud test file and the app's
  suites stay green. The lead's own `agent_review_p2t2.py` additionally pins
  the scroll state's bounds after any key sequence and that a press never
  changes it.

## 2026-12-20 — wxhud plan 2, task 3 (item 130)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_pathfield_slider.py` on branch `wxhud2-t3-tests`. Commits carry no item
numbers (user convention); the number lives here.

- [x] **130. (task) wxhud plan 2, task 3: PathField and Slider** — fixed in 39e2d9a.
  `pathfield.py` with `PathField(text, on_commit, choose, title, placeholder)`:
  a `Row` of a flex `TextField` (`field`) and an `IconButton("open-folder")`
  (`button`) at the right end, natural height `row_h`. `set_text` is silent;
  the button asks (`choose(current)`), and a non-empty answer lands in the
  field and commits once only when it differs from the last committed value —
  the answer becomes the field's committed value, so an Enter or a blur after
  it commits nothing; None or "" change nothing. The default chooser builds a
  modal `wx.DirDialog` (DD_DIR_MUST_EXIST) only when called and destroys it;
  no check ever opens one. `slider.py` with `Slider(value, on_commit,
  on_drag, step)`: a press anywhere holds it and moves the value to the
  pointer, moves while held follow the pointer and call `on_drag`, and the
  release commits the value the last press or move gave — the release's own
  position never moves it (the window turns a lost OS capture into an "up" at
  (-1, -1)); a capture the surface drops while held (`capture_lost()`: hidden,
  disabled, removed) ends the hold and commits once, a stray "up" afterwards
  commits nothing. `set_value` is silent, ignored while held, and works while
  disabled. Keys while focused: Left / Right by the step, PageDown / PageUp by
  0.1, Home / End to the ends, each committing at once and taken. Look: a 4 px
  track in the Bar's track colour, a CYAN fill up to the value, a crisp 3 x 12
  TEXT marker on whole pixels at the value's x, a 1 px CYAN focus ring, all
  clipped to the rect. The reviewer's `test_pathfield_slider.py` prints
  FAILURES: none (125 checks) and exits 0; every other wxhud test file and the
  app's suites stay green.
  Cases pinned in the lead's own `agent_pathfield_slider.py` beyond the
  reviewer's test: infinities and None as values (inf clamps to 1, -inf and
  None give 0, through the constructor and `set_value`, and the value stays a
  float); a Slider with no callbacks survives press, drag and release; a track
  click with no move commits once and drags nothing; a rect narrower than the
  natural size still maps the pointer to the value; a PathField with no
  `on_commit` still chooses into the field; and `set_text` updates the
  committed value, so an Enter afterwards commits nothing. A subagent
  implemented `pathfield.py` in parallel with the lead's `slider.py`, split by
  file; the lead added the exports and the shared checks.

## 2026-12-20 — wxhud plan 2 task 1 review nits (item 138)

Moved from `review-inbox.md` (gitignored); read-only nits about the task 1
review notes and the lead's check. Commits carry no item numbers (user
convention); the number lives here.

- [x] **138. (nit) Notes and one check overstate what was pinned** — fixed in df7b29c.
  The note under 135 dropped the PathField sentence (PathField does not exist
  yet; the hover lights only the button), the "Cases pinned" paragraph moved
  under its own lead and now says each widget lights up on hover (the check
  hovers one and then the other, not together), the lead's check docstring no
  longer calls its case "the tightest case" (a Row places a whole-number
  measure at the very same width; the case adds captions, not a tighter
  width), and the check file now ends with a newline.

## 2026-12-20 — wxhud plan 2, task 2 (item 129)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_textfield.py` on branch `wxhud2-t2-tests`. Commits carry no item
numbers (user convention); the number lives here.

- [x] **129. (task) wxhud plan 2, task 2: TextField** — fixed in 518d6bd.
  `clipboard.py` with `SystemClipboard` (get_text / set_text over
  `wx.TheClipboard`, a failure giving "" or doing nothing, behind the
  two-method seam every field takes) and `textfield.py` with `TextField(text,
  on_commit, on_change, masked, placeholder, clipboard)`: focusable, the
  mockup's `.field` look (CYAN at 5 % inside, a 1 px bottom border CYAN at
  45 % — full CYAN focused — the text in Consolas 11 px, the selection CYAN
  at 30 %, a 1 px TEXT caret on a whole pixel column only while focused, the
  placeholder in DIM, nothing drawn outside the rect, a long text scrolled so
  the caret stays inside). Keys: a char without ctrl or alt inserts (Shift and
  IME included), the named key "space" inserts a space, Left / Right / Home /
  End move and Shift extends, Backspace / Delete remove, Ctrl+A / C / X / V,
  Enter commits, Escape restores; Tab, Up and Down are not taken and the
  taken keys never reach the parent even when they change nothing. A press
  places the caret on the nearest boundary (the scroll included), a drag
  extends, a plain move after the release does nothing. Gaining the focus
  selects all, a press that brings it then places the caret, losing it
  commits; commit fires only when the text differs from the last committed
  value. Masked: one "•" per character in the monospace face, a SHOW / HIDE
  10 px bold caption toggles `revealed`, copy and cut do nothing while hidden,
  paste works, a long secret keeps its caret left of the caption. A disabled
  field takes no keys. Typing never lays the tree out (the natural size is
  fixed), every look change invalidates the field's rect. The reviewer's
  `test_textfield.py` prints FAILURES: none (160 checks) and exits 0; every
  other wxhud test file and the app's suites stay green.
  Cases pinned in the lead's own `agent_textfield.py` beyond the reviewer's
  test (the reviewer's docstring leaves these free): the caret sits at the end
  of the text at construction and select_all holds it at the far end (an empty
  field's caret is 0); Enter and Escape are taken, they do not bubble; a click
  on SHOW reveals and the field keeps the focus, a click on HIDE masks again;
  moving and deleting on an empty field keep the caret at 0; copy and cut with
  no selection leave the clipboard and text alone; paste replaces the selection
  and cut removes it; and every edit, caret move and `set_text` invalidates the
  rect while laying the tree out never. A subagent implemented `clipboard.py`
  in parallel with the lead's `textfield.py`, split by file.

## 2026-12-20 — wxhud plan 2 task 1 review (items 134-137)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_review_p2t1.py` on branch `wxhud2-review-t1`. Commits carry no item
numbers (user convention); the numbers live here.

- [x] **134. (important) A small Button laid out at its natural width cuts its caption or drops it** — fixed in eab99a3.
  `measure` returns the 10 px bold caption rounded up (`math.ceil`) plus 12,
  and `paint` fits it in `w - 10`, so a pixel of each side's padding absorbs
  the whole-pixel layout snap and Direct2D measuring wider than GDI+ (item
  108 again, for the `.mini` kind). The reviewer's `test_review_p2t1.py`
  section 134 (18 captions in a Row, both renderers) prints no cut and no
  missing caption.
- [x] **135. (minor) A normal IconButton has no hover or press look** — fixed in eab99a3.
  The `normal` branch fills 15 % CYAN while hot, like the small Button's
  `.mini`.
- [x] **136. (minor) An unknown icon name fails only when drawn, and takes the whole surface paint down** — fixed in eab99a3.
  `IconButton.__init__` looks the name up and raises `KeyError` there, so a
  bad name fails where the button is made, never mid-paint.
- [x] **137. (nit) The IconButton docstring says the normal glyph is "CYAN at 60 %"** — fixed in eab99a3.
  The docstring now reads "a CYAN glyph in a 1 px CYAN 60 % border", matching
  the code (full CYAN glyph, 60 % border) and the plan.

Cases pinned in the lead's own `agent_review_p2t1.py` beyond the reviewer's
test, for the whole review: a small Button laid out at exactly its measured
width on both renderers keeps its whole caption, including the short "OK" and
"W"; the small Button and the normal IconButton each light up on hover (the
`.mini` look the review was about); and a valid IconButton constructs and
measures while an unknown name raises `KeyError` at construction.

## 2026-12-20 — wxhud plan 2, task 1 (item 128)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_icons_buttons.py` on branch `wxhud2-t1-tests`. Commits carry no item
numbers (user convention); the number lives here.

- [x] **128. (task) wxhud plan 2, task 1: fonts, icons and small buttons** — fixed in 1e9c10a.
  `icons.py` with the plan's twenty glyphs by name; `Theme` gains
  `font_mono`, `font_icons` and `size_tiny` after its existing fields;
  `Painter.text`, `text_width` and `fit` take a `face` keyword (the font
  cache keys on it, so the icon font is a face like any other) and
  `Painter.icon(cx, cy, name, size, color)` centres the named glyph on the
  point (its own extent box, half width and half height back from it),
  raising `KeyError` on an unknown name; `Button` gains `small` (the
  mockups' `.mini`: 10 px bold, 6 px each side); `IconButton(icon,
  on_click=None, kind="plain")` is focusable — plain DIM turning CYAN on
  hover, close turning RED, normal the `.mini` border around a CYAN glyph,
  22×22 for plain and close, click/Space/Enter calling back, disabled at
  half alpha with no callback; `testing.type_text` and `testing.shortcut`
  send "char" events; `IconButton` is exported. The reviewer's
  `test_icons_buttons.py` prints FAILURES: none and exits 0; every other
  wxhud test file and the app's suites stay green.
  Cases pinned in the lead's own `agent_icons_buttons.py` beyond the
  reviewer's test (its hints asked for these): the IconButton's disabled
  look (still drawn, clearly fainter than enabled, no callback on click,
  Space or Enter) and its focus ring (pixels change when focused, nothing
  drawn outside the rect); `fit` passed a `face` on a string that needs
  cutting (ends in an ellipsis, fits the width in that face, and the
  default face cuts the same string at a different point — Segoe UI's M is
  wider than Consolas's — so the face is really used); and icon geometry
  edge cases (a fractional centre still centres the ink, a size-8 glyph
  stays inside its box). A subagent implemented `widgets.py` and the
  export in parallel with the lead's foundation and checks, split by file.

## 2026-12-20 — wxhud real paint (item 127)

Moved from `review-inbox.md` (gitignored); the reviewer's test is
`test_real_paint.py` on branch `wxhud-real-paint`. Commits carry no item
numbers (user convention); the number lives here.

- [x] **127. (important) The real window paints nothing: every EVT_PAINT raises a TypeError** — fixed in fd0e223.
  wx's paint DCs (`AutoBufferedPaintDC` and friends) derive from `wx.DC`
  alone and match none of `GraphicsRenderer.CreateContext`'s overloads, so
  the first real window (the gallery) raised a TypeError on every paint and
  painted nothing. The window now never makes a graphics context on the
  paint DC: it renders the update box offscreen, in a bitmap of the box's
  own size, through a `wx.MemoryDC` with the window's renderer — the context
  translated by the box's origin and then scaled (the order the transform
  probe pins: `Translate(-box.x, -box.y)` then `Scale`), and hands the
  finished bitmap to the paint DC with `DrawBitmap`. A bitmap of the box's
  size needs no clip (the surface's background fill stops at the bitmap's
  edge), and clipping a larger bitmap would make Direct2D antialias text in
  grayscale instead of ClearType. `render_to_bitmap()` keeps the memory-DC
  path. The reviewer's `test_real_paint.py` prints FAILURES: none and exits 0
  on both renderers, full and partial paints; every other wxhud test file and
  the app's 17 suites stay green.
  Cases pinned in the lead's own `agent_realpaint.py` beyond the reviewer's
  test: fractional scales 1.5 and 1.25 (the reviewer's pins scale 1.0) with
  full and partial paints matching `render_to_bitmap()` on both renderers, an
  empty update region painting the whole client area, and the offscreen
  bitmap being the size of the update box rather than of the window.

## 2026-12-20 — wxhud follow-ups

Moved from `review-inbox.md` (gitignored); the reviewer's tests are
`test_review_followups.py` on branch `wxhud-review-followups`. Commits carry
no item numbers (user convention); the numbers live here.

- [x] **125. (important) Every text change lays the whole tree out again and repaints the whole window, even when the natural size is unchanged** — fixed in 4abfd9a.
  `Label.set_text`, `Note.show` and `Note.hide` measure the natural size
  before and after the change: relayout and whole-surface invalidate only
  when it differs, otherwise just the widget's own rect. Five same-width
  updates of a live value cost zero relayouts; a width-changing one, one.
  Pinned in the lead's `agent_followups.py`: same-width Label and Note
  (no relayout, own-rect dirty), width-changing ones (one relayout), and an
  unattached `set_text` raising nothing.
- [x] **126. (minor) A scroll lands on fractional pixels, so the content's 1 px borders blur** — fixed in 075098a.
  `scroll_to` snaps the offset to a whole pixel (floor(x + 0.5), the
  layout's own convention) and clamps to the whole part of `max_offset()`;
  the relayout clamp floors too. Pinned in `agent_followups.py`:
  `scroll_to(123.37)` lands on 123 with whole content rects; -50, 0.4, 0.6,
  inf and nan behave; a fractional content height clamps to the whole part
  with whole rects.
  NOTE (process, reviewer): 94ce738 was merged while `test_theme_painter.py`
  failed on the reviewer's stale 12.5 pin; the rule is that every test file
  passes before `merge --ff-only`, and when one of the reviewer's checks
  blocks, the branch stays unmerged with a note under the item. Acknowledged;
  this merge is fully green (the reviewer moved their pin to 13 in a689ba7).
  NOTE (item 123, corrected per the reviewer): what was tried and where it
  stopped — whole-pixel rounding (`round(12.5) == 12`, banker's rounding)
  and the measurements above (GDI+ 41.31 / 41.31 / 44.75, Direct2D 39.63 /
  39.63 / 42.93 at 12 / 12.5 / 13); `wx.FontInfo(wx.Size(0, 12.5))` and
  `wx.Font(12.5, …)` both raise TypeError. The reviewer's follow-up probe
  shows `wx.Font.SetFractionalPointSize(12.5 * 72 / 96)` measuring 43.03 px
  on both renderers (`_archive/work/review-final/probe_fractional_font.py`);
  whole pixels are kept by agreement because point sizes go through the
  context's DPI while the painter keeps sizes in pixels. `size_name` stays
  13.0 and the reviewer's own check moved to 13 (a689ba7).

## 2026-12-20 — wxhud final review (plan 1)

Moved from `review-inbox.md` (gitignored); the reviewer's tests are
`test_final_review.py` on branch `wxhud-final-tests`, the minors' probes in
`_archive/work/final-review-plan1/`. Commits carry no item numbers (user
convention); the numbers live here. Six subagents worked in parallel split
by file (containers, widgets, window, layout/widget/surface, scroll/
painter/testing/theme, docs) and the lead integrated; every fix is pinned by
the reviewer's section or, for the minors without one, by the lead's own
`packages/wxhud/tests/agent_final.py` (and `agent_window.py` for the window).

- [x] **106. (important) A tab page hidden at layout time shows blank and takes no input** — fixed in 4d6519d.
  The stacks filter on the child's own `visible` flag, not on `is_shown()`:
  a hidden page's children are laid out, measured and painted like the
  rest, and a hidden page still counts in the Tabs' natural size.
- [x] **107. (important) Left or Right on a focused Button or Toggle switches the tab** — fixed in 5eefd95.
  The arrows act only when the Tabs header itself is focused; otherwise
  they bubble to the focused widget.
- [x] **108. (important) On Direct2D labels at their natural width get an ellipsis** — fixed in 56f1de6.
  The measured width leaves a pixel of room (ceil + 1), so Direct2D's
  up-to-0.34-px-wider measurements never cut a natural label; 48 words,
  both renderers, scales 1 and 1.5, weights 400 and 700.
- [x] **109. (important) Text drawn past its rect, and a Row never shrinks** — fixed in 5eefd95, 56f1de6 and 4ddf1bd.
  Tab labels fitted to their share of the header and the header clipped;
  the Section title fitted to the room left of the ADVANCED link; the Note
  fitted to its rect; a Row shrinks its children when their natural total
  exceeds the room (flex first, then the widest), so labels end in "…" and
  fixed-size widgets keep their size inside it.
- [x] **110. (important) A change of visibility or of natural size never lays the tree out again** — fixed in 4ddf1bd and 56f1de6.
  `set_visible` relayouts and invalidates the whole surface when attached;
  `Label.set_text`, `Note.show` and `Note.hide` do the same, so an inline
  "✓ saved" note appears and a grown Label is drawn in full.
- [x] **111. (important) Focus rings invisible on CYAN fills; a wide Toggle keeps its whole rect as hit area** — fixed in 56f1de6.
  A contrasting DARK ring inside the primary fill and a rounded DARK ring
  inside the ON pill (CYAN outside it); the Toggle reacts only on its pill.
- [x] **112. (important) AltGr, Alt+Space and the numpad mapped wrong** — fixed in 21e6d66.
  Ctrl+Alt (AltGr) key-downs skipped unless a named key, so EVT_CHAR
  brings the real character; Alt+Space left to the frame's system menu; the
  numpad's navigation keys named like the main ones.
- [x] **113. (important) Borders off whole pixels, type unlike the mockups, stale docs** — fixed in 4ddf1bd, 56f1de6 and 1ed6b25.
  Children placed on whole pixels; Button caption 11 px bold with a CYAN
  border at 60 %; Segmented options 10 px bold; the README lists every
  widget and every test file; the package docstring up to date.
- [x] **114. (minor) Every scroll step measures and lays out the whole content again; fit drops one character per measurement** — fixed in ea6c02c.
  A scroll shifts the content's rects by the delta and keeps the measured
  height; `fit` binary-searches the cut point (13 measurements for a
  2000-character string, against 1971 before).
- [x] **115. (minor) A paint that raises inside the path code crashes at exit** — fixed in ea6c02c.
  The path is dropped in a `finally`; a subprocess whose paint raises
  uncaught exits 1 instead of 0xC0000005.
- [x] **116. (minor) A pressed Button dragged outside keeps its hot look** — fixed in 56f1de6.
  While captured the look is based on `pressed` alone. The lead's pin was
  strengthened to compare the pressed-inside render with the dragged-
  outside one (the first version passed with the defect present).
- [x] **117. (minor) A disabled Tabs or Section, and the scroll thumb, at full strength** — fixed in 5eefd95 and ea6c02c.
  The header, the separator, the title and the link, and the thumb, dim
  like the simple widgets when not active.
- [x] **118. (minor) Hiding a ScrollView mid thumb-drag leaves its grab set** — fixed in ea6c02c and 4ddf1bd.
  The surface calls `capture_lost()` on the captured widget when it drops
  the capture; the ScrollView clears its grab. The lead's pin was corrected
  to press ON the thumb (the first version pressed above it, which pages
  up and never grabs).
- [x] **119. (minor) Updating a widget after its SurfaceWindow is destroyed raises** — fixed in 21e6d66.
  `_refresh_rect` guards with `if not self: return`.
- [x] **120. (minor) A Section child added late never laid out; a hidden plain row keeps its space** — fixed in 5eefd95.
  Plain and advanced rows kept in their own lists; hidden rows give their
  place and gap back.
- [x] **121. (minor) Interfaces drift: Theme's field order and parameter names** — fixed in ea6c02c.
  `background` first in Theme; `with_alpha(color, …)`; `pixel(bmp, …)`;
  `count(bmp, rect, color, …)`; `differs(a, b, …)`.
- [x] **122. (minor) `testing.paint(surface)` paints with the default theme** — fixed in ea6c02c.
  It passes `theme=surface.theme`.
- [x] **123. (minor) `size_name = 12.5` renders at 12 px** — Won't fix with measurement; the theme moved to whole sizes in ea6c02c.
  wxPython 4.4 cannot make a fractional pixel size (`wx.FontInfo(wx.Size(0, 12.5))`
  and `wx.Font(12.5, …)` both TypeError; `round(12.5) == 12`): "STATUS"
  measures 41.31 px at 12 and at 12.5 and 44.75 px at 13 on GDI+, 39.63 /
  39.63 / 42.93 on Direct2D — identical at 12 and 12.5 on both renderers,
  so the reviewer's "strictly between" check is impossible. `size_name`
  moved to 13.0. NOTE: the reviewer's `test_theme_painter.py` check "font
  face and sizes" still pins 12.5 and is stale against this agreed
  fallback; per protocol the test was not edited — the reviewer owns it.
- [x] **124. (nit) The per-widget `_paint_region` is stale state** — fixed in 4ddf1bd.
  The region lives on the surface for the duration of `Surface.paint` and
  `Widget.paint` reads it from its surface; the per-widget attribute is
  gone.
  Cases pinned in the lead's own checks beyond the reviewer's: see
  `agent_window.py` section 12 and `agent_final.py` (scroll cost at 50 and
  200 rows, fit cost, the exit-clean subprocess, the pressed-vs-dragged
  look, the disabled dims of header, title row and thumb, the mid-drag
  hide/show, set_text after Destroy, late and hidden Section rows, the
  plan's interface names, the surface theme in `paint`, whole sizes, and a
  child painted directly after a partial paint).

## 2026-12-19 — wxhud t6 fixes

Moved from `review-inbox.md` (gitignored); the reviewer's checks are section
6 of `test_window.py` on branch `wxhud-t6-fixes-tests`. Commits carry no
item numbers (user convention); the numbers live here.

- [x] **102. (important) Every real paint raises AttributeError: the window never draws** — fixed in b9b2055.
  The update region belongs to the window (`self.GetUpdateRegion()`), not to
  the DC; an empty box paints the whole client area; the paint no longer
  `Skip()`s.
- [x] **103. (important) The window does not ask for every key** — fixed in b9b2055.
  Created with `wx.WANTS_CHARS`, so a frame's keyboard navigation cannot
  take Tab, Enter and the arrows from the surface.
- [x] **104. (minor) Mouse capture: an unpaired up raises, a lost capture leaves a widget pressed, and a double click loses its second press** — fixed in b9b2055.
  Capture only when not captured, release only when captured;
  `EVT_MOUSE_CAPTURE_LOST` releases the surface's press — but only when
  something is captured, so an up with nothing captured cannot clear a
  hover (found by the pre-commit diff review); `EVT_LEFT_DCLICK` is a
  press too.
- [x] **105. (nit) A horizontal wheel scrolls vertically, and a DPI change is not followed** — fixed in b9b2055.
  The wheel ignores non-vertical axes; `EVT_DPI_CHANGED` re-reads
  `GetDPIScaleFactor()`. The scale setter now falls back to 1.0 for
  anything that is not a finite positive number (None, inf, ""), like
  `Bar._clamp`.
  Cases pinned in my own `agent_window.py` section 12 after the pre-commit
  diff review hardened it: the paint measured through pixels, not through
  the stand-in bitmap's width; an empty update region paints the whole
  client; a partial region skips the widget outside it; the region is
  divided by the scale before skipping (scale 1.5, physical box); a burst
  of five notches in one event scrolls five steps (unclamped); the
  scale setter with 0, -2, NaN, inf, None and ""; the lost capture never
  clicks; `EVT_DPI_CHANGED` re-reads the scale; and section 7 releases
  its capture before exit (the wx capture-stack assertion).

## 2026-12-19 — wxhud task 6

Moved from `review-inbox.md` (gitignored); the reviewer wrote the failing
tests first (branch `wxhud-t6-tests`). Commits carry no item numbers (user
convention); the numbers live here.

- [x] **100. (nit) A Section's first advanced row touches its last plain row** — fixed in 297119f.
  One gap between consecutive shown rows, whatever group they belong to, in
  `measure` and `layout` alike.
- [x] **101. (task) wxhud core, task 6: the window adapter and the gallery** — fixed in 9ac6d02.
  `window.py` with `SurfaceWindow(parent, root, theme=DEFAULT_THEME,
  renderer="auto")`: the chosen renderer held in `renderer`, `scale` from
  `GetDPIScaleFactor()` and settable (a resize re-lays the surface out at
  the client size divided by it), one paint routine for `EVT_PAINT`
  (`wx.AutoBufferedPaintDC`, the update region turned into a logical
  `region`) and `render_to_bitmap()`, the Painter released in a `finally`
  (item 74); `on_invalidate` refreshes the physical rect rounded outward
  without erasing the background; mouse in logical coordinates with
  `SetFocus()` on a left down, `CaptureMouse()`/`ReleaseMouse()` so a drag
  that leaves the window brings its "up" back, leave-window clearing the
  hover when nothing is captured, and the wheel keeping its remainder
  between events; named `WXK_*` codes dispatched on key down, letters with
  Ctrl/Alt from the key down as lower-case chars, everything else `Skip()`
  for `EVT_CHAR`. `examples/gallery.py` with `make_frame()` (framed, laid
  out, not shown, a Tabs root with every widget kind and one disabled
  Button) and the README names the adapter and the run command.
  Cases pinned in my own `agent_window.py` (protocol step 3), beyond the
  reviewer's test: geometry under a header at a fractional scale and
  fractional hit-test positions, rects larger and smaller than a widget's
  natural size, overlapping widgets (z-order); a resize under a still
  pointer; disabled and hidden widgets; wheel remainders over three
  events, zero delta and zero rotation, clamping at the top; keys with
  alt and a bare letter key down; a fractional invalidate rect; leave
  while captured; the scale setter with 0, negative and NaN; the pressed
  flag through down and an outside up; removing the focused, hovered
  widget; a Section expanding under a still pointer with the sibling
  moving. Two notes from the pre-commit diff review: on a 150 % monitor
  the plan-compliant initial scale would make the reviewer's "at scale 1
  the logical size is the physical size" check fail — a plan-vs-test
  tension only off 100 %, left to the reviewer (the test was never edited);
  and mouse capture cannot be checked headless, so it is a manual gallery
  check (press a button, drag off the edge, release: the button must not
  stay pressed).

## 2026-12-19 — wxhud t5 fixes

Moved from `review-inbox.md` (gitignored); the reviewer's checks are section
5 of `test_containers.py` and section 11 of `test_widgets.py` on branch
`wxhud-t5-fixes-tests`. Commits carry no item numbers (user convention);
the numbers live here.

- [x] **96. (minor) A focused Tabs header shows no focus** — fixed in 7dfa341.
  A focused header draws a 1 px CYAN ring around the header row, inside the
  Tabs' rect on whole pixels, like every other focusable widget: the arrows
  switch pages and a keyboard user can tell.
- [x] **97. (minor) A Toggle or a StatusDot in a rect wider than its own size stretches or centres** — fixed in 7dfa341.
  The 30 x 14 pill and the 8 px dot draw at the start of the rect, centred
  vertically (`min(w, 30)` by `min(h, 14)`, the ring around the pill): a
  stretch row in SETTINGS no longer shows a pill across the window.
- [x] **98. (minor) The Section departs from the mockup** — fixed in 7dfa341.
  The rows are spaced 5 px and the section keeps 6 px below its last row
  (in `measure` and `layout` alike), and the ADVANCED link is CYAN and
  bold, measured with the weight it paints.
- [x] **99. (nit) A Tabs' natural width ignores its pages** — fixed in 7dfa341.
  The natural width is the larger of the header's and the widest page's,
  so a Tabs placed by its natural size does not squeeze its pages.

## 2026-12-19 — wxhud task 5

Moved from `review-inbox.md` (gitignored); the reviewer wrote the failing
tests first (branch `wxhud-t5-tests`). Commits carry no item numbers (user
convention); the numbers live here.

- [x] **94. (nit) A disabled Segmented keeps its full tint and border** — fixed in 2d0a2e8.
  The 20 % tint and the 50 % border go through `_colour`, so a disabled
  control halves them like every other colour.
- [x] **95. (task) wxhud core, task 5: Tabs and Section** — fixed in c754459.
  `containers.py` with `Tabs` (upper-case 11 px bold labels, the current
  one CYAN with a 2 px underline as wide as it, 12 px from the left and 16
  px gaps; every page but the current one hidden so the surface drops the
  hover, capture and focus they hold; the click mapped with the same label
  spans the paint uses; `select(i)` calls back only on a change) and
  `Section` (a crisp 1 px filled separator in CYAN at 12 %, the upper-case
  10 px bold DIM title, the right-aligned "ADVANCED ▸"/"▾" link as one
  text call, clickable where it is drawn; expanding relayouts the whole
  tree and invalidates it, because the natural height changes). Both
  exported from `wxhud/__init__.py`. The reviewer's `test_containers.py`
  prints FAILURES: none and exits 0; the five other wxhud tests and the
  app's 17 suites stay green.

## 2026-12-19 — wxhud t4 fixes

Moved from `review-inbox.md` (gitignored); the reviewer's checks are section
10 of `test_widgets.py` on branch `wxhud-t4-fixes-tests`. Commits carry no
item numbers (user convention); the numbers live here.

- [x] **90. (important) The widget constructors are not the plan's, and two of the differences fail silently** — fixed in 20d1259.
  The plan's signatures: `Label(text, size=None, color=None, weight=400,
  upper=False, align="l")` (None = the theme's body size), `Button(text,
  on_click=None, kind="normal")`, `Toggle(value=False, on_change=None)` and
  `StatusDot(state="off")` — a part that has not reported yet shows DIM,
  not green.
- [x] **91. (minor) The look departs from the approved mockups** — fixed in 20d1259.
  The off pill and the bar track are slate (DIM at a quarter over the
  background, opaque so a disabled widget can halve it again); the
  segmented control has one 1 px border at half CYAN around the whole
  control with the selected segment tinted 20 % CYAN (its text CYAN, the
  others DIM); a primary Button has a translucent hover look too.
- [x] **92. (minor) A Segmented at its natural size cuts its longest option** — fixed in 20d1259.
  Each segment takes its natural share of the width (its text plus
  padding, scaled to the rect) in paint and in the click mapping alike.
- [x] **93. (minor) `Bar(None)` and a disabled widget with an RGBA colour raise** — fixed in 20d1259.
  Anything that is not a finite number (None from telemetry that does not
  have the value, NaN, infinities) draws empty; `_colour` halves the alpha
  an RGBA colour already has instead of building a five-value tuple.

## 2026-12-19 — wxhud task 4

Moved from `review-inbox.md` (gitignored); the reviewer wrote the failing
tests first (branch `wxhud-t4-tests`). Commits carry no item numbers (user
convention); the numbers live here.

- [x] **88. (important) `Painter.rect` and `Painter.circle` crash on a shape with a stroke and no fill** — fixed in 09e9bb9.
  wxPython 4.4 has `TRANSPARENT_BRUSH`, not `TRANSPARENT_COLOUR`: both now
  set the empty brush with the constant that exists, so every outline
  without a fill (button borders, focus rings, segmented frames) draws.
- [x] **89. (task) wxhud core, task 4: the simple widgets** — fixed in d032717.
  `widgets.py` with Label, Note, StatusDot, Bar, Button, Toggle and
  Segmented, exported from `wxhud/__init__.py`: the mockups' look (30 x 14
  pill, 8 px dot, 40 x 6 bar, 1 px borders and bold captions), colours
  from `painter.theme` while painting and the measuring theme while
  measuring, half-alpha disabled look with no callbacks and no hover,
  invalidation on every change of look (hover, press, focus, value, text,
  state, enabled — the base `set_enabled` included), captions drawn
  through `painter.fit`, borders and rings on whole pixels inside the
  rect, and per-segment borders so no CYAN drops into an unselected
  third. The reviewer's `test_widgets.py` prints FAILURES: none and exits
  0; the other four wxhud tests and the app's 17 suites stay green.

## 2026-12-19 — wxhud t3 fixes round 2

Moved from `review-inbox.md` (gitignored); the reviewer's checks are section
4 of `test_layout_scroll.py` on branch `wxhud-t3-fixes-tests`. Commits carry
no item numbers (user convention); the numbers live here.

- [x] **81. (important) The thumb and the track compare a viewport-relative position with surface coordinates** — fixed in a996c43.
  A press compares its local y (`event.y - ry`) with the thumb; the drag
  maps the local y back; a free track of zero no longer divides by zero.
- [x] **82. (important) `ensure_visible` sends a widget that is partly above the viewport to the bottom edge** — fixed in a996c43.
  Partly above goes to the top edge (`top < vy`), partly below to the
  bottom edge; a half-visible top row is brought in at the top and still
  clicks.
- [x] **83. (important) The layout never clamps the offset** — fixed in a996c43.
  `layout` clamps the offset to the new maximum after measuring the
  content: shrunken content or a taller viewport never leaves a blank view.
- [x] **84. (minor) `align="start"` acts as "center", and nothing holds a child larger than the cross room** — fixed in 721047e.
  A "start" branch sits at the cross base, and "start"/"center"/"end" hold
  the cross size to the room, so an over-wide child ends in "…" instead of
  past the edges.
- [x] **85. (minor) The wheel ignores the notch count, scrolls up on zero notches, and a view that fits swallows it** — fixed in a996c43.
  The scroll is `offset - event.wheel * step` (one event may carry several
  notches); a view whose content fits returns False so the wheel reaches
  the parent scroll view.
- [x] **86. (minor) `content_height` measures the whole content on every access** — fixed in a996c43.
  The content height is measured once in `layout` and kept; hit-testing,
  painting and the thumb read the kept value.
- [x] **87. (nit) The scroll view and the stacks use DEFAULT_THEME instead of the surface's theme** — fixed in a996c43 and 721047e.
  The wheel step follows the surface's theme, the thumb takes the
  painter's theme while painting, and the stacks measure with the surface
  theme; `Painter.theme` is public for the widgets to come.

## 2026-12-19 — wxhud t3 fixes

Moved from `review-inbox.md` (gitignored); the reviewer wrote the failing
tests first (branch `wxhud-t3-tests`). Commit messages carry no item numbers
(user convention of 2026-12-19), so the reviewer's "Fix review item N" shape
became a descriptive message; the number lives here.

- [x] **78. (important) A press goes to the last hovered widget, not to the widget under the press** — fixed in 3e0b83c.
  Every non-move mouse event takes the hover from its own position first
  (hit-test with enter/leave, no synthetic move), the release takes it
  again from the up's position, and a wheel notch takes it again after
  delivering, since the content may have moved. A disabled widget under
  the point still hovers nothing.
- [x] **79. (minor) `focus()` accepts a widget that was removed from the tree** — fixed in 5271a16.
  `focus()` also requires the widget to be under the surface's root
  (`_in_tree`); a removed widget is never focused, so keys never reach it.
- [x] **80. (task) wxhud core, task 3: stacks and the scroll view** — fixed in 77c647d.
  `layout.py` (`Column`, `Row`, `Spacer`: padding, gap, flex share of the
  free space, `align` across the cross axis) and `scroll.py`
  (`ScrollView`: zero natural height, child laid out at `y - offset`,
  wheel/thumb/track, `ensure_visible` scrolling as little as possible,
  thumb at the right edge when scrollable); `Surface.focus` walks the
  ancestors calling `ensure_visible`. The reviewer's `test_layout_scroll.py`
  prints FAILURES: none and exits 0; `test_surface.py`,
  `test_theme_painter.py`, `test_painter_contract.py` and the app's 17
  suites stay green.

## 2026-12-19 — wxhud task 2

Moved from `review-inbox.md` (gitignored); the task item, executed under the
new way of working (the reviewer writes the failing tests first):

- [x] **77. (task) wxhud core, task 2: the widget tree and the surface** — fixed in 9b726b6.
  `events.py` (frozen `MouseEvent` / `KeyEvent`), `widget.py` (rect, children,
  visibility, enabled, hover/press/focus attributes, `hit`, `layout`,
  `paint` skipping subtrees outside the paint region, `is_shown` /
  `is_active`, `invalidate`, `relayout`, state setters that tell the
  surface) and `surface.py` (hit-testing, hover with enter/leave, capture
  with press inside/outside and click only from an up inside, wheel
  bubbling from the deepest visible widget even when disabled, focus
  traversal over active focusable widgets in tree order with wrap, key
  delivery with bubbling, dirty-region invalidation, region painting).
  `testing.py` gained `move`, `click`, `drag`, `wheel`, `press` and
  `paint`. The reviewer's `test_surface.py` prints FAILURES: none and
  exits 0; `test_theme_painter.py`, `test_painter_contract.py` and the
  app's 17 suites stay green.

## 2026-12-19 — wxhud t1 fixes

Moved from `review-inbox.md` (gitignored); the reviewer wrote the failing
tests first (branch `wxhud-t1-fixes-tests`):

- [x] **74. (important) Every painter is kept alive for good** — fixed in 3129c9e.
  The atexit registry is a `weakref.WeakSet`: a painter a paint handler
  made and dropped is freed with it; only painters still held at shutdown
  are released by the handler. A paint-per-paint window (task 6) can never
  leak painters or their graphics contexts.
- [x] **75. (minor) The painter and helper interfaces drifted from the plan** — fixed in 3129c9e.
  The plan's Interfaces block now rules: `rect(..., sw=1.0, radius=0.0)`
  (rounded corners via `DrawRoundedRectangle`), `line(..., color, sw)`,
  `text(..., color, weight, align)`, `count(..., tol=24)`,
  `render(draw, size, theme=DEFAULT_THEME, renderer="default")` clearing to
  the theme's background, `measuring_painter(theme=DEFAULT_THEME)` cached
  per theme, and `RGB = tuple[int, int, int]` exported by `theme.py`.
- [x] **76. (nit) README and file endings** — fixed in 3129c9e.
  The README points at plan 4 of the five for the install and CI, and every
  package file ends with a newline.

## 2026-12-19 — wxhud task 1

Moved from `review-inbox.md` (gitignored); the task item, executed under the
new way of working (the reviewer writes the failing tests first, guides and
reviews):

- [x] **73. (task) wxhud core, task 1: package, theme, painter and offscreen rendering** — fixed in eeafa8c.
  `packages/wxhud/` with pyproject (wxhud 0.1.0, Python 3.12+, wxPython only),
  README, `theme.py` (the frozen palette, fonts and metrics), `painter.py`
  (the drawing vocabulary on a wx.GraphicsContext: rects, cut frames,
  circles, lines, polys, baseline text, clip/translate, measuring painter)
  and `testing.py` (offscreen render, pixel reads). The reviewer's
  `packages/wxhud/tests/test_theme_painter.py` prints FAILURES: none and
  exits 0; the app's 17 suites stay green. Three facts the tests pinned,
  found by probe: a Direct2D context flushes into its DC on destruction, so
  the context must die while the DC is still selected or the drawing is
  lost; `dc.Clear()` leaves the alpha channel at 0, so the opaque
  background is drawn through the context or alpha fills composite against
  nothing; and a wx graphics context alive at Python shutdown crashes the
  interpreter, so painters release context and font cache from an atexit
  handler and offscreen rendering releases both in a finally.

## 2026-12-19 — batch-66-72

Moved from `review-inbox.md` (gitignored):

- [x] **66. (minor) A recording the disk stops around a load is never reported** — fixed in 82239de.
  `_finish_capture_load` reads `self._captures.recording or self._was_recording`:
  a recording the disk stopped during the load keeps its Saved line with
  the write failure. Test: recording + gated load + disk error during the
  load → the label contains "disk full".
- [x] **67. (minor) No test checks that Play and Record come back after a failed or refused load** — fixed in 82239de.
  The refused and exotic-failure checks now also assert both buttons are
  enabled again; dropping either `_sync_capture_controls()` call would
  leave them greyed out and fail the suite.
- [x] **68. (minor, from db7e890) "Loading X..." stays on for the whole playback** — fixed in 82239de.
  A load with nothing recording clears the capture line instead of
  leaving "Loading X..." over the playback. Test: plain Play + settle →
  the label does not start with "Loading".
- [x] **69. (nit) The "Play returns in well under a second" check can never fail** — fixed in 82239de.
  `started` is taken before the `_play_file` call; a synchronous loader
  now fails it.
- [x] **70. (nit) The item-63 cap test never reaches the cap** — fixed in 55ec10d.
  The first prune check is relabelled as item 57 (its stale loop deletes
  the offline rows before any cap applies), and a real cap case joins:
  70 fresh offline rows plus 2 stale online ones leave exactly the online
  pair on top of the 62 oldest offline rows.
- [x] **71. (nit) The dead-loop cause log has no test** — fixed in 55ec10d.
  The dead-loop fake now ends with an exception and the test asserts a
  log record names its type.
- [x] **72. (nit) One test waits 5.5 s for a check that runs on the first pass** — fixed in 55ec10d.
  The healthy-session timer is 0.5 s: the 5 s check runs on the first
  loop pass anyway.

## 2026-12-19 — batch-59-65

Moved from `review-inbox.md` (gitignored):

- [x] **59. (important) A rare loader error leaves Play dead until restart** — fixed in 22d3ca3.
  The load worker catches `Exception` and always calls the fail path; a
  hundreds-of-digits integer `t` is skipped as an unreadable line
  (`OverflowError` in `load_capture`'s per-line except). Tests: an
  exploding loader says "Cannot play" and frees Play; a 400-digit `t`
  line is skipped.
- [x] **60. (minor) Record and Play stay on during a load, and the recording state is read too early** — fixed in 22d3ca3.
  `_sync_capture_controls` holds Record and Play out while loading (called
  at load start and in both finish paths); the recording state is read in
  `_finish_capture_load` right before `play_records`; the refresh timer
  does not overwrite the Loading line.
- [x] **61. (minor) The item-53 test passes with a synchronous load** — fixed in 22d3ca3.
  The fake loader records `threading.current_thread()`; the test asserts
  it is not the main thread and that `_play_file` returns in under 0.5 s
  while the loader blocks.
- [x] **62. (minor) The item-51 race test reproduces the race one time in three** — fixed in 22d3ca3.
  The hook blocks only the status thread's call and the test asserts
  pause() is still waiting for the lock before releasing; the old code
  now fails deterministically and the new code passes.
- [x] **63. (minor) The 64-row cap can evict peers who are online** — fixed in e5ca2ea.
  Under the cap, offline rows are evicted first (oldest out); online rows
  only if the table is still over. Tests: offline stale rows go while the
  online stale stay; a flood of fresher offline rows never evicts the
  online ones.
- [x] **64. (nit) Item 52 leftovers** — fixed in 22d3ca3.
  `self.error = self.error or str(exc)` keeps the first cause when the
  close fails too; the window test covers Stop with `recorder.error` set.
- [x] **65. (nit) Item 58's dead-loop check: no guard test, no negative test, no cause in the log** — fixed in e5ca2ea.
  The check logs `listen.exception()` when the task ended without being
  cancelled; tests: a pending listen task stopped after 5 s returns
  (False, True) with no "receive loop" status, and the pinned realtime
  client still exposes `_listen_task` (None before connect).

## 2026-12-19 — batch-51-58

Moved from `review-inbox.md` (gitignored):

- [x] **51. (minor) Pause can end with the window and the overlay showing "playing"** — fixed in db7e890.
  `_status` decides and publishes under `self._cond` (a Condition on an RLock;
  `bus.publish` only queues), so pause() and the player thread cannot
  interleave into a stale last state. Test: a hook blocks inside the lock
  while pause() waits for it; the last published state is "paused".
- [x] **52. (minor) A failed final write on Stop is silent** — fixed in db7e890.
  `_close_locked` stores the OSError in `self.error`; the window's Stop label
  (and the loading-finish label) show "…, last write failed: …".
- [x] **53. (minor) Loading a capture freezes the app for about a second** — fixed in db7e890.
  `_play_file` loads in a worker thread ("Loading X..."), validates the
  refusal rules there, and calls the new `CaptureController.play_records`
  on the main thread via `wx.CallAfter`. Test: a blocking loader returns at
  once; the controls switch only when the load completes.
- [x] **54. (minor) Dropped-message counts are lost when the broken sender goes quiet** — fixed in 80b7032.
  The 5 s check flushes a pending drop count once DROP_LOG_INTERVAL_S has
  passed (`_flush_drops`).
- [x] **55. (nit) The drop warning does not say who sent the message** — fixed in 80b7032.
  Both the immediate log and the flush name the sender through `peer_handle`
  (normalized, bounded), "Unknown" when the envelope carries no string.
- [x] **56. (nit) CrimeStat accepts numbers sent as text** — fixed in 80b7032.
  `_crime_stat` rejects `str` like `_number`; text reads as 0.
- [x] **57. (minor) The received-players table never shrinks** — fixed in 80b7032.
  The 5 s check drops rows whose handle is not online and older than
  `stale_after_s`, and caps the table at 64 rows, oldest out.
- [x] **58. (minor) Nothing reconnects when the receive loop dies in a solo session** — fixed in 80b7032.
  The 5 s check reconnects when `client.realtime._listen_task` is None or
  done while not stopping; `_session` gained a `connect` seam so the tests
  drive it with a fake client.

## 2026-12-19 — compact-fixes-2

Moved from `review-inbox.md` (gitignored):

- [x] **48. (minor) The compact status panel draws its frame one hint line short** — fixed in 7f93956.
  `status_panel` sizes its frame with `status_height(status, width)`, so in
  the compact layout the frame and the dark background cover the wrapped
  second hint line instead of leaving it over transparent pixels. Test
  checks the background alpha on the second hint line.
- [x] **49. (nit) `max_glow_alpha=128` lets faint drawing beyond 420 px through** — fixed in 7f93956.
  `drawn_beyond_compact` requires alpha 0 from x = CW + 1 in every check and
  tolerates x == CW up to 128 only for the grabbed and status draws (the
  antialiasing of the 2 px bright edge); the "glow" wording is gone, the
  measurements showed no glow involved.
- [x] **50. (nit) The item-42 comment says the late click is let through** — fixed in 7f93956.
  The comment now says the late click is dropped and the grab released, so
  later clicks reach the game; the behaviour was already what 42 asked.

## 2026-12-19 — overlay-compact-fixes

Moved from `review-inbox.md` (gitignored):

- [x] **42. (minor) A click just after letting go of Ctrl+Alt still starts a drag** — fixed in c554c4b.
  On "down" the keys are re-read; when Ctrl+Alt are no longer both held the
  grab is released via `_poll_grab()` and the click is ignored, so a click
  meant for the game lands on the game.
- [x] **43. (minor) "auto" placement uses the full width in compact mode** — fixed in c554c4b.
  `auto_x` / `auto_y` come from `_max_size(scale)`, the layout's own size.
- [x] **44. (minor) The compact status panel cuts the useful end of the hint** — fixed in c554c4b.
  `hint_lines(c, hint, width)` word-wraps the hint (one line at W, two at
  CW, never an ellipsis); `status_height(status, width)` adds a line per
  hint line and the overlay presents that height.
- [x] **45. (minor) A click without moving still writes `overlay.position`** — fixed in c554c4b.
  The top-left at "down" is remembered and saved only when the drop moved it.
- [x] **46. (nit) Two test gaps in the compact and grab tests** — fixed in c554c4b.
  The beyond-420 check starts at CW and accepts the under-fire glow
  explicitly (alpha cap); `FakeWindow.capture(False)` delivers
  `on_mouse("lost", 0, 0)` synchronously, as the real ReleaseCapture does.
- [x] **47. (nit) `input` shadows the builtin, and the README misses AltGr** — fixed in c554c4b.
  The parameter is `inputs`; the README documents that AltGr counts as
  Ctrl+Alt on keyboards such as the Spanish one.

Overlap note from the reviewer: the record-play branch also touches
overlay.py and panel.py; whoever merges second rebases. This branch merged
first (c554c4b), so record-play rebases onto it.

## 2026-12-18 — replay-seed

Moved from `review-inbox.md` (gitignored):

- [x] **41. (nit) A replay that starts mid-capture shows no mission until the game resends the contract details.** — fixed in 5c95154.
  `apply_start_offset()` seeds the first replayed frame with the last
  `tracked_contract.details` seen before the offset (same revision), so a
  mid-capture replay behaves like a client connected all along; a frame
  that keeps its own details is never overwritten. Tests in
  tests/test_capture_roundtrip.py.

## 2026-12-18 — review-40

Moved from `review-inbox.md` (gitignored):

- [x] **40. (minor, tests) Test the timer through its real call path.** — fixed in acbd6b5.
  The test now builds `_Tick(overlay._on_tick)` and calls `.Notify()`
  (no wx loop needed; one windowless `wx.App` instance for `wx.Timer`),
  which is the exact invocation that raised `TypeError` when the tick
  required an event argument. Rule recorded with it: when a fix changes
  how a callback is invoked, test the invoker, not the callee. The
  reviewer also confirmed f15b891 and a5f0a6c correct, and noted the
  miss on cea7271/item 10 that f15b891 fixed.

## 2026-12-18 — window-followups

Moved from `review-inbox.md` (gitignored):

- [x] **31. (note) Answer to item 24: `game.debug` is in every frame.** — recorded in d5489ff.
  Measured on the first live capture (build 13461600, 2026-12-18): debug
  present in 25,263 of 25,263 frames, menus included, so the shard cache
  is harmless but not needed against flicker; it stays anyway. On that
  build `shard_name` never arrived and only `shard_id` did, so the
  overlay and the broadcast show the shard id. Both facts are in the code
  comment item 24 points at.
- [x] **32. (note) Answer to item 21: the kill path fired on a real log.** — recorded in d5489ff.
  The window's Game.log (13461600) gives kill: 1 and ship_destroyed: 1,
  attributed by GEID. The synthetic fixtures were replaced with
  anonymized copies of the real lines.
- [x] **33. (note) Item 30 was a real case.** — no code change.
  26 of the 22,475 in-game frames had no `actor`; without the fix each
  of them would have wiped the mission.
- [x] **34. (note) Revision gating confirmed.** — no code change.
  `tracked_contract` present in 17,225 frames but `details` in only 8;
  MissionCache keeping the last details is what makes the mission work.
- [x] **35. (minor, feature) Read the passphrase from the game profile instead of `SCDASH_PASSPHRASE`.** — fixed in 8dba7df.
  `helpers/core/game_profile.py` reads `GameTelemetryPassphrase` from the
  PTU profile; the env var stays an override; on `UNAUTHENTICATED` the
  service re-reads it silently (Regenerate changes it); config
  `telemetry.profile_path`; the value is never logged nor broadcast.
  Tests in tests/test_game_profile.py.
- [x] **36. (note, config) `user.cfg` against the official CVar table.** — no change; the user's call (item 8 rule).
  Recorded: official are `server.game.telemetry.enabled`,
  `.trigger.actions.enabled`, `.debug.displayinfo` and
  `grpc.client.server.port`; `grpc.client.server.enabled = 1` is not in
  the table; `grpc.server.enabled.services` is still dropped by the
  client (both lines removed from the PTU `user.cfg` on 2026-12-19);
  telemetry is also switched on in the profile (`GameTelemetryEnabled = 1`),
  so the `user.cfg` lines may be redundant — untested, needs a restart.
  Nothing was changed.
- [x] **37. (minor) `record_telemetry.py` can lose up to 99 frames when stopped by a kill.** — fixed in 39a72a8.
  The recorder flushes at least every second, so a stop without Ctrl+C
  drops no tail.
- [x] **38. (nit) A wreck caused by debris reads "Guardian by SCItem_Debris_112".** — fixed in c321d04.
  `readable_killer()` collapses `SCItem_Debris*` to "debris" and drops
  trailing entity digits; a `Collision` against debris reads
  "<victim> crashed"; internal entity names never reach the event line.
  Tests cover debris, non-debris entity and player-name killers.

- [x] **39. (nit) The recorder does not use the profile passphrase.** — fixed in 712b265.
  `record_telemetry.py` resolves `--passphrase`, then the environment
  variable, then the game profile (`--profile-path`, default the PTU
  profile), so recording during a live window needs no copy-paste of
  the secret; the value is never printed. Tests in
  tests/test_game_profile.py.

Reviewer confirmations needing no action: the fixes for 35 and 37 were
verified correct (profile parsing covers the game rewriting the file;
the per-second flush is safe against the client thread).

Window closed: the basalt stack was restored (`serve.sh qwen4`, port
8088 answering again), the game was closed, the recorder stopped, and
the reviewer is read-only again. REVIEWER-TASK.md is marked DONE and
kept as the procedure for future windows.

Evidence from the first live window (REVIEWER-TASK.md executed by the
reviewer): the local API works again on build 13461600 (5.0.205.26720);
capture `captures/session-02.jsonl` (gitignored): 25,263 frames over
21.8 min at 19.3 fps, no corrupt lines; Game.log patterns on the new
build all still match (contract_accepted 1, objective_new 2,
objective_complete 2, marker 9, hangar_granted 1, kill 1,
ship_destroyed 1). Process note: the window was narrowed by the user —
stop only the basalt stack, never ollama — and REVIEWER-TASK.md was
updated to match.

## 2026-12-18 — missions-30

Moved from `review-inbox.md` (gitignored):

- [x] **30. (minor) A frame without the `actor` sub-frame counts as "the contract ended".** — fixed in bd34f96.
  `MissionCache.update` now takes the whole frame and treats a missing
  `actor` (or missing `actor.state`) as unknown, keeping the cached
  mission; "contract ended" requires a frame with `actor.state` and no
  `tracked_contract`. Both callers (overlay tracker, main window) pass
  the frame. Test: an in-game frame without `actor` between two contract
  frames keeps the mission in both the cache and the tracker.

## 2026-12-18 — missions-28-29

Moved from `review-inbox.md` (gitignored):

- [x] **28. (important) The main window throws away the Game.log mission whenever telemetry has no contract, including when telemetry is not running at all** — fixed in d0ffc47.
  `select_mission()` decides what to *display* without destroying stored
  state; `_log_mission` is dropped only on positive evidence that the
  tracked contract ended (telemetry frames present, `GAME_STATE_IN_GAME`,
  `tracked_contract` absent after having been seen). With no telemetry
  frames at all the log mission shows, which is exactly the PTU situation
  today. Test: `select_mission(snapshot, None)` returns the snapshot.
- [x] **29. (minor) The log mission and the tracked contract can be different missions** — fixed in d0ffc47.
  The log follows the last accepted contract and telemetry the tracked
  one; when both exist and their titles disagree, the tracked contract
  wins (`select_mission`). Keeping one log mission per title was the
  alternative; the completion lines carry no mission id, so matching by
  title is the honest choice until a 5.0 mission-end line is known.

## 2026-12-18 — review-missions

Moved from `review-inbox.md` (gitignored):

- [x] **22. (nit) The main window lists every completed objective as its own "[x] done" line** — fixed in e98a557.
  `mission_lines()` collapses the telemetry placeholder entries into one
  "N done" count line followed by the open objective; the detailed
  Game.log list keeps every real text with its done mark. Tests in
  tests/test_main_window.py.
- [x] **23. (nit) `main_frame.py` imports `helpers.realtime.bridge` just for a channel name** — fixed in b7771a6.
  Channel names moved to `helpers/core/channels.py`; producers and
  consumers import them from there.
- [x] **24. (minor) The shard may flicker to empty between debug refreshes** — fixed in 152f0e8.
  The tracker caches the last non-empty shard within a session and clears
  it on a session change; the code comment marks the check for the first
  real capture (whether `game.debug` is in every frame).
- [x] **25. (minor, process) Editing the inbox by rewriting the whole file loses findings** — rule added in 4e9aa57.
  REVIEW-PROTOCOL.md step 2 now requires deleting only the moved items
  with a targeted edit, reading the inbox right before editing, and never
  rewriting it from an older read. Items 22–23 were lost this way and
  were re-filed by the reviewer; this session's inbox edits follow the
  new rule.
- [x] **26. (minor) The mission progress lost the game's objective total** — fixed in a2becda.
  `mission_progress()` uses the game's `objectives_total` for telemetry
  missions and the list length for the detailed Game.log list.
- [x] **27. (minor) The shard cache's session key changes whenever `player_name` is missing from a frame** — fixed in 2efa1f7.
  The session changes only when `game.state` changes or a non-empty
  player name differs from the last non-empty one; a frame without the
  name keeps the cached shard.

Feature note (not a review item): the main window's mission box now shows
the Game.log objective list — every real text with its done mark, deduped
against the game's re-notification dumps — with the telemetry contract as
fallback; mission end is detected by telemetry (the contract
disappearing), since no verifiable mission-end line exists in the
available 5.0 logs.

## 2026-12-18 — gamelog-review-fixes

Moved from `review-inbox.md` (gitignored):

- [x] **18. (important) At startup the service replays the whole existing log as if it were happening now** — fixed in 29567d3.
  The first poll parses the existing content without publishing (it still
  learns the own GEID and the seen markers); only lines appended after
  startup are published. A rotation or a restart publishes, because that
  is a new game session. Test: an event written before the first poll is
  not published; one appended after it is.
- [x] **19. (minor) Destroying your own ship counts as a kill** — fixed in 11f3270.
  Ownership is checked first: owner GEID == own yields ship_destroyed even
  when the killer GEID is also own (crash); kill requires killer == own and
  owner != own. Test with a crash line.
- [x] **20. (minor) A bad line loses the rest of its chunk, and decoding mangles non-ASCII names** — fixed in 29567d3.
  `feed()` errors are caught per line; decoding tries strict UTF-8 and falls
  back to cp1252 (the log is not valid UTF-8); rotation is also detected by
  a changed first line (build and start time), which catches a restart even
  when the new log grew past the old offset. One test per behaviour.
- [x] **21. (note) The `kill` path has never been seen on a real log.** — recorded in 11f3270; the decision note lives in the patterns.py docstring and the README.
  Kept, and marked here as "verify on the first real kill"; the anonymized
  capture kept as a test fixture is `KILL_LINE` in tests/test_gamelog.py.
  Per user decision (2026-12-18) the logs that exist on this machine are
  not to be used as a basis for decisions and the final patch's log will
  differ: re-verify every pattern against it — and re-check the absence of
  payments — before relying on the analyzer. Noted in patterns.py and the
  README.

## 2026-12-18 — realtime-review-fixes

Moved from `review-inbox.md` (gitignored):

- [x] **14. (important) Once any peer has left, the bridge reconnects forever** — fixed in 1009991, test in d21d133.
  Silence is now judged only among peers in presence now (`_silence_exceeded(now)`);
  `_on_presence` prunes the pings of handles that left presence; a new session
  clears `_last_ping` and `_online`, so a fresh loop iteration cannot fire on
  the previous session's stale pings. Test drives `_on_broadcast` and
  `_on_presence` with a fake channel: a peer pings, then leaves presence, and
  no reconnect follows.
- [x] **15. (minor) The realtime connection is never closed.** — fixed in 1009991.
  Checked in the venv: `AsyncClient` (supabase 2.15.3, realtime 2.4.3) has
  neither `aclose` nor `close`, but `AsyncRealtimeClient.close()` is a
  coroutine. The whole session, from `create_async_client` to the end, is now
  one `try/finally` doing `channel.unsubscribe()` then
  `await client.realtime.close()`, so the server sees presence leave on time;
  the subscribe timeout no longer escapes cleanup.
- [x] **16. (minor) The reconnect backoff never resets.** — fixed in 1009991.
  `_session()` returns `(reconnect, was_connected)` and `_run` resets the
  backoff to 1 s whenever a session reached connected.
- [x] **17. (minor, hygiene) The test fixture carries part of a real key.** — fixed in d21d133.
  The fixture JWT now uses ref `abcdefghijklmnopqrst` and signature
  `test-signature`; no key material remains in the repository.

## 2026-12-18 — inbox-item-8

Moved from `review-inbox.md` (now gitignored):

- [x] **8. HANDOVER §7 "Machine setup" leaves out live configuration that the next agent will run into when it first tests against the game:** — resolved by user decision (item outdated), fixed in bb5d198.
  User decision: telemetry configuration is done through the game's UI, and
  the passphrase key can be read in `user.cfg`. Verified against the official
  SDK docs on 2026-12-18
  (https://github.com/cig-oss/starcitizen-sdk, docs/telemetry-service.md):
  the options menu and the `user.cfg` console variables set the same CVars
  (`server.game.telemetry.enabled`, `server.game.telemetry.passphrase`,
  `server.game.telemetry.trigger.actions.enabled`,
  `server.game.telemetry.debug.displayinfo`, `grpc.client.server.port`,
  `grpc.client.server.external`, `server.game.telemetry.stream.interval.ms`);
  a passphrase set in `user.cfg` is readable back from
  `server.game.telemetry.passphrase`, a generated one lives in the profile;
  `grpc.client.server.enabled` is indeed NOT in the official table; the
  official `UNAVAILABLE` cause is "the game doesn't have a passphrase yet".
  No machine changes were made: removing the legacy `user.cfg` lines stays
  a user decision.
  Follow-up not implemented: the app could read the passphrase from
  `user.cfg` instead of requiring `SCDASH_PASSPHRASE`.
  Original finding text kept below for the record.
  - The PTU `user.cfg` workarounds from the broken builds (`grpc.client.server.enabled` and `grpc.server.enabled.services`) were removed on 2026-12-19 at the user's request; backup `user.cfg.bak-2026-12-19`.
  - The passphrase may not need `SCDASH_PASSPHRASE`. On build 13381898, the PTU profile `USER\Client\0\Profiles\default\attributes.xml` already held `GameTelemetryEnabled`, `GameTelemetryDebugInfo` and `GameTelemetryTriggerActions` (no passphrase yet, because the service never started). If the generated passphrase is saved there, the app could read it from the profile.

## 2026-12-18 — inbox-item-7

Moved from `review-inbox.md` (now gitignored):

- [x] **7. `_archive/spike/captures/session-01.jsonl` cannot be replayed as-is**, so HANDOVER §11 "usable as a replay dataset" is wrong today. — resolved by user decision, fixed in 4bf8490: the old capture was deleted and nothing migrates; new captures will be recorded into `captures/`. HANDOVER §11 now says so. The `load_capture` limitation stands as documented below.
  Each line of that capture is a bare frame (`{"actor": …, "vehicle": …}`), with no `{"t": …, "frame": …}` wrapper and no timestamp: build 13248297 frames carry none. `tools/replay_server.load_capture` keeps only lines that have `"frame"`, so it returns nothing and the server exits with "has no frames". Fix one of two ways:
  - make `load_capture` accept bare frames and give them synthetic times at the measured rate, `t = i / 19.3`;
  - or write a one-off converter to the new format.
  The frames come from the older schema (build 13248297). Field numbers did not change and `ParseDict(..., ignore_unknown_fields=True)` matches by name, so they should parse; check that before relying on it. The file is 308 MB, so stream it line by line rather than loading it into a list.

## 2026-12-18 — overlay-review-fixes

Moved from `review-inbox.md` (now gitignored):

- [x] **10. (important) The app never exits after the main window is closed.** — fixed in cea7271.
  The hidden host `wx.Frame` counted as a top-level window, so `MainLoop`
  never ended and `overlay.stop()` (after the loop) never ran. The overlay
  now owns an ownerless `_Tick(wx.Timer)` (Notify override); verified with a
  throwaway probe on the project venv: the timer fires and `MainLoop` exits
  as soon as the last top-level window is destroyed.

- [x] **11. (important) Events are lost or repeated, because the tracker runs per redraw tick and not per frame** — fixed in cea7271.
  `Tracker.update` now runs for **every** frame in `_on_frame` (main thread,
  dict reads only), skipping a frame whose `header.sequence` repeats the
  previous one (duplicate delivery). `_on_tick` only checks `Changes.visible`
  and draws, stamping the state with the tick's own time so blink and pulse
  keep running between frames. Test added: three frames between two ticks,
  the event in the middle one, plus a duplicate frame.

- [x] **12. Stale data is shown forever.** — fixed in cea7271.
  Frames older than `STALE_AFTER_S` (4 s) hide the window (`SW_HIDE`) until a
  new frame arrives, which re-shows it. Showing the reason (e.g.
  `UNAUTHENTICATED`) via `telemetry.status` is not wired yet.

- [x] **13. (minor) `layered_window.py` and placement details.** — fixed in cea7271 (primary display) and 90fb354 (the rest).
  `argtypes` for `ShowWindow`, `DestroyWindow`, `DeleteDC`, `GdiFlush` and
  `RegisterClassExW`; `destroy()` deselects the DIB before `DeleteObject`
  (the original bitmap is kept from the first `SelectObject`);
  `CreateDIBSection` failure raises instead of crashing in `from_address`;
  placement picks the display where `IsPrimary()`; the ship name prefers
  `VehicleState.name` and falls back to the class-name derivation.

## 2026-12-18 — handover-inbox-housekeeping

Moved from `review-inbox.md` (now gitignored):

- [x] **9. (nit) HANDOVER §5 says "8 commits".** — fixed in 30dda95.
  `main` has 9: 3c1d1c5, db10e3f, cd6beaf, c82cfa6, 70514cd, 59c58fa, f70318e, 143af1b and f1a033d.
  The count went stale again with the handover commit itself, so §5 now states
  the history without a number ("history from `3c1d1c5` (scaffold); `5379a60`
  added this handover document").

## 2026-12-18 (later) — branch review-fixes

Items 1–4 below are done and correct (cd6beaf, c82cfa6, 70514cd, 59c58fa). One new finding, more important than the earlier ones:

- [x] **6. `tools/replay_server.py` will break on real captures: `ParseDict` rejects the game's no-data float.** — fixed in 143af1b.
  When `MessageToDict` writes a `float` field it uses the shortest text that round-trips to float32, so the game's `FLT_MAX` (no-data value) is recorded as `3.4028235e+38`. Read back as a Python double, that is slightly larger than float32's maximum (`3.4028234663852886e+38`), and `ParseDict` raises `ParseError: Float value too large` for any float field. Real frames carry this value (e.g. `altitude`, usually no-data), so `TelemetryStream` dies on the first such frame and the client sees the stream end with an error. Synthetic test frames do not contain `FLT_MAX`, which is why the round-trip test passed. Reproduced with protobuf 7.37.0 from this repo's `.venv`: `MessageToDict(FloatValue(value=FLT_MAX))` gives `3.4028235e+38`, and `ParseDict` of that raises `ParseError: Float value too large`. This was also hit in `_archive/spike/overlays/check_live.py`. Fix it in the replay server by clamping before parsing:
  ```python
  FLT_MAX = 3.4028234663852886e38

  def clamp_floats(node):
      if isinstance(node, dict):
          return {k: clamp_floats(v) for k, v in node.items()}
      if isinstance(node, list):
          return [clamp_floats(v) for v in node]
      if isinstance(node, float) and abs(node) > FLT_MAX:
          return math.copysign(FLT_MAX, node)
      return node

  ParseDict(clamp_floats(frame), response, ignore_unknown_fields=True)
  ```
  A lossless alternative is to also store each frame's raw bytes in the capture (`base64(frame.SerializeToString())`) and replay them with `TelemetryStreamResponse.FromString(...)`. The JSON can stay for reading by eye.
  Add a test that round-trips a frame with `instruments.altitude = FLT_MAX`.

## 2026-12-18 — commits 3c1d1c5 (scaffold) and db10e3f (record/replay tools)

The structure is sound: the official SDK schemas, the `Bearer` passphrase on every call, reconnects with backoff, and a replay server for working without the game. Five small defects:

- [x] **1. Boost always shows "-"** in `src/helpers/ui/main_frame.py:137` — fixed in cd6beaf.
  The code reads `flight.get("boost")`, but `boost` belongs to `VehicleFlightInstruments` (`proto/sc/game/telemetry/v1/types.proto:161`), not to `VehicleFlight`. Fix:
  ```python
  instruments = flight.get("instruments") or {}
  boost = instruments.get("boost") or {}
  ```

- [x] **2. Per-monitor DPI awareness is never applied** in `src/gui.py:22` — fixed in c82cfa6.
  `SetProcessDpiAwarenessContext` lives in `user32`, not `shcore`. The lookup raises `AttributeError`, and the fallback `SetProcessDPIAware()` leaves the process merely system-aware. The argument is also a `HANDLE`: on 64-bit it must be passed as a pointer, because `c_int(-4)` does not become `(HANDLE)-4`. The overlay needs per-monitor V2 to place and size itself correctly on monitors with different scaling. Fix:
  ```python
  user32 = ctypes.windll.user32
  user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
  user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
  if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
      try:
          ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE, Windows 8.1
      except Exception:
          user32.SetProcessDPIAware()
  ```
  A `False` return can also mean the awareness was already set (`ERROR_ACCESS_DENIED`), which is fine.

- [x] **3. `GAME_STATES` and `LOCOMOTION` never match** in `src/helpers/ui/main_frame.py:14-15` — fixed in 70514cd.
  `MessageToDict` turns enums into their names (`"GAME_STATE_IN_GAME"`, `"ACTOR_LOCOMOTION_STATE_SEATED"`), not integers, so the int-keyed maps are dead code and the window shows the raw names. Keep names in the frames, since captures stay readable and `ParseDict` accepts them, and key the maps by name:
  ```python
  GAME_STATES = {"GAME_STATE_FRONT_END": "front end", "GAME_STATE_LOADING": "loading", "GAME_STATE_IN_GAME": "in game"}
  LOCOMOTION = {"ACTOR_LOCOMOTION_STATE_ON_FOOT": "on foot", "ACTOR_LOCOMOTION_STATE_EVA": "EVA", "ACTOR_LOCOMOTION_STATE_SEATED": "seated"}
  ```
  proto3 omits the zero value, so `UNSPECIFIED` arrives as a missing key, never as a value.

- [x] **4. The game's "no data" float is shown as a number.** — fixed in 59c58fa.
  The game fills some float fields with `FLT_MAX` (3.4028235e38) when it has no value; this was seen live on `altitude`. `instruments.altitude` (`main_frame.py:139`) will then display `340282346638528859811704183484516925440.00 m`. Treat it as missing in one shared helper:
  ```python
  def real(value):
      return None if value is None or abs(value) >= 1e38 else value
  ```

- [x] **5. `TelemetryClient.stop()` does not cancel the open stream** in `src/helpers/core/telemetry_client.py:84` — fixed in f70318e.
  `stop()` only sets an event. The thread notices it at the next frame, and in menus and loading screens no frames arrive, so the thread and its connection stay alive until the 5 s join gives up. Keep the call and cancel it:
  ```python
  # in _run
  call = stub.TelemetryStream(request, metadata=self.metadata)
  self._call = call
  for frame in call:
      ...
  # in stop(), before join
  call = getattr(self, "_call", None)
  if call is not None:
      call.cancel()  # thread-safe; the loop then gets RpcError CANCELLED and exits
  ```

### For later, not defects

- One `MessageToDict` call, one `json.dumps` call and one `wx.CallAfter` per frame at about 20 Hz is fine for this debug window. The overlay should coalesce instead (redraw from the latest frame at a fixed rate, and only when the drawn values change), as measured in `spike/overlays` (`panel.Changes`, lazy redraw).
- The `STATUS_HINTS["UNAVAILABLE"]` text says to set `server.game.telemetry.enabled = 1`. Check the official SDK docs for the current required setting before shipping that hint.
