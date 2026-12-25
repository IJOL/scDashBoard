r"""Tests for tools/supabase_setup.py, the Supabase install and update script.

Run from the project root:  .venv\Scripts\python.exe tests\test_supabase_setup.py

Never touches a real project: every CLI call goes to a fake runner that
records it and answers with canned output.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import supabase_setup  # noqa: E402
from supabase_setup import (  # noqa: E402
    CLI,
    parse_rows,
    prompt_values,
    publishable_key,
    read_shared,
    upsert_sql,
)

from helpers.core.shared_config import shared_defaults  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def raises_value_error(fn, needle=None):
    try:
        fn()
    except ValueError as exc:
        return needle is None or needle in str(exc)
    return False


class FakeRunner:
    """Stands in for subprocess.run. `script` maps an args prefix to (rc, stdout).

    Records every call as the args after CLI joined by spaces; for --file
    calls it also records the file's content (the file is deleted after).
    """

    def __init__(self, script, link_creates=None):
        self.script = script
        self.calls = []
        self.files = []
        self.kwargs = []
        self.link_creates = link_creates

    def __call__(self, cmd, **kwargs):
        args = list(cmd[len(CLI):])
        self.kwargs.append(kwargs)
        joined = " ".join(args)
        self.calls.append(joined)
        if "--file" in args:
            self.files.append(Path(args[args.index("--file") + 1]).read_text(encoding="utf-8"))
        if args[:1] == ["link"] and self.link_creates is not None:
            self.link_creates.parent.mkdir(parents=True, exist_ok=True)
            self.link_creates.write_text("abcdefghijklmnopqrst\n", encoding="utf-8")
        for prefix, (rc, out) in self.script.items():
            if joined.startswith(prefix):
                return subprocess.CompletedProcess(cmd, rc, out, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def called(runner, prefix):
    return any(c.startswith(prefix) for c in runner.calls)


TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
DEFAULTS = shared_defaults(TEMPLATE)
QUERY = "db query --remote --read-only --output-format json"
KEYS_JSON = json.dumps([{"name": "anon", "api_key": "eyJhbGciOiJIUzI1NiJ9.e30.x"},
                        {"name": "default", "type": "publishable", "api_key": "sb_publishable_abc"}])


def base_script(rows=None, push_rc=0, logged_in=True):
    rows = rows if rows is not None else [{"key": "realtime.channel", "value": json.dumps("group")}]
    return {
        "projects list": (0 if logged_in else 1, "[]"),
        "db push --remote": (push_rc, ""),
        QUERY: (0, json.dumps(rows)),
        "db advisors --remote": (0, ""),
        "projects api-keys": (0, KEYS_JSON),
    }


def run_main(runner, answers, root):
    said = []
    answers = iter(answers)
    code = supabase_setup.main(runner=runner, ask=lambda _p: next(answers, ""),
                               say=lambda *a: said.append(" ".join(str(x) for x in a)),
                               root=root, which=lambda _n: "npx")
    return code, "\n".join(said)


def linked_root(tmp, name):
    root = Path(tmp) / name
    ref = root / "supabase" / ".temp" / "project-ref"
    ref.parent.mkdir(parents=True)
    ref.write_text("abcdefghijklmnopqrst\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "config.json.template").write_text(json.dumps(TEMPLATE), encoding="utf-8")
    return root


# 1. parsing the CLI's JSON (Review Focus 1: shape unverified) ------------------

check("rows from a bare list", parse_rows('[{"key":"a","value":1}]') == [{"key": "a", "value": 1}])
check("rows from a wrapper", parse_rows('{"rows":[{"key":"a","value":1}]}') == [{"key": "a", "value": 1}])
check("rows from a data wrapper", parse_rows('{"data":[{"k":1}]}') == [{"k": 1}])
check("unknown shape raises with the raw text", raises_value_error(lambda: parse_rows('{"weird":1}'), "weird"))
check("non-JSON raises with the raw text", raises_value_error(lambda: parse_rows("oops not json"), "oops"))

reader = FakeRunner({QUERY: (0, json.dumps([{"key": "realtime.channel", "value": '"g"'},
                                            {"key": "realtime.broadcast_interval_s", "value": "2.5"}]))})
check("read_shared decodes the JSON text of each value",
      read_shared(reader) == {"realtime.channel": "g", "realtime.broadcast_interval_s": 2.5})
check("read_shared asks for value::text, read-only",
      reader.calls and reader.calls[0].startswith(QUERY) and "value::text" in reader.calls[0])

# 2. prompts ------------------------------------------------------------------

FULL = {**DEFAULTS, "realtime.channel": "g"}  # a table holding all five keys
answers = iter(["", "", "fast", "0", "nan", "2", "", ""])  # keep, keep, bad, 0, nan, then 2, keep, keep
asked = []
changed = prompt_values(FULL, DEFAULTS, ask=lambda p: (asked.append(p), next(answers))[1], say=lambda *_: None)
check("Enter keeps, bad, zero and non-finite input re-ask, typed value parsed",
      changed == {"realtime.broadcast_interval_s": 2.0}, repr(changed))
check("the prompt shows the current value",
      "g" in asked[0] and DEFAULTS["realtime.event"] in asked[1])
same = prompt_values(FULL, DEFAULTS, ask=lambda _p: str(DEFAULTS["realtime.stale_after_s"])
                     if "stale" in _p else "", say=lambda *_: None)
check("typing the same value is not a change", same == {})
# Final review: on a fresh table, Enter must still store the shown default,
# or the group never gets shared values.
fresh_values = prompt_values({}, DEFAULTS, ask=lambda _p: "", say=lambda *_: None)
check("a fresh table plus Enter everywhere stores all five defaults",
      fresh_values == DEFAULTS, repr(fresh_values))
bad_stored = prompt_values({**FULL, "realtime.stale_after_s": "x"}, DEFAULTS, ask=lambda _p: "", say=lambda *_: None)
check("a stored value of the wrong type is rewritten on Enter",
      bad_stored == {"realtime.stale_after_s": DEFAULTS["realtime.stale_after_s"]}, repr(bad_stored))

# 3. the upsert SQL (Review Focus 5) --------------------------------------------

sql = upsert_sql({"realtime.channel": "o'neil-ñ\\x"})
check("quote doubled, non-ASCII kept, backslash kept",
      "'\"o''neil-ñ\\\\x\"'::jsonb" in sql and "on conflict (key) do update" in sql, sql)
check("round trip of the stored JSON",
      json.loads(sql.split("'realtime.channel', '")[1].split("'::jsonb")[0].replace("''", "'")) == "o'neil-ñ\\x")
check("foreign key refused", raises_value_error(lambda: upsert_sql({"x.y": 1})))

# 4. keys -----------------------------------------------------------------------

runner_with_keys = FakeRunner({"projects api-keys": (0, KEYS_JSON)})
check("publishable key picked, secrets never requested",
      publishable_key(runner_with_keys) == "sb_publishable_abc"
      and not any("--reveal" in c for c in runner_with_keys.calls))
check("no publishable key gives none",
      publishable_key(FakeRunner({"projects api-keys": (0, "[]")})) is None)
# The shape CLI 3.7.0 really prints (seen 2026-12-19, values replaced): the
# list sits under "keys", and the legacy service_role key comes in full even
# without --reveal, so only the publishable one may ever be returned.
REAL_SHAPE = json.dumps({
    "keys": [
        {"api_key": "eyJfake.anon.sig", "id": "anon", "type": "legacy", "name": "anon"},
        {"api_key": "eyJfake.service.sig", "id": "service_role", "type": "legacy", "name": "service_role"},
        {"api_key": "sb_publishable_realshape0123456789abcdef", "id": "a517", "type": "publishable",
         "prefix": "sb_publishable_realsh", "name": "default"},
        {"api_key": "sb_secret_masked", "id": "22f0", "type": "secret", "name": "default"},
    ],
    "message": "", "target": {"kind": "linked", "project_ref": "abcdefghijklmnopqrst"},
})
check("rows from the real api-keys wrapper (keys)", len(parse_rows(REAL_SHAPE)) == 4)
check("the real api-keys output yields the full publishable key, never a legacy one",
      publishable_key(FakeRunner({"projects api-keys": (0, REAL_SHAPE)}))
      == "sb_publishable_realshape0123456789abcdef")

# 5. the whole run ----------------------------------------------------------------

with tempfile.TemporaryDirectory() as tmp:
    full_run = FakeRunner(base_script())
    code, output = run_main(full_run, ["", "", "5", "", ""], linked_root(tmp, "full"))
    check("a full run succeeds", code == 0, output)
    check("login and link skipped when done", not called(full_run, "login") and not called(full_run, "link"))
    check("db push never gets --yes",
          any(c.startswith("db push --remote") for c in full_run.calls)
          and not any(c.startswith("db push") and "--yes" in c for c in full_run.calls))
    check("no CLI argument carries user input (the upsert goes by file)",
          not any("insert into" in c for c in full_run.calls)
          and full_run.files and "insert into public.config" in full_run.files[0]
          and '\'realtime.broadcast_interval_s\', \'5.0\'::jsonb' in full_run.files[0], repr(full_run.files))
    check("the upsert file is removed afterwards",
          not list((Path(tmp) / "full" / "supabase" / ".temp").glob("*.sql")))
    check("advisors check security",
          any(c.startswith("db advisors --remote --type security") for c in full_run.calls))
    # the two lines participants copy from Discord into PASTE CONNECTION
    lines = output.splitlines()
    url = "https://abcdefghijklmnopqrst.supabase.co"
    at = lines.index(url) if url in lines else -1
    check("the end prints the URL alone on its line, the key alone on the next",
          at > 0 and at + 1 < len(lines) and lines[at + 1] == "sb_publishable_abc", lines[-4:])
    check("a line above them says to post them in the group's Discord",
          at > 0 and lines[at - 1].startswith("Post these two lines in the group's Discord"), lines[-4:])
    from helpers.realtime.connection import parse_connection
    check("PASTE CONNECTION reads those two lines",
          at > 0 and parse_connection("\n".join(lines[at - 1:at + 2])) == (url, "sb_publishable_abc"))
    check("no secret key ever printed", "eyJhbGciOiJIUzI1NiJ9" not in output)

    all_rows = [{"key": k, "value": json.dumps(v)} for k, v in DEFAULTS.items()]
    keep_all_run = FakeRunner(base_script(rows=all_rows))
    code, _ = run_main(keep_all_run, [], linked_root(tmp, "keep"))
    check("unchanged values send no upsert", code == 0 and not keep_all_run.files
          and not any("--file" in c for c in keep_all_run.calls))

    # Final review: an exported SUPABASE_YES would skip the CLI's confirmation
    # and SUPABASE_PROJECT_ID would retarget it; neither may reach the CLI.
    import os
    os.environ["SUPABASE_YES"] = "1"
    os.environ["SUPABASE_PROJECT_ID"] = "otherprojectrefxxxxx"
    try:
        env_run = FakeRunner(base_script(rows=all_rows))
        run_main(env_run, [], linked_root(tmp, "env"))
    finally:
        del os.environ["SUPABASE_YES"], os.environ["SUPABASE_PROJECT_ID"]
    check("SUPABASE_YES and SUPABASE_PROJECT_ID never reach the CLI",
          env_run.kwargs and all(kw.get("env") is not None and "SUPABASE_YES" not in kw["env"]
                                 and "SUPABASE_PROJECT_ID" not in kw["env"] for kw in env_run.kwargs))

    failing_push = FakeRunner(base_script(push_rc=1))
    code, output = run_main(failing_push, [], linked_root(tmp, "push"))
    check("a failed db push stops with exit 1 before any query",
          code == 1 and not called(failing_push, QUERY))

    fresh_root = Path(tmp) / "fresh"
    (fresh_root / "src").mkdir(parents=True)
    (fresh_root / "src" / "config.json.template").write_text(json.dumps(TEMPLATE), encoding="utf-8")
    fresh = FakeRunner(base_script(logged_in=False),
                       link_creates=fresh_root / "supabase" / ".temp" / "project-ref")
    code, _ = run_main(fresh, [], fresh_root)
    check("not logged in and not linked: login then link, interactively",
          code == 0 and called(fresh, "login") and called(fresh, "link")
          and fresh.calls.index("login") < fresh.calls.index("link"))
    check("interactive steps keep the terminal (no captured output)",
          all(not kw.get("capture_output") for c, kw in zip(fresh.calls, fresh.kwargs)
              if c in ("login", "link") or c.startswith("db push")))

    unlinked_root = Path(tmp) / "unlinked"
    (unlinked_root / "src").mkdir(parents=True)
    (unlinked_root / "src" / "config.json.template").write_text(json.dumps(TEMPLATE), encoding="utf-8")
    code, _ = run_main(FakeRunner(base_script()), [], unlinked_root)
    check("a link that leaves no project ref stops with exit 1", code == 1)

    code, output = (supabase_setup.main(runner=FakeRunner({}), ask=lambda _p: "", say=lambda *a: None,
                                        root=Path(tmp), which=lambda _n: None), "")
    check("no npx stops with exit 1", code == 1)

# 6. the migration keeps the table read-only for clients -----------------------
# It cannot run here (no Docker); this guards its security-relevant lines.

# These checks are about the config table's own migration: the groups
# migration needs security definer functions by design (checked below).
MIGRATIONS = ROOT / "supabase" / "migrations"
schema = (MIGRATIONS / "20261219000000_shared_config.sql").read_text(encoding="utf-8").lower()
check("a migration creates public.config", "create table public.config" in schema)
check("row level security is on", "alter table public.config enable row level security" in schema)
check("clients may only select",
      "for select to anon, authenticated" in schema
      and not any(f"for {verb}" in schema for verb in ("insert", "update", "delete", "all")))
check("client roles lose every write privilege",
      "revoke insert, update, delete, truncate on public.config from anon, authenticated" in schema)
check("no SQL runner or write grant",
      "security definer" not in schema and "run_sql" not in schema
      and not any(f"grant {verb}" in schema for verb in ("insert", "update", "delete", "truncate", "all")))
# Final review: with auto-expose of new tables off, anon reads nothing
# without an explicit grant.
check("select is granted explicitly to the client roles",
      "grant select on public.config to anon, authenticated" in schema)

# 7. the groups migration: clients reach the groups only through functions -----
# It cannot run here either; the live check against the project covers what it
# does. These lines guard who may do what.

GROUPS_SQL = MIGRATIONS / "20261222000000_groups.sql"
check("a groups migration exists", GROUPS_SQL.is_file())
groups = GROUPS_SQL.read_text(encoding="utf-8").lower() if GROUPS_SQL.is_file() else ""
CLIENT_FUNCTIONS = ("groups_list", "groups_create", "groups_join", "groups_heartbeat", "groups_leave",
                    "groups_delete")
ALL_FUNCTIONS = CLIENT_FUNCTIONS + ("_groups_move",)
check("both tables are created with row level security on",
      all(line in groups for line in ("create table public.groups", "create table public.group_members",
                                      "alter table public.groups enable row level security",
                                      "alter table public.group_members enable row level security")))
grant_lines = [line.strip() for line in groups.splitlines() if line.strip().startswith("grant ")]
# the tables as whole words: "public.groups_list(" is a function, not the table
TABLE_WORD = re.compile(r"public\.(groups|group_members)\b")
check("clients get nothing on the tables",
      "revoke all on public.groups, public.group_members from anon, authenticated" in groups
      and not any(TABLE_WORD.search(line) for line in grant_lines)
      and "create policy" not in groups, grant_lines)
check("every function is security definer with an empty search_path",
      all(f"create or replace function public.{name}(" in groups for name in ALL_FUNCTIONS)
      and groups.count("create or replace function") == groups.count("security definer")
      == groups.count("set search_path = ''") == len(ALL_FUNCTIONS),
      (groups.count("create or replace function"), groups.count("security definer"),
       groups.count("set search_path = ''")))


def _statement(text, start):
    """The statement that begins with `start`, up to its semicolon ('' if absent)."""
    at = text.find(start)
    return text[at:text.find(";", at)] if at != -1 else ""


check("execution is revoked from public and granted to the client roles only",
      all("from public" in _statement(groups, f"revoke execute on function public.{name}(")
          for name in ALL_FUNCTIONS)
      and all("to anon, authenticated" in _statement(groups, f"grant execute on function public.{name}(")
              for name in CLIENT_FUNCTIONS)
      and "grant execute on function public._groups_move" not in groups)
check("passwords are hashed with bcrypt, never stored as given",
      "extensions.crypt(" in groups and "extensions.gen_salt('bf')" in groups)
check("the private channel is a digest of id and password",
      "extensions.digest(" in groups and "'grp-'" in groups)
CODES = ("bad_name", "name_taken", "short_password", "bad_member", "too_many_groups", "no_group",
         "wrong_password", "not_owner", "permanent")
check("every error code the client knows is raised", all(f"'{code}'" in groups for code in CODES),
      [code for code in CODES if f"'{code}'" not in groups])
def _function_body(text, name):
    """From `create or replace function public.<name>(` to the end of its body."""
    at = text.find(f"create or replace function public.{name}(")
    end = text.find("$$;", at)
    return text[at:end] if at != -1 and end != -1 else ""


# Final review: a heartbeat still on its way after a JOIN or CREATE must not
# pull the member back into the old group, nor put anybody into a group.
beat = _function_body(groups, "groups_heartbeat")
check("the heartbeat only renews a member already in the group",
      beat and "_groups_move" not in beat and "update public.group_members" in beat
      and "insert into" not in beat and "return null" in beat, beat[-400:])
check("the permanent group is Everyone",
      "'everyone'" in groups and "'everyone'" in _statement(groups, "insert into public.groups")
      and "permanent" in _statement(groups, "insert into public.groups"))

# 8. a JOIN prunes first, and LEAVE reads no group as Everyone -----------------
# User decision 2026-12-22: Quit leaves the group, and a JOIN first drops the
# members silent for 30 s, so a member coming back never revives a dead group.

PRUNE_SQL = MIGRATIONS / "20261222100000_groups_join_prunes.sql"
check("a migration makes JOIN prune first", PRUNE_SQL.is_file())
prune = PRUNE_SQL.read_text(encoding="utf-8").lower() if PRUNE_SQL.is_file() else ""
join = _function_body(prune, "groups_join")
lookup = join.find("select * into v_group")
check("the JOIN drops members silent for 30 s, then empty groups, before it looks the group up",
      bool(join) and "where gm.last_seen < now() - interval '30 seconds'" in join
      and -1 < join.find("delete from public.group_members") < lookup
      and -1 < join.find("delete from public.groups") < lookup
      and "not g.permanent" in join[:lookup], join[:700])
check("the JOIN keeps its checks and its channels",
      all(part in join for part in ("'bad_member'", "'no_group'", "'wrong_password'", "extensions.crypt(",
                                    "extensions.digest(", "public._groups_move(")))
leave = _function_body(prune, "groups_leave")
check("LEAVE with no group leaves Everyone, as JOIN and the heartbeat read it",
      bool(leave) and "p_group is null" in leave and "g.permanent" in leave, leave[-500:])
REPLACED = ("groups_join", "groups_leave")
prune_grants = [line.strip() for line in prune.splitlines() if line.strip().startswith("grant ")]
check("the replaced functions stay security definer, empty search_path, granted to the client roles only",
      prune.count("create or replace function") == prune.count("security definer")
      == prune.count("set search_path = ''") == len(REPLACED)
      and all("from public" in _statement(prune, f"revoke execute on function public.{name}(") for name in REPLACED)
      and all("to anon, authenticated" in _statement(prune, f"grant execute on function public.{name}(")
              for name in REPLACED)
      and "create table" not in prune and not any(TABLE_WORD.search(line) for line in prune_grants), prune_grants)

# 9. groups made for orders ----------------------------------------------------
# User, 2026-12-25: the creator of such a group presses an action and every member's game
# does it. What the functions do is tried on a Postgres of our own before the project's.

ORDERS_SQL = MIGRATIONS / "20261226000000_orders_groups.sql"
check("a migration makes groups for orders", ORDERS_SQL.is_file())
orders = ORDERS_SQL.read_text(encoding="utf-8").lower() if ORDERS_SQL.is_file() else ""
MADE = ("groups_list", "groups_create", "groups_orders_key", "groups_clock")
check("the key that checks an order is kept with the group, and only a key is",
      "alter table public.groups add column orders_key text" in orders and "check (orders_key ~ '^[a-za-z0-9+/]{43}=$')" in orders, orders[:900])
check("the two that change are made again, for `create or replace` cannot change what they give",
      "drop function public.groups_list()" in orders and "drop function public.groups_create(text, boolean, text, text, text)" in orders)
create = orders[orders.find("create function public.groups_create("):]
create = create[:create.find("$$;")]
check("an app older than this calls CREATE as before: its five arguments keep their names, and the new one has a default",
      all(name in create[:create.find("returns")] for name in ("p_name text", "p_private boolean", "p_password text", "p_member text", "p_handle text", "p_orders_key text default null")),
      create[:400])
check("... and CREATE keeps its checks", all(f"'{code}'" in create for code in ("bad_name", "name_taken", "short_password", "bad_member", "too_many_groups", "bad_orders_key"))
      and "extensions.crypt(" in create and "extensions.digest(" in create and "public._groups_move(" in create)
listed = orders[orders.find("create function public.groups_list("):]
listed = listed[:listed.find("$$;")]
check("the list says which ones take orders, and gives no key", "orders boolean" in listed and "g.orders_key is not null" in listed
      and "orders_key text" not in listed and "interval '30 seconds'" in listed, listed[:400])
check("every function stays security definer with an empty search_path, granted to the client roles only",
      orders.count("create function public.") == orders.count("security definer") == orders.count("set search_path = ''") == len(MADE)
      and all("from public" in _statement(orders, f"revoke execute on function public.{name}(") for name in MADE)
      and all("to anon, authenticated" in _statement(orders, f"grant execute on function public.{name}(") for name in MADE)
      and not any(TABLE_WORD.search(line) for line in orders.splitlines() if line.strip().startswith("grant ")),
      (orders.count("create function public."), orders.count("security definer")))
check("the clock is the time it is, not the one at which the call began", "clock_timestamp()" in orders)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
