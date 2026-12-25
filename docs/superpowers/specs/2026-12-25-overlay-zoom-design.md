# The overlay's zoom — short design

**Why:** the user, 2026-12-25: to scale, or zoom, the whole overlay, everything in it, at
1.5×, 2×, 3× and so on. At 1× it is 840 px wide with 12 px letters: a third of a 2560 px
screen, and small to read in the middle of a fight.

**Approved by the user on 2026-12-25**, with one zoom for both layouts.

## What it looks like

Drawn with the overlay's own code on a screen like the user's (2560 × 1440, with the
taskbar); every pilot is invented:

![1.5×, 2× and 3× on the screen, full and compact](assets/2026-12-25-overlay-zoom/zoom-screen.png)

Everything grows together: letters, bars, compass and buttons, in both layouts, in PVE and
in PVP, with or without live data, and later the chat with its box. It is drawn again at
each size, not stretched, so the letters stay sharp.

## How it is used

- **Ctrl+Alt over the overlay** shows `−`, the zoom and `+` beside the other buttons. One
  click is one step: 1× · 1.25× · 1.5× · 1.75× · 2× · 2.5× · 3× · 4×. While Ctrl+Alt is
  down the button that was clicked stays under the mouse, so it can be clicked again and
  again without moving it; let go, the overlay goes to its corner.
- **SETTINGS › OVERLAY › Zoom** has the same steps.
- It changes at once and nothing restarts: the mission, the pilots and the events stay.

![The buttons on the full layout](assets/2026-12-25-overlay-zoom/zoom-buttons.png)

![The buttons on the compact layout](assets/2026-12-25-overlay-zoom/zoom-buttons-compact.png)

The layout's button says `COMPACT` and `FULL` instead of `½` and `1×`: beside a zoom, `1×`
would mean something else.

**What does not fit** is shown as large as it does, and the choice is kept. On a 2560 px
screen the full layout gets to 3× and the compact one to 4×; on a 1920 px one, to 2× and 3×.

## It stays in its corner

Today the overlay keeps its top left corner, with room under it for eight pilots. With two
pilots that is 130 px of air; at 2.5× it would be more than 300, and the overlay would
float in the middle of the screen (left). Held by the corner of the screen it is nearest
to (right), it grows upwards at the bottom and to the left at the right:

![Today's rule and the new one, at 2.5× with two pilots](assets/2026-12-25-overlay-zoom/zoom-hold.png)

- The same corner holds it when the zoom, the layout or the number of pilots changes, so
  going to 3× and back leaves it where it was.
- It can be dragged down to the very edge of the screen; today it stops earlier, where
  eight pilots would fit.
- In the lower half of the screen your own block goes up a line when a pilot comes, and
  down when one leaves. An event does not move it: its line is always counted.
- An overlay placed by hand before this change stays where it is until it is dragged or
  zoomed, or its layout changes.

## What it costs

Measured on the user's PC with the overlay's own drawing code, redrawing ten times a
second, which is the most it does. In per cent of one core:

| | 1× | 1.5× | 2× | 3× | 4× |
| --- | --- | --- | --- | --- | --- |
| Full | 1.8 | 2.9 | 3.6 | 7.0 | 12 |
| Compact | 1.0 | 1.6 | 2.1 | 3.9 | 6.0 |

It redraws only when something changes, so it is usually less. The window measured was
never shown: what Windows spends putting it over the game is not in these numbers, and is
to be looked at with the user.

## Approaches considered

- **Drawing it again at each size (proposed).** Sharp letters; it costs more as it grows.
  The overlay already does it for Windows' own 125 % and 150 %.
- **Stretching the picture.** The same cost to show and blurred letters.
- **Only larger letters.** The columns would no longer fit.
- To change it, **the mouse wheel** with Ctrl+Alt is the usual gesture, but the overlay
  hooks nothing: with the game in front the wheel may never reach it, and the game would
  see it too. **Dragging a corner** gives any size but the exact ones asked for. Either can
  come later.

## My calls, approved with the rest

- The steps, and nothing smaller than 1×.
- One zoom for both layouts.
- `COMPACT` and `FULL` on the layout's button.
- It is held by its nearest corner.

## Done when

Tests cover every step in both layouts and modes, that a click lands on its button at every
zoom, that the overlay stays in its corner, and what does not fit. Then the user sees it over
the game at 1.5× and 2×.

## Changed while building

Seen in the final review:

- **Windows' own scale.** This page says that the overlay already followed it, and it never
  had: the code asked wx for a name that it does not have, and said nothing. Now it does. On
  a screen at 100 % nothing changes; for a player with Windows at 125 % or 150 % the overlay
  at 1× is that much larger than in earlier versions.
- **An overlay placed by hand before this change** takes the corner of the panel that it has
  in the game, also when it is zoomed with the game closed, when what shows is lower.
- **The layout changed in SETTINGS** no longer starts the overlay again.
- **A screen that is unplugged, or changes**, takes the overlay with it at once, and gives it
  back; before, it waited out of sight until there was something new to draw.
- **A click that moves the mouse less than 4 px** is no drag, as in Windows.
