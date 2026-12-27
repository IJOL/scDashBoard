# Review of the branch `actions` (the ACTIONS tab)

Base `9259eb0`, head `ad94a6e`. Reviewed 2026-12-25, read-only on every checkout and on git.
Everything was run on a copy in `tree/`. Nothing was shown on the desktop, port 2942 and
`src/config.json` were not touched, and no process of mine is left.

**Verdict: not ready as it is; ready with fixes.** 1 Critical, 5 Important, 6 Minor.

The suite passes on the copy: 81/81 files in 17 s (`out/suite.txt`). Each probe is a script in
`probes/`, with its output under the same number in `out/`.

"The real window" below means the real `MainWindow`, services and gRPC client, never shown,
fed with wx's own mouse messages, against a made-up game on a free port.

## Strengths

- **No press is repeated or left behind by the connection.** 24,177 presses from six threads
  while the made-up game died and came back twelve times on the same port: none arrived twice,
  none more than 0.2 s late, none after its answer had been given (p6). gRPC's own retries are
  off, and the channel is dropped with its stream.
- **A button held down while things change sends nothing.** The list changing, the search being
  typed, telemetry going and coming back, or a capture starting and stopping between press and
  release: no call in any of the four cases (p1, E).
- **The keyboard cannot send.** PRESS and HOLD take no focus, so key repeat has no way in.
- **Quitting is quick and clean** with a press, a hold of 1 s or a list on its way to a game that
  does not answer: nine runs, exit code 0, under 0.2 s, nothing on stderr (p5).
- **A capture that starts between click and answer** behaves as designed: the row says so, a click
  while it plays sends nothing, and the button comes back afterwards (p8, 4).
- **Long lists are fast.** With 400 actions open, a key in the search takes about 60 ms in the real
  window and an answer 40 to 110 ms (p8, 5).
- **Damaged config is harmless.** 84 combinations of wrong `actions.favourites` and
  `actions.hold_ms` all open, hold, star and save (p7).
- The guide's command for trying the tab with the replay tool works as written (p15, on another port).

## Issues

### Critical

#### C1. A double click on a group's title can press another action

`packages/wxhud/src/wxhud/containers.py:402-418`, `scroll.py:106`, `window.py:85`;
`src/helpers/ui/actions_page.py:266,271,323`

**What goes wrong.** The first click closes the group and the list gets shorter. If it was scrolled
near its end, the scroll view pulls it back, so other rows slide under the resting pointer. The
second click lands on whatever is there now. PRESS and HOLD sit in the same columns as the right
end of the title row, where the count is.

**When.** The list is longer than the window and scrolled near its end, and there are rows above for it
to bring down: another open group, or the favourites. The pointer has to be over the right end of the
title. That is where it is if the player has just used a PRESS of that group and moves straight up to
close it.

**How I checked.** In the real window, with 60 actions and two of six groups open, a double click on
the count of CATEGORY 05 made the game carry out `v_do_something_rather_long_016` (p8, 1). With every
group open, over ten layouts, all nine titles in sight of a list that scrolls did the same (p2). With
one group open it depends on the shape of the list: with four favourites and four long categories the
second click pressed a favourite, and with twelve categories it only opened another group (p20). Two
separate clicks do it too, not only a fast double click.

**Why it matters.** The player closes a heading and the ship does something they never pointed at.
This is the defect the brief ranks worst, and the SDK's terms ask for commands "the player
deliberately initiates".

**Fix.** Two guards for PRESS and HOLD, both in wxhud:

1. A press that is the second half of a double click does not fire. wx reports it
   (`EVT_LEFT_DCLICK`), but `window.py:85` turns it into a plain press.
2. A button that a new layout brought under a resting pointer does not fire until the pointer moves.

I tried both in a second copy: a double click on a title sends nothing, a double click on PRESS sends
one press, four deliberate clicks on one button still send four, and the suite stays at 81/81. The
diff is `out/tried-fixes.diff`; it also covers I2, I3 and I4.

### Important

#### I1. A double click on PRESS sends two presses

`src/helpers/ui/actions_page.py:333-341`; `window.py:85`

**What goes wrong.** The buttons are off only until the answer comes, and a local game answers in a
few milliseconds. The second click of a double click finds the button on again. The design says
"an impatient second click does not send another"; in practice it does.

**How I checked.** In the real window, with a game that answers within 33 ms and applies the SDK's
200 ms limit (p4, p18):

| Time between the two clicks | Presses that reach the game | What the player gets |
| --- | --- | --- |
| 120 or 180 ms | 2 | Done once, but the row ends on "too soon" instead of "sent" |
| 220, 300 or 400 ms | 2 | Done twice: a toggle goes back to where it was |

