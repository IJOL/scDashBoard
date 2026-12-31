r"""Checks for the groups and the shared settings on the relay: what Supabase's functions did
(design: docs/superpowers/specs/2026-12-26-own-server-design.md), asked for as the app asks,
with its own client.

    .venv\Scripts\python.exe relay\tests\check_groups.py

It starts the relay on this PC (tests/local_server.py), three times: with the silence that
puts one out and the minute of the wrong passwords cut short, with room for many groups, and
with its real times, for its sleep. No account, no network, no window. About a minute; its
last line is FAILURES: none.
"""

import concurrent.futures
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(Path(__file__).resolve().parent)]

from local_server import KEY, Server  # noqa: E402

from helpers.core.shared_config import SHARED_KEYS, fetch_shared, shared_defaults, validate_shared  # noqa: E402
from helpers.realtime.groups import HEARTBEAT_S, PRIVATE_CHANNEL, GroupsApi, GroupsError  # noqa: E402

ORDERS = "A" * 43 + "="
SILENT_S, GUESS_S = 3, 4
failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700], flush=True)
    if not cond:
        failures.append(name)


def section(name, body, *args):
    print(f"== {name}", flush=True)
    try:
        body(*args)
    except Exception as exc:  # reported, and the next one runs
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def someone():
    return str(uuid.uuid4())


def refusal(call, *args):
    """The code the server refuses that call with; "" when it does not."""
    try:
        call(*args)
    except GroupsError as exc:
        return exc.code
    return ""


def ask(server, path, body=None, key=KEY, method=None, raw=None, line=None):
    """(status, what it answers) of a call that the app would not make like that. `line`: the
    address it comes from, which on Cloudflare nobody but Cloudflare says."""
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
    request = urllib.request.Request(server.url + path, data=data, method=method or ("POST" if data is not None else "GET"),
                                     headers={"Content-Type": "application/json", "User-Agent": "scDashBoard-check",
                                              **({"apikey": key} if key else {}), **({"CF-Connecting-IP": line} if line else {})})
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            status, text = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, text = exc.code, exc.read()
    try:
        return status, json.loads(text) if text.strip() else None
    except ValueError:
        return status, text[:200]


def rpc(server, name, body, line=None):
    return ask(server, f"/rest/v1/rpc/groups_{name}", body, line=line)


def named(api, name):
    return next((group for group in api.list() if group.name == name), None)


class Noted(GroupsApi):
    """The app's client, that keeps what the server must never write down as it is: the owner
    tokens, and the password and the channel of each private group."""
    secrets = set()

    def create(self, name, private, password, *rest, **more):
        group, channel, token = super().create(name, private, password, *rest, **more)
        self.secrets.update({token, *((password, channel) if private else ())})
        return group, channel, token


def stored(server, where="*"):
    """{file: its bytes} of what the server keeps, but for the files it has open for itself."""
    kept = {}
    for file in server.store.rglob(where):
        try:
            kept[str(file.relative_to(server.store))] = file.read_bytes()
        except OSError:  # a folder, or one that it has open for itself
            continue
    return kept


def rows_of(server):
    """{table: its rows} of the object's own store. Cloudflare's simulator has a table there too."""
    with tempfile.TemporaryDirectory() as folder:
        for name, data in stored(server, "do/**/*").items():
            if "metadata" not in name and not name.endswith("-shm"):
                (Path(folder) / Path(name).name).write_bytes(data)
        store = sqlite3.connect(next(Path(folder).glob("*.sqlite")))
        try:
            tables = [name for (name,) in store.execute("select name from sqlite_master where type = 'table'") if not name.startswith("__miniflare")]
            return {table: list(store.execute(f'select * from "{table}"')) for table in tables}
        finally:
            store.close()


# -- the door ------------------------------------------------------------------------------------

def the_door(server):
    for path, body in (("/rest/v1/rpc/groups_list", {}), ("/rest/v1/config?select=key,value", None)):
        for key, wanted in ((None, "No API key found in request"), ("another", "Invalid API key")):
            status, said = ask(server, path, body, key=key)
            check(f"{path.split('?')[0]} with {'no' if key is None else 'another'} key: 401, and nothing else",
                  status == 401 and said.get("message") == wanted, (status, said))


# -- the groups ----------------------------------------------------------------------------------

