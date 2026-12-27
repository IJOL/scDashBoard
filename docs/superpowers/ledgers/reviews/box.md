# Final review: writing to the group from the game (`chat-box`, 4725942..a111e4a)

**Verdict: ready to merge with fixes.** 0 Critical, 1 Important, 12 Minor.

The dangerous part, taking the keyboard and giving it back, is sound in everything that can be tried without a desktop. The one thing that has to change first is that the line does not say for whom it is. Most of the rest is one or two lines each.

Everything was checked on copies under this folder (`tree` = the branch, `base` = 4725942). Probes are in `probes/`, their output in `out/`, pictures in `pics/`. Line numbers are the branch's. No window was shown, no key pressed, no real window given to `Desktop.give`. What wx does by itself was read in the machine code of the installed library (`out/wx-*.asm.txt`).

I tried a fix for each finding but 11, 12 and 13 on another copy (`fixed`, diff in `out/fixes.diff`): the probes then pass, and of the seven test files I ran there only the checks fail that pin findings 2 and 4. It is a sketch without tests of its own, not something to merge.

## Strengths

- **Without a box, nothing has changed.** The same scripted session through both trees (two layouts, two modes, two zooms, menu, pilots, messages, buttons, a drag, stale data): every picture, place, saved setting and pace of the poll is the same, 681 lines and 256 redraws (`p06`). With a box that nobody uses, only `CHAT` among the buttons and the fast poll while Ctrl+Alt is down are new, as designed.
- **`Desktop.give` is right on every path** (`p01`, on a made-up user32): refused, joined, not joinable, nobody in front, ourselves in front, an exception while joined. The threads never stay joined.
- **The states hold.** 153 random sessions, 5966 events, 411 lines opened, with Windows refusing or saying yes and doing nothing: Enter says it once and to its group, refused words stay, the words are always over their frame, no closed line keeps the keyboard, the poll goes back to its pace (`p09`).
- **The words stay in their frame** at 4 Windows scales, 8 zooms and both layouts (`p07`, `pics/`).
- **No leaks:** 400 lines opened and closed leave the same GDI and USER objects (`p04`).
- An old `config.json` without the key gets Home; odd values switch it off and raise nothing; everything that the box imports is reachable for the packager (`p11`).
- The whole suite passes on my copy: 101 of 101.

## Issues

### Critical

None.

### Important

**1. The line does not say for whom it is, so private words can go to Everyone.**
`src/helpers/overlay/chat_box.py:160` (no `placeholder`), `src/helpers/overlay/overlay.py:532` (only the id is passed).

- *What happens:* a private group may be deleted by its creator while you fly, and the app goes to Everyone by itself. Nothing on the overlay says so. The line then opens for Everyone, looks the same as always, and Enter says the words there.
- *Checked:* `p02`, 9, with the real `GroupMembership`: the group goes, Ctrl+Alt+Home, `ambush at the jump point, 21:00`, Enter: said to Everyone. Neither the overlay's words nor the field name the group.
- *Why it matters:* the protection there is (`the group has changed`) only covers a group that goes while the line is open. The design settled this for the window's field ("one group, the one that the field names"), and the GUIDE (line 317) and `ChatField`'s own docstring say it of every field. For this one it is not true.
- *Also:* words left half written for the group that has gone are dropped without a word at the next opening (read only). GROUPS shows them as `not sent`.
- *Fix:* pass the name too and give the field `placeholder=f"Write to {name}"`; it already stays with the caret in it. `pics/hint-now-and-proposed.png` shows that it fits, in the compact layout too.

### Minor

**2. If the data stops for four seconds while you write, the rest of the sentence goes to the game.** `overlay.py:485` and `:561`. The line closes by itself and the game gets the keyboard, so with `engaging the vanguard, eject if you must` the game receives ` eject if you must` as keys (`p02`, 5). It is what the plan says ("when live data is lost"), but the user may not have seen this consequence. It is rare: a recorded session of 22 minutes, with menus and loading, has no gap over 0.06 s (`p03`). Fix: keep the line until Enter, Esc or the keyboard going, and show the telemetry's state afterwards. Worth a question to the user.

