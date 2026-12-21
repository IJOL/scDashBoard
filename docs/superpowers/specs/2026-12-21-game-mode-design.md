# The game mode — short design (approved 2026-12-21)

**Why:** the user wants to see where they are, and where each member of the
group is: the Persistent Universe, Arena Commander or Star Marine (Electronic
Access), or the main menu. SCLogAnalyzer reads it from the Game.log
(`Mode[GameMode.EA_…]`, gamerules); the telemetry API carries it in every
frame (`GameFrame.game_mode`), so no log pattern is needed.

**Data:** `game.game_mode` of each frame. Seen live (2026-12-19 capture):
`SC_Default` in game, `SC_Frontend` at the main menu, absent during part of
the loading. An absent value keeps the last one (as the shard). Electronic
Access ids start with `EA_` (SCLogAnalyzer's code uses `EA_SquadronBattle`).

**Names** (`helpers.overlay.state`): `SC_Default` → Persistent Universe (PU);
`SC_Frontend` → Main menu (MENU); `EA_<Name>` → Arena Commander · <Name>
spaced (AC); any other id as it comes; empty when unknown.

**Mine:** STATUS > ME shows the name next to the ship's mode and speed; the
window's subtitle ends with the short form (`v… · LIVE · PU`).

**The group:** `game_mode` travels with the player's state (bounded like any
peer text); a participant's row carries an `AC` or `MENU` tag before ARM and
CS, in STATUS > GROUP and in the overlay. In the PU, or from a client that
sends no mode, no tag.

**Approaches considered:** reading the Game.log as SCLogAnalyzer does (more
patterns to keep, and only for the player himself) versus the API's field
(free, every frame, also broadcast to the group): the API.
