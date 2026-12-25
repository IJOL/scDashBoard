r"""Tests for the passphrase each telemetry call uses, and for how soon the next call
comes (helpers.services.telemetry_service, helpers.core.telemetry_client and
tools/record_telemetry.py).

Run from the project root:  .venv\Scripts\python.exe tests\test_telemetry_passphrase.py

Zero setup (2026-12-25): the game reads its passphrase from USER.cfg when it starts,
and does not copy it to its profile, so both places are tried. The installs, the
passphrases and the game's answers are invented here; nothing connects anywhere, and
no check prints a passphrase.
"""

import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import grpc  # noqa: E402

import record_telemetry  # noqa: E402
from helpers.core import telemetry_client  # noqa: E402
from helpers.core.channels import STATUS_CHANNEL  # noqa: E402
from helpers.core.game_cfg import turn_on_telemetry  # noqa: E402
from helpers.core.game_env import PROFILE  # noqa: E402
from helpers.core.telemetry_client import TelemetryClient  # noqa: E402
from helpers.services import telemetry_service  # noqa: E402
from sc.game.telemetry.v1 import api_pb2  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class Records(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, self.format(record)))


LOGGED = Records()
for module in (telemetry_service, telemetry_client):
    logging.getLogger(module.__name__).addHandler(LOGGED)
    logging.getLogger(module.__name__).setLevel(logging.DEBUG)
    logging.getLogger(module.__name__).propagate = False

ENV = "SCDASH_TEST_PASS"
SETTING = "telemetry.passphrase"
SECRETS = ("from-env", "from-file", "from-profile", "from-setting", "new-one", "newer-one", "ptu-file", "ptu-profile")


class FakeClient:
    """TelemetryClient as the service sees it; the checks say what the game answers."""

    def __init__(self, target, passphrase, on_frame, on_status):
        self.passphrase = passphrase
        self.on_status = on_status
        self.started = False

    def set_passphrase(self, passphrase):
        self.passphrase = passphrase

    def start(self):
        self.started = True

    def stop(self):
        self.on_status("stopped")

    def accepts(self):
        self.on_status("connected", target="here")

    def refuses(self):
        self.on_status("error", code="UNAUTHENTICATED", details="no", hint="")

    def closes(self):
        self.on_status("error", code="UNAVAILABLE", details="gone", hint="")

    def is_flooded(self):
        self.on_status("error", code="RESOURCE_EXHAUSTED", details="wait", hint="")


telemetry_service.TelemetryClient = FakeClient


class FakeBus:
    def __init__(self):
        self.states = []

    def publish(self, channel, content, **_metadata):
        assert channel == STATUS_CHANNEL, channel
        self.states.append(content["state"])


class FakeConfig:
    def __init__(self, values):
        self.values = values
        self.sets = []

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value
        self.sets.append(key)


