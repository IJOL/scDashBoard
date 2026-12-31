r"""Checks for the tables that make themselves, and the SQL (design:
docs/superpowers/specs/2026-12-31-server-tables-design.md), against the relay on this PC.

    .venv\Scripts\python.exe relay\tests\check_tables.py

No account, no network, no window. Its last line is FAILURES: none.
"""

import contextlib
import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "relay" / "tools"), str(ROOT / "tools" / "dev"), str(ROOT / "src")]

from local_server import KEY, Server  # noqa: E402

ADMIN = "test-admin"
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


def call(server, method, path, body=None, admin=None, key=KEY, raw=None):
    """(status, what it answers)."""
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
    request = urllib.request.Request(server.url + path, data=data, method=method, headers={
        "Content-Type": "application/json", "User-Agent": "scDashBoard-check",
        **({"apikey": key} if key else {}), **({"Authorization": f"Bearer {admin}"} if admin else {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            status, text = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, text = exc.code, exc.read()
    try:
        return status, json.loads(text) if text.strip() else None
    except ValueError:
        return status, text[:200]


def add(server, table, body, admin=None, query=""):
    return call(server, "POST", f"/rest/v1/{table}{query}", body, admin=admin)


def refused(answer, code, status=400):
    return answer[0] == status and isinstance(answer[1], dict) and answer[1].get("message") == code


def bare(row):
    return {name: value for name, value in row.items() if name not in ("id", "updated_at")}


def rows(server):
    row = {"body": "Pyro4", "degrees": 224.174164, "at": 1798668216771, "rough": False, "place": "Goner's Deal \u00f1", "more": {"a": [1, None, "x"]}}
    said = add(server, "turns", row)
    check("without the admin key no table is made", refused(said, "no_table"), said)
    status, made = add(server, "turns", row, ADMIN)
    check("a row in a table that did not exist is kept", status == 201 and len(made) == 1, (status, made))
    status, read = call(server, "GET", "/rest/v1/turns")
    check("... and read back the same", status == 200 and read == made and bare(read[0]) == row, read)
    check("... with a number and a time of the server's", read[0]["id"] == 1 and abs(read[0]["updated_at"] - time.time() * 1000) < 10000, read)
    server.again()
    check("it is there after the server starts again", call(server, "GET", "/rest/v1/turns") == (200, read))
    check("... and then anybody adds rows", add(server, "turns", {"body": "Nyx1", "degrees": 1})[0] == 201)

    said = add(server, "turns", {"body": "a", "build": "9"})
    check("a new column needs the admin key", refused(said, "no_column"), said)
    for wrong in ("other", KEY):
        said = add(server, "turns", {"body": "a", "build": "9"}, wrong)
        check("... and neither a wrong one nor the players' is it", refused(said, "no_column"), said)
    add(server, "turns", {"body": "a", "build": "9"}, ADMIN)
    read = call(server, "GET", "/rest/v1/turns")[1]
    check("with it the column is made, and the rows of before have nothing there", [row["build"] for row in read] == [None, None, "9"], read)

    status, made = add(server, "two", [{"n": 1}, {"n": 2.5}], ADMIN)
    check("a list of rows is kept, in its order", status == 201 and [row["n"] for row in made] == [1, 2.5], made)
    words = {"order": 1, "group": "a"}
    check("words of SQL are names as any other", add(server, "select", words, ADMIN)[0] == 201 and bare(call(server, "GET", "/rest/v1/select")[1][0]) == words)
    add(server, "nulls", {"a": None, "b": 1}, ADMIN)
    check("a column that only had null does not exist yet", bare(call(server, "GET", "/rest/v1/nulls")[1][0]) == {"b": 1}, call(server, "GET", "/rest/v1/nulls"))
    check("... it needs nobody's key", add(server, "nulls", {"a": None, "b": 2})[0] == 201)
    add(server, "nulls", {"a": "x", "b": None}, ADMIN)
    check("... and a value makes it", bare(call(server, "GET", "/rest/v1/nulls")[1][-1]) == {"a": "x", "b": None}, call(server, "GET", "/rest/v1/nulls"))
    same = [{"yes": True, "list": [], "text": "7", "big": 2 ** 53 - 1, "low": -0.25}, {"yes": False, "list": {"b": "\u20ac'\""}, "text": "", "big": 0, "low": 1e-9}]
    add(server, "kinds", same, ADMIN)
    check("every kind of value comes back as it went", [bare(row) for row in call(server, "GET", "/rest/v1/kinds")[1]] == same, call(server, "GET", "/rest/v1/kinds"))

    before = call(server, "GET", "/rest/v1/two")
    for bad in ("7", True, [1], {"a": 1}):
        said = add(server, "two", [{"n": 3}, {"n": bad}], ADMIN)
        check(f"{bad!r} in a column of numbers is refused, and nothing of its list is kept", refused(said, "bad_kind") and call(server, "GET", "/rest/v1/two") == before, said)
    said = add(server, "fresh", [{"n": 3}, {"n": "x"}], ADMIN)
    check("... nor the table that it would have made", refused(said, "bad_kind") and refused(add(server, "fresh", {"n": 1}), "no_table"), said)
    check("reading a table that does not exist gives nothing, and makes nothing", call(server, "GET", "/rest/v1/nowhere") == (200, []) and refused(add(server, "nowhere", {"n": 1}), "no_table"))

    for name in ("id", "updated_at"):
        check(f"{name} is the server's", refused(add(server, "two", {"n": 1, name: 5}, ADMIN), "reserved"))
    for name in ("Calibration", "_x", "sqlite_a", "a" * 49, "a-b", "a%22b", "config", "groups", "members", "rpc"):
        said = add(server, name, {"n": 1}, ADMIN)
        check(f"no table is called {name[:12]}", refused(said, "bad_name"), said)
    for name in ("groups", "members", "_cf_KV"):
        said = call(server, "GET", f"/rest/v1/{name}")
        check(f"{name} is not read as a table", refused(said, "bad_name"), said)
    for name in ("A", "_x", "", "a b", 'a"b', "__proto__", "b" * 49):
        said = add(server, "two", {name: 1}, ADMIN)
        check(f"no column is called {name[:12]!r}", refused(said, "bad_name"), said)
    for bad in ({}, [], 7, "x", [7], [{"n": 1}, {}], [{"n": 1}, None]):
        said = add(server, "two", bad, ADMIN)
        check(f"{bad} is no row", refused(said, "bad_request"), said)
    said = call(server, "POST", "/rest/v1/two", raw=b"{not json", admin=ADMIN)
    check("nor is what is not JSON", refused(said, "bad_request"), said)
    check("a call of 64 KB is the longest", call(server, "POST", "/rest/v1/two", raw=b" " * 65537, admin=ADMIN)[0] == 413)
    check("... and that long it is taken", call(server, "POST", "/rest/v1/two", raw=b'{"n": 1}'.ljust(65536), admin=ADMIN)[0] == 201)
    check("the shared settings are where they were", {"key": "realtime.channel", "value": "scdashboard"} in call(server, "GET", "/rest/v1/config?select=key,value")[1])
    check("without the players' key nothing is answered", call(server, "GET", "/rest/v1/two", key=None)[0] == 401 and call(server, "GET", "/rest/v1/two", key=None, admin=ADMIN)[0] == 401)
    check("a method that there is not is nowhere", call(server, "PUT", "/rest/v1/two", {"n": 1})[0] == 404 and call(server, "GET", "/rest/v1/two/x")[0] == 404)


def filters(server):
    add(server, "f", [{"n": 1, "t": "a", "b": True}, {"n": 2, "t": "b,c"}, {"n": 3, "t": "it's \"100%\"", "b": False}, {"n": 4}], ADMIN)
    everything = call(server, "GET", "/rest/v1/f")

    def got(query):
        status, read = call(server, "GET", "/rest/v1/f?" + query)
        return [row.get("n") for row in read] if status == 200 else read["message"]

    for query, want in (
            ("n=eq.2", [2]), ("n=neq.2", [1, 3, 4]), ("n=gt.2", [3, 4]), ("n=gte.2", [2, 3, 4]), ("n=lt.2", [1]), ("n=lte.2", [1, 2]),
            ("n=in.(1,3)", [1, 3]), ("t=in." + quote('("b,c",a)'), [1, 2]), ("t=in." + quote('("it\'s \\"100%\\"")'), [3]), ("n=in.()", []),
            ("t=is.null", [4]), ("t=neq.a", [2, 3, 4]), ("n=gt.1&n=lt.4", [2, 3]), ("t=eq." + quote("it's \"100%\""), [3]), ("t=eq.a.b", []),
            ("t=eq." + quote("a' or '1'='1"), []), ("b=eq.true", [1]), ("b=eq.false", [3]), ("id=eq.4", [4]), ("updated_at=gt.0", [1, 2, 3, 4]),
            ("order=n.desc", [4, 3, 2, 1]), ("order=b.desc,n.desc", [1, 3, 4, 2]), ("order=n&limit=2&offset=1", [2, 3]), ("offset=3", [4]), ("limit=0", []),
            ("nothing=eq.1", []), ("order=nothing", [1, 2, 3, 4]), ("select=n", [1, 2, 3, 4]), ("select=*&n=eq.1", [1]),
            ("n=like.1", "bad_filter"), ("n=2", "bad_filter"), ("n=eq.x", "bad_filter"), ("n=eq.", "bad_filter"), ("b=eq.1", "bad_filter"), ("n=is.2", "bad_filter"),
            ("n=in.1", "bad_filter"), ("limit=-1", "bad_filter"), ("limit=x", "bad_filter"), ("offset=1.5", "bad_filter"), ("order=n.up", "bad_filter"),
            ("n=in.(" + ",".join("1" * 120) + ")", "bad_filter"), (quote('n"') + "=eq.1", "bad_name")):
        check(f"filter {query[:60]}", got(query) == want, got(query))
    check("select gives those columns alone", call(server, "GET", "/rest/v1/f?select=n,t&n=eq.1") == (200, [{"n": 1, "t": "a"}]), call(server, "GET", "/rest/v1/f?select=n,t&n=eq.1"))
    check("no filter has changed anything", call(server, "GET", "/rest/v1/f") == everything)

    for method, body in (("PATCH", {"t": "z"}), ("DELETE", None)):
        for query in ("", "?limit=1", "?nothing=eq.1", "?order=n&select=n"):
            said = call(server, method, f"/rest/v1/f{query}", body)
            check(f"{method} {query or 'with nothing'}: it takes a filter", refused(said, "no_filter"), said)
        check(f"{method} of a table that does not exist does nothing", call(server, method, "/rest/v1/nowhere?n=eq.1", body) == (200, []))
        said = call(server, method, "/rest/v1/groups?name=eq.x", body)
        check(f"{method} does not reach the groups", refused(said, "bad_name"), said)
    check("... and all the rows are there", call(server, "GET", "/rest/v1/f") == everything)
    status, changed = call(server, "PATCH", "/rest/v1/f?n=eq.2", {"t": "z", "b": True})
    check("PATCH changes the rows of the filter, and says them", status == 200 and [bare(row) for row in changed] == [{"n": 2, "t": "z", "b": True}] and got("t=eq.z") == [2], changed)
    check("... with their new time", changed[0]["updated_at"] > everything[1][1]["updated_at"], changed)
    check("... and the others stay", got("t=eq.a") == [1] and got("n=gt.0") == [1, 2, 3, 4])
    check("... a value may go", bare(call(server, "PATCH", "/rest/v1/f?n=eq.2", {"t": None})[1][0]) == {"n": 2, "t": None, "b": True})
    for body, code in (({"n": "x"}, "bad_kind"), ({"new": 1}, "no_column"), ({"id": 9}, "reserved"), ([{"n": 1}], "bad_request"), ({}, "bad_request"), (None, "bad_request")):
        said = call(server, "PATCH", "/rest/v1/f?n=eq.2", body, raw=b"null" if body is None else None)
        check(f"PATCH with {body} is refused", refused(said, code), said)
    check("... the admin's makes the column", call(server, "PATCH", "/rest/v1/f?n=eq.2", {"new": 1}, admin=ADMIN)[1][0]["new"] == 1)
    status, gone = call(server, "DELETE", "/rest/v1/f?n=eq.2")
    check("DELETE takes the rows of the filter, and says them", status == 200 and [row["n"] for row in gone] == [2] and got("n=gt.0") == [1, 3, 4], gone)


def conflicts(server):
    first = add(server, "c", {"body": "Pyro4", "degrees": 1, "place": "here"}, ADMIN)[1][0]
    said = add(server, "c", {"body": "Pyro4", "degrees": 2}, query="?on_conflict=body")
    check("the first on_conflict of a column takes the admin key", refused(said, "not_unique"), said)
    time.sleep(0.02)
    status, made = add(server, "c", {"body": "Pyro4", "degrees": 2}, ADMIN, "?on_conflict=body")
    check("on_conflict changes the row that there is", status == 201 and bare(made[0]) == {"body": "Pyro4", "degrees": 2, "place": "here"} and made[0]["id"] == first["id"], made)
    check("... with a new time", made[0]["updated_at"] > first["updated_at"], made)
    status, made = add(server, "c", [{"body": "Pyro4", "degrees": 3}, {"body": "Nyx1", "degrees": 9}], query="?on_conflict=body")
    read = call(server, "GET", "/rest/v1/c")[1]
    check("... and from then on anybody does", status == 201 and [(row["body"], row["degrees"]) for row in read] == [("Pyro4", 3), ("Nyx1", 9)], read)
    said = add(server, "c", {"body": "Pyro4", "degrees": 4})
    check("the same one with no on_conflict is refused, and it is said why", said[0] == 400 and "UNIQUE" in said[1]["message"], said)
    for body in ({"degrees": 4}, {"body": None, "degrees": 4}):
        said = add(server, "c", body, query="?on_conflict=body")
        check(f"on_conflict with {body} is refused", refused(said, "bad_request"), said)
    said = add(server, "c", {"body": "x"}, ADMIN, "?on_conflict=B-b")
    check("... and with an odd name", refused(said, "bad_name"), said)
    add(server, "d", [{"a": 1}, {"a": 1}], ADMIN)
    said = add(server, "d", {"a": 1}, ADMIN, "?on_conflict=a")
    check("a column with repeated values cannot be it", said[0] == 400 and call(server, "GET", "/rest/v1/d")[1][0]["a"] == 1 and len(call(server, "GET", "/rest/v1/d")[1]) == 2, said)
    status, made = add(server, "e", {"a": 1, "b": 2}, ADMIN, "?on_conflict=a")
    check("the admin makes the table with it at once", status == 201 and add(server, "e", {"a": 1, "b": 3}, query="?on_conflict=a")[1][0]["b"] == 3)


def bounds(server):
    for _ in range(22):
        add(server, "long", [{"t": "x" * 10000}] * 5, ADMIN)
    said = call(server, "GET", "/rest/v1/long")
    check("an answer of over 1 MiB is refused", refused(said, "too_long"), str(said)[:200])
    check("... and a part of it is not", len(call(server, "GET", "/rest/v1/long?limit=20")[1]) == 20)
    add(server, "many", {"n": 0}, ADMIN, "?on_conflict=n")
    for start in range(1, 10000, 1111):
        add(server, "many", [{"n": n} for n in range(start, min(start + 1111, 10000))])
    read = call(server, "GET", "/rest/v1/many?offset=9500")[1]
    check("a table takes 10,000 rows", len(read) == 500 and read[-1]["n"] == 9999, len(read))
    check("an answer has 1,000 at most", len(call(server, "GET", "/rest/v1/many")[1]) == 1000 and len(call(server, "GET", "/rest/v1/many?limit=5000")[1]) == 1000)
    said = add(server, "many", {"n": 10000})
    check("one more is refused", refused(said, "table_full") and call(server, "GET", "/rest/v1/many?n=eq.10000") == (200, []), said)
    check("... but the ones that there are can change", add(server, "many", {"n": 5}, query="?on_conflict=n")[0] == 201)
    call(server, "DELETE", "/rest/v1/many?n=eq.7")
    check("... and with one less there is room", add(server, "many", {"n": 10000})[0] == 201)


def tables(server):
    return call(server, "POST", "/rest/v1/rpc/sql_read", {"query": "select type, name, sql from sqlite_master order by name"})


def sql(server):
    def read(query, **more):
        return call(server, "POST", "/rest/v1/rpc/sql_read", {"query": query}, **more)

    def run_it(query, admin=ADMIN):
        return call(server, "POST", "/rest/v1/rpc/sql_run", {"query": query}, admin=admin)

    add(server, "s", [{"n": n} for n in range(4)], ADMIN)
    group = call(server, "POST", "/rest/v1/rpc/groups_create", {"p_name": "Alfa", "p_member": "0123456789abcdef", "p_handle": "Ana"})
    groups, known, before = call(server, "POST", "/rest/v1/rpc/groups_list", {}), tables(server), call(server, "GET", "/rest/v1/s")
    check("a group, some tables and some rows to begin with", group[0] == 200 and len(groups[1]) == 2 and known[0] == 200 and len(known[1]) > 5 and len(before[1]) == 4, (group, known))
    for trick in ("with x as (select 1) delete from s", "delete from s returning *", "select 1; delete from s", "delete from s; select 1", "select 1; drop table s", "create table z (a)",
                  "insert into s (n) values (9)", "update s set n = 0", "select 1; commit; delete from s", "select 1; rollback; delete from s", "delete from groups", "drop table members", "pragma user_version = 5"):
        said = read(trick, admin=ADMIN)
        check(f"sql_read refuses: {trick}", said[0] == 400 and ("read_only" in said[1]["message"] or "transaction" in said[1]["message"] or "not_allowed" in said[1]["message"]), said)
        check("... and nothing changed", call(server, "GET", "/rest/v1/s") == before and tables(server) == known and call(server, "POST", "/rest/v1/rpc/groups_list", {}) == groups)
    check("... it says so", refused(read("delete from s"), "read_only") and refused(read("create table z (a)"), "read_only"), read("create table z (a)"))
    check("whoever has the connection asks with a SELECT", read("select count(*) as c, max(n) as top from s -- note") == (200, [{"c": 4, "top": 3}]), read("select count(*) as c, max(n) as top from s -- note"))
    said = read("select nothing from s")
    check("a wrong query says what is wrong", said[0] == 400 and "nothing" in said[1]["message"], said)
    said = read("with recursive x(n) as (select 1 union all select n + 1 from x where n < 5000) select n from x")
    check("an answer has 1,000 rows at most", said[0] == 200 and len(said[1]) == 1000, str(said)[:100])
    for body in ({}, {"query": 7}, {"query": ""}, [], None):
        for name in ("sql_read", "sql_run"):
            said = call(server, "POST", f"/rest/v1/rpc/{name}", body, admin=ADMIN, raw=b"null" if body is None else None)
            check(f"{name} with {body} is refused", refused(said, "bad_request"), said)
    for admin in (None, "other", KEY):
        said = run_it("delete from s", admin)
        check(f"sql_run takes the admin key ({admin})", said[0] == 401 and call(server, "GET", "/rest/v1/s") == before, said)
    check("... and the players' too", call(server, "POST", "/rest/v1/rpc/sql_run", {"query": "delete from s"}, admin=ADMIN, key=None)[0] == 401)
    said = run_it("create table mine (name text, much real); insert into mine values ('a', 1.5), ('b', 2)")
    check("sql_run makes a table", said == (200, {"rows": [], "written": 2}), said)
    check("... that is read as the others", call(server, "GET", "/rest/v1/mine?much=gt.1.7") == (200, [{"name": "b", "much": 2}]), call(server, "GET", "/rest/v1/mine?much=gt.1.7"))
    check("... and written", add(server, "mine", {"name": "c", "much": 3})[0] == 201 and call(server, "PATCH", "/rest/v1/mine?name=eq.c", {"much": 4})[1] == [{"name": "c", "much": 4}])
    check("sql_run gives the rows", run_it("select n from s order by n desc limit 1") == (200, {"rows": [{"n": 3}], "written": 0}), run_it("select n from s order by n desc limit 1"))
    said = run_it("delete from s; select nothing from s")
    check("of two statements with the second wrong, nothing is left of the first", said[0] == 400 and call(server, "GET", "/rest/v1/s") == before, said)
    check("... and it changes what it says", run_it("delete from s where n = 1")[0] == 200 and len(call(server, "GET", "/rest/v1/s")[1]) == 3)
    check("after all of it the groups are the same", call(server, "POST", "/rest/v1/rpc/groups_list", {}) == groups)
    check("what is no call of ours is nowhere", call(server, "POST", "/rest/v1/rpc/sql_other", {"query": "select 1"}, admin=ADMIN)[0] == 404 and call(server, "GET", "/rest/v1/rpc/sql_read", admin=ADMIN)[0] == 404)


def reviewed(server):
    """What the review of the branch found."""
    def life():
        return call(server, "GET", "/status")[1]["life"]

    def run_it(query, name="sql_run"):
        return call(server, "POST", f"/rest/v1/rpc/{name}", {"query": query}, admin=ADMIN)

    before = life()
    for query in ("insert or rollback into groups select * from groups", "select 1; insert or RollBack into members select * from members",
                  "create table r (a unique on conflict rollback)", "pragma case_sensitive_like = on"):
        for name in ("sql_read", "sql_run"):
            said = run_it(query, name)
            check(f"{name} does not take: {query[:45]}", refused(said, "not_allowed"), said)
    check("... and the server has not fallen", life() == before)
    check("a name with that word in it is another thing", run_it("select 1 as rollback_n, 2 as pragma_n", "sql_read") == (200, [{"rollback_n": 1, "pragma_n": 2}]))

    many = "with recursive x(n) as (select 1 union all select n + 1 from x where n < 3000) "
    said = run_it("create table lot (n number); insert into lot " + many + "select n from x; select n from lot")
    check("sql_run takes a query of more rows than it answers", said[0] == 200 and len(said[1]["rows"]) == 1000 and said[1]["written"] == 3000, str(said)[:200])
    for query in ("delete from lot returning n", "update lot set n = 0 returning n, hex(zeroblob(2000)) as x", many.replace("< 3000", "> 0") + "select n from x"):
        said = run_it(query, "sql_read")
        check(f"sql_read leaves one half read and nothing falls: {query[:30]}", (refused(said, "read_only") or refused(said, "too_long") or (said[0] == 200 and len(said[1]) == 1000)) and life() == before, str(said)[:200])
    check("... nor changes", run_it("select count(*) as c, max(n) as top from lot", "sql_read") == (200, [{"c": 3000, "top": 3000}]))
    said = run_it("delete from lot returning n")
    check("... also when it changes them", said[0] == 200 and len(said[1]["rows"]) == 1000 and call(server, "GET", "/rest/v1/lot") == (200, []), str(said)[:200])
    check("... and the server has not fallen", life() == before)

    run_it("create table odd (n number, j json); insert into odd values (1, 'not json'), (2, '[1]')")
    check("text of the admin's in a column of json is read as it is", call(server, "GET", "/rest/v1/odd") == (200, [{"n": 1, "j": "not json"}, {"n": 2, "j": [1]}]), call(server, "GET", "/rest/v1/odd"))
    add(server, "cut", [{"n": n} for n in range(1500)], ADMIN)
    for method, body in (("PATCH", {"n": 0}), ("DELETE", None)):
        for more in ("limit=1", "offset=1"):
            said = call(server, method, f"/rest/v1/cut?n=gte.0&{more}", body)
            check(f"{method} with {more} is refused: it would be all of them", refused(said, "bad_filter"), said)
    status, gone = call(server, "DELETE", "/rest/v1/cut?n=gte.0")
    check("DELETE takes them all, and says 1,000 at most", status == 200 and len(gone) == 1000 and call(server, "GET", "/rest/v1/cut") == (200, []), len(gone))
    for _ in range(25):
        add(server, "cut", [{"n": 1, "t": "x" * 10000}] * 5, ADMIN)
    status, gone = call(server, "DELETE", "/rest/v1/cut?n=eq.1")
    check("... and 1 MiB at most", status == 200 and 90 < len(gone) < 110 and call(server, "GET", "/rest/v1/cut") == (200, []), (status, len(gone)))
    said = call(server, "POST", "/rest/v1/cut", raw=b'{"j": {"a": [1, 1e999]}}', admin=ADMIN)
    check("a number without end is refused inside a list too", refused(said, "bad_request") and call(server, "GET", "/rest/v1/cut") == (200, []), said)
    check("two rules whose names would be alike", add(server, "b_in_c", {"a": 1}, ADMIN, "?on_conflict=a")[0] == 201 and add(server, "c_", {"a_in_b": 1}, ADMIN)[0] == 201
          and add(server, "in_c", {"a_in_b": 1}, ADMIN, "?on_conflict=a_in_b")[0] == 201 and add(server, "b_in_in_c", {"a": 1}, ADMIN, "?on_conflict=a")[0] == 201)


def tools(server):
    import before_push
    import sql as tool
    add(server, "tool", [{"n": 1, "t": "\u20ac"}, {"n": 2}], ADMIN)

    def said(*args, admin=ADMIN):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(list(args), connection=(server.url, KEY), admin=admin)
        text = out.getvalue()
        check(f"no key in what it prints ({args[0][:20]}...)", KEY not in text and ADMIN not in text, text)
        return code, text

    code, text = said("select n, t from tool order by n")
    check("the tool asks with a SELECT, a row in each line", code == 0 and [json.loads(line) for line in text.splitlines()] == [{"n": 1, "t": "\u20ac"}, {"n": 2, "t": None}], text)
    code, text = said("delete from tool")
    check("... which changes nothing", code == 1 and "read_only" in text and len(call(server, "GET", "/rest/v1/tool")[1]) == 2, text)
    code, text = said("delete from tool where n = 1", "--run")
    check("... and with --run it does", code == 0 and len(call(server, "GET", "/rest/v1/tool")[1]) == 1, text)
    code, text = said("delete from tool", "--run", admin="")
    check("with no admin key of its own it says how to have one", code == 1 and "--new-admin-key" in text and len(call(server, "GET", "/rest/v1/tool")[1]) == 1, text)
    code, text = said("delete from tool", "--run", admin="other")
    check("... and a wrong one is refused", code == 1 and "not_admin" in text, text)

    import tables as maker

    def made(*args, admin=ADMIN):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = maker.main(list(args), connection=(server.url, KEY), admin=admin)
        text = out.getvalue()
        check(f"no key in what it prints ({' '.join(args)[:30]}...)", KEY not in text and ADMIN not in text, text)
        return code, text

    code, text = made("spots", "name:text", "key:text!", "at:number", "shown:bool", "point:json")
    check("a table is made with its columns", code == 0, text)
    row = {"name": "a", "key": "k", "at": 1.5, "shown": False, "point": [1, 2, 3]}
    check("... and anybody writes in it, and reads the same", add(server, "spots", row)[0] == 201 and bare(call(server, "GET", "/rest/v1/spots")[1][0]) == row, call(server, "GET", "/rest/v1/spots"))
    check("... with the rule that its key is not repeated", bare(add(server, "spots", {"key": "k", "at": 2}, query="?on_conflict=key")[1][0]) == {**row, "at": 2})
    code, text = made("spots", "name:text", "more:number")
    check("the same with one more column adds it, and keeps the rows", code == 0 and bare(call(server, "GET", "/rest/v1/spots")[1][0]) == {**row, "at": 2, "more": None}, text)
    known = tables(server)
    check("... and once more does nothing", made("spots", "name:text", "more:number")[0] == 0 and tables(server) == known)
    for wrong in (("spots", "name:number"), ("spots", "a:word"), ("spots", "a"), ("groups", "a:text"), ("Spots", "a:text"), ("spots", "A:text"), ("spots", "id:number"), ("none",), ("x", 'a"b:text')):
        code, text = made(*wrong)
        check(f"{' '.join(wrong)}: it says why not, and nothing is made", code != 0 and text and tables(server) == known, text)
    code, text = made()
    check("with nothing it lists the tables, with their columns and how many rows", code == 0 and "spots" in text and "point:json" in text and "key:text!" in text and "groups" not in text, text)
    code, text = made("other", "a:text", admin="")
    check("with no admin key it says how to have one", code == 1 and "--new-admin-key" in text and tables(server) == known, text)
    check("git does not see the admin key", subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "relay/admin-key.txt"]).returncode == 0)
    check("... and before_push finds one", any(shape.search("sca_" + "a" * 43) for shape in before_push.SHAPES.values()))


def locations(server):
    """The app's own part (src/helpers/services/locations.py) with the real server."""
    import types

    import tables as maker
    from helpers.atlas.atlas import VERSION, Atlas
    from helpers.atlas.spots import Finder
    from helpers.atlas.calibration import Calibration
    from helpers.core.channels import POINT_CHANNEL
    from helpers.realtime.groups import GroupsApi
    from helpers.services.saved_spots import SavedSpots
    from helpers.services.locations import Locations
    atlas = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [],
                   "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", [6469339219.762925, -3794425469.167467, 0.0]]]})
    reading = {"at": 1798385313.959, "point": (6469915591.204, -3794306578.906, 808551.425), "game": True}

    class Config(dict):
        def set(self, key, value):
            self[key] = value

    class Pc:
        def __init__(self, name, group=None):
            self.config, heard = Config({"realtime.server_url": server.url, "realtime.server_key": KEY}), []
            bus = types.SimpleNamespace(subscribe=lambda channel, one: heard.append(one) if channel == POINT_CHANNEL else None, unsubscribe=lambda _one: None)
            self.spots = SavedSpots(bus, {}, lambda: Finder(atlas), Calibration(), lambda **_how: "")
            self.spots.start()
            self.spots.save()
            heard[0](types.SimpleNamespace(content=reading))
            self.spots.rename(1, f"{name}'s \u00f1 \"spot\", 100%")
            self.shared = Locations(self.config, self.spots, lambda: name)
            if group:
                self.config["realtime.group"] = {"id": group, "name": "x", "private": False}
            self.shared.entered(group or "")
            self.shared.step()

        def share(self):
            self.shared.toggle(1)
            self.shared.step()
            return self.shared.said

        def sees(self):
            self.shared.refresh()
            return sorted(spot.by for spot in self.spots.all if spot.by)

    early = Pc("Early")
    said = early.share()
    check("with no table it is said", said == "Not shared: this server has no place for it", said)
    with contextlib.redirect_stdout(io.StringIO()):
        code = maker.main("locations key:text! name:text body:text planet:text at:number point:json group_id:text owner:text handle:text".split(), connection=(server.url, KEY), admin=ADMIN)
    api = GroupsApi(server.url, KEY)
    member = "0123456789abcdef"
    group = api.create("Shared", False, "", member, "Ana")[0]
    ana, bob, eve = Pc("Ana", group), Pc("Bob", group), Pc("Eve")
    check("the owner's tool makes the table, and a spot is shared", code == 0 and ana.share() == "Shared with your group", ana.shared.said)
    check("who is in the group sees it, and who is not does not", (bob.sees(), eve.sees()) == (["Ana"], []), (bob.sees(), eve.sees()))
    got, own = next(spot for spot in bob.spots.all if spot.by), ana.spots.find(1)
    check("... as it was saved", (got.name, got.body, got.at, got.point) == (own.name, own.body, own.at, own.point), got)
    check("one in Everyone is for all", eve.share() == "Shared with everybody" and (ana.sees(), bob.sees()) == (["Eve"], ["Ana", "Eve"]), (eve.shared.said, ana.sees(), bob.sees()))
    ana.spots.rename(1, "Another")
    ana.shared.renamed(1)
    ana.shared.step()
    check("a new name reaches the others", bob.sees() and "Another" in [spot.name for spot in bob.spots.all], bob.spots.all)
    api.leave(group, member)
    check("the group went, and the next that shares deletes its spots", eve.share() == "No longer shared" and eve.share() == "Shared with everybody"
          and [row["handle"] for row in call(server, "GET", "/rest/v1/locations")[1]] == ["Eve"], call(server, "GET", "/rest/v1/locations"))


