# Orders groups — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the creator of a group made for orders presses an action in ACTIONS, and the game of
everybody who follows does it at the same moment: at once, one by one, or as a rhythm of lights.

**Architecture:** an order is one more kind of event on the group's channel, signed with a key
that only the creator's PC has. `orders.py` (plain functions) signs, checks, and works out what
one member does and when; the *desk* (`orders_desk.py`, a thread) knows whether one follows,
waits for each moment by the server's clock and presses in the game. The bridge only carries.
Before all that, the bridge learns to send less, so that ten pilots fit in Supabase's free plan.

**Tech Stack:** Python 3.12, wxPython 4.4, wxhud, `cryptography` (Ed25519, already in the
bundle), Supabase Realtime broadcast and Postgres functions; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-orders-group-design.md`, approved by the user on
2026-12-25, with leave to apply the migration to the hosted project once it is tried locally.

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\orders-group`, branch `orders-group`; absolute paths, `git -C`; rebase onto `main` before starting and after every commit.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir> 7`.
- Tests never show a window, press or register a real key, reach the network or a game, nor read `src/config.json`.
- Never in Everyone, and never on a test channel: there is no creator there.
- Never by order, whatever arrives: an action whose name has `self_destruct`, `eject`, `emergency_exit` or `jettison` in it, as whole words.
- The private key of a group, a password and a member id never reach the log, the channel nor a status.
- An app older than this one goes on as it is in the same groups: it ignores orders, and the server's functions keep the names and the arguments that it uses.
- Whatever a peer sends can neither raise nor draw outside its place.
- The channel's protocol stays plain broadcast and presence: a relay of our own that speaks it may take Supabase Realtime's place later.
- UI text in English, exactly as in the spec's drawings. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. An order that is not the creator's, or not for now: forged, changed by one letter, replayed, of another group, minutes old, for a forbidden action, or a thousand of them. (Task 3.)
2. A member who should not be doing it: they pressed stop, left, are at the main menu, play a capture, or have just started the app; also in the middle of a rhythm. (Task 4.)
3. A PC whose clock is wrong by minutes or jumps while playing, and a server that answers slowly: orders keep their moment, and never fire twice. (Tasks 3 and 4.)
4. The lights when something ends early: stop, leave, the creator's app closing, the game closing. Nobody is left in the dark. (Task 4.)
5. Ten pilots: a burst (everybody hit at once, everybody joining, everybody answering an order) is over in a second or two, and any ten seconds stay under 40 messages a second on average. (Tasks 1 and 4.)

---

### Task 1: Say less, so that ten fit

**Files:**
- Create: `src/helpers/realtime/pace.py`
- Modify: `src/helpers/realtime/bridge.py` (`_session`'s sending of the own state, `_on_presence`), `docs/GUIDE.md` (Groups: what is sent and how often), `src/helpers/ui/settings_schema.py` (help of `realtime.broadcast_interval_s`: `The least time between two states of yours; with more pilots it grows.`)
- Test: create `tests/test_pace.py`; `tests/test_realtime.py`, `tests/test_chat.py`

**Interfaces — produces:**
- `pace.gap(pilots: int, base: float = 1.0) -> float`: `max(base, pilots * (pilots + 1) / 30)` seconds between two states of one pilot.
- `pace.differs(before: dict, after: dict) -> bool`: whether others would see it. Tolerances: `hull`, each of `faces` 0.02; `health` 1; in `combat`, `boost` 0.1 and `speed` the larger of 10 and 5 % of `before`; anything else, any difference.
- `pace.urgent(before, after) -> bool`: worse trouble than before (`UNDER FIRE`, `MISSILE`, `DISABLED`, `DOWN`, in that order), or `combat["lock"]` comes. That it is over is no hurry (final review).
- `Pace(base, rnd=random.random)`, each wait of its own 15 % shorter or longer at random, so that who starts together does not go on together: `due(state, pilots, now) -> bool`, `sent(state, now)`, `hurry(at)` (one more state at that time, whatever has changed). Due when: nothing has been sent yet; or it is urgent and 1 s has passed; or it differs and `gap` has passed; or 10 s have passed; or a `hurry` is due.
- The bridge, with its pace in `_pace`: nothing goes out when the last **new** frame is more than `GAME_QUIET_S = 5.0` old (the game is closed): today the last state is repeated for ever. When somebody enters presence, `hurry(now + random.uniform(0, HELLO_S))`, `HELLO_S = 3.0`: they see everybody within 3 s and not all at once.

- [ ] **Step 1: failing tests**
  - `gap`: 1, 5 → 1.0; 7 → 1.87; 10 → 3.67 (±0.01); base 2 → never under 2.
  - `differs`: each tolerance on both sides of its edge; a new mission, place, shard, alarm, `cm`, `hit` → True; the same → False; a ship against a person, and a state without `combat` against one with it → True, and nothing raises.
  - `Pace`: the first at once; the same again → not before 10 s; a hull that falls every 0.1 s with ten pilots → one each 3.67 s; `UNDER FIRE` then → at once, and `FLYING` 0.2 s later → at 0.5 s; `hurry` once.
  - ten pilots for 60 s, simulated: everybody changing all the time → 33 messages a second at most on average (each state counts 1 + pilots) and never 100 in one; everybody `UNDER FIRE` in the same instant → 110 in that second, one state each, and under 40 on average over the ten seconds around it; everybody still → under 12 a second.
  - the bridge on the made-up server: a game that sends nothing new → no state after 5 s, and they start again with it; a pilot that enters has everybody's state within 3.5 s.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them and `test_groups.py`, `test_tunnel.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Send a state when it has changed, and slower with more pilots".

