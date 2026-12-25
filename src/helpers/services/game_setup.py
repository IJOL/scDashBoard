"""Zero setup: learns where the game is and switches its telemetry on.

2026-12-25 (user): the app works like SCLogAnalyzer, with nothing to configure
in it and nothing to switch on in the game's Options. One thread looks every
few seconds:

- the running game tells its folder (helpers.core.game_finder), and at the
  start so does the exe's own folder; both go into game.installs;
- every known install that holds the game gets the lines that switch its
  telemetry on in its USER.cfg (helpers.core.game_cfg), with the game open or
  closed: they work from its next start.

An install is seen to once per run, and again when the switch or the passphrase
changes in SETTINGS. A USER.cfg that cannot be written may only be in use: every
lookup tries again, and the player hears of it when the second one fails too. With
telemetry.auto_enable off the app's lines are taken out instead, and folders are
still learned.

The passphrase of those lines is the one SETTINGS shows (telemetry.passphrase).
The first time a run sees an install, the one already in its USER.cfg comes first:
another copy of the app, or the player, may have put it there, and its running game
knows no other.

What happened goes out on GAME_SETUP_CHANNEL, for the window to tell the player:

    {"kind": "installs", "names": [...]}               folders learned
    {"kind": "passphrase"}                             SETTINGS holds another one
    {"kind": "on", "names": [...]}                     telemetry switched on just now
    {"kind": "failed", "name": ..., "reason": ...}     a USER.cfg was left alone

The last one comes once per run. The passphrase itself is a secret: never in a
notice, never in the log.
"""

import logging
import threading

from ..core.channels import GAME_SETUP_CHANNEL
from ..core.game_cfg import (
    CfgError, cfg_passphrase, new_passphrase, take_out, telemetry_on, turn_on_telemetry, usable_passphrase,
)
from ..core.game_env import PROFILE, GameEnvironment
from ..core.game_finder import (
    GAME_EXE, INSTALLS_KEY, holds_game, installs_beside, installs_running, remember_installs,
)
from ..core.game_process import process_paths
from ..core.game_profile import read_passphrase

log = logging.getLogger(__name__)

SWITCH_KEY = "telemetry.auto_enable"
PASSPHRASE_KEY = "telemetry.passphrase"
LOOKUP_EVERY_S = 5.0
STOP_WAIT_S = 3.0  # quitting waits this long for a lookup under way


