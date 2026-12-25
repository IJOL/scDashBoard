"""Zero setup: learns where the game is and switches its telemetry on.

2026-12-25 (user): the app works like SCLogAnalyzer, with nothing to configure
in it and nothing to switch on in the game's Options. One thread looks every
few seconds at whether the game runs:

- the running game tells its folder (helpers.core.game_finder), and at the
  start so does the exe's own folder; both go into game.installs;
- while no game runs, every known install whose profile has a telemetry switch
  off gets it switched on (helpers.core.game_profile). The game rewrites that
  file when it exits, so nothing is written until two lookups in a row find no
  game and one more, right before the write, finds none either. Any channel
  running counts for all of them, and so does a lookup that fails.

An install gets one look between two games: whether it was written or refused,
it is not tried again until a game has been opened and closed, or the app
restarted. telemetry.auto_enable (SETTINGS) stops the writing, not the finding.

What happened goes out on GAME_SETUP_CHANNEL, for the window to tell the player:

    {"kind": "installs", "names": [...]}               folders learned
    {"kind": "on", "names": [...]}                     switched on just now
    {"kind": "open"}                                   off, and the game is open
    {"kind": "failed", "name": ..., "reason": ...}     a profile was left alone

The last two come once per run.
"""

import logging
import threading

from ..core.channels import GAME_SETUP_CHANNEL
from ..core.game_env import PROFILE, GameEnvironment
from ..core.game_finder import GAME_EXE, INSTALLS_KEY, installs_beside, installs_running, remember_installs
from ..core.game_process import process_paths
from ..core.game_profile import SWITCHES, ProfileError, switches_off, turn_on_telemetry

log = logging.getLogger(__name__)

SWITCH_KEY = "telemetry.auto_enable"
LOOKUP_EVERY_S = 5.0
CLOSED_LOOKUPS = 2  # this many in a row without the game: it is closed, and done saving its profile
STOP_WAIT_S = 3.0   # quitting waits this long for a lookup under way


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
        self._closed_lookups = 0   # lookups in a row that found no game
        self._looked_at = set()    # the folders already seen to since the last game
        self._asked_open = False   # this game's profile was already read while it runs
        self._told = set()         # the notices that come once per run
        self._logged = set()       # the unexpected errors already logged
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
        """End the thread; a lookup under way finishes first."""
        self._ending.set()
        if self._thread is not None:
            self._thread.join(STOP_WAIT_S)
            self._thread = None

    def _run(self):
        while not self._ending.is_set():
            self._guard(self.step)
            self._ending.wait(self._every)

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

    def _names(self) -> tuple:
        return tuple(self._config.get(INSTALLS_KEY, {}) or {})

    def _learn(self, found: dict):
        names = remember_installs(self._config, found)
        if names:
            log.info("game folders found: %s", ", ".join(f"{name} ({found[name]})" for name in names))
            self._publish(kind="installs", names=names)

    # -- one lookup ------------------------------------------------------------------

    def step(self):
        """Look once for the game, and act on what is seen."""
        try:
            running = self._processes(GAME_EXE)
        except OSError:
            self._closed_lookups = 0  # nobody knows: as if the game were open
            return
        if running:
            self._game_open(running)
            return
        self._asked_open = False
        self._closed_lookups += 1
        if self._closed_lookups >= CLOSED_LOOKUPS and self._enabled():
            self._switch_on()

    def _enabled(self) -> bool:
        return bool(self._config.get(SWITCH_KEY, True))

    def _game_open(self, running):
        self._closed_lookups = 0
        self._looked_at.clear()
        found = installs_running(running, self._names())
        self._learn(found)
        if found and not self._asked_open and self._enabled():
            self._asked_open = True
            if any(_no_data(folder) for folder in found.values()):
                self._publish_once(kind="open")

    def _switch_on(self):
        written, refused = [], None
        for name, folder in self._environment.installs().items():
            key = str(folder).lower()
            if key in self._looked_at:
                continue
            profile = folder / PROFILE
            try:
                if switches_off(profile):
                    if self._opened_meanwhile():
                        self._closed_lookups = 0
                        break  # not looked at: its turn comes when that game closes
                    turn_on_telemetry(profile)
                    written.append(name)
            except ProfileError as exc:
                log.warning("game telemetry is still off in %s: %s", name, exc)
                refused = refused or {"name": name, "reason": str(exc)}
            self._looked_at.add(key)
        if written:
            log.info("game telemetry switched on in %s", ", ".join(written))
            self._publish(kind="on", names=written)
        if refused:
            self._publish_once(kind="failed", **refused)

    def _opened_meanwhile(self) -> bool:
        """The last look before a write; not knowing counts as open."""
        try:
            return bool(self._processes(GAME_EXE))
        except OSError:
            return True

    # -- telling ---------------------------------------------------------------------

    def _publish(self, **notice):
        self._bus.publish(GAME_SETUP_CHANNEL, notice)

    def _publish_once(self, **notice):
        if notice["kind"] not in self._told:
            self._told.add(notice["kind"])
            self._publish(**notice)


def _no_data(folder) -> bool:
    """Whether the game in `folder` runs without giving its data (the other
    switches only add to it). An unreadable or missing profile says nothing."""
    try:
        return SWITCHES[0] in (switches_off(folder / PROFILE) or ())
    except ProfileError:
        return False
