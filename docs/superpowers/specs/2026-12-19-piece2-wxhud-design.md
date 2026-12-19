# Piece 2 — the wxhud toolkit and the drawn main window — design

## Intent

User, 2026-12-19:

- "no me gusta nada de nada la ventana tipo windows del siglo pasado que se
  abre con el programa, me gustaría que todo tuviera la pinta gráfica chula
  que tiene el overlay"
- "no quiero editar a mano config.json nunca, nunca, nunca; fíjate en lo
  relacionado en SCLogAnalyzer, que la solución era espectacular"
- "quiero la pieza 2 y me gustaría aprovechar para estudiar un cambio de
  framework o crear el nuestro propio soportado por wxPython"
- "quiero que el nuevo framework adicional sea su propio subproyecto"
- "y no hemos hablado de los triggers, ¿qué podemos hacer?" — then chose an
  ACTIONS tab in this window, and voice commands later as their own piece

The classic wx main window (`src/helpers/ui/main_frame.py`, native controls)
is replaced by a window drawn in the overlay's visual language. The controls
it needs are built once, as a reusable toolkit, **wxhud**, which lives as its
own subproject in this repository.

What the user uses the window for: switching each part on and seeing its
state, seeing more detail than the overlay shows, changing settings, and
little else. The app can live in the tray most of the time.

## Decisions (user)

- **Base:** our own toolkit on wxPython, not Qt (PySide6) and not a web view.
  The toolkit is called **wxhud** and is a subproject: `packages/wxhud/` in
  this repo, with its own `pyproject.toml`, tests and README.
- **Look:** opaque dark (mockup C in `assets/2026-12-19-piece2/look.html`):
  the overlay's language — cyan accents, cut corners, small uppercase
  section labels, the overlay palette — on a solid dark background. No
  Windows title bar: the window draws its own.
- **Tabs:** STATUS, ACTIONS, SETTINGS, CAPTURES (the mockups say ESTADO,
  AJUSTES, CAPTURAS only because they were discussed in Spanish; all UI text
  is English, as everywhere in the app). Where ACTIONS sits in the row is my
  call.
- **ACTIONS:** the game actions the API lets a client trigger
  (`ListTriggerableActions` / `TriggerGameAction`), one deliberate click
  each — see Part 2. **Voice commands** that trigger actions come later, as
  a piece of their own with its own design.
- **SETTINGS** (`assets/.../ajustes.html`): generated from
  `src/config.json.template`. Every change is **saved and applied at once**
  (no Accept/Cancel; a discreet "✓ saved" confirms it). Rarely used keys sit
  under a collapsible **ADVANCED ▸** per section. The keys the group shares
  through Supabase (`shared_config.SHARED_KEYS`) are shown **locked**
  ("set by the group"), never edited here. "Start with Windows" is a switch
  at the top.
- **STATUS** (`assets/.../estado-capturas.html`, left): all four blocks —
  POWER (one switch per part: telemetry, group, Game.log, overlay, each with
  its live state), ME, MISSION with EVENTS, and the GROUP table with more
  columns than the overlay.
