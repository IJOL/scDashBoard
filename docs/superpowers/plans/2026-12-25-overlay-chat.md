# Group chat on the overlay — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the group talks without leaving the game: messages show under the pilots for a
moment, a key opens a line to answer, and GROUPS has the whole conversation.

**Architecture:** a message is one more kind of event on the group's channel, sent and
checked by the realtime bridge and published on the message bus. The overlay draws the
last ones; a small window of its own, over the overlay's box, takes the keyboard while
the player types and gives it back. GROUPS keeps the conversation of the session.

**Tech Stack:** Python 3.12, wxPython 4.4, wxhud, GDI+ through the overlay's canvas,
Supabase Realtime broadcast; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-overlay-chat-design.md`, approved by the user on 2026-12-25.

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\overlay-chat`, branch `overlay-chat`; absolute paths, `git -C`. Task 2 starts after the overlay's zoom is in `main` (`2026-12-25-overlay-zoom.md`), whose corner it uses; Tasks 1 and 3 do not touch the overlay and can go before; rebase onto `main` before starting and after every commit.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir>`.
- Tests never show a window, never take the focus or the keyboard, never register a real key, never connect to the group's real channel and never read `src/config.json`.
- The user approved this plan on 2026-12-25: Tasks 1 to 4 now. **Task 5 waits for them**: `_archive/work/chat/keyboard_probe.py` is run with them and the game open, and says which key the game leaves alone and whether the keyboard goes back to it.
- The app never presses a key in the game. It takes the keyboard only when the player asks, and gives it back to the window that had it.
- 200 characters, one line; the last three messages, 15 s each; nothing stored, neither on the server nor on disk; the log never holds what was said.
- Without messages nothing changes: the drawings and heights the tests pin today stay as they are, in PVE and in PVP.
- Whatever a peer sends can neither raise nor draw outside its column.
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. The box loses the keyboard without the player asking (the game takes it back, Alt+Tab): the next keys go to the game, so the box must close at once, keep what was written, and not steal the keyboard again. (Task 5.)
2. A message that never left: the connection was dead, the group was switched off, or its group had just been deleted; it must never reach another group's channel nor look sent. (Task 1.)
3. A peer that floods, or sends 100,000 characters, line breaks, or characters that turn the text around: the overlay stays readable and the app does not slow down. (Tasks 1 and 2.)
4. The overlay at the bottom of the screen with eight pilots and three messages, on a second monitor, or being dragged as a message arrives. (Task 2.)
5. A long conversation in GROUPS: a new message must not move what the player is reading further up. (Task 3.)

---

### Task 1: The words, from one app to the others

**Files:**
- Create: `src/helpers/realtime/chat.py`
- Modify: `src/helpers/core/channels.py`, `src/helpers/realtime/bridge.py`, `src/helpers/core/app_services.py`, `src/helpers/ui/settings_page.py` (`SENDS`)
- Test: create `tests/test_chat.py`; `tests/test_settings_page.py`

**Interfaces — produces:**
- `channels.CHAT_CHANNEL = "realtime.chat"`, carrying `{"handle": str, "text": str, "own": bool, "lost": bool}`.
- `chat.CHAT_TYPE = "chat"`, `chat.TEXT_MAX = 200`; `chat.clean(value) -> str`: one line, every run of white space one space, no character of the Unicode categories Cc, Cf, Co, Cs or Cn, at most `TEXT_MAX`; `""` for anything that is not text.
- `chat.Throttle(rate, burst).allows(key, now) -> bool`: a bucket for each key, 256 keys at most, the oldest out.
- `RealtimeBridge.say(text) -> str`, from any thread: `""` when it takes the message (an empty one is taken and sends nothing), else `"not connected to the group"`.
- `AppServices.say(text) -> str`: the bridge's answer, or `"the group is switched off"`.

