# The ACTIONS tab — short design

The user chose this tab on 2026-12-19 ("no hemos hablado de los triggers, ¿qué
podemos hacer?") and approved its design as part of
`2026-12-19-piece2-wxhud-design.md` ("ACTIONS"). This page repeats what was
approved and adds what has changed since: the GROUPS tab, and zero setup, which
switches the game's actions on by itself.

## What it looks like

```
 STATUS   GROUPS   ACTIONS   SETTINGS   CAPTURES
 [ Search                               ]  112 actions  [REFRESH]

 FAVOURITES
 ★ Toggle landing system                          sent    [PRESS]
 ★ Invoke ping         [0.5|1|2|5|10] s  [HOLD]           [PRESS]
 ▸ PLAYER EMOTES                                               34
 ▾ SPACESHIP GENERAL                                           11
 ☆ Lock all doors                                         [PRESS]
 ☆ Self destruct                                  (in red) [PRESS]
 ☆ …
 ──────────────────────────────────────────────────────────────
 LAST SENT
 12:31:05  Toggle landing system        sent
 12:30:58  Invoke ping, held 1 s        blocked by the game
```

## What was approved (2026-12-19)

- **The list comes from the game**, never from our code: `ListTriggerableActions`
  when telemetry connects and on REFRESH. Grouped by the game's categories, which
  open and close, with a search field and the favourites pinned at the top.
- **One click sends one action.** An action the game lets a client hold also has a
  HOLD button; the length is fixed when it is pressed (10 s at most, 1 s to begin
  with), chosen next to it and remembered.
- **The answer shows next to the action for a moment** and goes into a short log at
  the bottom: sent, blocked by the game, too soon, not available now, not allowed,
  cannot be held, failed.
- **The tab says what is missing** when actions cannot work: telemetry not
  connected, a capture playing, the game giving no actions.
- `tools/replay_server.py` can serve a list, to try the tab with the game closed.

## The rule it has to keep

The SDK's Developer Terms, §4: "The player controls each action… Send only
documented commands that the player deliberately initiates", and no automation nor
macros. So:

- Only a click on PRESS or HOLD sends anything, once. Telemetry, a refresh, the
  group or a timer never do. Nothing is sent again by itself, not even after a
  failure.
- **These two buttons take the mouse only.** A key held down repeats, and Enter on a
  focused button would send the action again and again.
- While an action is on its way its buttons are off, and a double click counts as one:
  a game on the same PC answers before the second click comes.
- A button that a change of the list brings under a resting pointer takes no click
  until the pointer moves: closing a group near the end of the list brought another
  row under the hand, and the next click pressed that one.

## Calls I made

- The tab goes after GROUPS.
- **Self destruct, eject and emergency exit ask first**, in red, with the dialog the
  app uses to delete. They are in the game's own list, one row away from locking the
  doors, and a slip there costs the ship. The app knows them by name; if the game
  adds others with no way back, they have to be added.
- An action shows as words: `v_toggle_landing_system` → `Toggle landing system`, with
  the game's shorthand said as on its screens (IFCS, VTOL, SCM, quantum drive). The
  search finds the game's own name too.
- Categories and actions in alphabetical order, the categories closed at first; a
  search opens the ones with a match. Favourites in the order they were marked.
- Five lengths for HOLD (0.5, 1, 2, 5 and 10 s) instead of a field to type in.
- The answer stays 2.5 s; the log keeps the last three, and its room is there from the
  start: nothing on the page moves when an answer comes, nor when a star is marked.
- With the actions off in the game the tab says what the app does about it: it
  switches them on in `USER.cfg`, and they work from the next game start.

## Not in this piece

Voice commands (their own piece, later). A button that gives the keyboard back to
the game after a click, and favourites on the overlay: ideas for the user to weigh.

## Not verified

The list was read once, on the first 5.0 PTU (2026-11-22): 112 actions in 11
categories, and only the ping could be held. It is what `tools/actions-example.json`
has now. LIVE's may be another one. Nobody has triggered an action yet, and what the
game answers with actions switched off is unknown: a refusal, of the list or of a
press, says that they are off, and an empty list that the game may still be loading.
The tab needs a try with the user in the game before it is merged.

## Done when

Tests cover the calls against a made-up game over real gRPC, the grouping, the
search, the favourites, and that nothing but a click sends anything. Then the user
tries it in the game.