- **CAPTURES** (same file, right): Record; the list of captures in
  `captures\`, newest first, played with one click, **renamed and deleted
  from the list**; the player bar (pause, 1×/2×/4×, stop, time bar); and
  "Open…" for a capture elsewhere.
- **Config renewal and start with Windows**, as SCLogAnalyzer does them.

## Goals

- No native-looking control left in the main window; OS dialogs (folder
  picker, file open) are the only exception.
- Nothing in the app ever requires editing `config.json`: every template key
  is reachable from SETTINGS, including keys added in later versions,
  without writing UI code for them.
- The window costs nothing while idle and little while live: it repaints
  only what changed, and live values at most ~5 times a second.
- wxhud is testable headless: widgets render into an offscreen bitmap and
  take simulated mouse and keyboard input, so the suite stays plain scripts
  with no visible windows.

## Non-goals

- Accessibility (screen readers), right-to-left text, platforms other than
  Windows 10/11.
- A general layout engine or theming system: one theme, simple stacks.
- Moving the overlay onto wxhud. The overlay stays a raw Win32 layered
  window drawn with direct GDI+ (`helpers/overlay`); wxhud only shares its
  palette and visual language.
- Editing the group's shared settings from the app (they change by rerunning
  `tools/supabase_setup.py`, by design).

## Anti-goals

- A window that looks like a themed Windows dialog.
- Continuous redraw loops, animation timers or GPU-heavy rendering.
- Any path where the user has to open `config.json`.
- Bigger installs: wxhud adds no third-party dependency.

## Constraints

- Windows 10/11; Python 3.12; wxPython 4.4 (wxWidgets 3.4) — its Direct2D
  graphics renderer is available on this machine (`wx.GraphicsRenderer.
  GetDirect2DRenderer()`), GDI+ is the default.
- The app is one PyInstaller exe (~45 MB today), built by CI on a tag.
  wxhud must be installed into the build environment from the repo folder.
- The bus delivers on a worker thread; every UI change is marshalled with
  `wx.CallAfter` (as the current window does).
- Telemetry arrives at ~19 Hz: the window coalesces (latest value wins) and
  repaints live blocks at most ~5 Hz.
- Project rules: English for code, UI text and commits; worktrees and
  fast-forward merges; tests are plain scripts run with the project venv.
- **Star Citizen SDK Developer Terms §4** (they bind any tool that connects
  to the game): "The player controls each action… Send only documented
  commands that the player deliberately initiates… A display may update
  automatically in response to telemetry. That update must never trigger a
  gameplay action." and "Do not automate gameplay, use bots or prohibited
  macros." Every action this app sends comes from one deliberate player
  gesture; nothing fires on its own, nothing chains several actions, and
  nothing in the group can fire an action in another player's game. §4 also
  asks a tool to explain what it does and how it uses data.

## Approaches considered

| | A. Own toolkit on wx (**picked**) | B. Qt (PySide6) | C. Web view (WebView2) |
| --- | --- | --- | --- |
| Look | identical to the overlay, drawn by us | excellent, CSS-like styling | easiest to make beautiful |
| Cost | we write the controls (text field is the hard one) | migrate the whole app off wx (two toolkits cannot share a process): gui, overlay timers, every `wx.CallAfter` | browser process, own GPU process, 100+ MB RAM |
| Size | exe stays ~45 MB | estimated +60–80 MB (not measured) | WebView2 runtime + bridge |
| Resources | lowest (repaint on change) | low | highest — against the project's least-CPU/GPU rule |

Also dropped: Dear PyGui / imgui (GPU redraw every frame), and native wx
controls with a dark theme (the "last-century" look the user rejected).

## Part 1 — wxhud (`packages/wxhud/`)

```text
packages/wxhud/
  pyproject.toml        name "wxhud", version 0.1.0, requires wxPython>=4.2, Python>=3.12
  README.md             what it is, the widget list, the testing helpers
  src/wxhud/            the package
  tests/                plain-script tests, headless