How it works, where the names leave a choice: `say` publishes the player's own line at once and leaves the message for the worker, which sends one a second at most (`CHAT_EVERY_S = 1.0`) as `{"type": "chat", "id": <8 hexadecimal digits>, "text": …}`. The server returns it (`broadcast: self`): that echo is the only proof that it left, because the library swallows a send on a closed connection. Without it in `ECHO_WAIT_S = 6.0` the line is published again with `lost`. A message is meant for one channel: if the bridge has moved to another, it is lost, never sent there.

- [ ] **Step 1: failing tests**
  - `clean`: `"  two\non me "` → `"two on me"`; 5,000 characters → 200; `"a\u202eb\x07c"` → `"abc"`; `None`, `5`, `["x"]` → `""`; accents and `ñ` stay.
  - `Throttle(1, 3)`: three at once pass and the fourth does not; one more a second later; another key is not affected; 300 keys leave 256.
  - `say`: before connecting and after `stop` → `"not connected to the group"`, with nothing published nor sent; connected → `""`, published once with `own`, and sent in an envelope with the handle, the time and the event above; two at once leave in order, a second apart; during a replay it is sent, though the state is not.
  - its echo: in time → nothing more is published; none in 6 s → the same line once with `lost`; one that comes later shows nothing.
  - the group is deleted between the two: `lost`, and nothing on the other channel.
  - received: published with the cleaned text and handle, `own` false; an empty or absurd one is dropped without raising; the fourth in a second from the same pilot is dropped, and so is the eleventh in a second whoever sends it (one a second is the limit of the design; three at once are let through because the network delivers in bunches).
  - `AppServices.say`: with the group off, and with it on.
  - SETTINGS says that what you write in the chat goes to the group.
- [ ] **Step 2: run** `tests\test_chat.py` — Expected: FAIL, `helpers.realtime.chat` does not exist. **Step 3: implement. Step 4: run** it with `tests\test_realtime.py`, `tests\test_app_services.py` and `tests\test_settings_page.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Carry the group's chat on its channel".

### Task 2: Under the pilots

**Files:**
- Modify: `src/helpers/overlay/state.py`, `src/helpers/overlay/panel.py`, `src/helpers/overlay/overlay.py`, `src/helpers/core/app_services.py`
- Test: create `tests/test_overlay_chat.py`

**Interfaces:**
- Consumes: `CHAT_CHANNEL` and its content (Task 1); from the zoom, `place.top_left` and `panel.settled_height`, which does not count the messages.
- Produces: `Tracker.add_chat(handle, text, t, own=False, lost=False)`; `S.chat`, a tuple of `(at, handle, text, own, lost)`, oldest first; `Overlay.add_chat(message)`; `panel.CHAT_LINE_H = 19`, `panel.CHAT_SHOW_S = 15.0`, `panel.BOX_H = 30`, `panel.CHAT_MAX_H = 91`, `panel.chat_lines(S) -> list` (the ones that show now, three at most) and `panel.chat_height(S) -> int`.

The drawing is the approved one: a line, then the name in cyan (amber if it is yours) at 25 and the words at 126 up to the edge; it fades in its last two seconds. A lost one says `not sent: ` and its words, in red. Its age comes from `S.t`, which moves with each redraw. The window's bitmap is `CHAT_MAX_H` taller. The messages go under what the overlay's corner holds, so your own block does not move for them; only when they do not fit on the screen does `place.top_left` take the window up, until they are gone.

- [ ] **Step 1: failing tests**, with a canvas that writes down what is drawn
  - of five messages the last three show, the oldest on top; one of 14.9 s shows and one of 15.1 s does not, with no new frame between them; from second 13 it fades.
  - the height grows 23, 42 and 61 px, in both layouts, in PVE and in PVP, and at the main menu; without messages every check of `tests/test_overlay.py` and `tests/test_overlay_pvp.py` passes unchanged.
  - the longest name and 200 characters stay in their columns.
  - `Changes`: a new message redraws, the same ones do not, and a fading one redraws eight times at most.
  - at the bottom of its monitor, with eight pilots and three messages, at 1× and at 2×, the window goes up just enough and comes back to its place when they are gone; `overlay.position` is not saved; in the middle of the screen it does not move; during a drag it follows the cursor only.
  - during a replay the messages show too.
  - `AppServices` feeds the overlay while it runs, on the wx thread, and stops when it stops.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** the four overlay files and `tests\test_app_services.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Show the group's chat under the pilots".

