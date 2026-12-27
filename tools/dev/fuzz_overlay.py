"""The held overlay with everything in any order: the mouse, the keys, the game's frames, the group, SETTINGS, a capture that
plays; and then all of it let go. It must raise nothing, do one thing for each press, and end at its corner and with nobody
holding it. The window is a made-up one (tests/overlay_fakes.py) and the clock is the trial's own.

usage: fuzz_overlay.py [<tree>] [<runs>]          (this tree, 150 runs of 400 steps: some 45 s)
"""
import collections
import copy
import random
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

TREE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 150
sys.path[:0] = [str(TREE / part) for part in ("packages/wxhud/src", "tests", "src")]
sys.dont_write_bytecode = True

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-fuzz-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

import overlay_fakes  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay import overlay as module  # noqa: E402
from helpers.overlay.grab import CHAT_KEYS  # noqa: E402
from helpers.overlay.place import top_left  # noqa: E402
from helpers.realtime.payload import Meet  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.services.meeting import Meeting  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

FINDER, PAGE_DOWN, NOW = Finder(the_atlas()), CHAT_KEYS["pagedown"], 1_800_000_000.0
PLACES = [Spot(place.body, place.name, place.km) for place in FINDER.atlas.places]
NOWHERE, NYX = [], [{"id": "Nyx1", "display_name": "Nyx I"}]
LORVILLE = [{"id": "Stanton1", "display_name": "Hurston"}, {"id": "Stanton1_Lorville", "display_name": "Lorville"}]
clock = [1000.0]
module.time = types.SimpleNamespace(perf_counter=lambda: clock[0])


class Window(overlay_fakes.Window):
    """The made-up window, that knows whether clicks go through it."""

    through = True

    def set_click_through(self, on):
        self.through = on


overlay_fakes.Window = Window