### Task 2: The server

**Files:**
- Create: `supabase/migrations/20261226000000_orders_groups.sql`
- Modify: `src/helpers/realtime/groups.py`
- Test: `tests/test_supabase_setup.py`, `tests/test_groups.py`; `_archive/work/orders/pg/` (not tracked): the four migrations and the calls below on PGlite (`npm i @electric-sql/pglite`, with its `pgcrypto`), with the roles `anon` and `authenticated` and the schema `extensions` made by hand

**Interfaces — produces:**
- `public.groups.orders_key text`, null or 44 characters of base64 (`^[A-Za-z0-9+/]{43}=$`). A group with one is an orders group, for good.
- `groups_list()` with one more column at the end, `orders boolean`; `groups_create(…, p_orders_key text default null)`, which raises `bad_orders_key` for a malformed one. Both are dropped and made again in the same migration, with their grants: PostgREST finds them by the names of the arguments, so older apps still do.
- `groups_orders_key(p_group uuid) returns text` (null when it takes no orders or is gone); `groups_clock() returns double precision`, milliseconds since 1970 by `clock_timestamp()`. As the rest: security definer, empty `search_path`, revoked from `public`, granted to `anon` and `authenticated`.
- `GroupInfo.orders: bool | None` (None when the server says nothing: an older one, where no group can be made for orders); `GroupsApi.create(name, private, password, member, handle, orders_key="")`, which sends the new argument only when there is one; `GroupsApi.orders_key(group_id) -> str` (`""` for none, and with a server without the function); `GroupsApi.clock() -> float`, over a connection that it keeps (`http.client`): a new one for each call would put the TLS greeting in the round trip.
- `JoinedGroup.orders_key: str = ""`, asked for by `GroupMembership` after each join of a stored group; a failure to ask is asked again at the next beat. `GroupMembership(…, on_joined=callback)` tells of each `JoinedGroup` when its group, name or key is another one, Everyone included.
- Config, hidden: `realtime.orders = {group id: {"key": <private, base64>, "line": [ids]}}`; `orders_kept(config, group_id) -> dict`, `keep_orders(config, group_id, **what)`; `forget_owned` drops the ones of the groups that are gone too.

- [ ] **Step 1: failing tests**: the migration's text as the other two are checked (guards, grants, the arguments by name); the client: what is sent and what is made of each answer, an older server (404) included; the membership brings the key, also when the first try fails; `forget_owned` leaves no key behind.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: on PGlite**: an orders group and a plain one made and listed; the call of an older app (five arguments); a bad key refused; the key given for the one and null for the other and for one deleted; two readings of the clock grow; nothing on the tables for `anon`. Expected: every line `PASS`.
- [ ] **Step 6: commit** "Let a group be made for orders". The hosted project waits for Task 8.

### Task 3: An order: signing it, checking it, and what each one does

