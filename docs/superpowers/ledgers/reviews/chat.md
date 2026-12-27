# Final review: the group's chat (`overlay-chat`, 8ec2f7f..79d8f64)

**Verdict: merge with fixes.** 2 Critical, 4 Important, 11 Minor. The six serious ones are small. I tried a fix for each on a copy: every one worked, and only one existing check has to change (`trial-fixes.diff` beside this file: a trial, not a patch to apply blindly).

How it was checked: read whole, then probes on copies in this folder (`probes/pNN_*.py [tree]`, their output in `out/pNN.txt`). Where it matters they run the real `AppServices`, `RealtimeBridge`, `GroupMembership`, `GroupsPage`, `ChatSection` and the real `realtime` 2.34.3 library over a socket made of memory. Nothing was shown on the desktop, nothing was connected to, and no checkout was changed.

## Strengths

- **The bridge keeps its accounts well.** Five random runs of six apps that write, join, leave, create, delete, switch the group off and on and lose the network, in any order: 1,957 lines taken, none on another group's channel, none gone without a word, none told or sent twice (p05). The window never waited more than 215 ms, which is the older wait of the switch. No deadlock.
- **The overlay goes up and comes back exactly.** 500 random corners, zooms, layouts, Windows scales and monitors, 203 of them dragged as a message came: no problem, nothing saved (p21).
- **Without messages it is the overlay of before**, moment by moment in place and pixels (p19). One difference: with eight pilots and an event at 1.5× or 2×, one more row shows the red edge's glow, which the smaller bitmap used to cut.
- **It is cheap**: 2 ms a message in the whole window with 200 kept, 14 ms a step of a resize, 0.3 ms more a redraw of the overlay (p06, p10, p15). `Painter.wrap` lost no letter and passed no edge in 3,000 random texts (p23).
- **Nothing said reaches the log**, also through cuts, a deleted group and broken messages (p24). An older app ignores the chat cleanly (p11).
- It looks as the approved drawings, also in the smallest window. The README and the guide do not promise writing from the game.
- The branch alone passes 98 of 99 test files (the other is the known cp1252 one). `main` has four commits after its base, in the same overlay code: put together there are no conflicts, 99 of 99 pass, and the overlay probes give the same.

## Critical

### C1. Two pilots with the same name never read each other, and both see their words as sent

`src/helpers/realtime/bridge.py:678-686`

**What happens.** `_receive` takes any chat line under my name for my own echo and drops it. It has the message's id, but only uses it to stop the wait.

**When.** The usual start is enough. Without a frame from the game in 60 s the bridge joins as `realtime.username`, which is empty in the template, so as `Unknown` (`:183`, `:591-601`). It keeps that name for the whole session, also after the game says the real one (`:391`). The README's order is "run scDashBoard, then start the game", and *Start with Windows* does the same. So two friends who never filled SETTINGS › *Name in the group* are both `Unknown`, in the game too. The same player on two PCs is the other case.

**Checked.** p01: each of the two sees only its own lines, none marked as lost, while a third pilot reads them all. p02: they are still `Unknown` once the game has said their names.

**Why it matters.** The chat does not work between them and looks as if it did. A try with a second copy of the app, the game closed on both, would meet it at once.

**Fix.** Know the echo by its id: keep the last ids sent, take only those as mine, and pass any other line to `_receive_chat`. Tried; no existing test breaks (the one that should have is Minor 11). Older than the branch, and worth doing with it: rejoin once when the game says the name.

### C2. Words that a private group did not take go to Everyone with the next Enter

`src/helpers/ui/chat_section.py:283-294` and `:217-235`; `bridge.py:239-255`

**What happens.** When the group is gone, the bridge moves to Everyone by itself. Enter in the gap says `Not sent: not connected to the group` and keeps the words. Two seconds later the same Enter publishes them to Everyone.

**When.** Its creator deletes the group; or everybody in it is silent for 30 s, since any player's list of groups then removes it (`20261222000000_groups.sql:85-88`). So a network cut does it too, and that is when one gets "Not sent" and tries again.

**Checked.** p04, whole stack: a stranger in Everyone reads `the loot is in bunker 7, the code is 4512`. At that second Enter the window still says `YOUR GROUP Night Ops PRIVATE`, because the list is read every 5 s (picture: `out/p04-twice.png`). The only sign is the thin `Everyone` line in the list. A single Enter just after the move does the same.

