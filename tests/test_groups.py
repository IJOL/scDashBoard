r"""Tests for the groups client (helpers.realtime.groups): the six server
functions over PostgREST, their errors, and the group this PC is in, kept in
hidden config keys.

Run from the project root:  .venv\Scripts\python.exe tests\test_groups.py

No network: every request goes to a fake opener that records it and answers
with canned bodies or raises. The config is a fake over a nested dict.
"""

import copy
import io
import json
import re
import sys
import threading
import time
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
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
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


try:
    from helpers.realtime import groups  # noqa: E402
    from helpers.realtime.groups import (  # noqa: E402
        DEFAULT_GROUP_NAME, ERROR_TEXT, HEARTBEAT_S, NAME_MAX, PASSWORD_MIN, CurrentGroup, GroupInfo,
        GroupMembership, GroupsApi, GroupsError, PrivateChannelFilter, api_from_config, check_new_group,
        current_group, forget_owned, keep_orders, member_id, orders_kept, owned_token, remember_owned, set_current_group,
    )
except ImportError as exc:
    check("helpers.realtime.groups imports", False, f"{type(exc).__name__}: {exc}")
    finish()

from helpers.realtime.connection import WHO  # noqa: E402

URL = "https://server.example.dev"
KEY = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"
PASSWORD = "secret1"
TOKEN = "0c8a3f0e-6f4e-4b52-9a39-3c3a1e4c9b1f"


# -- fakes --------------------------------------------------------------------------

class Response:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Records every request; answers the next scripted item: bytes (200),
    (status, bytes) for an HTTP error, or an exception to raise."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def __call__(self, request, timeout=None):
        body = request.data
        self.requests.append({
            "url": request.full_url,
            "method": request.get_method(),
            "headers": {name.lower(): value for name, value in request.header_items()},
            "body": json.loads(body.decode("utf-8")) if body else None,
            "timeout": timeout,
        })
        answer = self.answers.pop(0) if self.answers else b""
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, tuple):
            status, data = answer
            raise urllib.error.HTTPError(request.full_url, status, "error", {}, io.BytesIO(data))
        return Response(answer)


class FakeConfig:
    def __init__(self, values=None):
        self.values = copy.deepcopy(values or {"realtime": {"server_url": URL, "server_key": KEY,
                                                            "group": None, "member_id": ""}})
        self.sets = []

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.sets.append((key, copy.deepcopy(value)))
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = copy.deepcopy(value)


def api(*answers):
    opener = FakeOpener(*answers)
    return GroupsApi(URL, KEY, opener=opener), opener


def error_of(call):
    try:
        call()
    except GroupsError as exc:
        return exc
    return None


# -- the calls ----------------------------------------------------------------------