class World:
    """An invented LIVE (and PTU), and the telemetry service over them."""

    def __init__(self, file=None, profile=None, setting="", env=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.live, self.ptu = Path(self._tmp.name) / "LIVE", Path(self._tmp.name) / "PTU"
        for folder in (self.live, self.ptu):
            (folder / PROFILE).parent.mkdir(parents=True)
        self.write(self.live, file, profile)
        self.config = FakeConfig({"telemetry.passphrase_env": ENV, SETTING: setting,
                                  "game.installs": {"LIVE": str(self.live), "PTU": str(self.ptu)}})
        self.playing(self.live)
        os.environ.pop(ENV, None)
        if env:
            os.environ[ENV] = env
        self.bus = FakeBus()
        self.service = telemetry_service.TelemetryService(self.bus, self.config)
        self.service.start()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        os.environ.pop(ENV, None)
        self._tmp.cleanup()

    def write(self, folder, file=None, profile=None):
        """What the install's USER.cfg and profile hold; None leaves each as it is."""
        if file:
            turn_on_telemetry(folder, file)
        if profile:
            (folder / PROFILE).write_text(
                f'<Attributes><Attr name="GameTelemetryPassphrase" value="{profile}"/></Attributes>', encoding="utf-8")

    def playing(self, folder):
        """`folder` is the install in use: its Game.log is the newest."""
        for other in (self.live, self.ptu):
            (other / "Game.log").write_text("log\n", encoding="utf-8")
            when = 2000 if other == folder else 1000
            os.utime(other / "Game.log", (when, when))

    @property
    def client(self):
        return self.service._client

    @property
    def tried(self):
        return self.client.passphrase

    def until(self, passphrase):
        """Refuse until the client tries this one; False when it never does."""
        for _ in range(10):
            if self.tried == passphrase:
                return True
            self.client.refuses()
        return False

    def refusals(self, count):
        """The passphrases of the calls that follow `count` refusals in a row."""
        out = []
        for _ in range(count):
            self.client.refuses()
            out.append(self.tried)
        return out


# 1. The first call -------------------------------------------------------------------------------

def first_call_checks():
    with World(file="from-file", profile="from-profile", setting="from-setting", env="from-env") as world:
        check("the environment variable goes first", world.tried == "from-env" and world.client.started)
    with World(file="from-file", profile="from-profile", setting="from-setting") as world:
        check("then the one in USER.cfg, which is the one the game reads", world.tried == "from-file")
    with World(profile="from-profile", setting="from-setting") as world:
        check("then the one in the game's profile", world.tried == "from-profile")
    with World() as world:
        check("none anywhere: the client starts all the same", world.tried is None and world.client.started)
        world.write(world.live, file="from-file")
        world.client.closes()
        check("... and takes the first that appears", world.tried == "from-file")


section("the first call", first_call_checks)


# 2. After a call that failed -----------------------------------------------------------------------

def next_call_checks():
    with World(file="from-file", profile="from-profile", env="from-env") as world:
        check("a refusal goes on to the next one known, and round again",
              world.refusals(4) == ["from-file", "from-profile", "from-env", "from-file"])
        world.client.is_flooded()
        check("a game that refuses everybody for a second says nothing about this one", world.tried == "from-file")
        world.client.refuses()
        world.client.closes()
        check("the game closed: the best one again, for its next start", world.tried == "from-env")
    with World(file="from-file", profile="from-file") as world:
        check("the same one in two places is one", world.refusals(2) == ["from-file", "from-file"])
        world.write(world.live, profile="new-one")
        check("the places are read again after every refusal", world.refusals(1) == ["new-one"])
    with World(file="from-file") as world:
        world.write(world.ptu, file="ptu-file", profile="ptu-profile")
        world.playing(world.ptu)
        check("... those of the install in use by then", world.refusals(2) == ["ptu-file", "ptu-profile"])


section("the next call", next_call_checks)


# 3. The one the game accepted last --------------------------------------------------------------------

def accepted_checks():
    with World(file="from-file", profile="from-profile") as world:
        world.client.accepts()
        world.write(world.live, file="new-one")  # changed in SETTINGS while the game runs
        world.client.closes()
        check("a passphrase changed with the game open: the new one is tried first", world.tried == "new-one")
        check("... and then the one that game still has", world.refusals(1) == ["from-file"])
        world.client.accepts()
        world.service.stop()
        world.service.start()
        check("... also when telemetry is switched off and on, or a capture was played",
              (world.tried, *world.refusals(1)) == ("new-one", "from-file"))
        check("none of that touches SETTINGS", world.config.sets == [], world.config.sets)


section("the one accepted last", accepted_checks)


def last_resort_checks():
    with World(file="from-file") as world:
        world.write(world.live, file="new-one")  # typed in SETTINGS with the game open, and then the app starts again
        world.service.stop()
        world.config.values[SETTING] = "new-one"
        service = telemetry_service.TelemetryService(world.bus, world.config)
        service.start()
        client = service._client
        client.refuses()
        check("the app started again in the same game: the one it replaced in USER.cfg is tried", client.passphrase == "from-file")
    with World(profile="from-profile", setting="from-setting") as world:  # the lines taken out, the game not restarted
        check("with the app's lines taken out, the one in SETTINGS is tried after the profile's",
              (world.tried, *world.refusals(2)) == ("from-profile", "from-setting", "from-profile"))


section("the last resorts", last_resort_checks)


def unsendable_checks():
    odd = "contrase\u00f1a"
    with World(file="from-file", profile=odd, setting=odd, env=odd) as world:
        check("one that no call could carry is never tried, wherever it is", (world.tried, *world.refusals(2)) == ("from-file",) * 3)
    with World(file="from-file", setting=5) as world:
        check("nor something in SETTINGS that is not a text", (world.tried, *world.refusals(1)) == ("from-file",) * 2)


section("what cannot be sent", unsendable_checks)


# 4. Regenerate in the game's Options --------------------------------------------------------------------

def regenerate_checks():
    with World(file="from-file", profile="from-profile", setting="from-file") as world:
        world.client.accepts()
        world.client.refuses()  # the game ends the running stream
        check("Regenerate: until the profile has the new one, the known ones are tried", world.tried == "from-profile")
        world.refusals(3)
        world.write(world.live, profile="new-one")
        check("... and then the new one", world.until("new-one"))
        check("SETTINGS waits for the game to accept it", world.config.sets == [], world.config.sets)
        world.client.accepts()
        check("... and takes it then", world.config.values[SETTING] == "new-one" and world.config.sets == [SETTING],
              world.config.sets)
        world.write(world.live, profile="newer-one")
        world.client.refuses()
        check("a second Regenerate is followed as well", world.until("newer-one"))
        world.client.accepts()
        check("... into SETTINGS", world.config.values[SETTING] == "newer-one")

    def not_taken(label, happens, **places):
        with World(**places) as world:
            happens(world)
            check(f"SETTINGS keeps its own: {label}", world.config.sets == [], world.config.sets)

    def first_refused(world):
        world.client.refuses()
        assert world.tried == "from-profile", "the profile's turn"
        world.client.accepts()

    not_taken("typed there with the game open, and the app started again", first_refused,
              file="from-setting", profile="from-profile", setting="from-setting")

    def restarted(world):
        world.client.accepts()
        world.client.closes()
        first_refused(world)

    not_taken("the game was closed and opened between", restarted, file="from-file", profile="from-profile",
              setting="from-file")

    def dropped_and_back(world):
        world.client.accepts()
        world.client.refuses()
        world.client.refuses()
        assert world.tried == "from-file", "round again"
        world.client.accepts()

    not_taken("the game takes the same one again", dropped_and_back, file="from-file", profile="from-profile",
              setting="from-file")

    def odd(world):
        world.client.accepts()
        world.write(world.live, profile="two words")
        world.client.refuses()
        assert world.tried == "two words", "the profile's turn"
        world.client.accepts()

    not_taken("the new one could not be written as a line of USER.cfg", odd, file="from-file", setting="from-file")

    with World(file="from-file") as world:
        client = world.client
        world.service.stop()
        client.refuses()
        client.accepts()
        check("a late word from a stopped client changes nothing", world.service._client is None and world.config.sets == [])
        check("every state still goes out on the bus", world.bus.states == ["stopped", "error", "connected"], world.bus.states)


section("Regenerate", regenerate_checks)


# 5. How soon the next call comes -------------------------------------------------------------------------

class Failure(grpc.RpcError):
    def __init__(self, code):
        self._code = code

    def code(self):
        return self._code

    def details(self):
        return "as told"


class FakeCall:
    """One call to the game: a frame when it is accepted, then the failure."""

    def __init__(self, outcome):
        self._frames, self._code = outcome

    def __iter__(self):
        for _ in range(self._frames):
            yield api_pb2.TelemetryStreamResponse()
        raise Failure(self._code) if self._code else RuntimeError("a bug")

    def cancel(self):
        pass


class Waits:
    """The client's stop event: writes the waits down instead of waiting."""

    def __init__(self, count):
        self.waits, self._count = [], count

    def is_set(self):
        return len(self.waits) >= self._count

    def wait(self, seconds):
        self.waits.append(seconds)


def play(outcomes):
    """Run the client over these calls. Returns the waits and what it logged."""
    script = list(outcomes)

    class Stub:
        def __init__(self, _channel):
            pass

        def TelemetryStream(self, _request, metadata=None):
            return FakeCall(script.pop(0))

    real = telemetry_client.api_pb2_grpc.GameTelemetryServiceStub
    telemetry_client.api_pb2_grpc.GameTelemetryServiceStub = Stub
    before = len(LOGGED.lines)
    try:
        client = TelemetryClient(target="127.0.0.1:1", passphrase="from-file")
        client._stop = Waits(len(outcomes))
        client._run()
    finally:
        telemetry_client.api_pb2_grpc.GameTelemetryServiceStub = real
    return client._stop.waits, LOGGED.lines[before:]


GONE, WRONG = grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.UNAUTHENTICATED


def retry_checks():
    waits, lines = play([(0, GONE)] * 12)
    check("the first try again comes after 1 s, and never more than 5 s apart",
          waits[0] == 1 and max(waits) == 5 and waits == sorted(waits), waits)
    check("the same failure is logged once", [level for level, _line in lines] == ["WARNING"], lines)
    waits, lines = play([(0, GONE)] * 3 + [(0, WRONG)] * 3 + [(0, GONE)] * 3 + [(1, GONE)] + [(0, GONE)] * 2)
    warned = [line for level, line in lines if level == "WARNING"]
    check("another failure is logged too, and the same one again after a connection",
          ["UNAVAILABLE" in line for line in warned] == [True, False, True, True], warned)
    check("... which is logged itself", [line for level, line in lines if level == "INFO"] == ["telemetry stream connected"],
          lines)
    check("a connection starts the waits again", waits[9:] == [1, 2, 4], waits)
    _waits, lines = play([(0, None)] * 4)
    check("an error of the app's own is logged once as well", [level for level, _line in lines] == ["ERROR"],
          [level for level, _line in lines])


section("the next try", retry_checks)


# 6. The recorder tool --------------------------------------------------------------------------------------

def recorder_checks():
    with World(file="from-file", profile="from-profile") as world:
        profile = world.live / PROFILE

        def resolve(cli=None, install=world.live):
            return record_telemetry.resolve_passphrase(cli, ENV, profile, install)

        check("the recorder takes the install's USER.cfg before its profile", resolve() == "from-file")
        check("... the profile alone when it is told which", resolve(install=None) == "from-profile")
        os.environ[ENV] = "from-env"
        check("... the environment variable before both", resolve() == "from-env")
        check("... and --passphrase before everything", resolve("new-one") == "new-one")
    with World(profile="from-profile") as world:
        check("... and the profile when USER.cfg has none",
              record_telemetry.resolve_passphrase(None, ENV, world.live / PROFILE, world.live) == "from-profile")


section("the recorder", recorder_checks)


# 7. The secret -----------------------------------------------------------------------------------------------

check("no log line carries a passphrase",
      len(LOGGED.lines) > 5 and not [1 for _level, line in LOGGED.lines for secret in SECRETS if secret in line],
      len(LOGGED.lines))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
sys.exit(0)
