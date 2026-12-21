# The main menu without alarms, and five fixes from the first look at v0.1.2 — short design

**Why:** the user ran v0.1.2 from source with LIVE (2026-12-21) and reported, in
their words:

- "no me gusta que cuando estamos en el menú ponga PILOT DOWN y parpadee en rojo
  el borde; es una situación habitual, se debería señalizar un poco pero no con
  ese mensaje ni de esa manera";
- "preferiría que LIVE - MENU se viera en el overlay mejor que lo de local_shard
  (que es señal de que está en el menú)";
- "en el título de la ventana se ve vv0.1.2";
- "que repita el estado del overlay en ME es un desperdicio de espacio";
- "cuando la ventana está visible no tiene el icono de la app sino el genérico";
- "si pulso Ctrl+Alt y muevo el ratón encima del overlay se ve el puntero de
  movimiento pero no arrastras la ventana; en algún momento lo he visto funcionar";
- "necesitamos testear todo esto correctamente, TDD".

## 1. The main menu and the loading screen

**What the game sends** (5.0 capture `session-02`, 25,263 frames):

| moment | `game.state` | actor sub-frame | shard id |
| --- | --- | --- | --- |
| main menu | `GAME_STATE_FRONT_END` | absent | `local_shard` |
| loading (≈35 s in, ≈3 s out) | `GAME_STATE_LOADING` | absent | `local_shard`, then the real id |
| in game | `GAME_STATE_IN_GAME` | present | the real id |
| real death | `GAME_STATE_IN_GAME` | present, vitals without health (proto3 omits 0) | the real id |
| respawn gap after a death | `GAME_STATE_IN_GAME` | absent for 26 frames (1.3 s) | the real id |

Today a missing actor reads as health 0, so the menu and the loading screen are
"dead": PILOT DOWN in blinking red, the red blinking edge, a red 0, and DOWN in
red for the rest of the group. A real death also brings `GAME_EVENT_TYPE_ACTOR_DOWNED`.

**The rule** (`helpers.overlay.state`): a phase from `game.state` — `menu`
(FRONT_END), `loading` (LOADING), `game` (IN_GAME); a frame without a state keeps
the last phase (the first one is `game`, today's behaviour). Dead only in the
game phase, from a frame that carries the actor (health ≤ 0); an in-game frame
without the actor keeps the last vitals and the last dead flag, as location,
CrimeStat and armistice are kept already. The vitals cache is cleared on every
game-state change, with the shard and location caches.

**The overlay** (user's choice: *remove the big block at the menu*): in the menu
and loading phases the own block (compass, PILOT, the three bars, the status line)
is not drawn, in the full and in the compact layout; the panel starts with the
location line, then the mission line, the group and the event line. Nothing is
red and nothing blinks because of the phase. The location line's right side
shows `<install> · MENU` or `<install> · LOADING` in cyan instead of the shard
(`<install>` is the install in use, as in the window title, e.g. `LIVE`; without
an install configured only `MENU` / `LOADING`). A real death keeps PILOT DOWN and
the red edge exactly as today.

**The group:** the broadcast status is `MENU` or `LOADING` in those phases (DOWN
only for a real death). Both are grey in the overlay and in STATUS > GROUP; such
rows draw no shield, hull or health bar. The MENU tag is not repeated next to a
MENU or LOADING status (the AC tag stays as it is).

## 2. STATUS without ME (user's choice: *remove it whole*)

STATUS keeps POWER, MISSION + EVENTS and GROUP. Where the player is stays in the
window title (`… · LIVE · PU / AC / MENU`).

## 3. One v in the version

`version.VERSION` already starts with `v` (`v0.1.2-a70692e-quartz`); the window
title and SETTINGS' version line add another. Both show the version with exactly
one leading `v`, whether or not the string they get starts with one.

## 4. The taskbar icon

Facts: the window holds the app icon (WM_GETICON returns it for the big and the
small icon), the icon file has a single 256×256 image, and from source the
window belongs to the base Python's `pythonw.exe` (the venv launcher starts it as
a child). Windows groups taskbar buttons by the process's application id, so
without an id of its own the button belongs to `pythonw.exe`. The fix: the app
sets an explicit AppUserModelID (`IJOL.scDashBoard`) at startup, before any
window exists. Whether that alone gives the button the app icon is checked by the
user on the taskbar after the change (not claimed before).

## 5. Dragging the overlay over the game

Recorded 2026-12-21 with a read-only watcher: with VS Code in front, Ctrl+Alt,
press and drag moved the overlay from (1700, 993) to (1740, 857) and the mouse
was released at the drop. The user saw it fail earlier with the game running.
What differs is the window in front; the game can keep the mouse messages to
itself (raw input), while the key and button states and the cursor position
(GetAsyncKeyState, GetCursorPos) still read correctly — the grab cursor appeared.

The fix: the drag stops depending on the overlay window's mouse messages. While
grabbed the overlay polls faster (every 15 ms instead of the redraw interval);
a press of the primary button seen by the poll while grabbed starts the drag
(offset = cursor − window top-left) when no window message started it; while
dragging every poll moves the window to the cursor minus the offset; the release
ends the drag and saves the position as today. A button already held when the
grab starts does not start a drag. The window messages keep working as today
(the mode button click, a drag they start). The user confirms over the game.

## Not in this change

The ACTIONS tab (the triggers) is plan 5 of the piece 2 design and is not built
yet; it gets its own plan.

## Approaches considered

- Menu block: hidden (chosen by the user) or the same block greyed out with
  dashes and MAIN MENU.
- ME: removed (chosen by the user) or one line with the game mode's full name.
- The phase: `game.state` (chosen: in every frame, it names the menu and the
  loading itself) over `game_mode` (absent during part of the loading) or the
  actor's presence alone (cannot tell the menu from the respawn gap).
- The drag: polling the button and the cursor while grabbed (chosen: nothing
  hooked, as the grab itself) over a low-level mouse hook (global, and the
  original design chose "polled on the tick, nothing hooked").