def call_checks():
    client, opener = api(json.dumps([
        {"id": "a", "name": "Everyone", "private": False, "permanent": True, "pilots": 7},
        {"id": "b", "name": "Night Ops", "private": True, "permanent": False, "pilots": 5},
    ]).encode())
    rows = client.list()
    check("list reads the rows",
          rows == [GroupInfo("a", "Everyone", False, True, 7), GroupInfo("b", "Night Ops", True, False, 5)], rows)
    sent = opener.requests[0]
    check("list is one POST to rpc/groups_list with an empty body",
          sent["url"] == f"{URL}/rest/v1/rpc/groups_list" and sent["method"] == "POST" and sent["body"] == {},
          sent)
    check("the key goes in apikey only, never as a bearer",
          sent["headers"].get("apikey") == KEY and "authorization" not in sent["headers"]
          and sent["headers"].get("content-type") == "application/json", sent["headers"])
    check("... and it says who calls: Cloudflare turns away Python's own name", sent["headers"].get("user-agent") == WHO, sent["headers"])

    client, opener = api(json.dumps([{"id": "g", "channel": "grp-x", "owner_token": TOKEN}]).encode())
    made = client.create("Bounty", True, PASSWORD, "m1m1m1m1", "Vexa")
    check("create sends its arguments", opener.requests[0]["url"].endswith("/rpc/groups_create")
          and opener.requests[0]["body"] == {"p_name": "Bounty", "p_private": True, "p_password": PASSWORD,
                                             "p_member": "m1m1m1m1", "p_handle": "Vexa"}, opener.requests[0])
    check("create returns id, channel and token", made == ("g", "grp-x", TOKEN), made)
    client, opener = api(json.dumps([{"id": "g", "channel": "grp-x", "owner_token": TOKEN}]).encode())
    client.create("Parade", False, "", "m1m1m1m1", "Vexa", orders_key="k" * 43 + "=")
    check("... and one for orders sends its key too", opener.requests[0]["body"].get("p_orders_key") == "k" * 43 + "=", opener.requests[0]["body"])

    client, opener = api(json.dumps([{"id": "a", "name": "Everyone", "private": False, "permanent": True, "pilots": 7, "orders": False},
                                     {"id": "b", "name": "Parade", "private": False, "permanent": False, "pilots": 5, "orders": True},
                                     {"id": "c", "name": "Odd", "private": False, "permanent": False, "pilots": 5, "orders": None}]).encode())
    check("the list says which ones take orders", [row.orders for row in client.list()] == [False, True, False])
    check("... and None is that the server knows nothing of it", GroupInfo("a", "Everyone", False, True, 7).orders is None)

    key = "A" * 43 + "="
    client, opener = api(json.dumps(key).encode(), b"null", (404, json.dumps({"code": "PGRST202"}).encode()), b'"no key"', b"7")
    got = [client.orders_key("g") for _ in range(5)]
    check("the key of a group: none for a plain one, with an older server, nor for what is no key", got == [key, "", "", "", ""]
          and opener.requests[0]["url"].endswith("/rpc/groups_orders_key") and opener.requests[0]["body"] == {"p_group": "g"}, got)
    client, _opener = api(urllib.error.URLError("down"))
    exc = error_of(lambda: client.orders_key("g"))
    check("... and with no network it is not that there is none", exc is not None and exc.code == "network", exc)

    client, opener = api(b"null", b'"grp-g"')
    default = client.join(None, "", "m1m1m1m1", "Vexa")
    named = client.join("g", PASSWORD, "m1m1m1m1", "Vexa")
    check("join sends its arguments, null for the default group",
          opener.requests[0]["body"] == {"p_group": None, "p_password": "", "p_member": "m1m1m1m1",
                                         "p_handle": "Vexa"}, opener.requests[0]["body"])
    check("join returns the channel, None for the default", (default, named) == (None, "grp-g"), (default, named))

    client, opener = api(b"true", b"false")
    beats = (client.heartbeat("g", "m1m1m1m1", "Vexa"), client.heartbeat(None, "m1m1m1m1", "Vexa"))
    check("heartbeat answers true or false", beats == (True, False), beats)
    check("heartbeat sends its arguments", opener.requests[0]["url"].endswith("/rpc/groups_heartbeat")
          and opener.requests[1]["body"] == {"p_group": None, "p_member": "m1m1m1m1", "p_handle": "Vexa"})

    client, opener = api(b"", b"")
    client.leave("g", "m1m1m1m1")
    client.delete("g", TOKEN)
    check("leave and delete send their bodies and accept an empty answer",
          opener.requests[0]["url"].endswith("/rpc/groups_leave")
          and opener.requests[0]["body"] == {"p_group": "g", "p_member": "m1m1m1m1"}
          and opener.requests[1]["url"].endswith("/rpc/groups_delete")
          and opener.requests[1]["body"] == {"p_group": "g", "p_owner_token": TOKEN}, opener.requests)


def clock_checks():
    """The clock is asked for eight times in a row: over one connection, or most of what is
    measured would be its greeting."""
    import http.server

    seen, answers = [], []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # it keeps the connection

        def do_POST(self):  # noqa: N802
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append((self.client_address[1], self.path, self.headers.get("apikey"), body, self.headers.get("User-Agent")))
            status, answer = answers.pop(0) if answers else (200, b"1798000000000.25")
            self.send_response(status)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = GroupsApi(f"http://127.0.0.1:{server.server_address[1]}", KEY)
    try:
        got = [client.clock() for _ in range(4)]
        check("the server's clock, in milliseconds", got == [1798000000000.25] * 4, got)
        check("... asked for as the rest is", {(path, key, body, who) for _port, path, key, body, who in seen} == {("/rest/v1/rpc/groups_clock", KEY, b"{}", WHO)}, seen[:1])
        check("... all of them over one connection", len({port for port, *_ in seen}) == 1, [port for port, *_ in seen])
        answers.extend([(404, b'{"code": "PGRST202"}'), (200, b"null"), (200, b'"x"'), (500, b"")])
        codes = [getattr(error_of(client.clock), "code", None) for _ in range(4)]
        check("an older server has none, and what is no time is an error", codes == ["missing", "server", "server", "server"], codes)
        check("... and the next one is asked for all the same", client.clock() == 1798000000000.25)
    finally:
        server.shutdown()
        server.server_close()
    exc = error_of(GroupsApi(f"http://127.0.0.1:{server.server_address[1]}", KEY, timeout=3).clock)
    check("a server that is gone is no network", exc is not None and exc.code == "network", exc)
    exc = error_of(GroupsApi("nonsense", KEY).clock)
    check("... and so is a URL that is none", exc is not None and exc.code == "network", exc)


