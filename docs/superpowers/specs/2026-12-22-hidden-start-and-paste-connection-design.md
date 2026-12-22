# Hidden start and paste connection — design

Date: 2026-12-22. Size: a small change. First of the pieces the user ordered
on 2026-12-22: (1+2) this one, (3) groups, public or private with a password,
created by any user, (4) group chat on the overlay, then plan 5 (ACTIONS).

## Intent

The user, 2026-12-22: "de inicio solo se ve overlay, la ventana siempre
inicia oculta; necesitamos una manera sencilla de configurar la información
de supabase abriendo la ventana de config y pegando la información en 2
líneas, primero url y después el token; lo publicaremos en Discord
privadamente". The app should start out of the way, and joining the group
should be: copy the Discord message, one click.

## Goals

1. **The window starts hidden, always.** `gui.py` no longer shows it at
   start; only the overlay appears. The window opens from the tray icon
   (click, or the menu's Show window), as today.
2. **A second launch shows the running window** (my call, from the piece 2
   design, which planned it and was never built). Today a second copy shows
   an "already running" message box and quits; with the window hidden at
   start, and Windows 11 hiding new tray icons behind the ^ arrow, starting
   the app again must be a way to reach it. The second copy signals the
   first (a named event the first one waits on) and quits without a box; the
   first shows its window and raises it.
3. **PASTE CONNECTION** in SETTINGS › GROUP (REALTIME): a button that reads
   the clipboard, finds the Supabase URL and key in it, saves both and
   switches the group on.
   - The clipboard's non-empty lines, trimmed. The URL is the line that
     starts with `https://`; the key is the line that starts with
     `sb_publishable_`, or a legacy anon JWT (`eyJ…`, which the app already
     accepts). Their order does not matter and other lines are ignored, so a
     Discord message with a greeting above still works (my call).
   - Both or nothing: with no URL, no key, or two candidates for either, it
     saves nothing and says why under the button (`Not saved: the clipboard
     has no Supabase URL`), like the other settings' errors.
   - On success: `realtime.supabase_url` and `realtime.supabase_key` are
     saved, the two fields show them (the key masked), and the group is
     switched on (`realtime.enabled`), restarted if it was already running.
     The row says Saved.
   - The key never reaches the log, an error text or an unmasked field.
4. **`tools/supabase_setup.py` prints the two lines ready for Discord**: URL
   on the first line, key on the second, nothing else on them, under a line
   saying to paste them in Discord as they are.
5. README and docs/GUIDE.md: the window starts in the tray; joining a group
   is copy and PASTE CONNECTION.

## Non-goals

- Groups, the chat and ACTIONS: their own pieces, in that order.
- A multi-line text field in wxhud (approach B below).
- Start with Windows and `--start-hidden` from the piece 2 design: with the
  window always hidden at start, `--start-hidden` has nothing left to do.

## Anti-goals

- Half a connection saved (a new URL with the old key, or the reverse).
- The key in plain text anywhere outside config.json.
- A second copy of the app that runs: still one per Windows session.

## Approaches

The user picked **A**.

- **A. A PASTE CONNECTION button** that reads the clipboard. One click after
  copying from Discord; no new control in wxhud (its clipboard seam,
  `SystemClipboard.get_text()`, already exists and tests replace it).
- **B. A two-line text box** to paste into and confirm. Closest to the words
  "pegar en 2 líneas", but wxhud has no multi-line field and it would have
  to be built.
- **C. Smart paste in the URL field:** pasting two lines sends the second to
  the key field. Cheap, but invisible: nobody would know it is there.

## Left to the builder

The button's place in the section (first row of GROUP is my pick), the
named event's name, how the second copy's signal reaches the wx main thread,
and the test seams (fake clipboard, fake event).