### Task 3: The conversation in GROUPS

**Files:**
- Create: `src/helpers/ui/chat_section.py`
- Modify: `packages/wxhud/src/wxhud/painter.py`, `packages/wxhud/src/wxhud/textfield.py`, `src/helpers/ui/groups_page.py` (`bus` as its first parameter; the section after YOUR GROUP), `src/helpers/ui/main_window.py`
- Test: create `tests/test_chat_section.py` and `packages/wxhud/tests/test_wrap.py`; `packages/wxhud/tests/test_textfield.py` (its check of the constructor's parameters), `tests/test_groups_page.py`

**Interfaces:**
- Consumes: `CHAT_CHANNEL`, `REALTIME_STATUS_CHANNEL` (`{"state": "connected", "group": name, …}`), `AppServices.say`.
- Produces: `Painter.wrap(text, size, width, weight=400) -> list[str]`, cut at spaces, and inside a word that is longer than the line; `TextField(…, on_enter=None, on_escape=None)`: each is called with the text after the field has done its own part, never on a loss of focus; `ChatSection(bus, services, now=datetime.now)` with `.widget`, `.close()`.

CHAT has a list of 132 px, each message with its hour (`21:04`), its name and its words whole, on as many lines as they need; under it a field, `Write to your group`, and `SEND`. It keeps the last 200. A line with the group's name in the middle marks each change of group. Before the first message it says `Nobody has said anything yet.`

- [ ] **Step 1: failing tests**
  - `wrap`: a text that fits is one line; the lines, joined with a space, are the text; none is wider than the room; a word of 300 letters is cut; an empty text is `[""]`.
  - `on_enter` and `on_escape`: with Enter, with Escape, and not when the focus goes.
  - a message from the bus shows whole with its hour, name and colour, on the wx thread; the 201st takes the first one out; a lost one says `not sent: `.
  - at the end of the list a new one scrolls to it; with the player further up, nothing under their eyes moves.
  - Enter and `SEND` say it through `services.say` and empty the field; refused, the field keeps it and under it `Not sent: the group is switched off` shows in red until the next try; an empty field sends nothing; more than 200 characters cannot be typed nor pasted.
  - another group's name adds its line, the same group's reconnection does not; `close()` leaves no subscription.
  - at the window's smallest size nothing leaves the section.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** the four files and `tests\test_main_window.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Show the group's conversation in GROUPS".

### Task 4: Trying it alone, and the docs

**Files:**
- Modify: `tools/realtime_tester.py`, `README.md`, `docs/GUIDE.md`
- Test: `tests/test_realtime_tester.py`

- [ ] **Step 1: failing test**: with `--talk`, `pilot_words(index, t) -> str` gives each invented pilot something to say every 20 to 40 s, never two of them in the same second, one of 200 characters and one with accents; what they send is accepted whole; a message from the app is printed as `<- NAME says: …`. **Step 2: run** — Expected: FAIL. **Step 3: implement**, and the docs: README's highlights, controls and what goes to the group; the GUIDE's overlay, Groups and tester sections. **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Let the invented pilots talk, and document the chat".

### Task 5: Writing from the game

Tried with the user and the game open on 2026-12-25: the game lets no other program's hotkey
through (`RegisterHotKey` gives nothing with it in front), does nothing itself with Ctrl+Alt and
Home, End, Insert, Page Up or Page Down, and the state of the keys can be read all the same, as
the overlay does with Ctrl+Alt. Windows refuses the keyboard to a program that is not in front;
joined for an instant to the input of the window that is (`AttachThreadInput`) it gives it, in
about 0.15 s, and the way back takes as long. The user chose **Ctrl+Alt+Home**.

**Files:**
- Create: `src/helpers/overlay/chat_box.py`, `src/helpers/ui/chat_field.py` (the field that `chat_section.py` has now)
- Modify: `src/helpers/overlay/grab.py`, `src/helpers/overlay/overlay.py`, `src/helpers/overlay/panel.py`, `src/helpers/core/app_services.py`, `src/config.json.template` (`"chat_key": "home"` after `zoom` in `overlay`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_page.py` (`RESTARTS["overlay.chat_key"] = ()`), `README.md`, `docs/GUIDE.md`
- Test: create `tests/test_chat_box.py`; `tests/overlay_fakes.py`, `tests/test_settings_model.py`, `tests/test_settings_page.py`, `tests/test_app_services.py`

**Interfaces:**
- Consumes: `AppServices.say(text, group)`, with the id of the group there was when the box was opened (`current_group(config)`, `""` for Everyone): one written for a group that is gone is not said to Everyone; `TextField(on_enter, on_escape)`, `panel.BOX_H`.
- Produces: `Win32Input.key(vk) -> bool` (down, or pressed since the last look); `chat_box.KEYS = {"home": 0x24, "end": 0x23, "insert": 0x2D, "pageup": 0x21, "pagedown": 0x22}`; `chat_box.Desktop` with `foreground() -> hwnd`, `give(hwnd) -> bool`, `held(vk) -> bool`; `ChatBox(say, desktop=None, make_window=None)` with `open(rect, scale, group, name) -> bool`, `place(rect, scale)`, `tick()`, `close()`, `writing: bool`, `note: str`; `S.writing` and `S.chat_note` on the state; `panel.box_rect(S, compact) -> (x, y, w, h)`, where the words go; `panel.chat_button_rect(width, height=HMAX)`, left of the zoom's buttons; `Overlay(…, say=None)`.

The overlay draws the box of the approved drawing (`>` and `ENTER sends · ESC closes`), and `ChatBox` puts over `box_rect` a borderless window with one wxhud `TextField`, at the overlay's own scale, always on top and out of the taskbar; it is made when the box opens and destroyed when it closes. The overlay reads `overlay.chat_key` as it draws, like its mode, and looks at the key at each poll, every 15 ms while Ctrl+Alt is down or somebody writes. The keyboard goes back when Enter or Esc is let go, not before: held down, it would repeat itself in the game.

- [ ] **Step 1: failing tests**, all with a fake desktop and a fake window
  - Ctrl+Alt and the key open the box over the overlay's own drawing, at every zoom, in both layouts and modes, and remember which window had the keyboard; the CHAT button does the same, and the buttons do not touch, stay inside the panel and leave the drag as it is.
  - Enter says it, closes and gives the keyboard back to that window; with nothing written it only closes; refused, it stays with the words and the reason in amber in the place of the hint; Esc forgets the words, closes and gives the keyboard back.
  - the keyboard goes elsewhere: it closes, keeps the words for the next time in the same group and gives the keyboard to nobody.
  - Windows does not give it the keyboard: it closes at once and says so in the log; no key of the player goes to a box that looks open and is not.
  - the key again with the box open: nothing new opens and the words stay.
  - the box moves with the panel when pilots or messages come and go; it closes with the overlay and when a drag begins. (Live data lost closed it too, until the final review: see the design.)
  - `off` does nothing; another key in SETTINGS works at once.
  - SETTINGS > OVERLAY has **Chat key** with HOME, END, INSERT, PAGEUP, PAGEDOWN and OFF, `With Ctrl+Alt it opens a line to write to your group. The game does not get your keys until Enter or Esc.`
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them with the overlay's files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Write to the group from the game".

### Finish

- [ ] Whole suite; the messages and the box drawn offscreen beside the approved drawings, in both layouts and both modes.
- [ ] One fresh reviewer on the whole branch, read-only; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only`, `git worktree remove`, `git branch -d`. No push, no release.
- [ ] With the user: the tester's pilots talking on the overlay, and an answer written from the game to a second copy of the app.