**Files:**
- Create: `src/helpers/realtime/orders.py`, `src/helpers/realtime/clock.py`
- Modify: `src/helpers/core/actions.py` (`NO_WAY_BACK` gains `jettison`), `tools/actions-example.json` (LIVE's 191 actions, from `_archive/work/actions/live-actions-20261225-184842.json`), `src/gui.py` (`self_test` names both modules)
- Test: create `tests/test_orders.py`; `tests/test_actions.py`

**Interfaces — produces:**
- `new_keys() -> (private, public)`, base64 of 32 bytes; `follower_id(member: str, group_id: str) -> str`, the first 8 hexadecimal digits of the SHA-256 of `member:group_id`.
- `Order(id, group, by, at, kind, line, action="", hold_ms=0, step_ms=0, seconds=0)`, frozen. `at`: milliseconds by the server's clock. `kind`: `press`, `blink`, `turns`, `run`, `stop`, `line` (it only says the numbers). `line`: the follower ids in order, the creator's first, `""` for an empty place, 64 at most.
- `signed(order, private) -> dict`: `{"type": "order", "body": <JSON text>, "sig": <base64>}`; the signature is of the bytes of `body` as sent.
- `Reader(group_id, public).read(event_data, now_ms) -> Order | None`, with `refused: dict` counting `signature`, `group`, `seen`, `late` (over 1 s), `early` (over 10 s ahead), `forbidden`, `flood` (over four in 2 s) and `malformed` (also a body over 4,000 characters, looked at before the signature). `now_ms=None`, no clock yet: neither late nor early. `line` and `stop` do not count for the flood.
- `forbidden(action: str) -> bool`, by `actions.Action.no_way_back`.
- `rest(in_ship: bool, lit: bool) -> str`: the action that leaves the lights as a rhythm does, `""` when they are so.
- `moments(order, place: int | None, in_ship: bool) -> list[(at, action, hold_ms)]`: `press` → one, at `at + place * step_ms`; the rhythms, one beat each `step_ms` for `seconds`: `blink` on at the even beats, `turns` on when `beat + place` is even, `run` on when `beat % len(line) == place`. In a ship `v_lights_on` / `v_lights_off`, said at the first beat and then only when it changes; on foot `toggle_flashlight`, from off, only when it changes. At the end the ship's are on and the flashlight off.
- `ServerClock(timer=time.perf_counter)`: `measure(ask, tries=8) -> bool` keeps how far the server's milliseconds are from the timer in the quickest round trip (its middle), and what it knew when none comes; `now_ms() -> float | None`; `error_ms`, half that round trip. It never looks at the PC's clock.

- [ ] **Step 1: failing tests**
  - an order signed and read is the same one; one letter of the body or of the signature changed, another key, another group, the same one twice, 1.1 s late, 11 s early, no clock, each forbidden name (`v_self_destruct`, `v_eject`, `v_emergency_exit`, `v_jettison_volatile_cargo`) properly signed, five in 2 s → each refused for its own reason, or read.
  - twenty malformed bodies (not JSON, a list, missing keys, NaN, a huge number, 10,000 ids, a `line` that is no list, an unknown `kind`) → None, no exception, under 5 ms each.
  - `moments` of the three rhythms for a line of 3 with an empty place, written out beat by beat, in a ship and on foot; the last one leaves the lights as the spec says; the same action never twice within 0.2 s; `press` one by one at 0, 500 and 1,000 ms.
  - `ServerClock`: with answers that take 40, 300 and 60 ms each way or only one way, the error stays under `error_ms`; the PC's clock put back an hour in the middle changes nothing.
  - LIVE's list has the four, and only they ask before being sent.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them and `test_actions_page.py`, `test_build.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Sign an order, check it, and work out what each one does".

### Task 4: The desk: following, giving, and the moment

**Files:**
- Create: `src/helpers/services/orders_desk.py`
- Modify: `src/helpers/core/channels.py` (`ORDERS_CHANNEL = "orders.state"`), `src/helpers/core/app_services.py`, `src/helpers/realtime/bridge.py`, `src/helpers/realtime/payload.py`, `src/gui.py` (`self_test`)
- Test: create `tests/test_orders_desk.py` and `tests/test_orders_bridge.py`; `tests/test_app_services.py`

**Interfaces — consumes:** Tasks 1 to 3. **Produces:**
- `OrdersDesk(bus, config, services, api_factory=api_from_config, keys=None, clock=ServerClock)`, made by `AppServices` as `services.orders` and living as long as it; `close()`, the first thing that closes, while the game still answers. Out of a group for orders it has no thread and listens to nothing.
- `entered(group_id, name, public_key)`, called by the bridge's membership at each `on_joined`, and by the bridge when it stops (`"", "", ""`, as in Everyone; on a test channel it is never called). The creator is who has the private key of that group.
- For the window and the overlay: `state -> DeskState(role, group, following, place, count, followers, others, order, order_id, by, at_ms, ends_ms, did, sent)`, frozen; `role` is `""`, `"member"` or `"creator"`, `did` what one's own game answered to the last order, `sent` the creator's last six, each `Sent(order, asked, answers, own)` with `answers` a tuple of `(handle, answer)`, also `state.answers` for the last one; `in_s()` and `past_s()`, seconds until one's turn and since it was over; published on `ORDERS_CHANNEL` when it changes.
- `follow(on: bool)`; a new group and a new start of the app begin without following, except right after ACCEPT AND JOIN (`accept(group_id)`), and for the creator, who always does.
- `press(action, hold_ms=0, step_ms=0) -> str`, `lights(kind, step_ms, seconds) -> str`, `stop_lights()`, `renumber()`: the creator's; `""` when it goes, else why not (`you do not direct this group`, `it never goes by order`, `the server's clock is not known yet`, `four in two seconds at most`, `not connected to the group`). An order is for 1.5 s after the call. The creator's own game does it when the order comes back from the server; one that does not come back is `LOST`.
- `hear(event_data)` from the bridge's thread; `told() -> dict` for the own state: `{"follow": <id>, "did": [[<order id>, <answer>], …]}`, the last four orders, nothing when one does not follow. The answer goes with the next state (Task 1's `differs` sees it), never in a message of its own.
- `RealtimeBridge.attach(desk)`, before `start()`: `send_order(event_data) -> bool`, out at the next pass of the loop, never waiting for the pace. `participant_from_envelope` adds `"follow": str` and `"did": ((order id, answer), …)`, bounded as the rest.
- The numbers: the creator's desk keeps the line in `realtime.orders`. A new follower goes at the end, one that is not there keeps the place, `renumber()` takes the empty ones out. It sends a `line` when it changes, and each 30 s.
- The key: while in an orders group the desk's thread looks each 50 ms at Ctrl+Alt and `overlay.orders_key`: a member stops or follows, the creator stops the lights.

How it does an order: `moments()` go to a heap of the thread, which sleeps until the next one and calls `services.trigger_action`. Before each one it looks again: following, in that group, in the game (`S.phase == "game"`, from the frames), no capture playing. A new rhythm takes the place of the one under way; a press goes on top. Stopping, leaving or an end puts the lights as they end (Task 3) at once.

- [ ] **Step 1: failing tests**, with a made-up server, game and clock
  - three apps and a creator: a press reaches the four games within 20 ms of each other, 1.5 s after the click; one by one, 0.5 s apart; a rhythm, each its own part.
  - who does nothing: stopped by the key, one that left, at the main menu, playing a capture, the app just started, a member of Everyone, an order signed by another member.
  - in the middle of a rhythm of 30 s: the key, LEAVE, the group deleted, the creator's app gone (theirs ends by itself), the creator's STOP → nothing more is pressed, and the lights end on.
  - the numbers: three enter, the second goes and comes back → still the second; meanwhile `count` is the same and their beat is silent; RENUMBER; the creator's app starts again with the same line.
  - the answers: `OK`, `MAP_INACTIVE`, no game → the creator's `answers` has each with its name.
  - no private key, member id nor password in the log or in anything published; a desk closed twice, and one that never entered a group, end their thread.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them with `test_chat.py`, `test_groups.py`, `test_pace.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Do in every game what the group's creator presses".

### Task 5: GROUPS

**Files:**
- Modify: `src/helpers/ui/groups_page.py`, `src/helpers/ui/main_window.py` (its `confirm`)
- Test: `tests/test_groups_page.py`

**Interfaces — consumes:** `GroupInfo.orders`, `GroupsApi.create(…, orders_key)`, `new_keys`, `keep_orders`, `services.orders` (the desk). **Produces:** nothing for others.

As drawn: the switch and its line in NEW GROUP, the `ORDERS` tag before PUBLIC or PRIVATE, the question on joining (title `Join <name>?`, `ACCEPT AND JOIN`, `CANCEL`) and, in YOUR GROUP, the line and its button: `Its creator's orders are done in your game by themselves. You are <n> of <m>.` with STOP FOLLOWING, or `You do not follow its orders now.` with FOLLOW; the creator reads `Your ACTIONS are done in everybody's game.` and has no button.

- [ ] **Step 1: failing tests**: a group made with the switch has a key and is kept with it, without the switch as today; CANCEL joins nothing and calls nothing; ACCEPT joins and follows; no question for a plain group, Everyone, nor one's own; the button and the line follow the desk; nothing is cut at the window's two widths; a server without the functions shows no switch.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Make and join groups for orders in GROUPS".

### Task 6: ACTIONS, for the creator

**Files:**
- Modify: `src/helpers/ui/actions_page.py`
- Test: `tests/test_actions_page.py`

As drawn, a section over the list only while `state.role == "creator"`: who follows (`5 of 5 follow you`, `Nobody follows you yet`), EVERYBODY / ONLY ME, ALL AT ONCE / ONE BY ONE every 0.2 / 0.5 / 1 s, RENUMBER, and the lights: BLINK, ODD / EVEN, RUN, every 0.25 / 0.5 / 1 s, for 5 / 10 / 30 s, STOP. PRESS and HOLD call the desk instead of the game with EVERYBODY; the four that have no way back always go to the own game alone, and ask. LAST SENT: `Salute  to everybody: 4 of 5 · Vexa_Nova: not available now`, the count growing in its line. Everything else of the tab stays as it is, also for members.

- [ ] **Step 1: failing tests**: PRESS with EVERYBODY calls `desk.press` once and `trigger_action` never, ONLY ME the other way round; the four; the lights' buttons with what is chosen; the answers in LAST SENT, with one who went meanwhile; the section comes and goes with the role without losing the list's place; nothing is cut at both widths; without the role nothing changes in the tab (the file's checks of today stay as they are).
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Give orders from ACTIONS".

### Task 7: The overlay's line and the key

**Files:**
- Modify: `src/helpers/overlay/panel.py`, `src/helpers/overlay/overlay.py`, `src/helpers/core/app_services.py` (the desk's state to the overlay), `src/config.json.template` (`"orders_key": "end"` after `chat_key`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_page.py` (`RESTARTS["overlay.orders_key"] = ()`)
- Test: create `tests/test_overlay_orders.py`; `tests/test_settings_model.py`, `tests/test_settings_page.py`

**Interfaces — produces:** `panel.ORDERS_H = 21`, between the pilots and the messages, in both layouts and both modes, only in an orders group; it does not move the corner's block (`settled_height` counts it). `Orders key` in SETTINGS > OVERLAY, the chat key's choices, `With Ctrl+Alt it stops or follows the orders of your group.`; either of the two refuses the other's value: `The chat key uses it.`, `The orders key uses it.`

- [ ] **Step 1: failing tests**: what the line says and its colours for a member that follows and one that does not (`Orders stopped`, `Ctrl+Alt+End follows them`), an order that comes (`in 1 s`, then `done` or the game's answer for 3 s), and the creator with and without a rhythm; 32-character names of a group and an action are cut inside; without an orders group the pictures and heights of today, to the pixel; it is drawn again only when it says something else; the line being written still goes over its frame; the two keys.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them with every `test_overlay*.py` and `test_chat_box.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Show the orders on the overlay, and stop them with a key".

### Task 8: On the real server, and the documents

**Files:**
- Modify: `tools/realtime_tester.py`, `README.md`, `docs/GUIDE.md`, `supabase/README.md`, `docs/images/window-groups.png`
- Test: `tests/test_realtime_tester.py`

**Interfaces — produces:** `--group NAME --password P --follow`: the invented pilots join that private orders group with its password (any other is refused, Everyone too), follow it, and print for each order what they would press and how many milliseconds from its moment they were.

- [ ] **Step 1: failing tests** of the tester's part. **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: the hosted project** (the user's leave of 2026-12-25): `db push --dry-run` says this migration alone; then the push, the advisors, and `live_check.py` for the groups again, for older apps. Expected: every line `PASS`.
- [ ] **Step 6: five invented pilots** in a private orders group of a made-up creator (a script with the app's own desk and a made-up game), 60 s: presses, one by one and the three rhythms. Expected: every follower within 50 ms of its moment, no order lost, under 100 messages in any second; the group deleted at the end.
- [ ] **Step 7: the documents**, and **commit** "Try the orders with invented pilots, and document them".

### Finish

- [ ] Whole suite, `whole_app.py`, the packaged exe with `check-exe.sh`; the pages and the overlay drawn offscreen beside the approved drawings.
- [ ] One fresh reviewer on the whole branch, read-only; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only`, `git worktree remove`, `git branch -d`. No push, no release.
- [ ] With the user: they direct a friend in the game.