```

scDashBoard depends on it as an editable local install (`-e ./packages/wxhud`
in `requirements.in`/`requirements.txt`); the release workflow installs it
before PyInstaller, which then collects it as a normal package.

### Core

- **Theme** — the overlay palette (CYAN 53,224,255; AMBER 255,176,0; RED
  255,59,48; GREEN 60,230,138; TEXT 224,238,245; DIM 126,152,166; DARK
  7,11,17), the background (solid dark, mockup C), fonts (Segoe UI, the
  overlay's sizes and weights), metrics (padding, row height, cut size), and
  the cut-corner outline helper. One theme; values in one place.
- **Surface** — one custom-painted `wx.Window` that hosts a widget tree. It
  paints through a buffered DC and a `wx.GraphicsContext` from the Direct2D
  renderer when available (else the default), repaints only invalidated
  rectangles, and routes input: mouse to the topmost widget under the cursor
  (hover, press, capture during a drag, wheel to the nearest scroll view),
  keyboard to the focused widget, Tab / Shift+Tab focus traversal, a visible
  focus ring.
- **Widget** — base class: rectangle, children, visible/enabled, `measure()`,
  `paint(gc, theme)`, input hooks (mouse, key, char, focus), `invalidate()`.
- **Layout** — vertical and horizontal stacks with padding, gap and
  fixed/flexible sizes; a vertical scroll view (wheel, thumb drag, track
  click). No grid engine.
- **Testing helpers** (`wxhud.testing`) — render a tree into an offscreen
  `wx.Bitmap` and read pixels; simulate click, drag, wheel, typing and keys;
  query focus and hover. No window is ever shown.

### Widgets (v1: what piece 2 needs, nothing more)

Label; Button (normal, primary, danger, icon-only); Toggle; Segmented
choice; TextField (single line: caret, mouse and Shift selection,
Ctrl+A/C/X/V through `wx.Clipboard`, Home/End, a masked mode with a reveal
button for secrets, committed IME text through char events); PathField
(TextField + folder button opening `wx.DirDialog`); Slider used as the time
bar (drag, track click, keyboard; while held, external updates never move
it — the semantics already fixed in the current window); Table (columns,
rows, hover, selection, per-row actions, inline rename through a TextField,
scrolls); Tabs; Section with a collapsible ADVANCED ▸ part; status dot;
small bar (hull/health); inline "✓ saved" note.

### Window, dialogs, tray

- **HudFrame** — a borderless top-level `wx.Frame` whose Surface draws the
  frame itself: cut-corner border, a title row (app name, version,
  environment) that drags the window, minimize and close buttons, a resize
  grip. Windows 11's rounded corners are turned off for it so the cut
  corners show. It remembers its position and size.
- **Confirm dialog** — a small HudFrame used modally (delete a capture).
  Files and folders use the OS dialogs.
- **TrayIcon** — a thin wrapper over `wx.adv.TaskBarIcon` with an icon,
  a tooltip and a menu built from (label, callback, checked) items.

## Part 2 — the scDashBoard main window (`src/helpers/ui/`)

The old `main_frame.py` goes away. Its pure helpers (mission lines,
`select_mission`, progress, clock and slider maths, `playback_text`) move to
a small module and keep their tests.

### STATUS

- **POWER** — telemetry, group (realtime), Game.log and overlay: a status
  dot, one line of live state (e.g. "Connected to 127.0.0.1:2942 · 19 fps",
  "scdashboard · 3 online", the last error with its hint) and a switch. The
  switch **is** the setting (`telemetry.auto_connect`, `realtime.enabled`,
  `gamelog.enabled`, `overlay.enabled`): flipping it saves the key and
  starts or stops that part now. The telemetry switch is off-limits while a
  capture plays.
- **ME** — ship, mode and speed, hull, location, shard, tags (ARMISTICE,
  CS n, missile lock), from the same tracker data the overlay draws.
- **MISSION + EVENTS** — the tracked mission with its objective list (the
  Game.log list when available, `select_mission` as today) and the last
  events.
- **GROUP** — every participant: handle, ship, status, hull/health bar,
  mission › objective, location, shard (amber when not mine), tags.

This needs the app's parts to start and stop at runtime: today `gui.py`
creates the overlay, the realtime bridge and the Game.log service once at
startup. A small **AppServices** object owns them, exposes `start(part)`,
`stop(part)`, `running(part)`, and wires their bus subscriptions, so the
window, the tray menu and `gui.py` share one way to switch them.

### ACTIONS

- The list comes from the game, never from our code: `ListTriggerableActions`
  is called when telemetry connects and on a refresh button. Actions are
  grouped by their category (collapsible groups), with a search field, and
  favourites pinned at the top (a star per action, saved in the config as
  a list of action names — a key SETTINGS does not show, since this tab
  manages it).
- One click on an action sends `TriggerGameAction` once. Holdable actions
  also have a hold button: the API fixes the hold at press time (`hold_ms`,
  at most 10 s; there is no separate release), so each holdable action
  keeps its own hold duration (default 1 s), chosen next to it and saved.
- Each send shows its result next to the action for a moment — OK,
  blocked by the game (menu, cutscene, pilot incapacitated), too soon (the
  game refuses the same action within 200 ms), not allowed, not holdable,
  failed — and goes into a short log at the bottom of the tab.
- The tab says what is missing when actions cannot work: telemetry not
  connected; the in-game option **Game Telemetry Actions** off (with where
  to switch it on); a capture playing (the live client is stopped).
- The calls go through the telemetry client's channel with the same
  passphrase metadata, off the UI thread with a short timeout; results come
  back with `wx.CallAfter`. §4: the list may update with telemetry, but only
  a click sends anything.
- `tools/replay_server.py` already answers both RPCs (an empty list, OK to
  any action); it gains an optional fixture list so the tab can be tried
  without the game.

### SETTINGS

- Generated from the template. A sidecar `settings_schema.py` gives each
  key what the template cannot say: label, help line, section, kind
  (bool, choice, path, secret, text, int, float), choices, range, advanced,
  hidden. A key **missing from the schema still appears**, under ADVANCED
  of its template section, with a control inferred from its type and the key
  itself as the label — so a new template key never needs UI code.
- Sections follow the mockup: APPLICATION (start with Windows; my call: also
  the version and a short note of what the app reads and what it sends to
  the group, which §4 asks for), GAME, OVERLAY, TELEMETRY AND GAME.LOG,
  GROUP (REALTIME). Shared keys are shown locked.
- **GAME (user decision):** the five known Star Citizen channels — LIVE,
  PTU, EPTU, TECH-PREVIEW and HOTFIX — each with an optional folder (empty
  means not installed). The environment selector shows AUTO plus the
  channels that have a folder. The template's `game.installs` gains the
  three missing channels with empty folders; AUTO (`game_env`) considers
  only channels with a folder. No list editor is needed, and installs are
  never added by editing `config.json` again (the README changes to say
  so).
- Saved on change through `ConfigManager.set` and applied live: switches
  through AppServices, overlay layout/position immediately, the rest by
  restarting the part that reads the key. Text fields save when they lose
  focus or on Enter, not on every keystroke.
- `ui.frame_log_max_lines` is removed with the raw frame log.

### CAPTURES

- Record / Stop recording with the file name and frame count (and the
  reason when the disk stopped it), as today.
- The list of `captures\` (newest first): date, duration (first and last
  timestamp, read from the file's first and last lines), size; the playing
  one marked. One click plays. Rename inline; delete asks for confirmation
  and sends the file to the Recycle Bin (`SHFileOperationW` with
  `FOF_ALLOWUNDO`, no new dependency). "Open…" plays a file from anywhere.
- The player bar: pause/resume, 1×/2×/4×, stop, time bar, time line — the
  same controller and rules as today (no recording while playing, Stop
  brings live telemetry back if it ran).

### Tray, startup and single instance

- The app lives in the tray: ✕ hides the window to the tray (the first time,
  a tray balloon says it is still running); the tray menu has Show,
  Overlay on/off, Record / Stop recording, and Quit.
- `--start-hidden` starts in the tray; **Start with Windows** writes
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\scDashBoard` =
  `"<exe>" --start-hidden` (frozen exe only; from source the switch is
  disabled and says why).
