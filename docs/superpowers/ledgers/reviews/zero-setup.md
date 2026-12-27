# Review of `zero-setup` (e8d4d78..fae9fef)

Code paths are under `scDashBoard-worktrees\zero-setup\`. Probes, their outputs and a patch are in
`scDashBoard\_archive\work\review-zero-setup\` (`probes\`, `out\`, `suggested-fixes.diff`). The probes run the
real `GameSetup`, `TelemetryService`, `TelemetryClient`, `ConfigManager` and bus against a made-up game on a free port, in
temporary folders. The game's folders, any `src/config.json`, the launcher's files and port 2942 were never touched.

## 1. Strengths

- **The edit of `USER.cfg` is solid.** On 2,734 random files (mixed line endings, stray bytes, old blocks, the player's own telemetry
  lines) no byte of the player's was lost or moved, an independent reader always got what the app wants, a second call wrote
  nothing, and `take_out` gave the file back. The symbolic-link test really runs on this machine.
- **The secret stays in.** No notice, log line or shared state carries it, not even with a passphrase gRPC cannot send.
- **Threads and shutdown hold.** Notices reach the window on the main thread, a change typed just before quitting is written,
  and 2,520 simulated first starts, with the service reading the file while the setup replaces it, gave no collision.
- **Regenerate with the app connected works**, also when the game saves the new one late, while a capture plays, and when the
  app quits right after.
- **Trying every 5 s is cheap enough for an app that stays open all day**: under 1 KB and about 0.02 handles per failed try (some
  260 handles a day, inside gRPC), and the process scan leaves none.
- **The tests would notice.** 36 of my 41 mutants fail them. The five survivors are listed under M9.

## 2. Issues

### Critical

None.

### Important

**I1. A channel learned after the first look gets SETTINGS' passphrase over the one its running game has just read.**
`src/helpers/services/game_setup.py:163-170`

"The one already in `USER.cfg` comes first" only applies while `self._passphrase is None`, the first look of the run. A channel
that becomes known later, normally because its game is running, goes straight to `turn_on_telemetry(folder, shown)`.

- Who meets it: somebody with one exe in LIVE and another in PTU on a different disk (or an exe and the source); or, with a single
  copy, somebody whose PTU `USER.cfg` has their own passphrase line for another program, which is the way the SDK documents.
- What they get: the app overwrites the only copy of the passphrase the running game has, and is then refused until that game is
  restarted. From the next start the other program is refused too, and nothing tells the player why.
- Confirmed with `probes\probe_learned_later.py`. Two copies: `overlay connects: False`, ten `UNAUTHENTICATED` in a row. The
  player's own line: the same, plus `at PTU's next start the viewer is: REFUSED`. Control, the same PTU known at the first look:
  connects, and the viewer is accepted. No test has such an install.
- Fix: treat the first sight of each install like the first look: if its file already has a passphrase, take that one, and
  SETTINGS and the other installs follow. It is three lines, in `suggested-fixes.diff`; with them both cases connect, the
  viewer goes on working, and the whole suite passes (76/76).

**I2. A passphrase the SDK allows but the app's own pattern does not is replaced instead of respected.**
`src/helpers/services/game_setup.py:189-192`, `src/helpers/services/telemetry_service.py:101`, pattern in
`src/helpers/core/game_cfg.py:49`

The SDK allows up to 128 printable ASCII characters; the app only letters, digits and single hyphens. One in the profile such as
`my_secret` or `Hunter2!` counts as "the game has none", so a new random one goes to `USER.cfg` and wins at the next start. The
spec promises the opposite: "the one in the game's profile, so the player's other telemetry programs go on working". The plan's
own check ("two words") fixes the current behaviour.

- What they get: their other program is refused from the next game start. All they are told is "Game telemetry is on", and
  SETTINGS refuses the old passphrase if they try to put it back. If they set one like that in the game with the app connected,
  the overlay comes back, but the next start brings the old one back.
