# Zero setup — short design

**Why:** the user wants scDashBoard to work like SCLogAnalyzer: drop the exe in
the game's LIVE folder and play. Nothing to configure in the app, and nothing to
switch on in the game's Options ("no tiene sentido que necesite configuración en
el UI de SC").

Today two things stand in the way. The template inside every exe carries this
PC's install folders (`C:\…\LIVE`, `E:\…\PTU`), wrong for anybody else. And on a
fresh install the game's telemetry is off until the player finds three switches
in Options.

## What was verified live (LIVE 5.0, 2026-12-25)

Each row is a start of the game, to the main menu. In the first three the profile
held no telemetry line but the one under test, as on a fresh install.

| written from outside | result |
| --- | --- |
| profile: `GameTelemetryEnabled` = 1 | the game makes a passphrase, saves it in the profile and streams; no `game.debug`, so no shard |
| profile: plus `GameTelemetryDebugInfo` = 1 | every frame carries `game.debug` with `shard_id` |
| `USER.cfg`: the three switches, **written while the game was open** | taken at the next start: passphrase, data and shard; the game copies the switches to the profile |
| `USER.cfg`: the switches and a passphrase, with **another one in the profile** and, on earlier lines, a third one and the shard's switch at `0` | the last line of each wins, over the earlier line and over the profile |

- `USER.cfg` is the way the official SDK documents for a program ("add the
  variables to the `user.cfg` file in your game installation folder").
- The game never rewrites `USER.cfg`, it opens for writing while the game runs,
  and comment lines starting with `;` pass without a word in its log.
- **The game does not copy that passphrase to its profile** (it had not after two
  and a half minutes), and its log does not print it. An app that looks only in
  the profile is refused, as the one running during that test was.
- **The wait is the app's.** With a passphrase it did not know, the app connected
  44 to 53 s after the game's service came up; with one it knew, 17 s. The game
  makes its passphrase at once; the time goes in the app's retries, up to 30 s
  apart. A client that knew it and tried every second was in within 5 s.
- Windows gives the running game's path (`…\LIVE\Bin64\StarCitizen.exe`) with
  the query right Task Manager uses; one scan of all processes takes 6 ms.
- Not tested: Regenerate in the game's Options, triggering an action (the ACTIONS
  tab will), and a start after deleting the game's `USER` folder.

## 1. Finding the game

The template's five install folders become empty. The app fills them in
`game.installs` (saved in config.json, shown in SETTINGS > GAME) from two
places:

- **The exe's own folder**, at every start of the packaged exe, as SCLogAnalyzer
  does: when it holds the game, or a `Game.log`, it is that install, and so are
  its sibling folders that hold the game (`Bin64\StarCitizen.exe`).
- **The running game**, looked up every 5 s: the folder above its `Bin64`. This
  covers running from source and an exe kept anywhere else.

An install takes its folder's name, and only the five known channels count
(LIVE, PTU, EPTU, TECH-PREVIEW, HOTFIX). A folder already set is replaced only
when it no longer holds the game, so a game moved to another disk is followed.
`game.environment` stays as it is (AUTO: the newest Game.log). While no install
is known, STATUS says so and how to solve it.

## 2. Turning telemetry on

In every known install that holds the game, the app keeps these lines at the end
of `USER.cfg`, a file it creates when there is none (user's choice: the three
switches, and the passphrase of section 3):

```ini
; scDashBoard put these lines here for its overlay; its SETTINGS take them out. Do not share the passphrase.
server.game.telemetry.enabled = 1
server.game.telemetry.debug.displayinfo = 1
server.game.telemetry.trigger.actions.enabled = 1
server.game.telemetry.passphrase = scdash-0123456789abcdef0123456789abcdef
```

- **At any time**, with the game open or closed; they work from its next start.
- **Once per install and run**, and again when the switch or the passphrase
  changes in SETTINGS. A `USER.cfg` that already says the same, in any order and
  whoever wrote it, is left as it is. A later line that says otherwise moves ours
  to the end. A file that cannot be written just now (an antivirus, an editor) is
  tried again at every lookup.
- **Safety:** every other byte stays (a missing newline at the end is added);
  the new file takes the old one's place in one step, and one backup stays
  beside it (`USER.cfg.scdashboard-bak`, the latest only). A read-only file, or
  one that is not plain text, is left alone.
- **Off takes them out:** with the switch off in SETTINGS the app removes its own
  lines, and only those. From then on the game goes by its own profile.

## 3. The passphrase

User's choice (2026-12-25): the app sets it, from its own SETTINGS, so that
nobody waits for the game to make one and for the app to find out.

