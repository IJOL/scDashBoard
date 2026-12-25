r"""Tests for what the group's bridge carries for the desk of the orders: the ones that come,
the ones that it gives, and what the others have to know of one.

Run from the project root:  .venv\Scripts\python.exe tests\test_orders_bridge.py

The desk is a made-up one: the real one has tests of its own (test_orders_desk.py).
"""

import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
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
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.core.channels import PARTICIPANTS_CHANNEL  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from realtime_fakes import Bus, Config, Pilot, Server, wait  # noqa: E402

if not hasattr(RealtimeBridge, "attach"):
    check("the bridge takes a desk", False, "no attach()")
    finish()

GROUP = {"id": "g", "name": "Parade", "private": False, "password": ""}


class Desk:
    def __init__(self, **says):
        self.calls, self.heard, self.says, self.send, self.breaks = [], [], says, None, False

    def entered(self, *what):
        self.calls.append(what)

    def hear(self, event_data):
        self.heard.append(event_data)
        if self.breaks:
            raise RuntimeError("a bug of ours")

    def told(self):
        return dict(self.says)


class Api:
    """The groups' server for one install: `key` checks the orders of its group."""

    def __init__(self, key="KEY", alive=True):
        self.key, self.alive = key, alive

    def join(self, group_id, _password, _member, _handle):
        return "grp-g" if group_id else None

    def heartbeat(self, *_who):
        return self.alive

    def leave(self, *_who):
        pass

    def orders_key(self, _group_id):
        return self.key


def carries():
    server = Server()
    ana, bea = Pilot(server, "Ana", interval=10), Pilot(server, "Bea", interval=10)
    try:
        desks = {}
        for pilot in (ana, bea):
            desks[pilot.handle] = desk = Desk()
            pilot.bridge.attach(desk)
        check("with no session it takes none", desks["Ana"].send({"type": "order", "body": "early"}) is False)
        ana.join()
        bea.join()
        time.sleep(0.4)  # the first state of each has gone, and the next is far
        order = {"type": "order", "body": "x", "sig": "y"}
        check("with one it does", desks["Ana"].send(order) is True)
        came = wait(lambda: desks["Bea"].heard and desks["Ana"].heard, 0.4)
        check("an order goes at once, whatever the pace of the states, as the desk made it", came and desks["Bea"].heard == [order], desks["Bea"].heard)
        check("... and it comes back to who gave it: the name does not decide, the signature does", desks["Ana"].heard == [order], desks["Ana"].heard)
        check("the one of before the session never goes", not [data for _name, _who, data in server.sent if data.get("body") == "early"])
        for number in range(3):
            desks["Ana"].send({**order, "body": str(number)})
        wait(lambda: len(desks["Bea"].heard) == 4, 1.0)
        check("several go in their order", [event["body"] for event in desks["Bea"].heard[1:]] == ["0", "1", "2"], desks["Bea"].heard)
        desks["Bea"].breaks = True
        desks["Ana"].send(order)
        wait(lambda: len(desks["Bea"].heard) == 5, 1.0)
        desks["Bea"].breaks = False
        desks["Ana"].send(order)
        check("a desk that breaks does not end the reception", wait(lambda: len(desks["Bea"].heard) == 6, 1.0), len(desks["Bea"].heard))
        server.broken = True  # the connection dies as it was going
        desks["Ana"].send({**order, "body": "late"})
        ana.thread.join(2)
        check("the session is over: it takes no more", desks["Ana"].send(order) is False)
        server.broken = False
        ana.bus.states.clear()
        ana.join()
        time.sleep(0.4)
        check("... and the ones that waited do not go in the next one", not [data for _name, _who, data in server.sent if data.get("body") == "late"])
    finally:
        ana.leave()
        bea.leave()
    check("a bridge that has stopped takes none", desks["Ana"].send(order) is False)


def tells():
    server = Server()
    desk = Desk(follow="0123abcd", did=[["0a0a0a0a", "OK"]])
    ana, bea = Pilot(server, "Ana"), Pilot(server, "Bea")
    ana.bridge.attach(desk)
    try:
        ana.join()
        bea.join()
        rows = lambda: [row for content in bea.bus.on(PARTICIPANTS_CHANNEL)[-1:] for row in content]  # noqa: E731
        check("one's own state says that one follows, and what one's game said", wait(lambda: any(row["follow"] == "0123abcd" and row["did"] == (("0a0a0a0a", "OK"),) for row in rows()), 4.0), rows())
        desk.says = {}
        check("... and no more when one stops", wait(lambda: any(row["follow"] == "" and row["did"] == () for row in rows()), 2.0), rows())
        states = [data for _name, _who, data in server.of_kind("player_state", "Bea")]
        check("who has no desk says nothing of it, as today", states and all("follow" not in state and "did" not in state for state in states))
    finally:
        ana.leave()
        bea.leave()