- Confirmed: `probes\probe_other_program.py`, 7 of 9 SDK-legal passphrases `REFUSED` when they are in the profile, all 9 accepted
  when they are in `USER.cfg`; `probes\probe_regenerate.py`, S3.
- Not known: whether the game's Options lets a player type one. The README on main told players to "leave the passphrase field
  empty", so it seems so. If it does not, only passphrases made by the game get there, and this is Minor.
- Fix: when the profile has one the app would not write, leave the passphrase line out and write only the switches. The game keeps
  its own, which the service already tries. Do the same after such a change in the game.

### Minor

**M1. Regenerate is only followed if a stream was running at that moment.** `src/helpers/services/telemetry_service.py:101,108-110`
Regenerate with scDashBoard closed, then open it: it connects with the new one, but SETTINGS and `USER.cfg` keep the old one, and
the next game start brings it back (`probe_regenerate.py`, S1). A program given the new one is refused, and one that leaked is
valid again. The plan does this on purpose, because it looks like "typed in SETTINGS, app restarted", but the spec says
Regenerate "is respected". The two can be told apart: if `USER.cfg` was last written before the running game's process started,
that game did read it, so a refusal means it was changed in the game. Otherwise, state the limit in the spec and the GUIDE.

**M2. After an app restart in the same game session, the overlay can be refused although the app has the passphrase.**
`src/helpers/services/telemetry_service.py:46-56`
It happens after typing one in SETTINGS with the game open, or after switching the app's switch off, and then restarting the app.
The passphrase is in the backup in the first case and in SETTINGS in the second, but neither is tried. Restarting the game cures
it, as the hint says. Confirmed: `probe_app_restart2.py`, S4 and S8. Fix, in the patch: try SETTINGS' and the backup's last; both
cases then connect.

**M3. A refused write is final for that run, and the message is wrong in several cases.**
`src/helpers/services/game_setup.py:144-157`
- Another program has `USER.cfg` open for 50 ms (an antivirus, a backup): 20 lookups later there are still no lines, and the
  balloon sends the player to the game's Options (`probe_race.py`).
- The same while a new passphrase is being written: the balloon says telemetry "could not be switched on", though it is on, and at
  the next start of the app SETTINGS is back to the old one (`probe_refused.py`, R2).
- `USER.cfg` read-only and telemetry already on in the game: that balloon at every start of the app, with the overlay showing
  data (R3).
- `USER.cfg` read-only and the switch turned off: the lines stay and the player is told nothing (R1).

Fix: after `UNWRITABLE`, try again at the next lookups and log it once (`tests/test_game_setup.py` still passes that way); tell a
refused take-out as well; use another text when only the passphrase could not be written.

**M4. The client stays for ever on a passphrase gRPC cannot send.** `src/helpers/services/telemetry_service.py:106-113`
With a non-ASCII one in the environment variable or the profile, the call fails with `INTERNAL`, which `_choose_after` ignores, so
the right one in `USER.cfg` is not tried (`probe_metadata.py`). The ruling closed this for `USER.cfg` only. Fix: filter all
three places alike in `_passphrases`.

**M5. The recorder tries one passphrase only, but says otherwise.** `tools/record_telemetry.py:46-51,129-135`, `docs/GUIDE.md:212`
After a Regenerate with the app closed it is refused until the game restarts, where main's version (profile only) worked. It prints
"scDashBoard tries the others it knows", and the GUIDE says it finds the passphrase "as the app does". Traced, not run.

**M6. STATUS cuts the hint at the instruction.** `src/helpers/ui/status_page.py:308-311`
At the default window size the line needs 655 px and has 622: "If telemetry was just switched on, restart t…"
(`probe_status.py`). The overlay shows it whole.

