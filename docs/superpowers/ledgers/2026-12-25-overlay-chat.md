# SDD ledger — plan: docs/superpowers/plans/2026-12-25-overlay-chat.md
Pre-flight: T1 gives CHAT_CHANNEL with {"handle","text","own","lost"}, AppServices.say; T2 and T3 consume the channel, T3 say — match.
Pre-flight: T2 consumes place.top_left and panel.settled_height from the zoom (branch overlay-zoom, in review while this starts) — match; settled_height does not count the messages.
Pre-flight: T1 and T2 both change app_services.py: T1 adds say(), T2 a subscription in _subscribe_overlay — not the same lines.
Ruling: tasks 1 and 3 are written by the harness agent (items 301, 302) against my checks, at the same time as the zoom — the user wants it used — cost if wrong: a round of review.
Ruling: task 2 starts on top of overlay-zoom before that is merged, and is rebased when it is — nothing waits — cost if wrong: a small conflict.
Task 2: complete (commits ee6c681..ee2a18d, tests: bash -c 'export PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8; for f in test_overlay test_overlay_grab test_overlay_pvp test_overlay_zoom test_overlay_place test_app_services test_overlay_chat; do l=$(scDashBoard/.venv/Scripts/python.exe -B tests/$f.py 2>/dev/null | tail -1); echo "$f: $l"; [ "$l" = "FAILURES: none" ] || exit 1; done' → test_overlay_chat: FAILURES: none)
Task 1: complete (written by the harness agent, cherry-picked: "Carry the group's chat on its channel", "Harden the group's chat against floods, huge messages and dead connections"; tests: test_chat.py, agent_chat.py, test_realtime.py, test_app_services.py → FAILURES none), reviewed by me: a flooder silenced everybody, a huge message was cleaned whole, a dead connection left lines looking sent; all three pinned and fixed.
Task 3: complete (written by the harness agent, cherry-picked: "Show the group's conversation in GROUPS", "Make the GROUPS conversation readable with real-length names"; tests: test_chat_section.py, agent_chat_section.py, test_groups_page.py, test_wrap.py → FAILURES none), reviewed by me and drawn; I kept the words off the scroll bar.
Task 4: complete (tests: test_realtime_tester.py, test_settings_page.py → FAILURES none; README picture of GROUPS redrawn).
Final review: fresh reviewer (opus), report in _archive/work/review-chat/REPORT.md: 2 critical, 4 important, 11 minor. Fixed on branch `chat`, the same commits rebased onto main with the zoom. Every fix RED→GREEN.
Final: fixed two pilots with one name that never read each other (own lines known by their id) — tests/test_chat.py "two pilots with one name read each other"
Final: fixed the words for a private group that went to Everyone — tests/test_chat_section.py "for whom", tests/test_groups_page.py "the group moves", tests/test_chat.py "for one group"
Final: fixed piles of accents over the overlay — tests/test_overlay_chat.py "piled", tests/test_realtime.py
Final: fixed the messages that fell off with more than ten pilots — tests/test_overlay_chat.py "crowded"
Final: fixed the conversation that stopped following when narrower — tests/test_chat_section.py "scrolling"
Final: fixed `not sent` of words that did arrive — tests/test_chat.py "lost"
Final: regraded from minor and fixed: a minute without chat with the game closed, and Unknown for the whole session (what the player gets: "Not sent" for a minute after each JOIN, and friends without a name); the focus after SEND; the limit by the raw name; the lines kept for every width; CHAT hidden without the groups functions; a line before anybody speaks; words of the docs; a check that could not fail.
Final: suite 99/99; mutants 36/37 (the one left showed a rule that was not needed: taken out); the reviewer's probes on the fixed tree: seven random runs over the real library with no line in the wrong place, silent or twice; whole app: all good; exe built, self-test ok.
Final: Ruling: the words in the field when the group changes show as not sent and leave it, instead of asking for a second Enter — who reads "not sent" presses Enter again and again — cost if wrong: they are written again.
Final: Ruling: the field says `Write to <group>` instead of the plan's `Write to your group`, also with the caret in it — it is the only place that one looks at while writing — cost if wrong: none seen.
Final: Ruling: a message that comes back after being told lost shows again as said, against the plan ("one that comes later shows nothing") — it is the only proof that the red line was wrong — cost if wrong: one line more.
Final: Ruling: it joins the group after three seconds without the game, not sixty, and again when the game says the name — SETTINGS already said it — cost if wrong: the others see the name change once.
Final: Ruling: the first eight pilots have a row — the bitmap has room for eight, with the messages under them — cost if wrong: in a larger group nothing says that there are more.
Final: minor (deferred): quitting within a second drops the lines that wait their turn.
Final: minor (deferred): the wheel over the conversation does not move the page, not even at its end.
Final: minor (deferred): with a capture, a message from just before Play goes at Play, and one that comes while it is paused does not show on the overlay.

# Task 5, writing from the game (branch chat-box, from main 4725942)
Task 5: Ruling: no RegisterHotKey nor a `chat_key_error` in SETTINGS — the game lets no other program's hotkey through (tried with the user); the overlay reads the key at its poll — cost if wrong: none seen.
Task 5: Ruling: the keyboard goes back when the key that closed the line is let go — held down it would repeat itself in the game — cost if wrong: a tenth of a second.
Task 5: Ruling: words left half written for another group are not brought back — they were not for this one — cost if wrong: they are written again.
Task 5: Ruling: CHAT is at the left of the zoom's buttons, and the letters are the overlay's, 12 px — as in the approved drawing.
Task 5: complete (commits 119b294..a111e4a).
Final review of Task 5: fresh reviewer (opus), report in _archive/work/review-box/REPORT.md: 0 critical, 1 important, 12 minor. Fixes in 10ce370, each RED→GREEN in tests/test_chat_box.py, test_app_services.py and wxhud's test_window.py; mutants 41/41.
Final: fixed the line does not say for whom it is (private words to Everyone) — "it says for whom it is".
Final: regraded from minor and fixed, because keys reached the game or words were lost: data that stops in the middle of a sentence; a held Enter, Esc or Alt+F4; nobody with the keyboard; the opening key that moves the caret; the KeyError of CHAT with no data; the window that stays; the overlay stopped last; the euro sign; -1.
Final: Ruling: the line stays when the game goes quiet, against the plan ("when live data is lost") — the rest of the sentence was keys for the game — cost if wrong: the last picture stays until Enter or Esc.
Final: Ruling: with a refresh rate under 5 a quick chat key may be missed; SETTINGS says so and the poll is not changed — nobody sets it so low, and looking faster would redraw faster — cost if wrong: one presses for longer.
Final: minor (deferred): words left half written for a group that is deleted go without a word at the next opening.
