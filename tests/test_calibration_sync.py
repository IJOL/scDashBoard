r"""What one player measures of a planet, all know (helpers.services.calibration_sync). The server is a
made-up one; relay/tests/check_tables.py has it against the real one.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_calibration_sync.py
"""

import io
import json
import logging
import sys
import tempfile
import types
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.calibration import POOR, Calibration, Measure  # noqa: E402
from helpers.services.calibration_sync import CalibrationSync  # noqa: E402
from helpers.services.locations import Locations  # noqa: E402
from helpers.services.server_tables import ServerTables  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii")[:800])
    if not ok:
        failures.append(name)


NOW = 1798700000.0


def atlas(build="9"):
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": build, "language": "english"}, "places": [],
                  "bodies": [["Stanton2b", "Daymar", "stanton", 295.0, 2.48, None, "", [1.0e10, 2.0e10, 0.0]]]})


ATLAS = atlas()


class Table:
    def __init__(self):
        self.rows, self.calls, self.down, self.missing = {}, [], False, False

    def __call__(self, request, timeout=None):
        address = urllib.parse.urlsplit(request.full_url)
        table, body = address.path.rsplit("/", 1)[-1], json.loads(request.data) if request.data else None
        self.calls.append((request.get_method(), table, body))
        if self.down:
            raise urllib.error.URLError("no way there")
        if table != "calibration":
            return io.BytesIO(b"[]")
        if request.get_method() == "GET":
            return io.BytesIO(json.dumps([] if self.missing else list(self.rows.values())).encode())
        if self.missing:
            raise urllib.error.HTTPError(request.full_url, 400, "", {}, io.BytesIO(b'{"message": "no_table"}'))
        assert "on_conflict=key" in address.query
        for row in body:
            self.rows[row["key"]] = {**self.rows.get(row["key"], {}), **row, "id": 1, "updated_at": 5}
        return io.BytesIO(json.dumps(body).encode())

    def sent(self):
        return [call for call in self.calls if call[0] == "POST" and call[1] == "calibration"]


class Pc:
    def __init__(self, table, file=None, there=ATLAS, now=NOW):
        self.calibration = Calibration(file)
        if there is not None:
            self.calibration.atlas(there)
        self.now = now
        self.sync = CalibrationSync(self.calibration, ServerTables({"realtime.server_url": "http://127.0.0.1:1", "realtime.server_key": "the-key"}, table), clock=lambda: self.now)

    def measures(self, place, degrees=77.0, error=0.1, hand=False, build="9", **more):
        self.calibration.learn(Measure("Stanton2b", place, degrees, self.now, error, hand, build, True, **more))
        return self

    def knows(self):
        turn = self.calibration.of("Stanton2b")
        return None if turn is None else (round(turn.degrees, 1), turn.rough)


table = Table()
ana, bob = Pc(table), Pc(table)
bob.sync.step()
same("nobody has measured it", bob.knows(), None)
ana.measures("Stanton2b_Shubin").sync.step()
(_method, _table, (row,)), = table.sent()
same("one that is measured is sent, and nothing of who", (sorted(row), row["key"], row["build"]), (["at", "body", "build", "degrees", "error", "hand", "key", "place"], "Stanton2b:Stanton2b_Shubin", "9"))
bob.sync.step()
same("it is asked for every half hour", bob.knows(), None)
bob.now += 1801
bob.sync.step()
same("... and then the other knows it, with no reading", bob.knows(), (77.0, True))
bob.calibration.learn(Measure("Stanton2b", "Kudre", *ana.calibration.of("Stanton2b")[:2], 0.1, False, "9", True))
bob.sync.step()
same("one that is new here goes at once", len(table.sent()), 2)
ana.now += 1801
ana.sync.step()
same("two places that agree, one of each: exact for both", (ana.knows()[1], bob.knows()[1]), (False, False))
many = len(table.sent())
for _ in range(5):
    ana.now += 1801
    ana.sync.step()
same("nothing is sent twice", len(table.sent()), many)
table = Table()
quiet = Pc(table)
quiet.measures("a", error=POOR).measures("b", game=False).measures("c", build="8").measures("", hand=True).sync.step()
same("what is poor, not by the game's clock, of another version or of no place stays here", table.sent(), [])
early = Pc(table, there=None).measures("a")
early.sync.step()
early.calibration.atlas(atlas("9"))
early.now += 1801
early.sync.step()
same("before the atlas is there nothing goes, and then it does", len(table.sent()), 1)

with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "calibration.json"
    one = Pc(table, file)
    one.sync.step()
    table.down = True
    one.now += 1801
    one.sync.step()
    same("with no server what was brought stays", one.knows(), (77.0, True))
    table.down = False
    for name, empty in (("whose table is empty", {"rows": {}}), ("with no such table", {"missing": True})):
        for key, value in empty.items():
            setattr(table, key, value)
        one.now += 1801
        one.sync.step()
        same(f"nor does it go with a server {name}: the app has none of its own to go back to", (one.knows(), Pc(table, file).knows()), ((77.0, True), (77.0, True)))
    again = Pc(table, file)
    again.sync.step()
    same("... after starting again too", again.knows(), (77.0, True))
    table.down = False
    again.now += 1801
    again.sync.step()
table = Table()
table.missing = True
lone = Pc(table).measures("a")
lone.sync.step()
same("with no table one's own is used", lone.knows(), (77.0, True))
for answer in (b"", b"no json", b"{}", b"7", b'[7, null, {"key": 5}]'):
    odd = Pc(lambda request, timeout=None, answer=answer: io.BytesIO(answer)).measures("a")
    odd.sync.step()
    same(f"an answer of {answer!r} breaks nothing", odd.knows(), (77.0, True))

# in the thread of the locations
said = []


class Config(dict):
    def set(self, key, value):
        self[key] = value


class Broken:
    def step(self):
        said.append("broken")
        raise RuntimeError("a bug")


class Fine:
    def step(self):
        said.append("fine")


spots = types.SimpleNamespace(all=[], gone=set(), others=lambda rows: None, find=lambda ident: None)
logging.disable(logging.CRITICAL)
where = Locations(Config({"realtime.server_url": "http://127.0.0.1:1", "realtime.server_key": "the-key"}), spots, lambda: "Ana", opener=Table(), beside=(Broken(), Fine()))
where.step()
same("with no group part nothing is asked for", said, [])
where.entered("")
where.step()
logging.disable(logging.NOTSET)
same("one that fails does not stop the others", said, ["broken", "fine"])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
