"""The checks of the groups (relay/tests/check_groups.py) against the relay on Cloudflare, with its real times.

usage: live_groups.py <tree> quick|silence|guessing
The connection is relay/connection.txt (ignored by git); the key is never printed. The groups it makes are named as in the checks and go
at the end: they are of nobody, for there are no users yet. `silence` and `guessing` last some minutes: real minutes.
"""
import sys
import tempfile
import time
import types
from pathlib import Path

HERE, TREE, WHAT = Path(__file__).resolve().parent, Path(sys.argv[1]), sys.argv[2]
url, key = (HERE.parent / "connection.txt").read_text(encoding="utf-8").split()
sys.path[:0] = [str(TREE / "relay" / "tests"), str(TREE / "src")]


class Clean:
    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        return self._stream.write(text.replace(key, "<key>"))

    def __getattr__(self, name):
        return getattr(self._stream, name)


sys.stdout, sys.stderr = Clean(sys.stdout), Clean(sys.stderr)
import check_groups as c  # noqa: E402

c.KEY = key
import inspect  # noqa: E402

given = [one for one in inspect.signature(c.ask).parameters.values() if one.default is not inspect.Parameter.empty]
c.ask.__defaults__ = tuple(key if one.name == "key" else one.default for one in given)
c.SILENT_S, c.GUESS_S = 60, 60
of_the_store = ("neither a password nor the token", "... but the password's digest")  # what only a server on this PC can show
whole_check = c.check


def check(name, cond, detail=""):
    if name.startswith(of_the_store):
        print(f"--   {name}: not looked at, its store is not here")
    else:
        whole_check(name, cond, detail)


c.check = check
store = Path(tempfile.mkdtemp(prefix="live-"))
(store / "none.sqlite").write_bytes(b"")  # its store is not here to be looked at
server = types.SimpleNamespace(url=url, store=store)
api = c.GroupsApi(url, key)
cases = {
    "quick": [("public groups", c.public_groups), ("Everyone", c.everyone_checks), ("names and members", c.names), ("orders", c.orders),
              ("the clock", c.the_clock), ("shared settings", c.shared_settings), ("private groups", c.private_groups), ("odd calls", c.odd_calls)],
    "silence": [("silence", c.silence)],
    "guessing": [("guessing", c.guessing)],
}[WHAT]
if WHAT == "quick":
    c.section("the door", c.the_door, server)
for title, body in cases:
    c.section(title, body, server, api)
if WHAT == "quick":
    took = []
    for _ in range(12):
        began = time.perf_counter()
        api.list()
        took.append((time.perf_counter() - began) * 1000)
    print(f"     a call to the groups: {sorted(took)[6]:.0f} ms, the slowest of twelve {max(took):.0f} ms")
print("\nFAILURES: " + (f"{len(c.failures)}: " + ", ".join(c.failures) if c.failures else "none"))
sys.exit(bool(c.failures))