# -- the errors ---------------------------------------------------------------------

def error_checks():
    texts = []
    client, _ = api((400, json.dumps({"code": "P0001", "message": "wrong_password"}).encode()))
    exc = error_of(lambda: client.join("g", PASSWORD, "m1m1m1m1", "Vexa"))
    check("a raised server error becomes its code",
          exc is not None and exc.code == "wrong_password" and str(exc) == ERROR_TEXT["wrong_password"], exc)
    texts.append(str(exc))
    client, _ = api((400, json.dumps({"code": "P0001", "message": "something new"}).encode()))
    exc = error_of(client.list)
    check("an unknown server message is server", exc is not None and exc.code == "server", exc)
    texts.append(str(exc))
    client, _ = api((429, json.dumps({"code": "P0001", "message": "slow_down"}).encode()))
    exc = error_of(lambda: client.join("g", PASSWORD, "m1m1m1m1", "Vexa"))
    check("too many wrong passwords: it says to wait", exc is not None and exc.code == "slow_down"
          and str(exc) == "too many wrong passwords: wait a minute", exc)
    texts.append(str(exc))
    client, _ = api((404, json.dumps({"code": "PGRST202", "message": "Could not find the function"}).encode()))
    exc = error_of(client.list)
    check("missing functions", exc is not None and exc.code == "missing", exc)
    texts.append(str(exc))
    client, _ = api(urllib.error.URLError(OSError("refused")))
    exc = error_of(lambda: client.create("Bounty", True, PASSWORD, "m1m1m1m1", "Vexa"))
    check("network failure", exc is not None and exc.code == "network", exc)
    texts.append(str(exc))
    client, _ = api(b"<html>")
    exc = error_of(client.list)
    check("garbage answer", exc is not None and exc.code == "server", exc)
    texts.append(str(exc))
    client, _ = api((403, b"<html>oops</html>"))
    exc = error_of(lambda: client.delete("g", TOKEN))
    check("an unreadable error body is server", exc is not None and exc.code == "server", exc)
    texts.append(str(exc))
    client, _ = api((401, json.dumps({"message": "Invalid API key"}).encode()))
    exc = error_of(client.list)
    check("the key is not the server's: it says so, and what to do", exc is not None and exc.code == "wrong_key" and str(exc)
          == "the server does not take this key: copy the new connection and use PASTE CONNECTION in SETTINGS", exc)
    texts.append(str(exc))
    midnight = time.strftime("%H:%M", time.localtime((int(time.time()) // 86400 + 1) * 86400))  # of UTC, by the clock here
    for status, body in ((429, b"error code: 1027"), (500, b"error code: 1101"), (503, b""),
                         (500, json.dumps({"code": "P0001", "message": "broken"}).encode())):
        client, _ = api((status, body))
        exc = error_of(client.list)
        check(f"the server is in trouble ({status}, {body[:20]!r}): it may be its day's limit, and when that ends", exc is not None and exc.code == "later"
              and str(exc) == f"the server cannot answer now; if its day is spent, it comes back at {midnight}", exc)
        texts.append(str(exc))
    check("no secret in any error text",
          not any(secret in text for text in texts for secret in (KEY, PASSWORD, TOKEN, URL)), texts)
    check("every code has its text", all(code in ERROR_TEXT for code in (
        "bad_name", "name_taken", "short_password", "bad_member", "too_many_groups", "no_group",
        "wrong_password", "not_owner", "permanent", "network", "server", "missing", "no_connection")))
    check("the texts are the plan's copy",
          ERROR_TEXT["wrong_password"] == "wrong password"
          and ERROR_TEXT["no_connection"] == "no connection yet: use PASTE CONNECTION in SETTINGS > GROUP (REALTIME)"
          and ERROR_TEXT["permanent"] == "Everyone cannot be deleted")


# -- the local group ----------------------------------------------------------------

def local_checks():
    check("api_from_config: None without a key",
          api_from_config(FakeConfig({"realtime": {"server_url": URL, "server_key": ""}})) is None)
    check("api_from_config: None without an address",
          api_from_config(FakeConfig({"realtime": {"server_url": "", "server_key": KEY}})) is None)
    check("api_from_config: None with an address that is not https://",
          api_from_config(FakeConfig({"realtime": {"server_url": "http://server.example.dev", "server_key": KEY}})) is None)
    made = api_from_config(FakeConfig(), opener=FakeOpener())
    check("api_from_config: a client otherwise", isinstance(made, GroupsApi))

    config = FakeConfig()
    first = member_id(config)
    second = member_id(config)
    slow, made = FakeConfig(), []
    real_get = slow.get

    def slow_get(key, default=None):
        value = real_get(key, default)
        time.sleep(0.05)  # both threads read it empty, unless one waits for the other
        return value

    slow.get = slow_get
    threads = [threading.Thread(target=lambda: made.append(member_id(slow))) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    check("asked for by the GROUPS tab and the heartbeat at once, it is still one id", len(set(made)) == 1 and len(made) == 2, made)
    check("member_id is made once and kept",
          re.fullmatch(r"[0-9a-f]{32}", first or "") is not None and first == second
          and config.sets == [("realtime.member_id", first)], (first, config.sets))

    config = FakeConfig()
    mine = CurrentGroup("g", "Bounty", True, PASSWORD)
    set_current_group(config, mine)
    check("current group round trip", current_group(config) == mine and len(config.sets) == 1,
          (current_group(config), config.sets))
    set_current_group(config, None)
    check("no group is None", current_group(config) is None and config.get("realtime.group") is None)
    config.values["realtime"]["group"] = "junk"
    check("a malformed stored group reads as None", current_group(config) is None)
    config.values["realtime"]["group"] = {"id": "", "name": "x"}
    check("a stored group without an id reads as None", current_group(config) is None)


def rule_checks():
    check("the pinned values", (DEFAULT_GROUP_NAME, HEARTBEAT_S, NAME_MAX, PASSWORD_MIN) == ("Everyone", 20.0, 32, 6))
    cases = {("", False, ""): "bad_name", ("x" * 33, False, ""): "bad_name",
             ("  Bounty  ", True, "12345"): "short_password", ("Bounty", True, "123456"): None,
             ("Bounty", False, ""): None, ("a\nb", False, ""): "bad_name"}
    got = {case: check_new_group(*case) for case in cases}
    check("check_new_group", got == cases, got)


def schema_checks():
    from helpers.ui.settings_schema import SCHEMA
    template = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
    check("the three keys are in the template",
          "group" in template["realtime"] and template["realtime"]["group"] is None
          and template["realtime"].get("member_id") == "" and "owned" in template["realtime"]
          and template["realtime"]["owned"] is None, template["realtime"])
    check("the three keys are hidden in SETTINGS",
          SCHEMA["realtime.group"].hidden is True and SCHEMA["realtime.member_id"].hidden is True
          and SCHEMA["realtime.owned"].hidden is True)


# -- final review fixes ---------------------------------------------------------------

def review_client_checks():
    import http.client
    client, _ = api(b"null")
    check("a heartbeat for a member not in the group answers None",
          client.heartbeat("g", "m1m1m1m1", "Vexa") is None)
    client, _ = api(http.client.IncompleteRead(b""))
    exc = error_of(client.list)
    check("a broken HTTP answer is network", exc is not None and exc.code == "network", exc)
    client, _ = api(ValueError("unknown url type"))
    exc = error_of(client.list)
    check("an unusable URL is network, not a crash", exc is not None and exc.code == "network", exc)

    import logging
    secret_channel = "grp-" + "ab" * 32
    record = logging.LogRecord("realtime", logging.INFO, __file__, 1, "channel realtime:%s leave", (secret_channel,),
                               None)
    PrivateChannelFilter().filter(record)
    check("a private channel never reaches a log line",
          secret_channel not in record.getMessage() and "grp-<private>" in record.getMessage(), record.getMessage())
    public = logging.LogRecord("realtime", logging.INFO, __file__, 1, "joined grp-0c8a3f0e-6f4e", None, None)
    PrivateChannelFilter().filter(public)
    check("a public channel is left as it is", public.getMessage() == "joined grp-0c8a3f0e-6f4e", public.getMessage())

    config = FakeConfig()
    remember_owned(config, "g9", TOKEN)
    remember_owned(config, "g8", "other")
    check("the owner tokens are kept per group, apart from the current group",
          owned_token(config, "g9") == TOKEN and owned_token(config, "g8") == "other"
          and owned_token(config, "g1") == "")
    forget_owned(config, keep={"g9"})
    check("tokens of groups that are gone are dropped", owned_token(config, "g8") == "" and owned_token(config, "g9") == TOKEN)
    config.values["realtime"]["owned"] = "junk"
    check("a malformed owned map reads as empty", owned_token(config, "g9") == "")

    check("a password with PUBLIC chosen is refused, not dropped",
          check_new_group("Bounty", False, PASSWORD) == "public_password"
          and "PRIVATE" in ERROR_TEXT["public_password"])


class FakeGroupsApi:
    """Scripted join, heartbeat and leave answers (an exception is raised);
    `block_join` is an Event the joins wait on, for a call still out."""

    def __init__(self, joins=(), beats=(), leaves=(), block_join=None, keys=()):
        self.keys = list(keys)  # of the groups for orders: "" when they are over
        self.asked_keys = []
        self.joins = list(joins)
        self.beats = list(beats)
        self.leaves = list(leaves)
        self.block_join = block_join
        self.calls = []
        self.leave_threads = []

    def join(self, group_id, password, member, handle):
        self.calls.append(("join", group_id, password, member, handle))
        if self.block_join is not None:
            self.block_join.wait(5.0)
        answer = self.joins.pop(0) if self.joins else None
        if isinstance(answer, Exception):
            raise answer
        return answer

    def orders_key(self, group_id):
        self.asked_keys.append(group_id)
        answer = self.keys.pop(0) if self.keys else ""
        if isinstance(answer, Exception):
            raise answer
        return answer

    def heartbeat(self, group_id, member, handle):
        self.calls.append(("heartbeat", group_id, member, handle))
        answer = self.beats.pop(0) if self.beats else True
        if isinstance(answer, Exception):
            raise answer
        return answer

    def leave(self, group_id, member):
        self.calls.append(("leave", group_id, member))
        self.leave_threads.append(threading.current_thread().name)
        answer = self.leaves.pop(0) if self.leaves else None
        if isinstance(answer, Exception):
            raise answer


def membership(api, stored=None, handle="Vexa"):
    config = FakeConfig()
    config.values["realtime"]["member_id"] = "a1b2c3d4e5f6"
    config.values["realtime"]["group"] = stored
    statuses = []
    made = GroupMembership(config, api, handle=lambda: handle,
                           on_status=lambda state, **details: statuses.append(dict(details, state=state)))
    return made, config, statuses


BOUNTY = {"id": "g", "name": "Bounty", "private": False, "password": ""}
NIGHT = {"id": "p", "name": "Night Ops", "private": True, "password": PASSWORD}


def membership_checks():
    api = FakeGroupsApi(joins=[None])
    keeper, _config, _ = membership(api)
    wait = keeper.step()
    joined = keeper.joined()
    check("no stored group: Everyone joined at once, before any handle or websocket",
          api.calls == [("join", None, "", "a1b2c3d4e5f6", "Vexa")] and joined.name == DEFAULT_GROUP_NAME
          and joined.channel is None and keeper.ready.is_set() and wait == HEARTBEAT_S, (api.calls, joined))

    api = FakeGroupsApi(joins=["grp-g"])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.step()
    check("a stored group is joined with its channel", keeper.joined().channel == "grp-g"
          and keeper.joined().group_id == "g" and keeper.joined().name == "Bounty", keeper.joined())
    keeper.step()
    check("then it beats every HEARTBEAT_S", api.calls[-1] == ("heartbeat", "g", "a1b2c3d4e5f6", "Vexa"), api.calls)

    api = FakeGroupsApi(joins=[GroupsError("wrong_password"), None])
    keeper, config, statuses = membership(api, stored=dict(NIGHT))
    keeper.step()
    check("a stored group that no longer opens: forgotten, Everyone joined",
          current_group(config) is None and {"state": "group_gone", "group": "Night Ops"} in statuses
          and keeper.joined().name == DEFAULT_GROUP_NAME, (statuses, keeper.joined()))

    api = FakeGroupsApi(joins=[GroupsError("missing")])
    keeper, _config, _ = membership(api)
    wait = keeper.step()
    check("missing functions: off, ready, the shared channel, no more steps",
          keeper.off and keeper.ready.is_set() and keeper.joined() is None and wait is None)

    api = FakeGroupsApi(joins=[GroupsError("network"), None])
    keeper, _config, _ = membership(api)
    keeper.step()
    check("Everyone without the server: ready on the shared channel, not yet registered",
          keeper.ready.is_set() and keeper.joined().channel is None and keeper.joined().registered is False,
          keeper.joined())
    keeper.step()
    check("and registered at the next step", keeper.joined().registered is True
          and [c[0] for c in api.calls] == ["join", "join"], api.calls)

    api = FakeGroupsApi(joins=[GroupsError("network"), "grp-g"])
    keeper, _config, statuses = membership(api, stored=dict(BOUNTY))
    keeper.step()
    check("a stored group without the server: not ready, the reason said",
          not keeper.ready.is_set() and any(s["state"] == "error" and s.get("code") == "network" for s in statuses),
          statuses)
    keeper.step()
    check("then ready once the server answers", keeper.ready.is_set() and keeper.joined().channel == "grp-g")

    api = FakeGroupsApi(joins=["grp-g", "grp-g"], beats=[None])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.step()
    keeper.step()  # the heartbeat answers "not a member": it joins again in the same round
    check("a heartbeat for a member no longer in the group joins it again",
          [c[0] for c in api.calls] == ["join", "heartbeat", "join"] and not keeper.changed.is_set(), api.calls)

    api = FakeGroupsApi(joins=["grp-g", None], beats=[False])
    keeper, config, statuses = membership(api, stored=dict(BOUNTY))
    keeper.step()
    keeper.step()
    check("the group is gone: forgotten, Everyone joined, the bridge told to move",
          current_group(config) is None and {"state": "group_gone", "group": "Bounty"} in statuses
          and keeper.joined().name == DEFAULT_GROUP_NAME and keeper.changed.is_set(), (statuses, keeper.joined()))

    api = FakeGroupsApi(joins=["grp-g", None], beats=[False])
    keeper, config, _ = membership(api, stored=dict(BOUNTY))
    keeper.step()
    set_current_group(config, CurrentGroup("g2", "Mining", False))  # the page joined another meanwhile
    keeper.step()
    check("a gone group never clears a group stored meanwhile", current_group(config).id == "g2", current_group(config))

    api = FakeGroupsApi(joins=["grp-g"], beats=[GroupsError("network"), True])
    keeper, config, statuses = membership(api, stored=dict(BOUNTY))
    waits = [keeper.step() for _ in range(3)]
    check("a heartbeat error keeps the group, and goes on beating", current_group(config).id == "g" and keeper.joined().group_id == "g"
          and not any(s["state"] == "group_gone" for s in statuses) and waits == [HEARTBEAT_S] * 3, waits)

    api = FakeGroupsApi(joins=[GroupsError("slow_down"), "grp-p"])
    keeper, config, statuses = membership(api, stored=dict(NIGHT))
    wait = keeper.step()
    check("too many wrong passwords from this line, somebody else's perhaps: the group is kept, and asked for again",
          wait == HEARTBEAT_S and current_group(config) is not None and not keeper.ready.is_set()
          and [s.get("code") for s in statuses] == ["slow_down"], (wait, statuses))
    keeper.step()
    check("... and entered when that has passed", keeper.joined() is not None and keeper.joined().channel == "grp-p", keeper.joined())

    api = FakeGroupsApi(joins=[GroupsError("wrong_key")] * 7 + ["grp-p"])
    keeper, config, statuses = membership(api, stored=dict(NIGHT))
    waits = [keeper.step() for _ in range(7)]
    check("a key that the server does not take: asked again ever more seldom, for each call is one of everybody's day",
          waits == [30.0, 60.0, 120.0, 240.0, 480.0, 600.0, 600.0] and len(api.calls) == 7, (waits, len(api.calls)))
    check("... it says so, and keeps the group", current_group(config) is not None and {s.get("details") for s in statuses} == {ERROR_TEXT["wrong_key"]}, statuses)
    check("... and goes on by itself if it is taken again", keeper.step() == HEARTBEAT_S and keeper.joined().channel == "grp-p", keeper.joined())
    api = FakeGroupsApi(joins=[None], beats=[GroupsError("wrong_key"), GroupsError("wrong_key"), True, GroupsError("wrong_key")])
    keeper, _config, _ = membership(api)
    keeper.step()
    waits = [keeper.step() for _ in range(4)]
    check("... in the beats too, and from the start the next time", waits == [30.0, 60.0, HEARTBEAT_S, 30.0], waits)

    api = FakeGroupsApi(joins=["grp-g"], beats=[False])
    keeper, config, _ = membership(api, stored=dict(BOUNTY))
    keeper.step()
    keeper.stop()
    keeper.step()
    check("a stopped membership touches nothing", current_group(config).id == "g"
          and [c[0] for c in api.calls] == ["join"], api.calls)

    api = FakeGroupsApi(joins=[None])
    keeper, _config, _ = membership(api)
    keeper.start()
    ready = keeper.ready.wait(2.0)
    keeper.stop()
    check("its own thread joins at start", ready and api.calls[:1] == [("join", None, "", "a1b2c3d4e5f6", "Vexa")],
          api.calls)


# -- quitting leaves the group (user decision 2026-12-22) ------------------------------

def orders_checks():
    """Whether the group one is in takes orders, and the key that checks them."""
    from helpers.ui.settings_schema import SCHEMA

    key = "A" * 43 + "="

    def keeper_of(api, stored):
        told = []
        config = FakeConfig()
        config.values["realtime"].update(member_id="a1b2c3d4e5f6", group=stored)
        return GroupMembership(config, api, handle=lambda: "Vexa", on_joined=told.append), config, told

    api = FakeGroupsApi(joins=["grp-g"], keys=[key])
    keeper, _config, told = keeper_of(api, dict(BOUNTY))
    keeper.step()
    keeper.step()
    check("a group that takes orders comes with its key, asked for once", keeper.joined().orders_key == key and api.asked_keys == ["g"]
          and [(joined.group_id, joined.name, joined.orders_key) for joined in told] == [("g", "Bounty", key)], (keeper.joined(), told))
    api = FakeGroupsApi(joins=["grp-g"])
    keeper, _config, told = keeper_of(api, dict(BOUNTY))
    keeper.step()
    keeper.step()
    check("a plain one has none, and is not asked again", keeper.joined().orders_key == "" and api.asked_keys == ["g"] and len(told) == 1, (api.asked_keys, told))
    api = FakeGroupsApi(joins=["grp-g", "grp-g"], beats=[None], keys=[key, key])
    keeper, _config, told = keeper_of(api, dict(BOUNTY))
    keeper.step()
    keeper.step()
    check("the server forgets one for a while: one joins again, and nobody is told of a group that is the same", [call[0] for call in api.calls] == ["join", "heartbeat", "join"]
          and len(told) == 1 and keeper.joined().orders_key == key, (api.calls, told))
    api = FakeGroupsApi()
    keeper, _config, told = keeper_of(api, None)
    keeper.step()
    check("Everyone is never asked", api.asked_keys == [] and [joined.group_id for joined in told] == [None], (api.asked_keys, told))

    api = FakeGroupsApi(joins=["grp-g"], keys=[GroupsError("network"), GroupsError("network"), key])
    keeper, _config, told = keeper_of(api, dict(BOUNTY))
    keeper.step()
    check("the network fails just then: one is in the group all the same", keeper.joined().channel == "grp-g" and keeper.ready.is_set() and not keeper.changed.is_set())
    keeper.step()
    keeper.step()
    keeper.step()
    check("... and the key comes with a later beat, without leaving the channel", keeper.joined().orders_key == key and len(api.asked_keys) == 3
          and told[-1].orders_key == key and not keeper.changed.is_set(), (keeper.joined(), api.asked_keys))

    api = FakeGroupsApi(joins=["grp-g", "grp-g"], beats=[None], keys=[key, GroupsError("network")])
    keeper, _config, told = keeper_of(api, dict(BOUNTY))
    for _ in range(3):
        keeper.step()
    check("one joins the same group again with the network failing: its key is the same, and nobody is told that it takes none", [joined.orders_key for joined in told] == [key]
          and keeper.joined().orders_key == key and [call[0] for call in api.calls][:3] == ["join", "heartbeat", "join"], (told, api.asked_keys))

    api = FakeGroupsApi(joins=["grp-g", None], beats=[False], keys=[key])
    keeper, config, told = keeper_of(api, dict(BOUNTY))
    keeper.step()
    keeper.step()
    check("the group is deleted: one is told of Everyone, which takes none", [(joined.group_id, joined.orders_key) for joined in told] == [("g", key), (None, "")]
          and current_group(config) is None, told)

    def breaks(_joined):
        raise RuntimeError("a bug of whoever listens")

    keeper = GroupMembership(FakeConfig(), FakeGroupsApi(), on_joined=breaks)
    check("who listens cannot break it", keeper.step() == HEARTBEAT_S and keeper.joined() is not None)

    config = FakeConfig()
    check("nothing is kept of a group that is not one's own", orders_kept(config, "g") == {} and orders_kept(config, None) == {})
    keep_orders(config, "g", key="private")
    keep_orders(config, "g", line=["a", "b"])
    keep_orders(config, "h", key="another")
    check("the creator keeps the key and the numbers of each", orders_kept(config, "g") == {"key": "private", "line": ["a", "b"]} and orders_kept(config, "h") == {"key": "another"},
          config.get("realtime.orders"))
    remember_owned(config, "g", TOKEN)
    remember_owned(config, "h", TOKEN)
    forget_owned(config, ["h", "z"])
    check("... until the group is gone, as its token", orders_kept(config, "g") == {} and orders_kept(config, "h") == {"key": "another"} and owned_token(config, "h") == TOKEN
          and "private" not in str(config.values), config.values)
    class Slow(FakeConfig):
        """A read that takes a while, so that another thread gets in the middle."""

        def get(self, path, default=None):
            value = super().get(path, default)
            time.sleep(0.02)
            return value

    slow = Slow()
    threads = [threading.Thread(target=keep_orders, args=(slow, name), kwargs={"key": name}) for name in "abcd"]
    threads.append(threading.Thread(target=forget_owned, args=(slow, set("abcd"))))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    check("... from several threads at once, with none lost", {name: orders_kept(slow, name) for name in "abcd"} == {name: {"key": name} for name in "abcd"}, slow.get("realtime.orders"))
    forget_owned(config, [])
    check("... and nothing is left of the last one", config.get("realtime.orders") is None and config.get("realtime.owned") is None, config.values)
    for odd in ("junk", 5, {"g": "junk"}, {"g": None}, ["g"]):
        config.values["realtime"]["orders"] = odd
        check(f"settings edited by hand break nothing ({odd!r})", orders_kept(config, "g") == {})
        forget_owned(config, ["g"])
        keep_orders(config, "g", key="new")
        check("... and are written over", orders_kept(config, "g") == {"key": "new"}, config.get("realtime.orders"))
    check("they are hidden settings", SCHEMA["realtime.orders"].hidden is True)


def leaves(api):
    return [c for c in api.calls if c[0] == "leave"]


def quit_checks():
    api = FakeGroupsApi(joins=["grp-g"])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.start()
    keeper.ready.wait(2.0)
    keeper.stop(leave=True)
    check("stop(leave) leaves the group: its id and this PC's member, from the membership's own thread",
          leaves(api) == [("leave", "g", "a1b2c3d4e5f6")] and api.leave_threads == ["group-membership"],
          (api.calls, api.leave_threads))
    check("and the LEAVE is the last call", api.calls[-1][0] == "leave", api.calls)

    api = FakeGroupsApi(joins=[None])
    keeper, _config, _ = membership(api)
    keeper.start()
    keeper.ready.wait(2.0)
    keeper.stop(leave=True)
    check("in Everyone, stop(leave) leaves Everyone (no group id)", leaves(api) == [("leave", None, "a1b2c3d4e5f6")],
          api.calls)

    api = FakeGroupsApi(joins=["grp-g"])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.start()
    keeper.ready.wait(2.0)
    thread = keeper._thread
    keeper.stop()
    thread.join(2.0)
    check("a plain stop (the group switched off) leaves nothing", leaves(api) == [] and not thread.is_alive(),
          api.calls)

    api = FakeGroupsApi(joins=["grp-g"], leaves=[GroupsError("network")])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.start()
    keeper.ready.wait(2.0)
    raised = None
    try:
        keeper.stop(leave=True)
    except Exception as exc:  # noqa: BLE001 - the check is that nothing escapes
        raised = exc
    check("a LEAVE the server refuses raises nothing", raised is None and len(leaves(api)) == 1, (raised, api.calls))

    api = FakeGroupsApi(joins=[GroupsError("network")])
    keeper, _config, _ = membership(api)
    keeper.step()  # Everyone on the shared channel, not registered
    keeper.stop(leave=True)
    check("not registered anywhere: no LEAVE", leaves(api) == [], api.calls)

    api = FakeGroupsApi(joins=[GroupsError("missing")])
    keeper, _config, _ = membership(api)
    keeper.step()
    keeper.stop(leave=True)
    check("groups not installed: no LEAVE", leaves(api) == [], api.calls)

    api = FakeGroupsApi(joins=["grp-g"])
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    keeper.step()  # never started: stopped from the caller's thread
    keeper.stop(leave=True)
    keeper.stop(leave=True)
    check("a membership never started leaves from the caller, once", leaves(api) == [("leave", "g", "a1b2c3d4e5f6")],
          api.calls)

    gate = threading.Event()
    api = FakeGroupsApi(joins=["grp-g"], block_join=gate)
    keeper, _config, _ = membership(api, stored=dict(BOUNTY))
    real_wait = groups.LEAVE_WAIT_S
    groups.LEAVE_WAIT_S = 0.3
    try:
        keeper.start()
        time.sleep(0.1)  # the join is out and stuck
        began = time.monotonic()
        keeper.stop(leave=True)
        took = time.monotonic() - began
    finally:
        groups.LEAVE_WAIT_S = real_wait
        gate.set()
    keeper._thread.join(2.0)
    check("a call stuck on the network: stop(leave) gives up after LEAVE_WAIT_S, no LEAVE racing it",
          0.25 <= took < 1.0 and leaves(api) == [], (round(took, 2), api.calls))
    check("LEAVE_WAIT_S is a few seconds at most: quitting must not hang", 0 < real_wait <= 3.0, real_wait)


section("calls", call_checks)
section("the server's clock", clock_checks)
section("errors", error_checks)
section("local", local_checks)
section("rules", rule_checks)
section("schema", schema_checks)
section("review fixes: client", review_client_checks)
section("review fixes: membership", membership_checks)
section("quit leaves the group", quit_checks)
section("groups for orders", orders_checks)
finish()
