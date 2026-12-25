r"""Tests for the two action calls to the game: its list, and one press.

Run from the project root:  .venv\Scripts\python.exe tests\test_action_calls.py

The game here is made up: a real gRPC server on a free port of this PC that writes
down every request it gets, so the checks count what would have reached the game.
The rule under test is §4 of the SDK's terms: one call for one click, never one
more. Covers TelemetryClient, the way through TelemetryService and AppServices, and
the replay tool's made-up list.
"""

import json
import logging
import sys
import threading
import time
from concurrent import futures
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import grpc  # noqa: E402

import replay_server  # noqa: E402
from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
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


try:
    from helpers.core import telemetry_client
    from helpers.core.app_services import AppServices
    from helpers.core.telemetry_client import ActionCallError, TelemetryClient
    from helpers.services.telemetry_service import TelemetryService
except ImportError as exc:
    check("the action calls import", False, f"{type(exc).__name__}: {exc}")
    finish()

PASSPHRASE = "made-up-words"
Status = api_pb2.TriggerGameActionStatus
LIST = [("v_toggle_landing_system", "spaceship_movement", False), ("v_invoke_ping", "spaceship_scanning", True),
        ("pl_exit", "player", False)]


class LogText(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


LOGGED = LogText()
logging.getLogger("helpers").addHandler(LOGGED)
logging.getLogger("helpers").setLevel(logging.DEBUG)
logging.getLogger("helpers").propagate = False


class Game(api_pb2_grpc.GameTelemetryServiceServicer):
    """The made-up game. `calls`: (call, action, hold_ms or None, passphrase sent)."""

    def __init__(self):
        self.calls = []
        self.answer = (Status.TRIGGER_GAME_ACTION_STATUS_OK, "")
        self.refuses = None  # the gRPC status of every action call
        self.silent = False  # an action call gets no answer for a while
        self.closing = threading.Event()
        self.server = grpc.server(futures.ThreadPoolExecutor(max_workers=16))
        api_pb2_grpc.add_GameTelemetryServiceServicer_to_server(self, self.server)
        self.target = f"127.0.0.1:{self.server.add_insecure_port('127.0.0.1:0')}"
        self.server.start()

    def _got(self, context, call, action="", hold_ms=None):
        self.calls.append((call, action, hold_ms, dict(context.invocation_metadata()).get("authorization")))
        if self.silent:
            self.closing.wait(1.0)
        if self.refuses is not None:
            context.abort(self.refuses, "as told")

    def TelemetryStream(self, _request, _context):
        while not self.closing.is_set():
            yield api_pb2.TelemetryStreamResponse()
            time.sleep(0.01)

    def ListTriggerableActions(self, _request, context):
        self._got(context, "list")
        return api_pb2.ListTriggerableActionsResponse(actions=[
            api_pb2.TriggerableAction(action_name=name, category=category, holdable=holdable)
            for name, category, holdable in LIST])

    def TriggerGameAction(self, request, context):
        self._got(context, "trigger", request.action_name, request.hold_ms if request.HasField("hold_ms") else None)
        status, message = self.answer
        return api_pb2.TriggerGameActionResponse(status=status, message=message or request.action_name)

    def close(self):
        self.closing.set()
        self.server.stop(0).wait()

    @property
    def triggers(self):
        return [(action, hold_ms) for call, action, hold_ms, _sent in self.calls if call == "trigger"]


def wait_for(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False


class Connected:
    """A made-up game and a client streaming from it."""

    def __enter__(self):
        self.game = Game()
        self.states = []
        self.client = TelemetryClient(target=self.game.target, passphrase=PASSPHRASE, on_frame=lambda _frame: None,
                                      on_status=lambda state, **details: self.states.append((state, details.get("code"))))
        self.client.start()
        assert wait_for(lambda: ("connected", None) in self.states), self.states
        return self

    def __exit__(self, *_exc):
        self.game.closing.set()
        self.client.stop()
        self.game.close()


def refused(call, *args):
    """The code of the ActionCallError a call raises, or None when it raises none."""
    try:
        call(*args)
    except ActionCallError as exc:
        return exc.code
    return None


# 1. Without a game --------------------------------------------------------------------------------

def unconnected_checks():
    client = TelemetryClient(target="127.0.0.1:1", passphrase=PASSPHRASE)
    check("before the stream is up both calls say they are not connected",
          (refused(client.list_actions), refused(client.trigger_action, "v_a")) == ("NOT_CONNECTED", "NOT_CONNECTED"))
    with Connected() as world:
        world.client.stop()
        check("after stop() too, and the game gets nothing",
              refused(world.client.trigger_action, "v_a") == "NOT_CONNECTED" and world.game.calls == [], world.game.calls)
    with Connected() as world:
        world.game.close()
        check("after the game closes too", wait_for(lambda: world.states[-1][0] == "error" or world.states[-1][0] == "connecting")
              and refused(world.client.trigger_action, "v_a") == "NOT_CONNECTED", world.states[-2:])


section("without a game", unconnected_checks)


# 2. The calls ----------------------------------------------------------------------------------------

def call_checks():
    with Connected() as world:
        client, game = world.client, world.game
        got = client.list_actions()
        check("the list is the game's, in its order",
              got == [{"name": name, "category": category, "holdable": holdable} for name, category, holdable in LIST], got)
        check("one press arrives once, without a length", client.trigger_action("v_a") == ("OK", "v_a")
              and game.triggers == [("v_a", None)], game.triggers)
        for hold_ms, arrives in ((1500, 1500), (0, None), (-5, None), (20000, 10000), (None, None)):
            game.calls.clear()
            client.trigger_action("v_b", hold_ms)
            check(f"a hold of {hold_ms} ms arrives as {arrives}", game.triggers == [("v_b", arrives)], game.triggers)
        check("every call carries the passphrase of the stream",
              {sent for _call, _action, _hold, sent in game.calls} == {f"Bearer {PASSPHRASE}"})
        for number, name in ((number, name) for name, number in Status.items()):
            game.answer = (number, "why not")
            short = name.removeprefix("TRIGGER_GAME_ACTION_STATUS_")
            check(f"the answer {short} comes back with the game's message",
                  client.trigger_action("v_a") == (short, "why not"))
        game.answer = (99, "")
        check("an answer this version does not know is not an error of ours", client.trigger_action("v_a") == ("99", "v_a"),
              client.trigger_action("v_a"))


section("the calls", call_checks)


def failure_checks():
    with Connected() as world:
        client, game = world.client, world.game
        for code in (grpc.StatusCode.PERMISSION_DENIED, grpc.StatusCode.UNIMPLEMENTED, grpc.StatusCode.UNAUTHENTICATED):
            game.refuses = code
            game.calls.clear()
            check(f"a game that answers {code.name} is said, after one request for each call",
                  (refused(client.list_actions), refused(client.trigger_action, "v_a")) == (code.name, code.name)
                  and [call for call, *_rest in game.calls] == ["list", "trigger"], game.calls and len(game.calls))
        game.refuses = None
        game.silent = True
        game.calls.clear()
        real, telemetry_client.CALL_TIMEOUT_S = telemetry_client.CALL_TIMEOUT_S, 0.2
        try:
            started = time.monotonic()
            code = refused(client.trigger_action, "v_a")
            took = time.monotonic() - started
        finally:
            telemetry_client.CALL_TIMEOUT_S = real
        time.sleep(0.3)
        check("a game that does not answer is given up on, and not asked again",
              code == "DEADLINE_EXCEEDED" and took < 0.9 and len(game.triggers) == 1, (code, round(took, 2), game.triggers))
        check("the real wait is 3 s", real == 3.0, real)
        telemetry_client.CALL_TIMEOUT_S = 0.2
        try:
            started = time.monotonic()
            code = refused(client.trigger_action, "v_a", 10000)
            took = time.monotonic() - started
        finally:
            telemetry_client.CALL_TIMEOUT_S = real
        time.sleep(0.3)
        check("a hold waits no longer: an old click must not start one later", code == "DEADLINE_EXCEEDED" and took < 0.9,
              (code, round(took, 2)))

        codes = []
        game.silent = True
        waiting = threading.Thread(target=lambda: codes.append(refused(client.trigger_action, "v_late")))
        waiting.start()
        wait_for(lambda: ("v_late", None) in game.triggers)
        client.stop()
        waiting.join(3)
        check("a call under way when telemetry stops ends as not connected, sent once",
              codes == ["NOT_CONNECTED"] and game.triggers.count(("v_late", None)) == 1, (codes, game.triggers))
    options = []
    real_channel = telemetry_client.grpc.insecure_channel
    try:
        telemetry_client.grpc.insecure_channel = lambda target, options_=None, **kwargs: options.append(
            kwargs.get("options", options_)) or real_channel("127.0.0.1:1")
        client = TelemetryClient(target="127.0.0.1:1", passphrase=PASSPHRASE)
        client.start()
        wait_for(lambda: options)
        client.stop()
    finally:
        telemetry_client.grpc.insecure_channel = real_channel
    check("gRPC is told not to retry a call by itself", options and ("grpc.enable_retries", 0) in (options[0] or []), options)


section("failures", failure_checks)


def crowd_checks():
    with Connected() as world:
        answers = {}

        def many(who):
            for turn in range(20):
                name = f"v_{who}_{turn}"
                answers[name] = world.client.trigger_action(name)

        threads = [threading.Thread(target=many, args=(who,)) for who in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        check("calls from four threads while frames arrive each get their own answer, one request each",
              len(answers) == 80 and all(answer == ("OK", name) for name, answer in answers.items())
              and len(world.game.triggers) == 80 and world.states[-1][0] == "connected",
              (len(answers), len(world.game.triggers), world.states[-1]))


section("a crowd", crowd_checks)


# 3. The way through the app -----------------------------------------------------------------------------

def way_checks():
    class Config:
        def get(self, _key, default=None):
            return default

    service = TelemetryService(None, Config())
    services = AppServices(None, Config(), service, None)
    check("telemetry switched off: not connected, all the way up",
          {refused(call, *args) for owner in (service, services)
           for call, args in ((owner.list_actions, ()), (owner.trigger_action, ("v_a",)))} == {"NOT_CONNECTED"})
    with Connected() as world:
        service._client = world.client
        check("switched on, the list and the press go through",
              services.list_actions()[0]["name"] == LIST[0][0] and services.trigger_action("v_a", 700) == ("OK", "v_a")
              and world.game.triggers == [("v_a", 700)], world.game.triggers)
        service._client = None


section("the way through the app", way_checks)


# 4. The replay tool ----------------------------------------------------------------------------------------

def replay_checks():
    example = ROOT / "tools" / "actions-example.json"
    actions = replay_server.load_actions(example)
    check("the example file is the list that LIVE gave: 191 actions in 17 categories, five that can be held",
          (len({entry["action_name"] for entry in actions}), len({entry["category"] for entry in actions}),
           {entry["action_name"] for entry in actions if entry["holdable"]}) == (191, 17, {
               "v_invoke_ping", "v_scanning_trigger_scan", "v_ifcs_speed_limiter_up", "v_ifcs_speed_limiter_down", "foip_viewownplayer"}), len(actions))
    served = replay_server.ReplayServicer([], actions=actions).ListTriggerableActions(None, None).actions
    check("the replay tool serves it", [(a.action_name, a.category, a.holdable) for a in served]
          == [(e["action_name"], e["category"], e["holdable"]) for e in json.loads(example.read_text(encoding="utf-8"))])
    check("... and no actions unless it is told", len(replay_server.ReplayServicer([]).ListTriggerableActions(None, None).actions) == 0)


section("the replay tool", replay_checks)

check("no log line carries the passphrase", LOGGED.lines and not [line for line in LOGGED.lines if PASSPHRASE in line],
      len(LOGGED.lines))
finish()