def public_groups(server, api):
    ana, bea = someone(), someone()
    everyone = api.list()
    check("at the start there is Everyone, permanent, public and with nobody", [(g.name, g.permanent, g.private, g.pilots, g.orders) for g in everyone]
          == [("Everyone", True, False, 0, False)], everyone)
    check("... always the same one", api.list() == everyone)
    group, channel, token = api.create("Night Ops", False, "", ana, "Ana")
    check("CREATE: its id, its channel and the token of who made it", str(uuid.UUID(group)) == group and channel == f"grp-{group}" and len(token) >= 32, (group, channel, len(token)))
    row = named(api, "Night Ops")
    check("... it is in the list, with its creator in it", row is not None and (row.id, row.pilots, row.private, row.permanent, row.orders) == (group, 1, False, False, False), row)
    check("a name that is taken, whatever its case", refusal(api.create, "NIGHT ops", False, "", bea, "Bea") == "name_taken")
    check("... also with spaces around it", refusal(api.create, "  Night Ops ", False, "", bea, "Bea") == "name_taken")
    check("JOIN a public one gives its channel", api.join(group, "", bea, "Bea") == channel and named(api, "Night Ops").pilots == 2)
    check("... joining it again does not count twice", api.join(group, "", bea, "Bea") == channel and named(api, "Night Ops").pilots == 2)
    check("... a password it does not ask for is no trouble", api.join(group, "whatever", bea, "Bea") == channel)
    other, _channel, _token = api.create("Bravo", False, "", bea, "Bea")
    check("one is in one group at a time: making another leaves the first", (named(api, "Night Ops").pilots, named(api, "Bravo").pilots) == (1, 1))
    api.join(group, "", bea, "Bea")
    check("... and the last one out of a group ends it", named(api, "Bravo") is None and refusal(api.join, other, "", ana, "Ana") == "no_group")
    api.leave(group, bea)
    check("LEAVE with somebody still in it: it stays", named(api, "Night Ops").pilots == 1)
    api.leave(group, someone())
    check("... one who was not in it changes nothing", named(api, "Night Ops").pilots == 1)
    api.leave(group, ana)
    check("LEAVE the last one: it is gone", named(api, "Night Ops") is None)
    check("JOIN one that is gone", refusal(api.join, group, "", ana, "Ana") == "no_group")
    again, _channel, token = api.create("Night Ops", False, "", ana, "Ana")
    check("its name is free again", again != group)
    api.join(again, "", bea, "Bea")
    check("DELETE with a token that is not its own", refusal(api.delete, again, "x" * 36) == "not_owner" and refusal(api.delete, again, "") == "not_owner")
    api.delete(again, token)
    check("DELETE with its token: it goes with who is in it", named(api, "Night Ops") is None and api.heartbeat(again, bea, "Bea") is False)
    check("... once", refusal(api.delete, again, token) == "no_group")
    check("DELETE Everyone", refusal(api.delete, everyone[0].id, token) == "permanent")


def everyone_checks(server, api):
    ana = someone()
    everyone = api.list()[0]
    check("JOIN with no group is Everyone: no channel of its own", api.join(None, "", ana, "Ana") is None and api.list()[0].pilots == 1)
    check("... and by its id too", api.join(everyone.id, "", ana, "Ana") is None and api.list()[0].pilots == 1)
    check("the beat with no group is Everyone's", api.heartbeat(None, ana, "Ana") is True and api.heartbeat(None, someone(), "Bea") is None)
    api.leave(None, ana)
    check("LEAVE with no group is Everyone, which stays", [(g.name, g.pilots) for g in api.list()] == [("Everyone", 0)], api.list())