**Why it matters.** It cannot be taken back. The plan's review focus 1 and GUIDE:294 ("it never goes to another group") say that it does not happen. Lines already sent are safe; it is the words in the field that are not.

**Fix.** The words belong to the group where they were begun. If it is another one at Enter, do not send: `You are in Everyone now: Enter again says it there`. Tried: nothing reaches the stranger. Safer still: `say(text, group)`, compared by the bridge under its lock, and by the group's id rather than its name.

## Important

### I1. Anybody can paint over the whole overlay with stacked accents

`src/helpers/realtime/chat.py:34,50`; drawn in `panel.py:964-977`

`clean` takes out control, format, private, surrogate and unassigned characters, but not combining marks. A short word with 196 accents paints from the first row of the overlay down to its own line: over the hull, the mission and the pilots (p09, `out/marks/overlay-accents-above.png`). It needs no tampered client: paste it in the field and press Enter (p27).

One joker hides part of everybody's HUD in a fight, 15 s a message. It breaks the plan's "can neither raise nor draw outside its column".

**Fix.** Two marks in a row at most, in `clean`. Tried: nothing outside the line. The pilots' rows have the same hole since before (`payload._text`, p26), so far only for a tampered client or an odd *Name in the group*: mend both in one place.

### I2. With more than ten pilots in the group the messages fall off the overlay, the newest first

`src/helpers/overlay/panel.py:36-37, 108-109, 958-961`

The rows have no limit and the bitmap is made for eight. In the full layout, 10 pilots still leave the three messages, with 12 only the oldest shows, and with 14 none, in PVE and PVP; in the compact one, one of three with 14 (p08). By the sums the newest goes at 11.

Everyone, where everybody starts, has no limit of pilots. There the overlay would say nothing of the chat, with no sign of it.

**Fix.** Draw `S.participants[:MAX_PARTICIPANTS]` in `height` and `_rows`. Tried: all three show with 20 pilots and the overlay's tests pass.

### I3. After the window is made narrower, the conversation stops following

`src/helpers/ui/chat_section.py:135-137` (the offset is kept in pixels, `wxhud/scroll.py:108`)

Narrower, long messages take more lines and the end moves away: 588 of 588 becomes 588 of 1308. From then on the list does not count as being at its end, and new messages come in below, out of sight, until the player scrolls down by hand (p07: 1200 to 640 px and 790 to 560 px).

**Fix.** In `_Viewport.layout`, remember whether it was at the end and go back to it. Tried.

### I4. `not sent` is said of words that the group reads

`src/helpers/realtime/bridge.py:519-524`, `:678-686`, `:511-518`

Two ways, both with the real library (p03):

- The network stops for some seconds and the socket does not notice. TCP delivers when it is back: told lost at 6.3 s, read at 8.0 s.
- The socket closes. The library keeps the message for 10 s and sends it after rejoining, but the app gave it up at 6: told lost at 6.4 s, read at 7.0 s.

The echo then comes back, late, and proves that it left; the bridge ignores it. So when a stop lasts more than six seconds and the socket survives it, the red line is wrong each time. The player repeats the message and the group reads it twice, or believes that nobody knows.

**Fix.** Remember the ids told lost and, at their echo, publish the line again as sent (tried). And do not give the library a line while its socket is down: what the app has given up must not leave later.

## Minor