- **Where:** SETTINGS > TELEMETRY AND GAME.LOG, `Telemetry passphrase`
  (`telemetry.passphrase`), hidden like the Supabase key, with the same SHOW.
- **Which one:** the first time a run sees an install, the one in its `USER.cfg` if
  there is one, so a change made there by hand, or by another copy of the app, is
  respected; if not, the one in SETTINGS. The first time, the one in the game's profile, so the
  player's other telemetry programs go on working; and if the game has none, a new
  random one (`scdash-` and 32 hex digits). The template ships it empty: the repo
  is public, and a fixed one would be everybody's.
- **Changing it in SETTINGS** rewrites the lines. The game takes it at its next
  start; the overlay goes on until then. It accepts letters and digits, with
  single hyphens between them, 128 at most: what was tested (the SDK allows more).
- **Regenerate in the game's Options is respected.** As the SDK documents it, the
  game ends the running stream and puts the new one in its profile; once the game
  accepts that one, the app puts it in SETTINGS and in `USER.cfg`. Without this,
  `USER.cfg` would bring the old one back at the next start. It does if Regenerate
  is clicked with the app closed, which nobody tells it: SETTINGS is then the place.
- **Calling the game:** first the one in `USER.cfg`, which is the one the game
  reads; after a refusal, the last one the game accepted, the one in its profile,
  SETTINGS' and the one the app last replaced, in turns. The environment variable
  (advanced) still goes before them.
- One passphrase for every channel. It never reaches a log, a balloon, the group,
  a capture or COPY CONNECTION.

## 4. Connecting at once

The app tries again every 5 s at most, not 30, so the overlay has data a few
seconds after the game's service comes up. A failure that repeats is logged once,
not at every try.

## 5. Telling the player

The user chose "sola, avisando": it happens alone, with a tray balloon.

- Switched on: **Game telemetry is on** — `LIVE: it works from your next game
  start (lines added to USER.cfg).` One balloon for all the installs written; a
  change of passphrase alone shows none.
- Not written, once per run, when the second lookup fails too: **Game telemetry
  could not be switched on** — with the reason, and where to switch it on in the
  game if the overlay gets no data.

The switch is in SETTINGS > TELEMETRY AND GAME.LOG: `Turn the game's telemetry on`
(`telemetry.auto_enable`, on by default).

## 6. Game.log on from the first start

The template's `gamelog.enabled` becomes `true` (user's choice, 2026-12-25): now
that the app finds the install by itself, kills, lost ships, hangars and the
mission's objectives show without switching anything on. A value already saved in
config.json wins, and STATUS and SETTINGS still switch it off.

## Calls I made

- The off switch in SETTINGS and its default.
- Every channel found is switched on, not only LIVE (told to the user, approved).
- Which passphrase wins at each start, following Regenerate, and what the field
  accepts.
- The 5 s between tries, the 5 s lookup, the comment line, the backup's name, and
  the texts of the balloons and hints.
- On this PC, from source, LIVE is learned the first time the game is open; any
  other channel when it runs or when its folder is set in SETTINGS.
- The two hints the overlay shows with the game closed or refusing the
  passphrase stop asking for settings the app now takes care of.

## Not in this change

The overlay chat and the ACTIONS tab. Finding a game that is neither beside the
exe nor running, by searching the disks.

## Approaches considered

- **Where to switch telemetry on:** `USER.cfg` (chosen by the user: documented,
  a file of its own, no need to wait for the game to close, and it should outlive
  a deleted `USER` folder) or the game's profile, where the Options menu writes.
  The profile was approved first, on my wrong word that no `USER.cfg` line gave the
  shard, and built; it was replaced the same day, after the third test above.
- **The passphrase:** set by the app (chosen by the user) or left to the game, with
  the app reading it from the profile and trying again sooner. The second keeps
  the secret out of a file that players share, hence the warning in the comment.
- **Where to find the game:** the exe's folder plus the running game (chosen by
  the user) or the exe's folder alone, as SCLogAnalyzer does (then running from
  source, or an exe kept elsewhere, needs the folder set by hand). The RSI
  Launcher's own files are ruled out by the user (2026-12-25): its settings are
  encrypted, and the app is not to read its log.

## Done when

Tests cover finding the installs, what goes into `game.installs`, the edit of
`USER.cfg` and which passphrase is used when, on invented files, never the real
ones. Then, with the user: the app runs from main, learns LIVE when the game is
open, writes the lines and shows the balloon; the next game start streams with
the shard within seconds; and after a Regenerate in Options the overlay comes back
by itself. No push and no release without the user's OK.