**3. The window of a closed line can stay on the screen, and takes clicks.** `chat_box.py:125`. wx's `Destroy()` hides a window only when another of its windows shows, and deletes it when wx is idle. Usually the app's window is in the tray, and Windows' own message boxes never let wx be idle. So with the update question unanswered (`gui.py:177`), every line that closes leaves its window, a dark strip over the game, until the question is answered. A click on it takes the keyboard; Esc does not close it, and Enter says what is written in it and raises an `AttributeError` (`p04`; `p02`, 8; the message box itself read only). Minor because that question is about to become a window of the app. Fix: `self.frame.Hide()` before `Destroy()`, and ignore keys once the line is closed.

**4. A key held for longer reaches the game.** `chat_box.py:40`, `:191`, `:222`. Enter is given back after 0.5 s though it is still down, and there it may open the game's own chat. Esc waits or not depending on how fast the keyboard repeats, because each repeat starts the count again. After Alt+F4 the keyboard goes back at the next poll, with both keys down: held, they would close the game (`p02`, 1 and 2). Fix: wait for the key as the docstring says, with a limit of about 3 s; do not restart the count; wait for F4 and Alt too.

**5. When nobody has the keyboard, the line closes and gives it to nobody.** `chat_box.py:184-190`. `GetForegroundWindow` may answer nothing: with the session locked, at a UAC prompt, or while a window is losing it. The line closes at once, the words are kept, and the game is not offered the keyboard (`p02`, 6). The same if Windows says yes at the opening, the game loses the keyboard and it has not come in 0.3 s (`p19`; in the user's test it came in time). Whether Windows then finds the game by itself only a real desktop can tell. Fix: take "nobody" as "not decided yet", and if the line has to close with nobody in front, give it to who had it.

**6. `CHAT` clicked, Ctrl+Alt still down, and the data goes stale: `KeyError: 'chat'`.** `overlay.py:365`. The button that is held under the mouse no longer exists in the status panel. It is logged once and the overlay keeps showing the last live picture until Ctrl+Alt goes up (`p02`, 4). Fix: forget the pin when it is `chat` in `_draw_status`.

**7. The key that opens the line also moves its caret.** `chat_box.py:84` (the field takes every `home`). Pressed again, or held until it repeats, Ctrl+Alt+Home puts the caret at the start: with `half a sen` kept, going on gives `tencehalf a sen`. With Shift down as well it selects everything, and the next letter deletes the kept words (`p02`, 3). Fix: `BoxField` ignores named keys that come with Ctrl+Alt.

**8. `€` cannot be written.** `packages/wxhud/src/wxhud/window.py:295`, with `textfield.py:397`. `@`, `#` and `|` can. wx takes Ctrl+Alt off a character made with AltGr only if it has a byte in the C locale, which wxPython sets, and the euro has none; the field then takes it for a shortcut (`p10`). The GROUPS field has the same defect in the base. Fix: in `_on_char`, a character that brings both has neither.

**9. If the app quits with the line open, the keyboard is in a window that does not answer.** `app_services.py:214`. The overlay stops last, after the group, whose goodbye may take up to 8 s with the window's thread blocked (`p12`). It happens when an update that you accepted finishes downloading while you write. Fix: stop the overlay first when closing.

**10. At exactly -1 the words are somewhere else.** `chat_box.py:120`. For wx, -1 means "wherever": asked for `y = -1`, the window is at 200 (`p15`). Only with a screen above or at the left of the main one, and on one exact pixel. Fix: `wx.SIZE_ALLOW_MINUS_ONE`.

**11. With a low refresh rate the key is missed.** `overlay.py:204`, `:626`. The idle poll goes at the overlay's rate: a normal Ctrl+Alt+Home is missed 77 % of the times at 1 Hz, 35 % at 2 Hz and 3 % at 3 Hz, and never from 5 Hz on; the default is 10 (`p05`, 60 tries each). Fix: look at least every 200 ms while there is a chat key, or say it in the setting.

**12. No test looks at the code that touches Windows.** `chat_box.py:64`, `grab.py:98`. Leaving the threads joined, answering yes when Windows said no, never seeing the key, never destroying the window: `tests/test_chat_box.py` passes with each of them (`p13`). `give` can be tested with a made-up user32: `probes/p01_give.py` is nearly that test.

**13. The words, where they are not quite true.** GUIDE line 317 (finding 1); line 99 gives the height with messages and not the 30 px of the line. "Redraws at most" (`settings_schema.py:94`) and "ten times a second, the most it does" (GUIDE line 145): with the line open or Ctrl+Alt down it is 23 a second, not 11 (`p18`). The comment at `chat_box.py:102` says that Alt+F4 closes "as with Esc", but it keeps the words. The rest of what README, GUIDE and SETTINGS say of the line agrees with the code.

## To try with the user

In this order: the first one cannot fire anything.

1. **Without the game**, a capture playing and Notepad in front: Ctrl+Alt+Home, write `@ # € ~ ñ á ¿`, Enter, and go on typing at once. The rest must land in Notepad. Again with Esc.
2. **On foot in the hangar:** the same, then WASD without a click. Does a light strip flash when it opens? Do the letters look like the rest? They have the colour fringes of ClearType and the overlay's do not (`pics/full-1x.png`).
3. **Keys that were down:** hold W, open the line, let W go while writing, Enter. Does the pilot stop? In the ship, watch Ctrl and Alt: they are always down when the game loses the keyboard, and it never sees them go up. Does the ship go on strafing?
4. **The mouse in flight:** with the line open, does the ship go on turning? Open it with the fire button held.
5. **A click on the game:** the line closes; press the key again and the words are back.
6. **Alt+Tab**, quick and slow: where does it land? The line should be in the list as `scDashBoard: write to your group`, and go as soon as the list takes the keyboard.
7. **Win+L, and a UAC prompt,** with the line open: when you come back, who has the keyboard?
8. **Drag the overlay with the line open.** The game gets the keyboard back in the middle of the drag: does it take the mouse too, and the overlay jump?
9. **During a loading screen,** press the key. The two programs share their input for an instant: does the overlay freeze until the game answers?
10. **Hold Enter for a second:** does the game open its own chat (finding 4)?
11. `CHAT` with the mouse, the overlay at the bottom of the screen, on the second monitor, and at 2×.

## Declined to judge

- **What the game's anti-cheat thinks of joining its input:** the user did it twice and nothing happened; I cannot tell more.
- **Monitors with different scales:** both are at 100 % here.
- **The game run as administrator:** Windows gives neither the key nor the keyboard; the frame would flash and only the log says why.
- **An IME:** the project writes in Spanish and English only.
- **`~` and other dead keys followed by a space:** wxhud takes the space bar by itself; it is in step 1 above.
- **Opening by surprise, Home and then AltGr:** it needs both within 96 ms; from 110 ms on, never (`p05`), and one hand does both.
- **Enter closes the line, and the hint only says "sends":** it is in the approved drawing.
- **The key works with any program in front:** the overlay is there too.
- **The packaged exe:** not built, only read; its self-test names the new modules.
- **Exclusive full screen:** the GUIDE says that it is not for it.

## How it was run

- The whole suite ran once, before the message that the user was playing. After it: one short probe at a time, at the lowest priority.
- `p03` read `captures/session-02.jsonl` once, also before the message that asked not to touch that folder. It took only the times and the game's state, and has not been run again.

## Assessment

**Ready to merge? With fixes.** Finding 1 has to go in first: it is small, and it is the one that a player would not forgive. I would also take 3, 4, 6 and 8 before the next session with the user, because they are a line or two each and that session would meet them. Finding 2 is a question for the user. The others can wait. I would not change the structure: a small window over a frame that the overlay draws, with the poll looking after both, holds up well.
