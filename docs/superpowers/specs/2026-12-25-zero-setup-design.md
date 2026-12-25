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

Each test started the game to the main menu after editing its files while it was
closed.

| written from outside | result |
| --- | --- |
| profile: `GameTelemetryEnabled` = 1 alone | the game makes a passphrase, saves it in the profile, streams; no `game.debug`, so no shard |
| `USER.cfg`: `server.game.telemetry.enabled = 1` alone | the same, and the game copies the switch to the profile; no shard either |
| profile: plus `GameTelemetryDebugInfo` = 1 | every frame carries `game.debug` with `shard_id` |

- After the first test the game was closed: its own rewrite of the profile kept
  the switch and the passphrase.
- The running app re-read each new passphrase by itself.
- Windows gives the running game's path (`…\LIVE\Bin64\StarCitizen.exe`) with
  the query right Task Manager uses; one scan of all processes takes 6 ms.
- The RSI Launcher's settings are encrypted, but its log is plain text and names
  every folder it installs to and launches from. On this PC it gives the four
  installs, on two disks, in 53 ms (7.7 MB); it also names a folder that is gone.
- Not tested: what `GameTelemetryTriggerActions` allows (the ACTIONS tab will).

The profile is `<install>\user\client\0\Profiles\default\attributes.xml`.

## 1. Finding the game

The template's five install folders become empty. The app fills them in
`game.installs` (saved in config.json, shown in SETTINGS > GAME) from three
places, so the exe may sit anywhere:

- **The RSI Launcher's log**, at every start (user's idea, 2026-12-25):
  `logs\log.log` and `logs\log.old.log` under `%APPDATA%\rsi*launcher` (the
  launcher and its release candidate keep one each). A folder counts only while
  the game is in it (`Bin64\StarCitizen.exe`); the last one named wins. Only
  the folder is taken from the log: it is not copied, kept or sent.
- **The exe's own folder**, at every start of the packaged exe, as SCLogAnalyzer
  does: when it holds the game, or a `Game.log`, it is that install, and so are
  its sibling folders that hold the game. It wins over the launcher's log.
- **The running game**, looked up every 5 s: the folder above its `Bin64`.

An install takes its folder's name, and only the five known channels count
(LIVE, PTU, EPTU, TECH-PREVIEW, HOTFIX). A folder already set is replaced only
when it no longer holds the game, so a game moved to another disk is followed.
`game.environment` stays as it is (AUTO: the newest Game.log). While no install
is known, STATUS says so and how to solve it.

## 2. Turning telemetry on

For every known install, the app writes `1` in the three switches of the
profile when any of them is missing or not `1` (user's choice: all three):
`GameTelemetryEnabled`, `GameTelemetryDebugInfo`, `GameTelemetryTriggerActions`.
The game makes the passphrase itself.

- **Only with the game closed**, because it rewrites the profile when it exits:
  two lookups in a row without any `StarCitizen.exe`, and one more right before
  writing. One channel running counts for all, and so does a lookup that fails.
- **With the game open and telemetry off**, the app waits and writes when it closes.
- **No profile yet** (the game never ran): nothing to write until it has run.
- **Once per install and game:** after a write or a refusal the same install is
  not tried again until the game has been opened and closed, or the app restarted.

**Safety, since the file also holds the player's other game options:** only the
three switches are added or changed, as text, every other byte stays. The new
file is parsed and checked before it replaces the old one in a single step. One
backup stays beside it (`attributes.xml.scdashboard-bak`, the latest only). A
file that is not as expected is left alone. The passphrase is never logged.

## 3. Telling the player

The user chose "sola, avisando": it happens alone, with a tray balloon.

- Written: **Game telemetry is on** — `LIVE: it works from your next game start.`
  (one balloon for all the installs written).
- Game open with telemetry off, once per run: **Game telemetry is off** —
  `Close the game once and scDashBoard turns it on.`
- Could not be written, once per run: **Game telemetry is still off** — with the
  reason, and where to switch it on by hand in the game.

A switch in SETTINGS > TELEMETRY AND GAME.LOG, `Turn the game's telemetry on`
(`telemetry.auto_enable`, on by default), stops all of this. Without it, a player
who turns telemetry off in the game on purpose would find it on again.

## Calls I made (not discussed with the user)

- The off switch in SETTINGS and its default.
- Every channel found is switched on, not only LIVE (told to the user, approved).
- The 5 s lookup, the backup's name, and the balloon texts.
- The two hints the overlay shows with the game closed or refusing the
  passphrase stop asking for settings the app now takes care of.

## Not in this change

The overlay chat and the ACTIONS tab. Searching the disks for a game that no
launcher log names, that is not beside the exe and that is not running.

## Approaches considered

- **Where to switch telemetry on:** the profile (chosen: the only one known to
  give the shard, and what the Options menu writes) or `USER.cfg` (the game never
  rewrites it, but no line for the shard is known).
- **Where to find the game:** the launcher's log plus the exe's folder plus the
  running game (the user chose the last two, then asked for the launcher), or the
  exe's folder alone, as SCLogAnalyzer does (then running from source, or an exe
  kept elsewhere, needs the folder set by hand).

## Done when

Tests cover the lookup, the merge into `game.installs` and the profile edit on
invented files, never the real ones. Then, with the user: the profile is left
without the three switches, the app is started with the game closed, the balloon
shows, and the next game start streams with the shard. No push and no release
without the user's OK.