def calibration(server):
    import types

    import tables as maker
    from helpers.atlas.atlas import VERSION, Atlas
    from helpers.atlas.calibration import Calibration, Measure
    from helpers.services.calibration_sync import CalibrationSync
    from helpers.services.server_tables import ServerTables
    with contextlib.redirect_stdout(io.StringIO()):
        code = maker.main("calibration key:text! body:text place:text degrees:number at:number error:number hand:bool build:text".split(), connection=(server.url, KEY), admin=ADMIN)
    atlas = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [],
                   "bodies": [["Stanton2b", "Daymar", "stanton", 295.0, 2.48, None, "", [1.0e10, 2.0e10, 0.0]]]})
    now = types.SimpleNamespace(at=time.time())

    def pc():
        known = Calibration()
        known.atlas(atlas)
        return known, CalibrationSync(known, ServerTables({"realtime.server_url": server.url, "realtime.server_key": KEY}), clock=lambda: now.at)
    (ana, sends), (bob, hears) = pc(), pc()
    ana.learn(Measure("Stanton2b", "Caf\u00e9 \"1\"", 77.25, now.at, 0.1, False, "9", True))
    sends.step()
    hears.step()
    check("what one measures the other knows", code == 0 and bob.of("Stanton2b") is not None and bob.of("Stanton2b")[:2] == (77.25, now.at), bob.of("Stanton2b"))
    bob.learn(Measure("Stanton2b", "Caf\u00e9 \"1\"", 77.25, now.at, 0.1, True, "9", True))
    hears.step()
    now.at += 1801
    sends.step()
    rows = call(server, "GET", "/rest/v1/calibration")[1]
    check("what is said by hand is a row beside it, and makes it exact for all", [row["hand"] for row in rows] == [False, True] and ana.of("Stanton2b").rough is False, rows)