- A second launch brings the running window to the front instead of the
  current "already running" message box (a named event the first instance
  waits on), so double-clicking the app while it hides in the tray works.

### Config renewal

On startup, when the config's stored version differs from the app's, keys
no longer in the template are dropped, the user's values for the remaining
keys are kept (the template merge already adds new keys), the version is
stamped and the file saved. Nothing is ever reset to a default silently,
and every dropped key is logged by name. `game.installs` holds exactly the
five channels, so the user's folders are always kept keys; a channel name
outside the five (only possible from an old hand-edited file) is dropped and
logged like any other obsolete key.

## Order of work

1. **wxhud core** — package, Theme, Surface, Widget, layout, scroll view,
   testing helpers, and the simple widgets (Label, Button, Toggle,
   Segmented, Tabs, Section, status dot, bar).
2. **wxhud input-heavy widgets and window** — TextField, PathField, Slider,
   Table (with inline rename), HudFrame, Confirm dialog, TrayIcon.
3. **App plumbing** — AppServices, config renewal, start with Windows,
   `--start-hidden`, second-launch-shows-the-window.
4. **The main window** — STATUS, SETTINGS (schema + generation), CAPTURES,
   the tray menu; remove `main_frame.py`; README.
5. **ACTIONS** — the telemetry client's two action calls, the tab, the
   replay tool's fixture list.

Each is its own plan, worktree, final review and fast-forward merge.

**Later, not in this design:** voice commands that trigger actions, as
"accessible input" under §4 (one spoken command, one action). It gets its
own brainstorm; my starting proposal is Windows' built-in offline speech
recognition with a fixed command grammar, which costs far less CPU and GPU
than a speech model.

## Left to the builder

Exact metrics and font sizes beyond the overlay's; widget API names; how
invalidation is batched; which keys go under ADVANCED (proposal: telemetry
target and passphrase variable, overlay refresh rate, Game.log poll
interval); the window's default and minimum size; the tray balloon text;
how the second instance finds the first (named event, or `FindWindow` on a
unique window class).