def private_groups(server, api):
    ana, bea = someone(), someone()
    password = "corr\u00e9cto cab\u00e1llo \u20ac"
    check("a password of five characters", refusal(api.create, "Short", True, "12345", ana, "Ana") == "short_password" and refusal(api.create, "Short", True, "", ana, "Ana") == "short_password")
    group, channel, token = api.create("Hidden", True, password, ana, "Ana")
    check("CREATE a private one: its channel looks like the ones that the app keeps out of its log", PRIVATE_CHANNEL.fullmatch(channel) is not None, channel)
    worked_out = ["grp-" + hashlib.sha256(text.encode("utf-8")).hexdigest() for text in (f"{group}:{password}", f"{group}{password}", password, group)]
    check("... and nobody works it out from its id and a guess at its password, to look on the channel whether it is right", channel not in worked_out)
    row = named(api, "Hidden")
    check("... everybody sees that it is there, and that it is private", row is not None and row.private and row.pilots == 1, row)
    status, rows = rpc(server, "list", {})
    check("... and the list says no more of it", status == 200 and all(sorted(one) == ["id", "name", "orders", "permanent", "pilots", "private"] for one in rows), rows)
    for what, wrong in (("a wrong password", "wrong-password"), ("none", ""), ("the right one with a space more", password + " "), ("one with another case", password.upper())):
        check(f"JOIN with {what}", refusal(api.join, group, wrong, bea, "Bea") == "wrong_password")
    status, said = rpc(server, "join", {"p_group": group, "p_member": bea, "p_handle": "Bea"})
    check("JOIN that says nothing of the password", status == 400 and said.get("message") == "wrong_password", (status, said))
    check("... none of them got in", named(api, "Hidden").pilots == 1)
    check("JOIN with it: the same channel as its creator", api.join(group, password, bea, "Bea") == channel and named(api, "Hidden").pilots == 2)
    twin, twins_channel, twins_token = api.create("Hidden too", True, password, bea, "Bea")
    check("another one with the same password has another channel", twins_channel != channel)
    kept = stored(server)
    said = [name for name, data in kept.items() if any(secret.encode("utf-8") in data for secret in (password, token, twins_token))]
    check("neither a password nor the token of who made a group is written as it is in what the server keeps", any("sqlite" in name for name in kept) and said == [], said)
    digests = {digest for data in kept.values() for digest in re.findall(rb"pbkdf2\$(\d+)\$([0-9a-f]{32})\$([0-9a-f]{64})", data)}
    check("... but the password's digest, of a hundred thousand rounds and with a salt for each group", len(digests) >= 2 and {rounds for rounds, _salt, _hash in digests} == {b"100000"}
          and len({salt for _rounds, salt, _hash in digests}) == len(digests), sorted(digests))
    api.leave(group, ana)
    api.leave(twin, bea)


def names(server, api):
    ana = someone()
    good = ["x", "n" * 32, "\U0001f680" * 32, "\u00d1o\u00f1o \u00c1guila", "__proto__", "constructor", "'; drop table groups; --", "a%_b"]
    for name in good:
        group, _channel, _token = api.create(name, False, "", ana, "Ana")
        row = next((one for one in api.list() if one.id == group), None)
        check(f"a name like {name[:26]!r}", row is not None and row.name == name, row)
    group, _channel, _token = api.create("   in the middle   ", False, "", ana, "Ana")
    check("the spaces around a name go", named(api, "in the middle") is not None)
    for name in ("", "     ", "n" * 33, "\U0001f680" * 33, "two\nlines", "tab\there", "nul\x00", "del\x7f"):
        check(f"no name like {name[:26]!r}", refusal(api.create, name, False, "", ana, "Ana") == "bad_name")
    for member in ("", "short", "UPPER-CASE-ID", "g" * 12, "a" * 65, "spaces in it", "aaaaaaaa\n"):
        check(f"no member like {member[:20]!r}", refusal(api.create, "Odd", False, "", member, "Ana") == refusal(api.join, None, "", member, "Ana")
              == refusal(api.heartbeat, None, member, "Ana") == refusal(api.leave, None, member) == "bad_member")
    api.leave(group, ana)
    made = [api.create(name, False, "", someone(), "P")[0::2] for name in ("delta", "Alfa", "charlie", "Bravo")]
    check("the list: Everyone, and the rest by name, whatever the case", [group.name for group in api.list()] == ["Everyone", "Alfa", "Bravo", "charlie", "delta"], [group.name for group in api.list()])
    for group, token in made:
        api.delete(group, token)


def orders(server, api):
    ana = someone()
    plain, _channel, plain_token = api.create("Plain", False, "", someone(), "P")
    group, channel, token = api.create("Parade", False, "", ana, "Ana", orders_key=ORDERS)
    check("a group for orders says so in the list, and the others that they are not", (named(api, "Parade").orders, named(api, "Plain").orders) == (True, False))
    check("its key is for whoever asks", api.orders_key(group) == ORDERS and api.orders_key(plain) == "" and api.orders_key(someone()) == "")
    status, said = rpc(server, "orders_key", {"p_group": plain})
    check("... and one with none answers nothing, not a refusal", status == 200 and said is None, (status, said))
    for bad in ("x", "A" * 44, ORDERS + "\n", "A" * 42 + "!="):
        check(f"no group with a key like {bad[:10]!r}", refusal(api.create, "Bad", False, "", someone(), "P", bad) == "bad_orders_key")
    api.delete(group, token)
    api.delete(plain, plain_token)
    check("the key goes with its group", api.orders_key(group) == "")


