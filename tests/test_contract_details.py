r"""Tests for the details of the tracked contract, which the game sends once for each revision:
everybody in the app has them with every frame (helpers.services.telemetry_service), and a
recording keeps what the game sent and nothing more (helpers.services.capture).

Run from the project root:  .venv\Scripts\python.exe tests\test_contract_details.py
"""

import copy
import json
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

from helpers.core.channels import FRAME_CHANNEL  # noqa: E402
from helpers.services.capture import CaptureRecorder, load_capture  # noqa: E402
from helpers.services.telemetry_service import TelemetryService  # noqa: E402


class Settings:
    def get(self, _key, default=None):
        return default


class Bus:
    def __init__(self):
        self.listeners, self.frames = [], []

    def publish(self, channel, content):
        if channel == FRAME_CHANNEL:
            self.frames.append(content)
            for listener in self.listeners:
                listener(types.SimpleNamespace(content=content))

    def subscribe(self, channel, callback):
        if channel == FRAME_CHANNEL:  # nothing goes out on the others here
            self.listeners.append(callback)
        return callback

    def unsubscribe(self, callback):
        if callback in self.listeners:
            self.listeners.remove(callback)


def frame(revision=None, title=None, number=1):
    state = {"player_name": "Demo_Pilot"}
    if revision is not None:
        state["tracked_contract"] = {"revision": revision, **({"details": {"title": title, "current_objective": {"text": f"Go to {title}"}}} if title else {})}
    return {"header": {"sequence": str(number)}, "game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"vitals": {"health": {"current": 100.0}}, "state": state}}


def title_of(content):
    return (((content.get("actor") or {}).get("state") or {}).get("tracked_contract") or {}).get("details", {}).get("title")


def service_checks():
    bus = Bus()
    service = TelemetryService(bus, Settings())
    def sent(*args):
        service._on_frame(frame(*args))
        return title_of(bus.frames[-1])
    check("before any details there are none", sent(4) is None)
    check("the frame that has them has them", sent(5, "Padre") == "Padre")
    check("... and so has every one of the same revision", [sent(5) for _ in range(5)] == ["Padre"] * 5)
    check("another revision waits for its own", sent(6) is None and sent(6, "Lorville") == "Lorville" and sent(6) == "Lorville")
    check("a contract that is not followed for a while is the same when it is followed again: the game does not send it twice", sent() is None and sent(6) == "Lorville")
    service._on_frame({"game": {"state": "GAME_STATE_LOADING"}})
    check("frames without a pilot go by as they are", "actor" not in bus.frames[-1] and sent(6) == "Lorville")
    service._on_status("error", code="UNAVAILABLE", hint="")
    check("a stream that ends forgets them: another game begins its revisions again", sent(6) is None)
    service._on_frame(frame(6, "Hub"))
    service._on_status("connecting")
    check("... and so does one that begins", sent(6) is None)
    for odd in ({"actor": {"state": {"tracked_contract": {}}}}, {"actor": {"state": None}}, {"actor": None}, {}):
        service._on_frame(copy.deepcopy(odd))
    check("odd frames do no harm", bus.frames[-1] == {})


def late_checks():
    from helpers.overlay.state import Tracker
    bus = Bus()
    service = TelemetryService(bus, Settings())
    for n in range(40):
        service._on_frame(frame(1 + n // 10, f"Place {n // 10}" if n % 10 == 0 else None, n))
    seldom = Tracker()
    heard = [((seldom.update(one, 1.0 + n) or types.SimpleNamespace()).mission or {}).get("title") for n, one in enumerate(bus.frames[3::7])]
    check("who looks at one frame in seven misses none of them", list(dict.fromkeys(heard)) == ["Place 0", "Place 1", "Place 2", "Place 3"], heard)
    check("... and who comes late knows the one there is", Tracker().update(bus.frames[-1], 1.0).mission["title"] == "Place 3")


def recording_checks():
    with tempfile.TemporaryDirectory() as folder:
        bus = Bus()
        service, recorder = TelemetryService(bus, Settings()), CaptureRecorder(bus, folder)
        recorder.start()
        raw = [frame(5, "Padre", 1), frame(5, None, 2), frame(None, None, 3), frame(5, None, 4)]
        for one in raw:
            service._on_frame(copy.deepcopy(one))
        path, many = recorder.stop()
        kept = [content for _t, content in load_capture(Path(path))]
        check("a recording has what the game sent, and not what was put back", many == 4 and kept == raw, [title_of(one) for one in kept])
        check("... while everybody else had them", [title_of(one) for one in bus.frames] == ["Padre", "Padre", None, "Padre"], [title_of(one) for one in bus.frames])
        size = len(json.dumps(bus.frames[1]))
        began = time.perf_counter()
        for _ in range(2000):
            service._on_frame(frame(5))
        check("it costs next to nothing", (time.perf_counter() - began) / 2000 < 0.0005 and size > 0)


for title, body in (("the service", service_checks), ("who looks seldom or comes late", late_checks), ("the recordings", recording_checks)):
    section(title, body)
finish()
