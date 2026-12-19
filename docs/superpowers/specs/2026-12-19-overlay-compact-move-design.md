# Overlay: compact layout, and moving it with the mouse — design

## Intent

User, 2026-12-19: "necesitamos una visualización más compacta a mitad de
tamaño seleccionable desde el overlay; necesitamos poder mover el overlay
con el ratón, por ejemplo con una combinación de teclas si el ratón está
sobre el overlay". The compact view is "una disposición nueva sin bajar
tamaños ni cambiar escalas" — a layout of its own, left to the builder.

## Decisions (user)

- Compact view: a readable summary in about half the width (~420 px) with
  the same font sizes as the full panel; no scaling.
- Grab: hold **Ctrl+Alt** with the cursor over the overlay.
- Switch full/compact: a small **button on the overlay**, shown while
  grabbing.

## Approach

Poll, don't hook. On every overlay tick (`overlay.refresh_hz`, default 10)
the overlay reads the Ctrl and Alt key state (`GetAsyncKeyState`) and the
cursor position (`GetCursorPos`). Only our own window changes: it drops
`WS_EX_TRANSPARENT` while grabbed so it receives the mouse, and keeps
`WS_EX_NOACTIVATE`, so it never takes focus from the game. Rejected: a
global low-level mouse hook (`WH_MOUSE_LL`), heavier and more intrusive
next to the game's anti-cheat, for no gain.

## Design

### Grab mode

- Ctrl and Alt held and the cursor inside the window → grab mode: the
  window receives the mouse; the panel shows a highlighted edge and the mode
  button (`½` in full view, `1×` in compact); the cursor shows the move
  arrows.
- Left-drag anywhere except the button moves the window, keeping the grab
  offset (mouse captured during the drag) and clamped so the panel stays on
  the virtual screen. Releasing the button saves the top-left as
  `overlay.position` = `"x,y"` (physical pixels, the existing key).
- A click on the button switches full/compact and saves `overlay.compact`.
- Releasing Ctrl or Alt, or the cursor leaving the window, ends grab mode
  (click-through again) — but never in the middle of a drag.
- In game the cursor is free only in menus, mobiGlas or with the game's
  free cursor; grab mode works whenever the cursor is over the overlay.

### Compact layout (420 px wide, same fonts as the full panel)

```
+------------------------------------------------+
| 98  GUARDIAN  [::::|]          [SCM]  212 m/s  |  own: hull, ship, shields+hull bars, mode, speed
| SHIELDS RECHARGING 84                          |  the status line, as in full
| o Nyx > People's Service Station...  use1b-010 |  location, tags, shard
| <> Stop Attack on Ship > Go to Kee...      0/1 |  mission
| * Pepe      FLYING   Levski       euw1b-230    |  participants: handle, status,
| * Ana       ON FOOT  Ruin St.  ARM CS 3  -117  |  location, tags, shard
| | Destroyed Cutlass Black                      |  event line
+------------------------------------------------+
```

- Own line: hull number in its colour, ship name, shield-face and hull
  mini-bars (participant-row style), mode badge and speed on the right.
  On foot: health number, `PILOT`, and the health bar.
- Status, location, mission and event lines are the full panel's lines,
  drawn at 420 px.
- Participant rows drop the ship, bars and mission; they keep the dot,
  handle, status, location, `ARM`/`CS n` tags and shard (amber when it
  differs from the player's own).
- The telemetry status panel (no live data) is drawn at 420 px too.

### Window

- Same layered window and bitmap (840 × HMAX); the compact layout draws in
  its top-left 420 px and the window presents 420 px wide. The window keeps
  its top-left when the mode changes.

## Settings

- `overlay.compact` (bool, default false) — new template key.
- `overlay.position` — existing: `"auto"` or `"x,y"`; a drag writes `"x,y"`.
- The app writes both; nobody edits `config.json` by hand.

## Non-goals

Configurable keys; scaling; moving with the keyboard; the main window
(piece 2).

## Left to the builder

Exact compact column positions, the button's glyph and place, the grab
highlight, and the test names.
