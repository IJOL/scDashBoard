"""Finds the game's installs, so nobody has to type a folder.

Zero setup (2026-12-25, user): as with SCLogAnalyzer, the exe sits in the
game's LIVE folder and works from there. Two sources, both chosen by the user:

- the exe's own folder (installs_beside): when it is an install, so are its
  sibling folders that hold the game;
- the running game (installs_running): the folder above its Bin64, which also
  serves the app run from source and an exe kept anywhere else.

An install is named after its folder, and only the channels the configuration
knows count: the callers pass the keys of game.installs as `names`. What is
found goes into game.installs (remember_installs), the only place that holds a
machine path. The RSI Launcher's files are never read (user, 2026-12-25).
"""

from pathlib import Path

GAME_EXE = "StarCitizen.exe"
GAME_BIN = "Bin64"
GAME_LOG = "Game.log"
INSTALLS_KEY = "game.installs"


def holds_game(folder: Path) -> bool:
    """Whether the game's exe is in the folder now (leftover logs are not a game)."""
    return _is_file(folder / GAME_BIN / GAME_EXE)


def installs_beside(exe_dir, names) -> dict:
    """{channel: folder} for the app's exe kept inside an install: that folder,
    when it holds the game or a Game.log (SCLogAnalyzer's rule), and its
    siblings that hold the game. {} for any other folder, and for None."""
    if exe_dir is None:
        return {}
    exe_dir = Path(exe_dir)
    here = _channel(exe_dir, names)
    if here is None or not (holds_game(exe_dir) or _is_file(exe_dir / GAME_LOG)):
        return {}
    found = {here: exe_dir}
    for name in names:
        sibling = exe_dir.parent / name
        if name != here and holds_game(sibling):
            found[name] = sibling
    return found


def installs_running(paths, names) -> dict:
    """{channel: folder} for the running games, from the paths of their exes;
    None (Windows gave no path) and any other layout teach nothing."""
    found = {}
    for path in paths:
        if path is None or path.parent.name.lower() != GAME_BIN.lower():
            continue
        folder = path.parent.parent
        name = _channel(folder, names)
        if name is not None:
            found[name] = folder
    return found


def remember_installs(config, found: dict) -> list:
    """Save the found folders in game.installs; returns the channels changed.
    A saved folder stays while it holds the game, so a folder set by hand is
    kept and a game that moved to another disk is followed."""
    saved = config.get(INSTALLS_KEY, {}) or {}
    changed = []
    for name, folder in found.items():
        current = str(saved.get(name) or "")
        if current.lower() == str(folder).lower() or (current and holds_game(Path(current))):
            continue
        config.set(f"{INSTALLS_KEY}.{name}", str(folder))
        changed.append(name)
    return changed


def _channel(folder: Path, names):
    """The channel a folder is named after, in any letter case, or None."""
    return next((name for name in names if name.lower() == folder.name.lower()), None)


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:  # a disk or a network folder that does not answer
        return False
