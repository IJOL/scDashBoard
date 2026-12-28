r"""Who may come into the web panel (helpers.web.door).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_door.py

Plan 2026-12-28-web-panel-1, Task 2. The clock is moved by hand; no server, no config.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.web.door import here, Door, new_code, new_secret, own_host, own_origin  # noqa: E402

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


SECRET = "ab" * 32


def what_is_made():
    codes = {new_code() for _ in range(200)}
    check("a code is four digits", all(len(code) == 4 and code.isascii() and code.isdigit() for code in codes))
    check("codes are not all the same", len(codes) > 100, len(codes))
    secrets = {new_secret() for _ in range(20)}
    check("a secret is 32 bytes in hex, another each time", len(secrets) == 20 and all(len(bytes.fromhex(s)) == 32 for s in secrets))


def the_code():
    door = Door(SECRET, "4821", clock=Clock())
    cookie = door.enter("4821")
    check("the right code gives a cookie that is known", isinstance(cookie, str) and door.knows(cookie))
    check("... which holds neither the code nor the secret", "4821" not in cookie and SECRET not in cookie, cookie)
    for number, bad in enumerate(("4822", "", "48 21", None, "\u0664\u0668\u0662\u0661", 4821, "4821\n", "04821")):
        fresh = Door(SECRET, "4821", clock=Clock())
        check(f"not the code: {number}", fresh.enter(bad) is None, bad)
    for number, bad in enumerate((None, "", "x", cookie[:-1], cookie + "0", "\u00e9" * 64)):
        check(f"not the cookie: {number}", door.knows(bad) is False)
    for empty in ("", None):
        shut = Door(SECRET, empty, clock=Clock())
        check(f"a door with no code opens to nobody: {empty!r}", shut.enter("") is None and shut.enter(None) is None)


def the_cookie():
    cookie = Door(SECRET, "4821", clock=Clock()).enter("4821")
    check("the app started again knows it", Door(SECRET, "4821", clock=Clock()).knows(cookie))
    check("another code does not", not Door(SECRET, "4822", clock=Clock()).knows(cookie))
    check("another secret does not", not Door("cd" * 32, "4821", clock=Clock()).knows(cookie))


def five_wrong_ones():
    clock = Clock()
    door = Door(SECRET, "4821", clock=clock)
    inside = door.enter("4821")
    for _ in range(4):
        door.enter("0000")
    check("four wrong ones: no pause", door.waiting() == 0)
    check("four wrong ones: the right one enters, and the count begins again", door.enter("4821") is not None)
    for _ in range(4):
        door.enter("0000")
    check("... four more: still no pause", door.waiting() == 0)
    door.enter("0000")
    check("the fifth: a pause of 30 s", door.waiting() == 30, door.waiting())
    check("in it the right code does not enter", door.enter("4821") is None)
    check("in it who was in stays in", door.knows(inside))
    clock.now += 10.5
    check("it counts down in whole seconds, never to 0 before its end", door.waiting() == 20, door.waiting())
    door.enter("0000")
    check("a try in the pause does not make it longer", door.waiting() == 20, door.waiting())
    clock.now += 19.4
    check("just before its end", door.waiting() == 1, door.waiting())
    clock.now += 0.2
    check("after it", door.waiting() == 0 and door.enter("4821") is not None)


def hosts():
    names = ("NACHOPC",)
    for host in ("192.168.1.20:8765", "192.168.1.20", "127.0.0.1:8765", "localhost:8765", "LOCALHOST", "[::1]:8765", "[fe80::1]:8765",
                 "NACHOPC:8765", "nachopc:8765", "nachopc.local:8765"):
        check(f"own host: {host}", own_host(host, names) is True)
    for host in ("evil.example:8765", "192.168.1.20.evil.example", "nachopc.evil.example", "evil.local", "", None, ":8765", "[::1", "1.2.3", "192.168.1.20:x",
                 "192.168.1.20:8765:1", "a@192.168.1.20"):
        check(f"not our host: {host!r}", own_host(host, names) is False)


def from_here():
    for client, host, wanted in (("127.0.0.1", "localhost:8765", True), ("127.0.0.1", "LOCALHOST", True), ("127.0.0.1", "127.0.0.1:8765", True), ("192.168.1.30", "localhost:8765", False),
                                 ("127.0.0.1", "panel.trycloudflare.com", False), ("127.0.0.1", "192.168.1.20:8765", False), ("127.0.0.1", None, False), ("127.0.0.1", "", False)):
        check(f"here: {client} {host!r}", here(client, host) is wanted)


def origins():
    host = "192.168.1.20:8765"
    check("own origin", own_origin("http://192.168.1.20:8765", host) is True)
    check("own origin, whatever its case", own_origin("http://nachopc:8765", "NACHOPC:8765") is True)
    for origin in ("http://192.168.1.20:8766", "http://192.168.1.20", "https://192.168.1.20:8765", "null", "http://evil.example", "", None,
                   "http://192.168.1.20:8765/", "http://192.168.1.20:8765.evil.example"):
        check(f"not our origin: {origin!r}", own_origin(origin, host) is False)


for title, body in (("what is made", what_is_made), ("the code", the_code), ("the cookie", the_cookie), ("five wrong ones", five_wrong_ones),
                    ("hosts", hosts), ("from here", from_here), ("origins", origins)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures).encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
