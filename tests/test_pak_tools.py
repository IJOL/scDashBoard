r"""Tests for the tools that go through the whole of the game's Data.p4k (tools/pak).

Run from the project root:  .venv\Scripts\python.exe tests\test_pak_tools.py

The game here is the tiny one of tests/game_files.py. The player's game is never opened.
"""

import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tools" / "pak")]

import game_files as game  # noqa: E402
from datacore import DataCore, read_tables  # noqa: E402
from helpers.atlas.tables import star_map  # noqa: E402
from pak import Pak, kind_of  # noqa: E402

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def refuses(call, kind):
    try:
        call()
    except kind:
        return True
    return False


def run(tool, *arguments):
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "pak" / tool), *map(str, arguments)], capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout


def entry(name, extra):
    """One entry of an index, as the game writes them, whose sizes and place are in `extra`."""
    head = struct.pack("<4sHHHHHHIIIHHHHHII", b"PK\x01\x02", 45, 45, 0, 100, 0, 0, 0, 0xFFFFFFFF, 0xFFFFFFFF, len(name), len(extra), 0, 0xFFFF, 0, 0, 0xFFFFFFFF)
    return head + name + extra


with tempfile.TemporaryDirectory() as folder:
    install = Path(folder) / "LIVE"
    install.mkdir()
    files = game.game_files()
    (install / "Data.p4k").write_bytes(game.zipped(files, zip64=True))
    pak = Pak(install)
    check("every file of the archive is listed, in its order and with forward slashes", [one.name for one in pak.entries] == [name.replace("\\", "/") for name in files], [one.name for one in pak.entries][:3])
    check("... with its size, wherever it is written", [one.size for one in pak.entries] == [len(data) for data, _ in files.values()])
    check("... and reads whole", all(pak.bytes_of(one) == data for one, (data, _) in zip(pak.entries, files.values())))
    check("... none of them locked", not any(one.locked for one in pak.entries))
    check("a pattern finds them whatever the case", [one.name for one in pak.matching(r"^data/GAME2\.dcb$")] == ["Data/Game2.dcb"], [one.name for one in pak.matching("dcb")])

    # the game's own fields come after the ZIP64 one, and their length counts their four bytes of head
    sizes = struct.pack("<HHQQQI", 1, 28, 900, 300, 5 << 32, 0)
    own = struct.pack("<HH", 0x5000, 12) + bytes(8) + struct.pack("<HHH", 0x5002, 6, 1) + struct.pack("<HH", 0x5003, 8) + bytes(4)
    shut, clear = Pak._walk(entry(b"Data\\Scripts\\a.xml", sizes + own) + entry(b"Data\\b.dds", sizes + own.replace(struct.pack("<HHH", 0x5002, 6, 1), struct.pack("<HHH", 0x5002, 6, 0))))
    check("a file that its makers have locked says so, and the next one does not", (shut.locked, clear.locked) == (True, False), (shut.locked, clear.locked))
    check("... with its sizes and its place, further than 4 GB", (shut.name, shut.size, shut.packed, shut.offset) == ("Data/Scripts/a.xml", 900, 300, 5 << 32), shut.place)
    check("an index that is not one is refused", refuses(lambda: list(Pak._walk(b"nothing" * 20)), ValueError))
    check("the pieces of a picture count as the picture", [kind_of(name) for name in ("a/b.dds", "a/b.dds.7", "a/b.dds.7a", "a/README")] == [".dds", ".dds", ".dds", "(none)"])

    data = read_tables(install)
    core = DataCore(data)
    stars = core.of_kind("StarMapObject")
    check("the tables come out of the install folder by themselves", data == files["Data\\Game2.dcb" if "Data\\Game2.dcb" in files else "Data/Game2.dcb"][0])
    check("the same records as the app's own reader", {one.guid: one.name.split(".", 1)[1] for one in stars} == {guid: ident for guid, (ident, _, _) in star_map(data).items()}, [one.name for one in stars])
    whole = core.whole(stars[1])
    check("a record comes whole, its parent's fields first", (whole["weight"], whole["name"], whole["navIcon"], whole["hidden"]) == (1.5, "@Stanton2b", "Moon", True) and list(whole)[3] == "weight", whole)
    check("... with what is inside it, and an empty list as one", whole["inner"] == {"count": 3} and whole["tags"] == [], whole)
    check("... and it can be written as JSON", json.loads(json.dumps(whole)) == whole)
    check("tables of another version are refused", refuses(lambda: DataCore(game.tables(game.RECORDS, version=9)), ValueError))
    check("... and the ones that do not end where they say", refuses(lambda: DataCore(game.tables(game.RECORDS, spoil=b"more")), ValueError))

    code, said = run("datacore.py", install, "kinds")
    check("datacore.py counts the records of each kind", code == 0 and re.search(r"5\s+StarMapObject", said), said)
    code, said = run("datacore.py", install, "show", r"\.Nyx1$")
    check("... and shows one", code == 0 and json.loads(said)["name"] == "@Nyx1", said[:200])
    code, said = run("pak.py", install, "types")
    check("pak.py sums the archive by kind of file", code == 0 and ".dcb" in said and ".socpak" in said, said[:300])
    code, said = run("pak.py", install, "get", r"global\.ini$", Path(folder) / "out")
    check("... and takes files out", code == 0 and any((Path(folder) / "out").rglob("global.ini")), said[:200])
    check("without what to do, each says how it is used", run("pak.py")[0] == 1 and run("datacore.py")[0] == 1)
    pak.close()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