def no_admin(server):
    for key in (KEY, "", "undefined", "null"):
        check(f"nobody is the admin of a server with no key for it ({key!r})", refused(add(server, "turns", {"n": 1}, key), "no_table"))
        check("... nor runs SQL that changes things", call(server, "POST", "/rest/v1/rpc/sql_run", {"query": "select 1"}, admin=key)[0] == 401)
    check("... but a SELECT is answered", call(server, "POST", "/rest/v1/rpc/sql_read", {"query": "select 1 as a"}) == (200, [{"a": 1}]))


def run(name, cases, **worker_vars):
    print(f"\n==== {name}", flush=True)
    server = Server(**worker_vars)
    try:
        if not server.ready():
            check(f"the relay starts ({name})", False, server.said())
            return
        for title, body in cases:
            section(title, body, server)
        log = server.said(whole=True)
        check(f"its log says no key nor what was kept ({name})", ADMIN not in log.replace("RELAY_ADMIN_KEY", "") and "Goner" not in log, log[-600:])
    finally:
        server.stop()


def main():
    run("with an admin key", [("rows", rows), ("filters", filters), ("on conflict", conflicts), ("bounds", bounds), ("sql", sql), ("what the review found", reviewed), ("tools", tools), ("shared spots", locations), ("calibration", calibration)], RELAY_ADMIN_KEY=ADMIN)
    run("with none", [("no admin", no_admin)])
    run("with the players' for both", [("no admin", no_admin)], RELAY_ADMIN_KEY=KEY)
    print("\nFAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