def the_clock(server, api):
    times = [(time.time() * 1000, api.clock()) for _ in range(5)]
    check("the clock is the time of 1970, in milliseconds, and it goes on", all(abs(there - here) < 3000 for here, there in times)
          and [there for _here, there in times] == sorted(there for _here, there in times), times)


def shared_settings(server, api):
    defaults = shared_defaults(json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8")))
    got = fetch_shared(server.url, KEY)
    check("the shared settings are the five that the app knows, and it takes them all", sorted(got) == sorted(SHARED_KEYS) and sorted(validate_shared(got, defaults)) == sorted(SHARED_KEYS), got)
    check("... with the values that the app has of its own", validate_shared(got, defaults) == defaults, (got, defaults))


# -- time ------------------------------------------------------------------------------------------

def silence(server, api):
    ana, bea, cleo = someone(), someone(), someone()
    group, _channel, _token = api.create("Quiet", False, "", ana, "Ana")
    api.join(group, "", bea, "Bea")
    lonely, _channel, _token = api.create("Lonely", False, "", cleo, "Cleo")
    until = time.monotonic() + SILENT_S + 1.5
    while time.monotonic() < until:  # Ana says that she is there; Bea and Cleo do not
        alive = api.heartbeat(group, ana, "Ana")
        time.sleep(0.5)
    check("who says that is there stays in, also longer than the silence allowed", alive is True)
    check("a beat puts nobody out by itself: who is silent is in till somebody looks", api.heartbeat(group, bea, "Bea") is True)
    time.sleep(SILENT_S + 0.5)
    api.heartbeat(group, ana, "Ana")  # late, and nobody has looked: still in
    rows = {row.name: row.pilots for row in api.list()}
    check("the list puts out who has been silent, and ends the groups with nobody", rows == {"Everyone": 0, "Quiet": 1}, rows)
    check("the beat of one that was put out: join again", api.heartbeat(group, bea, "Bea") is None and named(api, "Quiet").pilots == 1)
    check("... and of one whose group is gone: it is gone", api.heartbeat(lonely, cleo, "Cleo") is False)
    time.sleep(SILENT_S + 0.5)
    check("a JOIN looks first too: a group whose last one died does not come back", refusal(api.join, group, "", bea, "Bea") == "no_group")
    group, _channel, _token = api.create("Quiet", False, "", ana, "Ana")
    time.sleep(SILENT_S + 0.5)
    check("and so does a CREATE: the name of a dead group is free", api.create("Quiet", False, "", bea, "Bea")[0] != group)
    api.leave(named(api, "Quiet").id, bea)


def guessing(server, api):
    ana, bea = someone(), someone()
    group, channel, _token = api.create("Safe", True, "the right one", ana, "Ana")
    said = [rpc(server, "join", {"p_group": group, "p_password": f"guess {number}", "p_member": bea, "p_handle": "Bea"}) for number in range(10)]
    check("ten wrong passwords are answered as such", all(status == 400 and answer.get("message") == "wrong_password" for status, answer in said), said[-1])
    status, answer = rpc(server, "join", {"p_group": group, "p_password": "guess 11", "p_member": bea, "p_handle": "Bea"})
    check("the next one waits", status == 429 and answer.get("message") == "slow_down", (status, answer))
    status, answer = rpc(server, "join", {"p_group": group, "p_password": "the right one", "p_member": bea, "p_handle": "Bea"})
    check("... also with the right one, or it would tell them apart", status == 429 and answer.get("message") == "slow_down", (status, answer))
    check("... and nothing else waits: who is in goes on, and public groups open", api.heartbeat(group, ana, "Ana") is True and api.join(None, "", bea, "Bea") is None)
    until = time.monotonic() + GUESS_S + 1
    while time.monotonic() < until:
        api.heartbeat(group, ana, "Ana")
        time.sleep(0.5)
    check("after that time the right one opens", api.join(group, "the right one", bea, "Bea") == channel)
    api.leave(group, ana)
    api.leave(group, bea)


def lines(server, api):
    ana, bea = someone(), someone()
    group, channel, _token = api.create("Lines", True, "the right one", ana, "Ana")

    def join(password, line):
        return rpc(server, "join", {"p_group": group, "p_password": password, "p_member": bea, "p_handle": "Bea"}, line=line)[0]

    wrong = [join(f"guess {number}", "203.0.113.7") for number in range(10)]
    check("ten wrong passwords from one address: that one waits, and another does not", wrong == [400] * 10 and (join("the right one", "203.0.113.7"), join("the right one", "203.0.113.8")) == (429, 200), wrong)
    wrong = [join(f"guess {number}", f"2001:db8:1:2:{number + 1:x}::{number + 1:x}") for number in range(10)]
    check("... a home has more addresses than anybody can count: the first half of a long one is the line", wrong == [400] * 10
          and [join("the right one", line) for line in ("2001:db8:1:2::1", "2001:0db8:0001:0002:a:b:c:d", "2001:db8:1:3::1", "2001:db8::2")] == [429, 429, 200, 200], wrong)
    time.sleep(1.5)
    check("... and it is a whole minute, not a moment", join("the right one", "203.0.113.7") == 429)
    api.leave(group, ana)
    api.leave(group, bea)


def its_times(server, api):
    silent = int(re.search(r"^const SILENT_MS = (\d+);", (ROOT / "relay" / "src" / "groups.js").read_text(encoding="utf-8"), re.M).group(1))
    check("who is silent is out after a minute: three beats of the app", silent == 60_000 == 3 * HEARTBEAT_S * 1000, (silent, HEARTBEAT_S))


# -- what comes odd, and all at once -------------------------------------------------------------------

def odd_calls(server, api):
    ana = someone()
    status, said = rpc(server, "nothing_like_it", {})
    check("a function that there is not: 404, as the app expects it", status == 404 and said.get("code") == "PGRST202", (status, said))
    for path in ("/rest/v1/", "/rest/v1/rpc/", "/auth/v1/signup", "/"):
        status, said = ask(server, path)
        check(f"GET {path}: there is nothing there", status == 404, (status, said))
    for path, want in (("/rest/v1/groups", 400), ("/rest/v1/members?select=*", 400), ("/rest/v1/group_members?select=*", 200)):
        status, said = ask(server, path)
        check(f"GET {path}: the groups are not read as a table", status == want and (said == [] or said.get("message") == "bad_name"), (status, said))
    status, said = ask(server, "/rest/v1/rpc/groups_list", method="GET")
    check("a function is called with POST", status in (404, 405), (status, said))
    odd = [None, 0, True, [], {}, "x", 1e308, {"p_name": 5}]
    bodies = [json.dumps(value).encode("utf-8") for value in odd] + [b"", b"{", b"\xff\xfe", b"[" * 20000]
    for name in ("list", "create", "join", "heartbeat", "leave", "delete", "orders_key"):
        got = [ask(server, f"/rest/v1/rpc/groups_{name}", raw=body, method="POST")[0] for body in bodies]
        check(f"groups_{name} with bodies that are none: refused, never broken", max(got) < 500, got)
    for field, name in (("p_group", "join"), ("p_password", "join"), ("p_member", "join"), ("p_handle", "join"), ("p_name", "create"), ("p_private", "create"),
                        ("p_orders_key", "create"), ("p_owner_token", "delete"), ("p_group", "delete"), ("p_group", "heartbeat"), ("p_group", "orders_key")):
        good = {"p_group": someone(), "p_password": "", "p_member": ana, "p_handle": "Ana", "p_name": "Fine", "p_private": False, "p_owner_token": "x"}
        got = [rpc(server, name, {**good, field: value})[0] for value in (5, -1.5, True, [], ["a"], {"a": 1}, "\x00", "x" * 3000)]
        check(f"groups_{name} with a {field} that is none: refused, never broken", max(got) < 500, got)
    for group in api.list()[1:]:
        api.leave(group.id, ana)
    check("a group that is no id is one that there is not", refusal(api.join, "not-an-id", "", ana, "Ana") == "no_group" and api.heartbeat("not-an-id", ana, "Ana") is False)
    got = [ask(server, "/rest/v1/rpc/groups_list", raw=json.dumps({"x": "y" * size}).encode("utf-8"))[0] for size in (4000, 4200, 60_000)]
    check("a body over four thousand and some bytes is not even read", got == [200, 413, 413], got)
    check("... and all goes on as before", [group.name for group in api.list()] == ["Everyone"], api.list())


def at_once(server, api):
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        for private in (False, True):
            got = list(pool.map(lambda _n: refusal(api.create, "Race", private, "the password", someone(), "P"), range(12)))
            check(f"twelve make a {'private' if private else 'public'} group of the same name at once: one does", sorted(got) == [""] + ["name_taken"] * 11 and named(api, "Race").pilots == 1, got)
            group = named(api, "Race").id
            got = list(pool.map(lambda _n: refusal(api.join, group, "the password", someone(), "P"), range(12)))
            check("... twelve join it at once: they are all in", set(got) == {""} and named(api, "Race").pilots == 13, (got, named(api, "Race")))
            ghosts = time.monotonic() + SILENT_S + 1
            while time.monotonic() < ghosts:
                time.sleep(0.2)
            check("... and gone when they are silent", named(api, "Race") is None)


def many(server, api):
    codes = [refusal(api.create, f"Group {number:03d}", False, "", someone(), "P") for number in range(195)]
    check("a hundred and ninety-five groups, and Everyone", set(codes) == {""} and len(api.list()) == 196, (set(codes), len(api.list())))
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda number: refusal(api.create, f"Late {number}", True, "the password", someone(), "P"), range(12)))
    check("two hundred at most, also when twelve come at once for the last four places", sorted(codes) == [""] * 4 + ["too_many_groups"] * 8 and len(api.list()) == 200, (sorted(codes), len(api.list())))
    check("... and not one more", refusal(api.create, "One too many", False, "", someone(), "P") == "too_many_groups")


