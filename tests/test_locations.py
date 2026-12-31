r"""Sharing a saved spot, and hearing what others share (helpers.services.locations; the design is
docs/superpowers/specs/2026-12-31-locations-design.md). The server is a made-up one, that does what
relay/src/tables.js does with these calls; relay/tests/check_tables.py has them against the real one.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_locations.py
"""

import io
import json
import logging
import re
import sys
import threading
import time
import types
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.spots import Finder  # noqa: E402
from helpers.atlas.calibration import Calibration  # noqa: E402
from helpers.atlas.turn import Turn  # noqa: E402
from helpers.core.channels import POINT_CHANNEL  # noqa: E402
from helpers.services.saved_spots import SavedSpots  # noqa: E402
from helpers.services.locations import Locations  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not ok:
        failures.append(name)


ATLAS = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [],
               "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", [6469339219.762925, -3794425469.167467, 0.0]]]})
AT, POINT = 1798385313.959, (6469915591.204, -3794306578.906, 808551.425)
ALFA, BETA = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"


class Table:
    """The server: its rows, the groups that there are, and every call."""

    def __init__(self):
        self.rows, self.groups, self.calls, self.down, self.missing, self.no_list = [], [ALFA, BETA], [], False, False, False
        self.before = lambda method, address: None

    def __call__(self, request, timeout=None):
        address = urllib.parse.urlsplit(request.full_url)
        method, body = request.get_method(), json.loads(request.data) if request.data else None
        self.calls.append((method, urllib.parse.unquote(address.path + ("?" + address.query if address.query else "")), body))
        self.before(method, address)
        if self.down:
            raise urllib.error.URLError("no way there")
        assert request.get_header("Apikey") == "the-key"
        if address.path.endswith("/groups_list"):
            if self.no_list:
                raise urllib.error.URLError("no way there")
            return io.BytesIO(json.dumps([{"id": one, "name": one[:3], "private": False, "permanent": False, "pilots": 1, "orders": False} for one in self.groups]).encode())
        assert address.path == "/rest/v1/locations", address.path
        if self.missing:
            if method == "GET":
                return io.BytesIO(b"[]")
            raise urllib.error.HTTPError(request.full_url, 400, "", {}, io.BytesIO(b'{"message": "no_table"}'))
        asked = dict(urllib.parse.parse_qsl(address.query, keep_blank_values=True))
        found = [row for row in self.rows if all(self.fits(row.get(name), how) for name, how in asked.items() if name not in ("select", "order", "limit", "on_conflict"))]
        if method == "POST":
            assert asked == {"on_conflict": "key"}
            row = next((one for one in self.rows if one["key"] == body["key"]), None)
            if row is None:
                self.rows.append(dict(body))
            else:
                row.update(body)
            found = [body]
        elif method == "PATCH":
            for row in found:
                row.update(body)
        elif method == "DELETE":
            self.rows = [row for row in self.rows if row not in found]
        return io.BytesIO(json.dumps(found).encode())

    @staticmethod
    def fits(value, how):
        if how.startswith(("eq.", "neq.")):
            return (value == how.split(".", 1)[1]) == how.startswith("eq.")
        return value in [one.strip('"') for one in re.fullmatch(r"in\.\((.*)\)", how)[1].split(",")]

    def of(self, method):
        return [call for call in self.calls if call[0] == method and "locations" in call[1]]


class Pc:
    """One player's app."""

    def __init__(self, table, name, group=None, entered=True, game=True):
        self.config = {"realtime.server_url": "http://127.0.0.1:1", "realtime.server_key": "the-key", "realtime.member_id": f"{name}0123456789abcdef".lower().encode().hex()[:32]}
        self.config = Config(self.config)
        self.listeners = []
        bus = types.SimpleNamespace(subscribe=lambda channel, call: self.listeners.append((channel, call)) or call, unsubscribe=lambda _one: None)
        turns = Calibration()
        turns.of = lambda body: Turn(122.70731, 1798385313.959)
        self.spots = SavedSpots(bus, {}, lambda: Finder(ATLAS), turns, lambda **how: (self.reading(game), "")[1], clock=lambda: AT)
        self.spots.start()
        self.shared = Locations(self.config, self.spots, handle=lambda: name, opener=table)
        if group:
            self.config["realtime.group"] = {"id": group, "name": "Alfa", "private": False}
        if entered:
            self.enter(group or "")

    def reading(self, game):
        for channel, call in self.listeners:
            if channel == POINT_CHANNEL:
                call(types.SimpleNamespace(content={"at": AT, "point": POINT, "heard": AT, "game": game}))

    def enter(self, group):
        self.config["realtime.group"] = {"id": group, "name": "Alfa", "private": False} if group else None
        self.shared.entered(group)
        return self.work()

    def save(self, name="Water"):
        self.spots.save()
        end = time.monotonic() + 3
        while self.spots.busy and time.monotonic() < end:
            time.sleep(0.002)
        self.spots.rename(self.spots.all[0].ident, name)
        return self.spots.all[0].ident

    def work(self):
        """What its thread would do now."""
        self.shared.step()
        return self

    def share(self, name="Water"):
        ident = self.save(name)
        self.shared.toggle(ident)
        self.work()
        return ident

    def sees(self):
        return sorted((spot.name, spot.by) for spot in self.work().spots.all if spot.by)