1. **The limit of one pilot goes by the raw name** (`bridge.py:709`). With characters nobody sees after it, one `Mallory` gets 10 lines in at once instead of 3; at 20 a second another pilot was heard 0 times out of 10, so finding 303 is only half closed. Names of 250 KB are kept whole: 64 MB (p17). Needs a tampered client. Fix: count by the name that is shown (tried: 3 lines, 10 of 10 heard, 0 MB). Against invented names, let pilots who are in presence skip the common limit.
2. **A minute without chat after each start, JOIN, CREATE or LEAVE with the game closed** (`bridge.py:113, 591-601`). Each session waits 60 s for a frame, also with the name filled in, while YOUR GROUP already shows the new group (p22, at scale). The wait is older; the chat makes it visible. Fix: with no telemetry connected, join at once with the configured name.
3. **After a click on SEND the focus stays on the button** and what is typed next is lost (`chat_section.py:185, 283-294`, p07). Fix: give it back to the field, without selecting refused words.
4. **Quitting drops the lines that wait their turn**, and nobody is told: two lines quickly and Quit within a second (`bridge.py:216-235`, p13). Fix: send them first; quitting already waits for the LEAVE.
5. **Each message keeps its wrapped lines for every width it has had** (`chat_section.py:60, 69-74`): 58 MB after one drag of 700 px with 200 long messages (p06). Fix: keep the last width.
6. **The wheel over the list never moves the page**, not even at the list's end (`wxhud/scroll.py:119-125`, p07). In the smallest window the list is 36 % of the page. Fix: when a notch changes nothing, let the page have it.
7. **With a capture**, a message from just before Play goes at Play, and one that comes while it is paused never shows on the overlay (`overlay.py:401-405`, `state.py:456`, p12). Fix: hand the messages to the new tracker, and put them on the state at each tick, as the speed and the pause.
8. **CHAT can stay hidden until a restart** (`groups_page.py:202-206`): GROUPS opened with no connection, then one pasted to a project without the groups functions (p14). Fix: show it in that branch.
9. **A group line before anybody speaks** (`chat_section.py:217-228`): `group_gone` carries a `group` too, so if the saved group died while the app was closed, the list begins with `Everyone` beside `Nobody has said anything yet.` (p14). Fix: look only at `connected`.
10. **Words that are not true, or missing.** GUIDE:30 (texts of 120 characters at most; the chat's are 200), GUIDE:97 (up to 307 px tall; 368 with three messages), GUIDE:294 (C2), GUIDE:298 (Minor 1). SETTINGS › *Share with the group* does not name the chat (`settings_schema.py:119`); the lines in APPLICATION do, and are whole in the smallest window (p16). wxhud's README lacks `on_enter`, `on_escape` and `Painter.wrap`.
11. **A check that cannot fail** (`tests/agent_chat.py:481-489`): "an echo of ours that is not ours shows nothing" runs while the made-up server is deaf, so nothing arrives (p25: 0 of 5). It is the only one on C1's path.

Checks to add with the fixes: two bridges with one name; words begun in a group that is gone; stacked accents by the rows they paint; 14 pilots and three messages; a narrower window with the list at its end; a late echo.

## Declined to judge

- **Somebody writes under another's name to third parties**: a client says who it is and the server does not check. The design has no sign-in. To me, a name that only looks like mine shows in cyan, never in amber (p17).
- **A flood by a tampered client with many visible names**: five lines a second at most. The design's answer is to change group.
- **A line whose echo is on its way when one leaves the group** is told lost though it was read: a window of about 0.15 s, seen once in the random runs.
- **The overlay taller than its monitor with the messages**, which the zoom's fit does not count: 7 of the 500 places, all with the compact layout, at the largest zoom that its screen takes, with seven or eight pilots (p21b). The bottom is cut, so the newest message goes first; but there the panel alone already takes most of the screen's height.
- **No messages on the overlay without live telemetry**: it shows the telemetry's state then, and no pilots either.
- **The server closes the channel but not the socket** (read only): each line is told lost and the bridge does not rejoin; as before.
- **A broken envelope is logged whole by the library**: no version of the app sends one; as before.
- **Enter with an input method** (read only): Windows gives those keys another code and the field does not see an Enter. Not tried: it needs a real keyboard focus.
- **Blank-looking messages, right-to-left and very wide letters**: harmless; the user limits the languages to Spanish and English.
- **No sound nor mark for a message that comes with another tab open**: the design says so.
- **Ten lines written at once leave in ten seconds** and all look sent meanwhile: one a second is the design's.
- **The zoom itself**: another reviewer has it.

## The author's rulings

- The two `Ruling:` lines of `progress.md` (the helper writes tasks 1 and 3; task 2 starts on the unmerged zoom): no objection. The second one paid off, it joins today's `main` without conflicts.
- I disagree with one decision of the plan, line 60: "one that comes later shows nothing", pinned by `tests/test_chat.py:285`. It throws away the only proof that a red line is wrong (I4).

## Assessment

**Ready to merge? With fixes.** The sending, the overlay and the drawing are solid. But in the app's usual start two friends may not read each other without knowing it (C1), and a private line can end in front of strangers (C2). Both, and the four Important ones, are a few lines each. After them, rebase on `main` and run the suite.