class Run:
    def __init__(self, seed):
        self.rng, self.role = random.Random(seed), ""
        rng = self.rng
        self.meeting = Meeting(clock=lambda: NOW + clock[0])
        self.made, self.config, self.mouse = overlay_fakes.overlay(
            places=lambda: FINDER if rng.random() < 0.995 else None, maps=lambda _body, _width=None: (64, 32, bytes((60, 60, 60)) * 64 * 32), orders=self.orders, meeting=self.meeting,
            overlay_map=rng.random() < 0.7, overlay_zoom=rng.choice((1, 1.5, 2, 4)), overlay_compact=rng.random() < 0.4)
        self.errors, self.twice = collections.Counter(), []
        self.playing, self.saved, self.key_too, self.key_now = False, 0, False, False

    def orders(self):
        return types.SimpleNamespace(role=self.role, order="", did="", following=True, group="Parade", by="", place=None, count=0, followers=[], others=0,
                                     in_s=lambda: -99, past_s=lambda: 99)

    def do(self, call, *args):
        try:
            call(*args)
        except Exception as exc:
            where = " > ".join(step.name for step in traceback.extract_tb(exc.__traceback__)[-4:])
            self.errors[f"{type(exc).__name__}: {exc} | {where}"] += 1

    def tick(self):
        self.key_now = False
        self.do(self.made._on_tick)

    def frame(self):
        frame = copy.deepcopy(overlay_fakes.FRAME)
        state = frame["actor"]["state"]
        state["location"] = {"hierarchy": self.rng.choice((NOWHERE, NYX, LORVILLE))}
        state["tracked_contract"]["details"]["current_objective"]["text"] = self.rng.choice(("Go to Padre's Storage", "Go to Lorville", "Neutralize"))
        self.do(self.made._on_frame, {**overlay_fakes.fresh(frame), **({REPLAY_KEY: True} if self.playing else {})})

    def message(self, kind):
        """The window's own message of the mouse, which comes only when clicks do not go through it."""
        left, top = self.made._window.rect()[:2]
        if not self.made._window.through or kind in ("up", "lost"):
            self.do(self.made._on_mouse, kind, self.mouse.at[0] - left, self.mouse.at[1] - top)

    def move(self):
        rng, (x, y, w, h), (at_x, at_y) = self.rng, self.made._window.rect(), self.mouse.at
        self.mouse.at = rng.choice(((rng.randrange(x, x + max(1, w)), rng.randrange(y, y + max(1, h))), (at_x + rng.randrange(-30, 31), at_y + rng.randrange(-30, 31)),
                                    (rng.randrange(0, 2560), rng.randrange(0, 1440))))
        if rng.random() < 0.5:
            self.message("move")

    def press(self):
        """The button goes down, or up; what one press has saved must be one thing, unless the key was used meanwhile."""
        self.mouse.pressed = not self.mouse.pressed
        if self.mouse.pressed:
            self.saved, self.key_too = len(self.config.saved), self.key_now
        else:
            did = [key for key, _value in self.config.saved[self.saved:] if key != "overlay.position"]
            if len(did) > 1 and not self.key_too:
                self.twice.append(did)
        if self.rng.random() < 0.6:
            self.message("down" if self.mouse.pressed else "up")

    def key(self):
        self.key_too = self.key_now = True
        self.mouse.down ^= {PAGE_DOWN}

    def capture(self):
        self.playing = not self.playing
        self.do(self.made._on_playback, {"state": "playing", "speed": 1.0} if self.playing else {"state": "stopped"})

    def pilots(self):
        rng = self.rng
        self.made.set_participants([dict(overlay_fakes.pilot(n), spot=rng.choice([None, *PLACES[:6]]), goal=None, meet=Meet(rng.choice(PLACES), NOW + rng.random() * 1000) if rng.random() < 0.2 else None)
                                    for n in range(rng.randrange(9))])

    def step(self):
        rng, config = self.rng, self.config
        clock[0] += rng.choice((0.004, 0.015, 0.015, 0.05))
        dice = rng.random()
        for share, what in ((0.45, self.tick), (0.15, self.frame), (0.10, self.move), (0.08, self.press), (0.06, lambda: setattr(self.mouse, "held", not self.mouse.held if rng.random() < 0.6 else True)),
                            (0.04, self.key), (0.02, lambda: self.message(rng.choice(("nearer", "farther")))), (0.03, self.pilots), (0.02, lambda: setattr(self, "role", rng.choice(("", "member")))),
                            (0.015, lambda: config.__setitem__("overlay.compact", rng.random() < 0.5)), (0.01, lambda: config.__setitem__("overlay.zoom", rng.choice((1, 1.25, 1.5, 2, 3, 4)))),
                            (0.005, lambda: config.__setitem__("overlay.mode", rng.choice(("pve", "pvp")))), (0.005, lambda: clock.__setitem__(0, clock[0] + 5)),  # the game goes quiet
                            (0.005, lambda: self.meeting.entered(rng.choice(("", "g", "h")))), (1, self.capture)):
            if dice < share:
                return what()
            dice -= share

    def end(self):
        """All let go: what is left that should not be."""
        made, config = self.made, self.config
        self.mouse.pressed = self.mouse.held = False
        self.mouse.down.clear()
        if self.playing:
            self.capture()
        for _ in range(4):
            self.frame()
            clock[0] += 0.05
            self.tick()
        wrong = [name for name in ("_grabbing", "_dragging", "_used", "_stay") if getattr(made, name)] + ["_map_held"] * (made._map_held is not None) + ["it takes the clicks"] * (not made._window.through)
        x, y, _w, h = made._window.rect()
        at = top_left(made._hold, made._size, h - 1, made._monitor())
        wrong += ["not at its corner"] * (max(abs(x - at[0]), abs(y - at[1])) > 1)
        return wrong + ["the map is not as it was left"] * ((made._state.map is not None) != bool(config.get("overlay.map")))


def main():
    errors, wrong, twice, began = collections.Counter(), {}, {}, time.monotonic()
    for seed in range(RUNS):
        run = Run(seed)
        for _ in range(400):
            run.step()
        left = run.end()
        errors.update(run.errors)
        wrong |= {seed: left} if left else {}
        twice |= {seed: run.twice} if run.twice else {}
    print(f"{RUNS} runs of 400 steps in {time.monotonic() - began:.0f} s")
    for what, many in errors.most_common(12):
        print(f"!! raised {many} times: {what}")
    for name, cases in (("left wrong at the end", wrong), ("did two things for one press", twice)):
        for seed, case in list(cases.items())[:5]:
            print(f"!! run {seed} {name}: {case}")
    print("all good" if not (errors or wrong or twice) else "NOT GOOD")
    return 1 if errors or wrong or twice else 0


if __name__ == "__main__":
    sys.exit(main())