**M7. A hard-linked `USER.cfg` is split.** `src/helpers/core/game_cfg.py:171`
With one file for several channels made with `mklink /H`, the swap leaves each channel its own file, and later edits to one no
longer reach the other (`probe_links.py`). Symbolic links and junctions are kept. Fix: write in place when `st_nlink > 1`, or say
so in the GUIDE.

**M8. A comment names a notice that no longer exists.** `src/helpers/core/channels.py:24-25`: "found off while the game runs".

**M9. What the tests would not notice**: an install learned later that has a passphrase (I1); a refused take-out (M3); a refusal tried
again at every lookup; which characters the pattern takes (an underscore could get in); a process list read half way; a
process handle left open. The code is right in the last two.

**M10. Suspected, not confirmed: quotes are lost.** `src/helpers/core/game_cfg.py:93,129-131`
When the player's line is `"correct horse battery"` or `"semi;colon"` and a switch is missing, the app's own line repeats the
passphrase without quotes and wins as the last one (`probe_quotes.py`). Nobody has tried in the game whether it reads both alike.
Safer: do not repeat the passphrase when the file's last one is already the chosen one.

### The rulings

I agree with them, except that the one on non-ASCII passphrases should cover the variable and the profile too (M4).

## 3. Review Focus

1. **First start, nothing known, game open: holds.** Folder learned, lines written, and the balloon and the overlay's hint both say
   to start the game again. Checked with the end-to-end script and the texts. STATUS cuts that hint (M6).
2. **Another program's passphrase: holds in the ordinary cases, fails in two.** A profile passphrase within the app's pattern and
   any `USER.cfg` line known at the first look go on working. It fails for a channel learned later (I1) and for other characters
   the SDK allows (I2).
3. **Regenerate, or one typed in SETTINGS: holds while the app is connected.** Checked with seven orders of events. The old one comes
   back after a Regenerate with the app closed (M1) or with other characters (I2). A typed one goes on until the app is
   restarted (M2).
4. **Unusual `USER.cfg` files: hold.** Checked with the tests, the random files and the link probe. What follows a refusal is weak
   (M3), and hard links are split (M7).
5. **Two copies: holds at the first look of a run, fails for an install learned later (I1).**

## 4. Declined to judge

- One passphrase for every channel, so another channel's own is replaced at the first look: the spec says so.
- A saved folder that still holds the game wins over the copy that is running (LIVE left on `C:` after copying it to `D:`): spec.
- Telemetry or actions switched off by the player, in Options or `USER.cfg`, come back while the app's switch is on: spec.
- Every channel found is written, also with "Read the game's telemetry" off: the user approved every channel; the switches are
  separate.
- A `USER.cfg` replaced while the app runs is repaired only at its next run: spec, "once per install and run".
- Only the first refused install is named, once per run, in a balloon that can be missed: spec.
- "It works from your next game start" shows even when data is already coming in: the spec fixes the text.
- Channel folders with other names teach nothing: spec, five known channels.
- With Game.log reading off, only the subtitle says no install is known: the plan limits the STATUS line to Game.log on.
- The passphrase is in plain text in `config.json` and the backup: like the Supabase key, and the README warns about sharing.
- Deleting the app leaves the lines in `USER.cfg`: the spec is silent; the README says how to take them out first.
- Whether Regenerate works over a `USER.cfg` passphrase, and when the game saves the new one: the spec lists it as not tested. If it
  is only saved when the game closes, the old one comes back (`probe_regenerate.py`, S7), so check it in the live test.
- What Windows shows when the "on" and "failed" balloons come together: I could not check it without showing them.
- A stream the game ends with `CANCELLED` stops the client for good: it was so before this branch, and the SDK documents another code.

## 5. Assessment

**Ready to merge? With fixes.** The risky part, editing the player's file, is sound. I1 should go in first: it locks the overlay out
for a whole session, breaks another program for good, and the fix is small and already tried. For I2, first look whether the
game's Options lets a player type a passphrase. The rest can follow.
