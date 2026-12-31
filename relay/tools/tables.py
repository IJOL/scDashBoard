"""The tables of the published relay: which there are, and making one.

usage: tables.py                                           the tables, with their columns and rows
       tables.py turns body:text! degrees:number at:number rough:bool

A column is its name and what it is of: text, number, bool, or json for a list or an object. With "!" it is not
repeated, and rows can be sent with ?on_conflict=body. Of a table that is there, the columns that it has not are added,
and nothing is lost. Every table has besides `id` and `updated_at`, the server's. To delete one:
sql.py "drop table turns" --run. Making takes the owner's key, as sql.py.
"""
import re
import sys

from sql import RELAY, ask

NAME = re.compile(r"(?!sqlite)[a-z][a-z0-9_]{0,47}")
COLUMN = re.compile(r"(?P<name>[^:]+):(?P<kind>text|number|bool|json)(?P<one>!?)")
THEIRS = ("groups", "members", "config", "rpc")  # the relay's own (relay/src/tables.js)

COLUMNS = """select t.name as "table", c.name as "column", c.type as kind,
  exists (select 1 from pragma_index_list(t.name) l, pragma_index_info(l.name) i where l."unique" = 1 and i.name = c.name) as one
  from sqlite_master t, pragma_table_info(t.name) c where t.type = 'table' and t.name not in ('groups', 'members') and substr(t.name, 1, 1) <> '_'
  and t.name not like 'sqlite%' order by t.name, c.cid"""


def wanted(table, columns):
    """[(name, kind, whether it is not repeated)]; ValueError says what is wrong."""
    if not NAME.fullmatch(table) or table in THEIRS:
        raise ValueError(f"no table can be called {table}: small letters, digits and _, 48 at most")
    if not columns:
        raise ValueError("a table takes some column, as name:text")
    out = []
    for text in columns:
        found = COLUMN.fullmatch(text)
        if found is None:
            raise ValueError(f"{text}: a column is as name:text, of text, number, bool or json")
        if not NAME.fullmatch(found["name"]) or found["name"] in ("id", "updated_at"):
            raise ValueError(f"no column can be called {found['name']}")
        out.append((found["name"], found["kind"], bool(found["one"])))
    return out


def making(table, columns, there):
    """The SQL that is missing; `there` is {column: (kind, whether it is not repeated)}, {} for no table."""
    steps = [] if there else [f'create table "{table}" (id integer primary key, updated_at integer)']
    for name, kind, one in columns:
        has, already = there.get(name, (None, False))
        if has is None:
            steps.append(f'alter table "{table}" add column "{name}" {kind}')
        elif has != kind:
            raise ValueError(f"{name} is of {has} already, and that does not change")
        if one and not already:
            steps.append(f'create unique index "one_{table}.{name}" on "{table}" ("{name}")')
    return "; ".join(steps)


def main(args, connection=None, admin=None):
    try:
        columns = wanted(args[0], args[1:]) if args else []
    except ValueError as why:
        print(why)
        return 2
    url, key = connection or (RELAY / "connection.txt").read_text(encoding="utf-8").split()
    status, said = ask(url, key, COLUMNS)
    if status != 200:
        print(f"refused ({status}): {said.get('message')}")
        return 1
    tables = {}
    for row in said:
        tables.setdefault(row["table"], {})[row["column"]] = (row["kind"].lower(), bool(row["one"]))
    if not args:
        for table, has in tables.items():
            status, count = ask(url, key, f'select count(*) as n from "{table}"')
            print(f"{table} ({count[0]['n'] if status == 200 else '?'} rows): " + " ".join(f"{name}:{kind}{'!' * one}" for name, (kind, one) in has.items() if name not in ("id", "updated_at")))
        if not tables:
            print("there are no tables yet")
        return 0
    try:
        query = making(args[0], columns, tables.get(args[0], {}))
    except ValueError as why:
        print(why)
        return 2
    if not query:
        print(f"{args[0]} is like that already")
        return 0
    if admin is None:
        file = RELAY / "admin-key.txt"
        admin = file.read_text(encoding="utf-8").strip() if file.is_file() else ""
    if not admin:
        print("there is no relay/admin-key.txt: publish.py <commit> --new-admin-key makes it")
        return 1
    status, said = ask(url, key, query, admin)
    print(f"{args[0]}: made" if status == 200 else f"refused ({status}): {said.get('message')}")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