# -- its sleep -------------------------------------------------------------------------------------------

def sleep(server, api):
    ana, bea = someone(), someone()
    group, channel, token = api.create("Sleepers", True, "the password", ana, "Ana", orders_key=ORDERS)
    everyone = api.list()[0].id
    before, kept = ask(server, f"/status?apikey={KEY}")[1].get("life"), rows_of(server)
    time.sleep(15)
    woken, here, there = server.said(whole=True).count("relay awake"), time.time() * 1000, api.clock()
    time.sleep(0.5)  # what it says takes a moment to be written
    check("the time is told at the door, without waking it: on Cloudflare its own goes late, up to a second, while it looks at passwords",
          abs(there - here) < 3000 and woken > 0 and server.said(whole=True).count("relay awake") == woken, (there - here, woken, server.said(whole=True).count("relay awake")))
    after = ask(server, f"/status?apikey={KEY}")[1].get("life")
    check("fifteen seconds with nothing to do: it sleeps", None not in (before, after) and after != before, (before, after))
    said, now = api.list(), rows_of(server)
    check("... and writes nothing to wake up, nor to say the list: it goes on when the day's writes are spent", len(said) == 2 and len(now["groups"]) == 2 and now == kept, (kept, now))
    row = named(api, "Sleepers")
    check("... and wakes up with its groups, as they were", row is not None and (row.id, row.pilots, row.private, row.orders) == (group, 1, True, True) and api.list()[0].id == everyone, row)
    check("... the password still opens it", refusal(api.join, group, "another one", bea, "Bea") == "wrong_password" and api.join(group, "the password", bea, "Bea") == channel)
    check("... its creator still deletes it", refusal(api.delete, group, "x" * 36) == "not_owner" and refusal(api.delete, group, token) == "" and named(api, "Sleepers") is None)