def row(**event_data):
    return participant_from_envelope("Peer", {"type": "player_state", **event_data})


def bounded():
    got = row(follow="0123abcd", did=[["0a0a0a0a", "OK"], ["0b0b0b0b", "MAP_INACTIVE"]])
    check("a peer that follows", (got["follow"], got["did"]) == ("0123abcd", (("0a0a0a0a", "OK"), ("0b0b0b0b", "MAP_INACTIVE"))), got)
    check("one that does not, or whose app knows nothing of it", (row()["follow"], row()["did"]) == ("", ()), row())
    odd = [5, None, ["x"], {"a": 1}, "not an id", "0123ABCD", "0123abcd5", True, [["a"]], [[1, 2]], [None], [["a", "b", "c"]], float("nan")]
    got = [(row(follow=value, did=value)["follow"], row(follow=value, did=value)["did"]) for value in odd]
    check("what is neither is nothing", got == [("", ())] * len(odd), got)
    got = row(did=[["i" * 5000, "A" * 5000]] * 1000)["did"]
    check("a thousand answers of a mile are four of a line", len(got) == 4 and all(len(text) <= 40 for one in got for text in one), (len(got), [len(text) for one in got for text in one]))
    check("... with nothing that breaks one", row(did=[["a\nb", "O\tK" + "\u0301" * 50]])["did"][0][0] == "a b" and row(did=[["a", "K" + "\u0301" * 50]])["did"][0][1].count("\u0301") <= 2)


def which_group():
    def bridge(stored, api, override=None):
        config = Config({"realtime.supabase_key": "x", "realtime.supabase_url": "https://abc.supabase.co", "realtime.member_id": "a" * 16, "realtime.group": stored})
        made, desk = RealtimeBridge(Bus(), config, channel_override=override, groups_api_factory=lambda _config: api), Desk()
        made.attach(desk)
        made._run = lambda: None  # no session: only who is in which group
        return made, desk

    made, desk = bridge(GROUP, Api())
    made.start()
    check("the desk is told of the group, and of the key that checks its orders", wait(lambda: desk.calls == [("g", "Parade", "KEY")], 2.0), desk.calls)
    late = made._membership._on_joined
    made.stop()
    check("... and that one is out when the group is switched off", desk.calls[-1] == ("", "", ""), desk.calls)
    count = len(desk.calls)
    late(made._membership.joined())
    check("... for good: what the last call to the server brings after that is not told", len(desk.calls) == count, desk.calls)
    made, desk = bridge(GROUP, Api(key=""))
    made.start()
    check("a group that takes none has no key", wait(lambda: desk.calls == [("g", "Parade", "")], 2.0), desk.calls)
    made.stop()
    made, desk = bridge(None, Api())
    made.start()
    check("Everyone is no group", wait(lambda: desk.calls == [("", "Everyone", "")], 2.0), desk.calls)
    made.stop()
    made, desk = bridge(GROUP, Api(), override="scdashboard-test")
    made.start()
    time.sleep(0.2)
    check("on a test channel there are no orders", all(call[0] == "" for call in desk.calls), desk.calls)
    made.stop()


def a_desk_that_waits():
    """The desk calls the bridge with a lock of its own, and the other way round: neither
    may wait for the other."""
    class Slow(Desk):
        def __init__(self):
            super().__init__()
            self.lock = threading.Lock()

        def entered(self, *what):
            with self.lock:
                super().entered(*what)

        def hear(self, event_data):
            with self.lock:
                super().hear(event_data)

        def told(self):
            with self.lock:
                return {}

    server, desk, going = Server(), Slow(), [True]
    ana = Pilot(server, "Ana", interval=0.05)
    ana.bridge.attach(desk)
    ana.join()

    def gives():
        while going[0]:
            with desk.lock:
                desk.send({"type": "order"})
            time.sleep(0.001)

    giver = threading.Thread(target=gives, daemon=True)
    giver.start()
    time.sleep(0.5)
    began = time.monotonic()
    ana.leave()
    took = time.monotonic() - began
    going[0] = False
    giver.join(2)
    check("giving orders while they come and the group is left, nobody waits for ever", not giver.is_alive() and not ana.thread.is_alive() and took < 2.0 and len(desk.heard) > 100, (took, len(desk.heard)))


section("what it carries", carries)
section("what it tells", tells)
section("what the others may say", bounded)
section("which group", which_group)
section("two locks", a_desk_that_waits)
finish()
