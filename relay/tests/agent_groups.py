r"""Edge cases of the relay's groups that the arbiter (check_groups.py)
leaves out: the bounds at their very edge (a body of exactly 4,096 bytes, a
name of exactly 32 code points with combining marks, a member of exactly 8
or 64, a password of six emoji, a key of 43 characters and the sign), what
a null means in each field, the minute of the wrong passwords with joins
that bring no password, and the clock and the config at their shape.

    .venv\Scripts\python.exe relay\tests\agent_groups.py

It starts the relay on this PC (tests/local_server.py), with the silence
that puts one out and the minute of the wrong passwords cut short. No
account, no network, no window. Its last line is FAILURES: none.
"""

import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(Path(__file__).resolve().parent)]

from local_server import KEY, Server  # noqa: E402

from helpers.realtime.groups import GroupsApi, GroupsError  # noqa: E402

GUESS_S = 4  # the minute of the wrong passwords, cut short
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


def ask(server, path, body=None, method=None):
    """(status, what it answers) of a call that the app would not make like that."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(server.url + path, data=data, method=method or ("POST" if data is not None else "GET"),
                                     headers={"Content-Type": "application/json", "User-Agent": "scDashBoard-agent",
                                              "apikey": KEY})
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            status, text = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, text = exc.code, exc.read()
    try:
        return status, json.loads(text) if text.strip() else None
    except ValueError:
        return status, text[:200]


def rpc(server, name, body):
    return ask(server, f"/rest/v1/rpc/groups_{name}", body)


def named(api, name):
    return next((group for group in api.list() if group.name == name), None)


def body_of(extra, size):
    """A JSON body of exactly `size` bytes: `extra` padded through its text."""
    base = json.dumps({**extra, "p_handle": ""})
    room = size - len(base.encode("utf-8"))
    if room < 0:
        raise ValueError("the base body is over the size")
    return {**extra, "p_handle": "x" * room}


# -- the body's bound, at its very edge -----------------------------------------------------------

def body_bounds(server, api):
    ana = someone()
    base = {"p_name": "Pad", "p_private": False, "p_password": "", "p_member": ana}
    status, _ = rpc(server, "create", body_of(base, 4096))
    check("a body of exactly 4,096 bytes is read and answered", status == 200, status)
    status, _ = rpc(server, "create", body_of(base, 4097))
    check("one byte more is 413, not read", status == 413, status)
    row = named(api, "Pad")
    check("... and the group the first one made is there", row is not None, row)
    if row is not None:
        api.leave(row.id, ana)
    pad = {"pad": ""}
    room = 4096 - len(json.dumps(pad).encode("utf-8"))
    status, _ = rpc(server, "list", {"pad": "x" * room})
    check("groups_list with a body of exactly 4,096 bytes: 200", status == 200, status)
    status, _ = rpc(server, "list", {"pad": "x" * (room + 1)})
    check("groups_list one byte over: 413", status == 413, status)


# -- names, counted in code points ------------------------------------------------------------------

def names_at_the_edge(server, api):
    ana = someone()
    combining = "e\u0301" * 16  # 32 code points, 16 letters
    group, _channel, _token = api.create(combining, False, "", ana, "Ana")
    check("a name of 32 code points with combining marks is a name",
          any(one.id == group for one in api.list()), combining.encode("unicode_escape"))
    api.leave(group, ana)
    check("a tab before a name is not a name: btrim takes spaces only",
          refusal(api.create, "\tTabbed", False, "", ana, "Ana") == "bad_name")
    check("a control character over ASCII is not of a name either, as in the app",
          [refusal(api.create, f"Next{sign}line", False, "", ana, "Ana") for sign in "\x80\x85\x9f"] == ["bad_name"] * 3)
    group, _channel, _token = api.create(" Spaced", False, "", ana, "Ana")
    check("a space before a name goes", named(api, "Spaced") is not None)
    api.leave(group, ana)
    check("Everyone in small letters is taken", refusal(api.create, "everyone", False, "", ana, "Ana") == "name_taken")
    first = api.list()[0].id
    other = someone()
    group_o, _channel, _token = api.create("Others", False, "", other, "P")
    check("... and Everyone keeps its id whatever else happens", api.list()[0].id == first)
    api.leave(group_o, other)


# -- the member, at its edges ----------------------------------------------------------------------

def member_at_the_edge(server, api):
    for member in ("00000000", "a" * 64, "--------"):
        check(f"a member of {len(member)} characters ({member[:12]}) is a member",
              api.join(None, "", member, "M") is None)
        api.leave(None, member)
    check("one character less is not", refusal(api.join, None, "", "a" * 65, "M") == "bad_member")
    check("... and neither is a name of 33 code points",
          refusal(api.create, "n" * 33, False, "", someone(), "P") == "bad_name")


# -- the password, at its edge ----------------------------------------------------------------------

def password_at_the_edge(server, api):
    ana, bea = someone(), someone()
    emoji = "\U0001f680" * 6
    group, channel, _token = api.create("EmojiPass", True, emoji, ana, "Ana")
    check("a password of six code points (emoji) opens a group",
          api.join(group, emoji, bea, "Bea") == channel)
    dollars = "a:b$c$d$"  # what the kept digest has between its parts
    group2, channel2, _token = api.create("DollarPass", True, dollars, bea, "Bea")
    check("... and so does one with colons and dollars, as it is",
          api.join(group2, dollars, ana, "Ana") == channel2)
    api.leave(group2, ana)
    api.leave(group2, bea)


# -- the key for orders, at its edge ----------------------------------------------------------------

def orders_key_at_the_edge(server, api):
    ana = someone()
    good = "A" * 42 + "+="  # 43 characters from the set, and the sign
    group, _channel, token = api.create("KeyEdge", False, "", ana, "Ana", orders_key=good)
    check("a key of 43 characters and the sign is a key", api.orders_key(group) == good)
    for bad in ("A" * 43, "A" * 44 + "=", "A" * 42 + "!!"):
        check(f"no group with a key like {bad[:12]!r}",
              refusal(api.create, "KeyBad", False, "", someone(), "P", bad) == "bad_orders_key")
    api.delete(group, token)


# -- the minute of the wrong passwords, with joins that bring none ----------------------------------

def guessing_edges(server, api):
    ana, bea = someone(), someone()
    open_group, open_channel, _token = api.create("OpenDoor", False, "", ana, "Ana")
    said = [api.join(open_group, "wrong", bea, "Bea") for _ in range(10)]
    check("wrong passwords on a public group are no trouble, and do not count",
          set(said) == {open_channel}, said[-1])
    guarded, guarded_channel, _token = api.create("Guarded", True, "the password", ana, "Ana")
    wrongs = [refusal(api.join, guarded, f"guess {number}", bea, "Bea") for number in range(10)]
    check("ten wrong passwords on a private one", set(wrongs) == {"wrong_password"}, wrongs[-1])
    status, said = rpc(server, "join", {"p_group": guarded, "p_password": "guess 10",
                                        "p_member": bea, "p_handle": "Bea"})
    check("the next one waits, and its body has exactly the four",
          status == 429 and sorted(said) == ["code", "details", "hint", "message"]
          and said.get("message") == "slow_down", (status, said))
    status, said = rpc(server, "join", {"p_group": guarded, "p_member": bea, "p_handle": "Bea"})
    check("... a join that brings no password does not wait: it is a wrong one",
          status == 400 and said.get("message") == "wrong_password", (status, said))
    status, said = rpc(server, "join", {"p_group": guarded, "p_password": "",
                                        "p_member": bea, "p_handle": "Bea"})
    check("... nor one with an empty one", status == 400 and said.get("message") == "wrong_password", (status, said))
    check("... and nothing else waits", api.heartbeat(guarded, ana, "Ana") is True)
    until = time.monotonic() + GUESS_S + 1
    while time.monotonic() < until:
        api.heartbeat(guarded, ana, "Ana")
        time.sleep(0.5)
    check("after that time the right one opens", api.join(guarded, "the password", bea, "Bea") == guarded_channel)
    api.leave(guarded, ana)
    api.leave(guarded, bea)
    api.leave(open_group, bea)


# -- moving: one group at a time --------------------------------------------------------

def move_edges(server, api):
    ana, bea = someone(), someone()
    group, _channel, _token = api.create("MoveTest", False, "", ana, "Ana")
    api.join(group, "", bea, "Bea")
    check("two in it", named(api, "MoveTest").pilots == 2)
    api.join(None, "", bea, "Bea")
    rows = {one.name: one.pilots for one in api.list()}
    check("joining Everyone moves out of the last one",
          rows.get("MoveTest") == 1 and rows.get("Everyone") == 1, rows)
    api.leave(None, bea)
    rows = {one.name: one.pilots for one in api.list()}
    check("... and leaving Everyone leaves Everyone empty", rows.get("Everyone") == 0, rows)
    api.join(group, "", bea, "Bea")
    api.join(None, "", ana, "Ana")
    check("... and the last one out ends it", named(api, "MoveTest") is None or named(api, "MoveTest").pilots == 1)
    api.join(None, "", bea, "Bea")
    check("... the last one out really ends it", named(api, "MoveTest") is None)
    api.leave(None, ana)
    api.leave(None, bea)


# -- what a null means in each field ----------------------------------------------------------------

def null_edges(server, api):
    ana = someone()
    status, said = rpc(server, "create", {"p_name": "NullPriv", "p_private": None,
                                          "p_password": None, "p_member": ana, "p_handle": None})
    check("a private that says nothing is public", status == 200, (status, said))
    row = named(api, "NullPriv")
    check("... and it is so in the list", row is not None and not row.private, row)
    if row is not None:
        api.leave(row.id, ana)
    status, said = rpc(server, "create", {"p_name": "NoMember", "p_private": False,
                                          "p_password": "", "p_handle": "H"})
    check("a create with no member is refused", status == 400 and said.get("message") == "bad_member", (status, said))
    group, _channel, token = api.create("NoToken", False, "", ana, "Ana")
    status, said = rpc(server, "delete", {"p_group": group})
    check("a delete with no token is refused", status == 400 and said.get("message") == "not_owner", (status, said))
    api.delete(group, token)
    status, said = rpc(server, "orders_key", {})
    check("the orders key with no group answers nothing, not a refusal",
          status == 200 and said is None, (status, said))


# -- the beat, and the clock, and the config ----------------------------------------------------------

def beat_and_clock_edges(server, api):
    ana = someone()
    status, said = rpc(server, "heartbeat", {"p_member": ana, "p_handle": 5})
    check("a beat with a handle that is no text is refused", status == 400, (status, said))
    check("... and with no group it is Everyone's: not in it", api.heartbeat(None, someone(), "H") is None)
    api.join(None, "", ana, "Ana")
    check("... in it, it renews", api.heartbeat(None, ana, "Ana") is True)
    api.leave(None, ana)
    times = [(time.time() * 1000, api.clock()) for _ in range(20)]
    check("the clock is a number, not a bool",
          all(isinstance(now, (int, float)) and not isinstance(now, bool) for _, now in times))
    check("... it goes on and it is near this PC's time",
          all(abs(here - there) < 5000 for here, there in times)
          and [there for _, there in times] == sorted(there for _, there in times))


def config_edges(server, api):
    status, rows = ask(server, "/rest/v1/config")
    keys = ["realtime.broadcast_interval_s", "realtime.channel", "realtime.event",
            "realtime.heartbeat_interval_s", "realtime.stale_after_s"]
    check("the config with no query is the config", status == 200 and sorted(one["key"] for one in rows) == keys, (status, rows))
    check("... each row is a key and a value, and nothing more",
          all(sorted(one) == ["key", "value"] for one in rows))
    status, rows2 = ask(server, "/rest/v1/config?select=key,value&order=key")
    check("... whatever its query", status == 200 and rows2 == rows)
    status, _ = ask(server, "/rest/v1/config", body={"key": "a", "value": 1}, method="POST")
    check("the config is not written: no table is called so", status == 400 and ask(server, "/rest/v1/config") == (200, rows), status)
    status, _ = ask(server, "/rest/v1/rpc/groups_clock", body={}, method="GET")
    check("a function is called with POST only", status == 404, status)


def refusal_shape(server, api):
    status, said = rpc(server, "join", {"p_group": None, "p_member": "no", "p_handle": "H"})
    check("a refusal has exactly the four of them, details and hint null",
          status == 400 and isinstance(said, dict) and sorted(said) == ["code", "details", "hint", "message"]
          and said["code"] == "P0001" and said["details"] is None and said["hint"] is None
          and said["message"] == "bad_member", (status, said))


def main():
    server = Server(GROUPS_SILENT_MS=3000, GROUPS_GUESS_MS=GUESS_S * 1000)
    try:
        if not server.ready():
            check("the relay starts", False, server.said())
            return
        api = GroupsApi(server.url, KEY)
        section("the body's bound, at its very edge", body_bounds, server, api)
        section("names, counted in code points", names_at_the_edge, server, api)
        section("the member, at its edges", member_at_the_edge, server, api)
        section("the password, at its edge", password_at_the_edge, server, api)
        section("the key for orders, at its edge", orders_key_at_the_edge, server, api)
        section("the minute of the wrong passwords", guessing_edges, server, api)
        section("moving, one group at a time", move_edges, server, api)
        section("what a null means", null_edges, server, api)
        section("the beat, the clock and the config", beat_and_clock_edges, server, api)
        section("the config and the refusals' shape", config_edges, server, api)
        section("the refusal's shape", refusal_shape, server, api)
    finally:
        server.stop()
    print("\nFAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()