class GameSetup:
    """`exe_dir` is the packaged exe's folder, None from source; `processes`
    gives the paths of the running processes of a name (process_paths)."""

    def __init__(self, bus, config, exe_dir=None, processes=process_paths, every=LOOKUP_EVERY_S):
        self._bus = bus
        self._config = config
        self._exe_dir = exe_dir
        self._processes = processes
        self._every = every
        self._environment = GameEnvironment(config)
        self._seen_to = {}       # folder: the switch and the passphrase it was last seen to with
        self._refusals = {}      # folder: the lookups in a row that could not write its file
        self._passphrase = None  # the one of this run, once an install has been seen to
        self._told = set()       # the notices that come once per run
        self._logged = set()     # the unexpected errors already logged
        self._ending = threading.Event()
        self._thread = None

    # -- the thread ------------------------------------------------------------------

    def start(self):
        """Look at the exe's folder now, so the app's parts start knowing the
        install, then keep looking for the game from a thread of its own."""
        if self._thread is not None:
            return
        self._guard(self.find)
        self._thread = threading.Thread(target=self._run, name="game-setup", daemon=True)
        self._thread.start()

    def stop(self):
        """End the thread; a lookup under way finishes first, and a change made
        in SETTINGS since then is written."""
        self._ending.set()
        if self._thread is not None:
            self._thread.join(STOP_WAIT_S)
            self._thread = None

    def _run(self):
        while not self._ending.is_set():
            self._guard(self.step)
            self._ending.wait(self._every)
        self._guard(self._see_to_installs)

    def _guard(self, call):
        try:
            call()
        except Exception as exc:  # one bad lookup must not end the thread, nor fill the log
            error = f"{type(exc).__name__}: {exc}"
            if error not in self._logged:
                self._logged.add(error)
                log.exception("the game setup failed (said once)")

    # -- finding the game ------------------------------------------------------------

    def find(self):
        """The install the exe itself is kept in, and its siblings."""
        self._learn(installs_beside(self._exe_dir, self._names()))

    def step(self):
        """One lookup: learn from the running game, then see to the installs."""
        try:
            running = self._processes(GAME_EXE)
        except OSError:
            running = ()  # nothing to learn this time
        self._learn(installs_running(running, self._names()))
        self._see_to_installs()

    def _names(self) -> tuple:
        return tuple(self._config.get(INSTALLS_KEY, {}) or {})

    def _learn(self, found: dict):
        names = remember_installs(self._config, found)
        if names:
            log.info("game folders found: %s", ", ".join(f"{name} ({found[name]})" for name in names))
            self._publish(kind="installs", names=names)

    # -- the lines in USER.cfg ---------------------------------------------------------

    def _see_to_installs(self):
        """Put the lines in every install that is due, or take them out."""
        on = bool(self._config.get(SWITCH_KEY, True))
        wanted = (on, self._config.get(PASSPHRASE_KEY) if on else None)
        due = {name: folder for name, folder in self._environment.installs().items()
               if self._seen_to.get(folder) != wanted and holds_game(folder)}
        if not due:
            return
        passphrase = self._choose_passphrase(due.values()) if on else None
        written, refused = [], None
        for name, folder in due.items():
            try:
                if not on:
                    take_out(folder)
                elif turn_on_telemetry(folder, passphrase):
                    written.append(name)
            except CfgError as exc:
                tries = self._refusals[folder] = self._refusals.get(folder, 0) + 1
                if tries == 1:
                    log.warning("the telemetry lines of %s were left as they are: %s", name, exc)
                elif on and not telemetry_on(folder):
                    refused = refused or {"name": name, "reason": str(exc)}
                continue
            self._refusals.pop(folder, None)
            self._seen_to[folder] = (on, passphrase)
        if written:
            log.info("game telemetry switched on in %s", ", ".join(written))
            self._publish(kind="on", names=written)
        if refused:
            self._publish_once(kind="failed", **refused)

    def _choose_passphrase(self, folders) -> str:
        """The one in SETTINGS, unless an install seen now for the first time has
        one in its USER.cfg. At the first look of a run, and when SETTINGS' is
        empty, the best there is: the USER.cfg of the game in use, SETTINGS, that
        game's profile, the other installs' files and profiles, a new one."""
        shown = self._config.get(PASSPHRASE_KEY) or ""
        chosen = shown
        if self._passphrase is None or not shown:
            in_use = self._environment.active()[1]
            known = [passphrase for folder in sorted(folders, key=lambda folder: folder != in_use)
                     for passphrase in (cfg_passphrase(folder), _profile_passphrase(folder))]
            known.insert(1, shown)
            chosen = next(filter(None, known), None) or new_passphrase()
        else:
            new_here = (cfg_passphrase(folder) for folder in folders if folder not in self._seen_to)
            chosen = next(filter(None, new_here), shown)
        if chosen != shown:
            self._config.set(PASSPHRASE_KEY, chosen)  # before any file: the app may end in between
        if chosen != shown or self._passphrase not in (None, chosen):
            self._publish(kind="passphrase")
        self._passphrase = chosen
        return chosen

    # -- telling ---------------------------------------------------------------------

    def _publish(self, **notice):
        self._bus.publish(GAME_SETUP_CHANNEL, notice)

    def _publish_once(self, **notice):
        if notice["kind"] not in self._told:
            self._told.add(notice["kind"])
            self._publish(**notice)


def _profile_passphrase(folder):
    """The one the game made for itself, when it could be written as a line."""
    passphrase = read_passphrase(folder / PROFILE)
    return passphrase if usable_passphrase(passphrase) else None