A double click on HOLD ends on "too soon" while the hold is running.

**Why it matters.** The landing gear goes down and up again, or the row says an action was refused
when it was done, which invites another click. I did not grade it Critical because the player did
click PRESS twice.

**Fix.** Guard 1 of C1 is enough: one press in all 25 combinations tried. The official viewer solves
it another way, keeping the button off for 900 ms after the answer, "comfortably past the server's
~200ms debounce" (`sdk-full/tools/telemetry-viewer/src/actions/actions.ts:41-44`).

The tests miss this because their runner never answers between two clicks
(`tests/test_actions_page.py:376-379`). Add one where it does.

#### I2. Every star sends the list back to the top

`src/helpers/ui/actions_page.py:244-246` (called from `:306` and `:219`); `scroll.py:106`

**What goes wrong.** `_show_list` takes the old content out before it puts the new one in. The empty
list is laid out in between, and the scroll goes to 0.

**How I checked.** Three stars far down the list in the real window: the scroll went from 792 to 0
each time (p8, 2). With the keyboard, starring also loses the focus (p13).

**It also happens without a click.** A list that comes back changed after a reconnection does the
same, and so does the same list in another order, because `:217` compares the order too. The buttons
are on meanwhile, so the pointer went from one action's PRESS to another's (p1, D). The module's own
docstring says this must not happen.

**Why it matters.** Marking favourites is how a player sets this tab up, and with a few hundred
actions each star throws them out of their place.

**Fix.** Keep the scroll position across the rebuild and compare the two lists without their order. The
tried diff keeps it always; a search whose text has just changed could start at the top instead.

#### I3. Escape in the search leaves the list filtered with an empty box

`src/helpers/ui/actions_page.py:105`; `packages/wxhud/src/wxhud/textfield.py:338-346`

**What goes wrong.** In wxhud's text field, Escape puts the last committed text back "no callbacks",
and this page filters only from `on_change`. After typing `ping` and pressing Escape the box is empty,
the line says "4 actions", and only the matches of `ping` show.

**How I checked.** p1 (A) and p13. REFRESH and time do not mend it; typing something else does. The
opposite also happens: type, Enter, clear by hand, Escape, and the word is back over a full list.

**Why it matters.** Escape is the usual way to clear a search. The player is left with most actions
missing and nothing that says why.

**Fix.** A small subclass in which Escape clears the text and calls `on_change`, much as SETTINGS has
its own `_SettingField`.

#### I4. With the game's actions off, a refused press shows a cut gRPC code and no advice

`src/helpers/ui/actions_page.py:52,146,333-343`; `src/helpers/core/actions.py:20-33`

**What goes wrong.** The page explains a refused *list*. If the game gives its list and refuses the
*press*, the row reads `failed (PERMISSION_D…`, LAST SENT says `failed (PERMISSION_DENIED)`, and the
top still says "One click sends one action to the game" (p8, 3).

**Why I expect the game to do this.** I could not see the real game, but the SDK points this way:

- Its own test refuses a press with `PERMISSION_DENIED` and "trigger_actions_enabled=0"
  (`crates/sc-telemetry-client/tests/integration.rs:265`).
- Its client does not count as connected until the list call succeeds, and it has to connect for
  players who never switched actions on, which is the default.

**Why it matters.** It would be the first thing a player sees if telemetry was already on in their
Options but actions were not, until the next game start. The approved design asks the tab to say this.

**Fix.** Treat a press refused with one of `REFUSALS` like a refused list: the same two lines on top,
the buttons off, and words for the code. It is in the tried diff.

#### I5. A HOLD can start up to 13 s after the click

`src/helpers/core/telemetry_client.py:143-144,155`

**What goes wrong.** The call for a hold waits 3 s plus the length of the hold, in case the game
answers when the hold ends. If the game is stuck, for example on a loading screen, that keeps an old
click alive for longer.

**How I checked.** A made-up game stuck for 9 s that drops calls the client has given up on: the PRESS
was dropped after 3 s, and the HOLD of 10 s was carried out 9 s after the click (p14). Whether the
real game drops such calls is not known.

**Why the wait is not needed.** The official client gives every call 5 s, holds of up to 10 s included
(`crates/sc-telemetry-client/src/rpc.rs:20,52-63`). If the game answered at the end of a hold, that
client would fail on every hold over 5 s. The protocol also says "Press now and release after".

**Fix.** Drop `extra_s` and the check that pins it (`tests/test_action_calls.py:242-251`). Confirm it
with one long HOLD when the user tries the tab in the game.