class Config(dict):
    def set(self, key, value):
        self[key] = value


# 1. One shares and the others see it
table = Table()
ana, bob, eve = Pc(table, "Ana", ALFA), Pc(table, "Bob", ALFA), Pc(table, "Eve")
one = ana.share()
(_method, address, sent), = table.of("POST")
same("sharing sends one row", (address, sorted(sent)), ("/rest/v1/locations?on_conflict=key", ["at", "body", "group_id", "handle", "key", "name", "owner", "planet", "point"]))
same("... with what is of the spot", (sent["name"], sent["body"], sent["planet"], sent["at"], sent["point"], sent["group_id"], sent["handle"]), ("Water", "Nyx1", "Nyx I", AT, list(POINT), ALFA, "Ana"))
same("... and one's own spot knows it", (ana.spots.find(one).group, ana.spots.find(one).key, ana.shared.said), (ALFA, sent["key"], "Shared with your group"))
bob.shared.refresh(), eve.shared.refresh()
same("who is in the group sees it, and who is not does not", (bob.sees(), eve.sees()), ([("Water", "Ana")], []))
same("each asks for what it may see", (table.of("GET")[-2][1].split("&")[0], table.of("GET")[-1][1].split("&")[0]), (f'/rest/v1/locations?group_id=in.("",{ALFA})', "/rest/v1/locations?group_id=eq."))
ana.shared.refresh()
same("one's own is not another's", ana.sees(), [])
eve.share("Cave")
for pc in (ana, bob):
    pc.shared.refresh()
same("one shared in Everyone is for all", (eve.shared.said, ana.sees(), bob.sees()), ("Shared with everybody", [("Cave", "Eve")], [("Cave", "Eve"), ("Water", "Ana")]))
same("nobody's member id goes in a spot", [pc.config["realtime.member_id"] in json.dumps(table.calls) for pc in (ana, bob, eve)], [False] * 3)

# 2. Its name, and taking it away
ana.spots.rename(one, "Water 2")
ana.shared.renamed(one)
ana.work(), bob.shared.refresh()
same("a new name reaches the others", bob.sees(), [("Cave", "Eve"), ("Water 2", "Ana")])
ana.shared.toggle(one)
ana.work(), bob.shared.refresh()
same("once more, and it is shared no longer", (ana.spots.find(one).group, ana.shared.said, bob.sees()), (None, "No longer shared", [("Cave", "Eve")]))
key = ana.spots.find(one).key
ana.shared.toggle(one)
ana.work()
same("shared again it is the same one", (ana.spots.find(one).key, [row["key"] for row in table.rows].count(key)), (key, 1))
saved = ana.spots.find(one)
ana.spots.forget(one)
ana.shared.forgotten(saved)
ana.work(), bob.shared.refresh()
same("forgotten, it goes for all", bob.sees(), [("Cave", "Eve")])
calls = len(table.calls)
plain = ana.save("Mine")
ana.shared.renamed(plain), ana.shared.forgotten(ana.spots.find(plain)), ana.work()
same("of one that is not shared nothing is said", len(table.calls), calls)
bob.shared.toggle(bob.spots.all[-1].ident)
bob.work()
same("another's is not shared again, nor taken away", len(table.rows), 1)
table.rows.append({**sent, "key": "k9", "owner": "somebody else"})
ana.spots.shared(plain, "k9", ALFA)
ana.shared.toggle(plain), ana.work()
same("nor by one who has its key", [row["key"] for row in table.rows if row["key"] == "k9"], ["k9"])