def other_settings(server, api):
    got = fetch_shared(server.url, KEY)
    check("a shared setting that its owner changes is the one that all get, and the others stay", got.get("realtime.channel") == "elsewhere" and sorted(got) == sorted(SHARED_KEYS), got)


def run(name, cases, **worker_vars):
    server = Server(**worker_vars)
    try:
        if not server.ready():
            check(f"the relay starts ({name})", False, server.said())
            return
        api = Noted(server.url, KEY)
        section("the door", the_door, server)
        if refusal(api.list):
            check(f"the relay has the groups ({name})", False, refusal(api.list))
            return
        for title, body in cases:
            section(title, body, server, api)
        log = server.said(whole=True)
        check(f"its log says no password, token nor private channel ({name})", "relay awake" in log and not any(secret in log for secret in Noted.secrets), log[-600:])
    finally:
        server.stop()
        check(f"what it kept goes with it ({name})", not server.folder.exists())


def main():
    run("short times", [
        ("public groups", public_groups), ("Everyone", everyone_checks), ("names and members", names), ("orders", orders),
        ("the clock", the_clock), ("shared settings", shared_settings), ("odd calls", odd_calls), ("private groups", private_groups), ("silence", silence),
        ("guessing", guessing), ("all at once", at_once),
    ], GROUPS_SILENT_MS=SILENT_S * 1000, GROUPS_GUESS_MS=GUESS_S * 1000)
    run("as published", [("many", many)])
    run("its real times", [("each line", lines), ("its times", its_times), ("settings of its owner's", other_settings), ("its sleep", sleep)],
        SHARED=json.dumps({"realtime.channel": "elsewhere"}))
    print("\nFAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