### Minor

- **M1. The answer can vanish with its row.** `actions_page.py:119-121,345-348`. LAST SENT is hidden
  at first and grows with each of the first four answers, taking its room from the list. Press the
  last row in sight and the row goes, with its answer (p16, both sizes). Give the section its full
  room from the start.
- **M2. Two actions can read the same.** `core/actions.py:12,47`; `actions_page.py:265,342`. `v_exit`
  and `pl_exit` are both "Exit" in FAVOURITES and LAST SENT. In the smallest window a name that can be
  held has 111 px, so `…ammo fwd` and `…ammo back` both read "Weapon cycle am…" (`out/smallest.png`).
  The player may press the wrong one. Show the category when two names match, and give the name more
  room in a narrow window.
- **M3. The advice for an empty list leaves REFRESH out.** `actions_page.py:53-54,162-163`. If the game
  gives an empty list only because it is still loading, the tab keeps telling the player to start the
  game again (p7). Add "or press REFRESH once you are in".
- **M4. A failure shows while the list is being read.** `actions_page.py:144-148`. After a reconnection
  that cut a list call short, the tab says "Could not read the actions: not connected" and "REFRESH
  asks again." while it is already asking (p7). Clear `_error` when a new call starts.
- **M5. Names and categories are not cut or cleaned.** `core/actions.py:45-53`. The plan says every text
  from the game is one line of 120 characters at most; only the message is. Nothing breaks, but
  control characters stay and a very long name hides the answer in LAST SENT (p7).
- **M6. Documents and tests.** wxhud's README (`:145`) and `gallery.py:1` say the gallery has every
  widget; `Group` is not there. The comment at `tests/agent_actions_window.py:342` says the tick pulls
  the list; it does not. `tests/test_actions_page.py:572` allows 6 s for nine keys that take about
  0.5 s, so it would not notice a page ten times slower.

## Noticed, not from this branch

**Colours inside every scroll view are wrong with Direct2D, the window's default renderer.**
Half-transparent colours drawn inside a clip come out wrong in the bitmap the window hands to its
paint DC. The PRESS and HOLD borders are green (60,235,15) instead of dim cyan (36,141,163), and the
chosen length is purple (p10 to p12, `out/escape.png`).

SETTINGS has had the same problem since before this branch, and `painter.py` and `scroll.py` are
unchanged here. It shows most on this tab, though, and the README's pictures do not show it: their
colours are the ones GDI+ gives (p17). A look at the real window settles it.

## Declined to judge

- **A click takes the focus from the game**, which may make the game block the action or send the next
  key to the app: needs the real game, and the design leaves it as an idea.
- **"No answer" for a press the game carries out later:** the client cannot call it back, and the text
  does not claim it was not sent.
- **"Not connected" for a press cut off by a capture**, although the game got it: the app cannot know.
- **A double click on the tray icon** whose second half lands on a PRESS of the window that has just
  opened: cannot be tried without the desktop; the guards of C1 would help.
- **The click that brings the window to the front also presses:** normal in Windows, and needed for one
  click from the game.
- **No confirmation for dangerous actions** (ejecting, for example): a product decision.
- **PRESS and HOLD cannot be reached with the keyboard:** decided in the design, for a good reason.
- **The first list is not asked for again after a failure:** by design, and the tab says REFRESH.
- **REFRESH gives no sign when the list is the same:** harmless.
- **Rare gRPC codes shown as they are** (`INTERNAL`, `RESOURCE_EXHAUSTED`): too rare to matter.
- **A double click on a star** can also mark the row next to it, or close a group: a nuisance that
  sends nothing.
- **SETTINGS › APPLICATION does not say the app can send actions:** the README does.
- **Right-to-left and invisible characters in names:** out of the project's scope; nothing breaks.

## The author's rulings

- **"A hold's call waits as long as the hold lasts, plus 3 s": I disagree.** The cost is more than "a
  game that hangs in a hold is noticed later": the hold can start that late, and the SDK's own client
  already answers the open question. See I5.
- The others hold: the line with the count that is always there, building while the user was away on an
  unmerged branch, the split of the work with the harness agent, and the README changes.

## Assessment

**Ready to merge? With fixes.** The calls, the threads and the shutdown are solid. What fails is at the
pointer: C1 can send an action nobody aimed at, and I1 breaks the design's promise about a second click.
Fix those two first, then I2 to I5; all are small. After that the branch still needs what its own design
asks for: a try with the user in the real game, where three things are worth watching. What the list and
a press answer with actions off, when a HOLD answers, and the colours inside the list.