# 3. What goes wrong
table = Table()
ana = Pc(table, "Ana")
ana.config["realtime.group"] = {"id": ALFA, "name": "Alfa", "private": True}
one = ana.share()
same("while one's group is not reached, nothing goes to everybody", (table.of("POST"), ana.shared.said, ana.spots.find(one).group), ([], "Not shared: your group is not reached yet", None))
never = Pc(table, "Eve", entered=False)
calls = len(table.calls)
one = never.share()
same("with no group part nothing is asked for", (len(table.calls), never.shared.said), (calls, "Not shared: GROUP (REALTIME) is off or not connected"))
old = Pc(table, "Old", game=False)
old.share()
same("a spot by this PC's own clock is not shared", (table.of("POST"), old.shared.said), ([], "Not shared: saved with no telemetry. Save it again"))
ana = Pc(table, "Ana")
table.down = True
one = ana.share()
same("with no way to the server it says so, and the spot is as it was", (ana.shared.said, ana.spots.find(one).group), ("Not shared: the server cannot be reached", None))
table.down, table.missing = False, True
ana.shared.toggle(one), ana.work()
same("with no table too", (ana.shared.said, ana.spots.find(one).group), ("Not shared: this server has no place for it", None))
table.missing = False
ana.shared.toggle(one), ana.work()
same("... and then it goes", ana.spots.find(one).group, "")
table.down = True
ana.shared.toggle(one), ana.work()
same("one that could not be taken away is still shared", (ana.shared.said, ana.spots.find(one).group), ("Still shared: the server cannot be reached", ""))
bob = Pc(table, "Bob")
table.down = False
bob.shared.refresh()
seen = bob.sees()
table.down = True
bob.shared.refresh()
same("the last ones stay when it cannot be asked", (seen, bob.sees()), ([("Water", "Ana")], [("Water", "Ana")]))
for answer in (b"", b"no json", b"{}", b"7", b"[7, null]"):
    odd = Pc(lambda request, timeout=None, answer=answer: io.BytesIO(answer), "Odd")
    odd.shared.refresh()
    same(f"an answer of {answer!r} breaks nothing", odd.sees(), [])

# 4. Changing group
table = Table()
ana, bob, eve = Pc(table, "Ana", ALFA), Pc(table, "Bob", ALFA), Pc(table, "Eve")
one = ana.share()
eve.share("Cave")
bob.shared.refresh()
same("in the group", bob.sees(), [("Cave", "Eve"), ("Water", "Ana")])
table.down = True
bob.enter(BETA)
same("in another one those of before are not seen, though the server does not answer", bob.sees(), [("Cave", "Eve")])
table.down = False
bob.enter(ALFA)
changed = []


def meanwhile(method, address):
    if method == "GET" and not changed:
        changed.append(True)
        bob.config["realtime.group"] = {"id": BETA, "name": "Beta", "private": False}
        bob.shared.entered(BETA)


table.before = meanwhile
bob.shared.refresh()
bob.shared.step()
table.before = lambda method, address: None
same("an answer for the group of before is thrown away", (bool(changed), bob.sees()), (True, [("Cave", "Eve")]))
ana.enter(BETA)
same("one's own that was shared in it is not shared in the new one", ana.spots.find(one).group, None)
ana.shared.toggle(one), ana.work(), bob.shared.refresh()
same("... and can be", (ana.spots.find(one).group, bob.sees(), len(table.rows)), (BETA, [("Cave", "Eve"), ("Water", "Ana")], 2))
ana.config["realtime.group"] = {"id": ALFA, "name": "Alfa", "private": False}
ana.shared.entered(""), ana.work()
same("in Everyone while the server is not reached, what is shared in the group is still so", ana.spots.find(one).group, BETA)

# 5. Those of groups that went
table.rows.append({**sent, "key": "dead", "group_id": "33333333-3333-3333-3333-333333333333"})
eve.shared.toggle(eve.save("Hill"))
table.no_list = True
eve.work()
same("with no list of the groups none is deleted", "dead" in [row["key"] for row in table.rows], True)
table.no_list = False
eve.shared.toggle(eve.save("Hill 2")), eve.work()
same("those of groups that went are deleted by the next that shares, and no other", sorted((row["name"], row["group_id"]) for row in table.rows), [("Cave", ""), ("Hill", ""), ("Hill 2", ""), ("Water", BETA)])
table.rows = [row for row in table.rows if row["name"] != "Hill"]
eve.shared.refresh(), eve.work()
same("one's own that somebody deleted is not shared any more", {spot.name: spot.group for spot in eve.spots.all}, {"Hill 2": "", "Hill": None, "Cave": "", })
other = Pc(table, "Eve")
other.shared.refresh()
same("one's own from another folder is seen, and nobody deletes it", (("Cave", "Eve") in other.sees(), len(table.rows)), (True, 3))

# 5b. What the review found (2026-12-31)
table = Table()
ana, bob, eve = Pc(table, "Ana", ALFA), Pc(table, "Bob", ALFA), Pc(table, "Eve")
one = ana.save()
ana.shared.toggle(one)
ana.config["realtime.group"] = None
ana.shared.entered("")
ana.work()
same("shared in a group and out of it before it went: nothing goes to everybody", (table.of("POST"), ana.shared.said, ana.spots.find(one).group), ([], "Not shared: you have changed group", None))


def leaves(method, address):
    if method == "POST" and "locations" in address.path:
        table.before = lambda method, address: None
        during()


ana.enter(ALFA)


def during():
    ana.config["realtime.group"] = None
    ana.shared.entered("")


table.before = leaves
ana.shared.toggle(one), ana.work()
same("... nor when one leaves while it goes", [row["group_id"] for row in table.rows], [ALFA])
ana.enter(ALFA), bob.shared.refresh()
same("(the others in the group have it)", bob.sees(), [("Water", "Ana")])
ana.enter("")
saved = ana.spots.find(one)
ana.spots.forget(one), ana.shared.forgotten(saved), ana.work()
same("forgotten from outside the group, it goes from there too", (saved.group, table.rows), (None, []))

ana.enter(ALFA)
two = ana.save("Cave")


def during():  # noqa: F811
    saved = ana.spots.find(two)
    ana.spots.forget(two), ana.shared.forgotten(saved)


table.before = leaves
ana.shared.toggle(two), ana.work()
same("forgotten while it is being shared, it is not left there", table.rows, [])
three = ana.save("Hill")


def during():  # noqa: F811
    ana.spots.rename(three, "Hill 2"), ana.shared.renamed(three)


table.before = leaves
ana.shared.toggle(three), ana.work()
same("renamed while it is being shared, the others have the new name", [row["name"] for row in table.rows], ["Hill 2"])
saved, table.down = ana.spots.find(three), True
ana.spots.forget(three), ana.shared.forgotten(saved), ana.work()
same("forgotten with no way to the server, it says so", ana.shared.said, "The others still see it: the server cannot be reached")
table.down = False
ana.shared.refresh(), ana.work()
same("... and it goes when there is one", (table.rows, ana.spots.gone, ana.sees()), ([], set(), []))


class Lost(Table):
    """It does what it is told, and its answer does not arrive."""

    def __call__(self, request, timeout=None):
        answer = super().__call__(request, timeout)
        if request.get_method() == "POST" and "locations" in request.full_url and not getattr(self, "lost", False):
            self.lost = True
            raise urllib.error.URLError("the answer did not arrive")
        return answer


table = Lost()
ana = Pc(table, "Ana")
one = ana.share()
same("one that arrived though its answer did not is known to be shared", (len(table.rows), ana.spots.find(one).group), (1, ""))
ana.shared.toggle(one), ana.work()
same("... and can be taken away", table.rows, [])

table = Table()
ana, bob = Pc(table, "Ana", ALFA), Pc(table, "Bob", ALFA)
ana.share()
real, turned = bob.spots.others, []


def others(rows):
    if not turned:
        turned.append(True)
        away = threading.Thread(target=lambda: (bob.config.set("realtime.group", None), bob.shared.entered("")))
        away.start()
        away.join(0.2)
        real(rows)
        turned.append(away)
    else:
        real(rows)


bob.spots.others = others
bob.shared.refresh()
turned[1].join(2)
table.down = True
same("changing group while an answer is being shown leaves none of the group of before", [spot.name for spot in bob.spots.all if spot.by], [])

# 6. Its thread, and the log
lines = []


class Heard(logging.Handler):
    def emit(self, record):
        lines.append(record.getMessage())


handler = Heard()
logging.getLogger().addHandler(handler)
logging.getLogger().setLevel(logging.DEBUG)
table = Table()
ana, bob = Pc(table, "Ana", ALFA), Pc(table, "Bob", ALFA)
for pc in (ana, bob):
    pc.shared.every_s = 0.05
    pc.shared.start(), pc.shared.start()
one = ana.save("Secret cave")
began = time.monotonic()
ana.shared.toggle(one)
same("nobody waits for the server", time.monotonic() - began < 0.05, True)
end = time.monotonic() + 5
while not any(spot.by for spot in bob.spots.all) and time.monotonic() < end:
    time.sleep(0.01)
same("its thread shares, and the other's hears", [spot.name for spot in bob.spots.all], ["Secret cave"])
table.down = True
time.sleep(0.2)
table.down = False
ana.shared.toggle(one)
while any(spot.by for spot in bob.spots.all) and time.monotonic() < end:
    time.sleep(0.01)
same("... and goes on after the server was away", bob.spots.all, [])
last = ana.save("Last")
ana.shared.toggle(last)
while ana.spots.find(last).group is None and time.monotonic() < end:
    time.sleep(0.01)
saved = ana.spots.find(last)
ana.spots.forget(last), ana.shared.forgotten(saved), ana.shared.stop()
same("what was forgotten just before closing goes too", (saved.group, table.rows), (ALFA, []))
for pc in (ana, bob):
    pc.shared.stop(), pc.shared.stop()
same("stopped, there is no thread", [thread.name for thread in threading.enumerate() if thread.name == "locations"], [])
logging.getLogger().removeHandler(handler)
said = " ".join(lines)
same("the log has no name, key, group nor point", [word for word in ("Secret", "the-key", ALFA, "6469915591", "Ana") if word in said], [])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
