# Tables in the server that make themselves: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** our relay keeps rows in tables that nobody made before, and answers SQL: `SELECT` for whoever has the connection, the rest for the owner.

**Architecture:** a second Durable Object class, `Tables`, with its own SQLite database, in `relay/src/tables.js`. The Worker's door in `relay/src/index.js` sends it `/rest/v1/<table>` and the two calls of SQL. `Hub`, with the groups and the live channels, is not touched.

**Tech stack:** plain JavaScript modules on Cloudflare Workers with SQLite Durable Objects; the checks in Python 3.12, against wrangler on this PC.

**Spec:** `docs/superpowers/specs/2026-12-31-server-tables-design.md`

## Global constraints

- Names of tables and columns: `^[a-z][a-z0-9_]{0,47}$`, never starting with `sqlite`, and always quoted in the SQL. `config` and `rpc` are not tables.
- 50 tables, 40 columns (the server's two apart), 10,000 rows in a table, 65,536 bytes in a call, 1,000 rows and 1 MiB in an answer.
- Columns of the server's: `id` (integer primary key) and `updated_at` (ms of the server).
- A refusal has the shape of `refusalReply(code)` in `index.js`: 400, with the code as its message.
- Values go as bound parameters, never inside the text of the SQL. An object takes at most 100 in one statement.
- Nothing is logged but counts: no key, no row, no query.
- No step touches the published server. Publishing is asked to the user, apart.
- Commits in English. Run Python with `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe`; `npm ci` in this worktree's `relay/` once, and no link to another `node_modules`.

## Review focus

1. A column whose first value is null: it is not made until a value says its kind, and until then it is not in the rows. (Task 1)
2. A table or column called as a word of SQL (`order`, `group`, `select`): it works as any other. (Task 1)
3. A list in which one row is refused: none of it is kept, nor the table or columns that it would have made. (Task 1)
4. A filter with a value of odd letters (`'`, `"`, `%`, a comma inside `in`): it is a value, and never SQL. (Task 2)
5. A table that is full: changing its rows with `on_conflict` still works, and only new ones are refused. (Task 2)

---

### Task 1: Rows are kept, and read back the same

**Files:**
- Create: `relay/src/tables.js`, `relay/tests/check_tables.py`
- Modify: `relay/src/index.js` (the Worker's `fetch`; `readCapped`, `jsonReply`, `refusalReply` and `notFoundReply` go to a new `relay/src/answers.js`, that both import), `relay/wrangler.jsonc`, `relay/tests/local_server.py`

**Interfaces:**
- Produces: `export class Tables extends DurableObject`, with `fetch(request)`; the binding `TABLES`, migration `{"tag": "v2", "new_sqlite_classes": ["Tables"]}`, and one object, `idFromName("tables")`.
- Produces: in `tables.js`, `kindOf(value) -> "text" | "number" | "bool" | "json" | null`; the kind is the declared type of the column, so nothing else has to remember it.
- Produces: `Server.again()` in `local_server.py`: stops the process and starts it with the same store.
- Produces: in `check_tables.py`, `call(server, method, path, body=None, admin=None) -> (status, answer)`, and `check`/`section` as in `check_groups.py`.

- [ ] **Step 1: Write the failing checks** in `check_tables.py`, section "rows":

```python
row = {"body": "Pyro4", "degrees": 224.174164, "at": 1798668216771, "rough": False, "place": "Goner's Deal ñ", "more": {"a": [1, None, "x"]}}
status, made = call(server, "POST", "/rest/v1/turns", row)
check("a row in a table that did not exist is kept", status == 201 and len(made) == 1, (status, made))
status, read = call(server, "GET", "/rest/v1/turns")
check("... and read back the same", status == 200 and {k: v for k, v in read[0].items() if k not in ("id", "updated_at")} == row, read)
check("... with a number and a time of the server's", read[0]["id"] == 1 and abs(read[0]["updated_at"] - time.time() * 1000) < 10000, read)
server.again()
check("it is there after the server starts again", call(server, "GET", "/rest/v1/turns") == (200, read))
```

  Also, each with its own `check`:
  - a second `POST` with a new column `build` keeps it, and the first row reads `build: None`
  - a list of two rows gives two, in its order
  - `{"order": 1, "group": "a"}` in a table called `select` is kept and read
  - `{"a": None, "b": 1}`: the row reads `b` and has no `a`; a later `{"a": "x"}` makes `a` of text
  - `"7"` in a column of numbers → `(400, …"bad_kind")`; `[good, bad]` keeps neither, and in a new table leaves no table
  - `GET` of a table that does not exist → `(200, [])`, and it still does not exist
  - `id` or `updated_at` in the body → `reserved`; `Turns`, `_x`, `sqlite_a`, 49 letters → `bad_name`; `{}`, `[]`, `7`, text that is not JSON → `bad_request`
  - 41 columns → `too_many_columns`; a table number 51 → `too_many_tables`; 65,537 bytes → 413
  - `POST /rest/v1/config` → 404, and its `GET` answers the shared settings; no key → 401

- [ ] **Step 2: Run them:** `…python.exe relay\tests\check_tables.py`. Expected: `FAIL a row in a table that did not exist is kept`, with 404.
- [ ] **Step 3: Write it.** Each `POST` is one `ctx.storage.transactionSync`, that a refusal undoes whole. The answer is 201 with the rows as they were kept. How many tables there are comes from `sqlite_master` with no name that starts with `_` or `sqlite`.
- [ ] **Step 4: Run them again.** Expected: `FAILURES: none`. Run `check_groups.py` and `check_relay.py` too, at the same time. Expected: the same.
- [ ] **Step 5: Commit:** `The server keeps rows in tables that make themselves`

### Task 2: Filter, change and delete

**Files:**
- Modify: `relay/src/tables.js`
- Test: `relay/tests/check_tables.py`

**Interfaces:**
- Consumes: `Tables`, `call`.
- Produces: `parseQuery(searchParams, columns) -> {where, values, select, order, limit, offset, conflict}`, exported from `tables.js`.

- [ ] **Step 1: Write the failing checks,** section "filters", over `[{"n": 1, "t": "a"}, {"n": 2, "t": "b,c"}, {"n": 3, "t": "it's \"100%\""}, {"n": 4}]` in table `f`:

```python
def got(query):
    status, rows = call(server, "GET", "/rest/v1/f?" + query)
    return [row["n"] for row in rows] if status == 200 else rows["message"]

for query, want in (("n=eq.2", [2]), ("n=neq.2", [1, 3, 4]), ("n=gt.2", [3, 4]), ("n=gte.2", [2, 3, 4]), ("n=lt.2", [1]), ("n=lte.2", [1, 2]),
                    ("n=in.(1,3)", [1, 3]), ('t=in.("b,c",a)', [1, 2]), ("t=is.null", [4]), ("n=gt.1&n=lt.4", [2, 3]),
                    ("t=eq." + quote("it's \"100%\""), [3]), ("order=n.desc", [4, 3, 2, 1]), ("order=n&limit=2&offset=1", [2, 3]),
                    ("nothing=eq.1", []), ("n=like.1", "bad_filter"), ("n=2", "bad_filter"), ("limit=-1", "bad_filter")):
    check(f"filter {query}", got(query) == want, got(query))
```

  Also:
  - `select=n` gives only `n`; `eq.true` finds a column of true and false
  - `POST ?on_conflict=body` twice with the same `body` leaves one row, the same `id` and a later `updated_at`; a column that the second does not bring stays as it was
  - `on_conflict` with repeated values already → `not_unique`; a row without that column → `bad_request`
  - `PATCH ?n=eq.2 {"t": "z"}` changes that one, and answers it; `DELETE ?n=eq.2` answers it, and it is gone
  - `PATCH` and `DELETE` with no filter → `no_filter`, also with only `limit` or a column that does not exist, and all rows are there
  - `PATCH` and `DELETE` of a table that does not exist → `(200, [])`
  - filled up to 10,000 with `sql_run` once Task 3 has it: a new row → `table_full`, and one that `on_conflict` changes is changed

- [ ] **Step 2: Run them.** Expected: `FAIL filter n=eq.2`.
- [ ] **Step 3: Write it.** With no `order`, by `id`. `neq` does find the rows with null, unlike PostgREST: the checks above say so (SQL: `is not`). Look at how full a table is with `max(id)`, and count its rows only from 10,000 on: counting at each `POST` would spend Cloudflare's quota of rows read. An answer over 1 MiB is refused with `too_long`.
- [ ] **Step 4: Run them again.** Expected: `FAILURES: none`.
- [ ] **Step 5: Commit:** `Filter, change and delete the rows of a table`

### Task 3: SQL

**Files:**
- Modify: `relay/src/tables.js`, `relay/src/index.js`
- Test: `relay/tests/check_tables.py`

**Interfaces:**
- Consumes: `Tables`, `call(…, admin=…)`, which sends `authorization: Bearer <admin>`.
- Produces: `POST /rest/v1/rpc/sql_read` and `…/sql_run`, both `{"query": text}`. The first answers the list of rows; the second, `{"rows": […], "written": n}`.

- [ ] **Step 1: Write the failing checks,** section "sql", with the server started with `RELAY_ADMIN_KEY="test-admin"`:

```python
for trick in ("with x as (select 1) delete from f", "delete from f returning *", "select 1; delete from f", "select 1; drop table f", "create table z (a)",
              "insert into f (n) values (9)", "select 1; commit; delete from f", "pragma user_version = 5"):
    before = call(server, "GET", "/rest/v1/f")
    status, said = call(server, "POST", "/rest/v1/rpc/sql_read", {"query": trick})
    check(f"sql_read refuses: {trick}", status == 400, (status, said))
    check("... and nothing changed", call(server, "GET", "/rest/v1/f") == before and tables(server) == known)
```

  Also:
  - `select count(*) as c from f` gives `[{"c": 4}]`; a wrong query → 400 with what SQLite says
  - a recursive query of 5,000 rows gives 1,000
  - `sql_run` makes a table, and `GET` reads it; two statements of which the second is wrong leave nothing of the first
  - `sql_run` with no admin key, a wrong one, or the players' key → 401; in a server with no `RELAY_ADMIN_KEY`, and in one where it is the same as `RELAY_KEY`, always 401
  - `sqlite_master` has no `groups` nor `members`, though a group was made before
  - while a query of some 3 s runs, ten answers of `groups_list` come in under 0.5 s each

- [ ] **Step 2: Run them.** Expected: `FAIL sql_read refuses…` with 404 in place of 400.
- [ ] **Step 3: Write it.** `sql_read` runs inside `transactionSync` and always throws at the end, so that all is undone; it takes at most 1,000 rows from the cursor, and refuses with `read_only` when `rowsWritten` is not 0. The Worker looks at the admin key before waking the object.
- [ ] **Step 4: Run the four files of checks** (`check_tables`, `check_groups`, `agent_groups`, `check_relay`), at the same time. Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit:** `SELECT for whoever has the connection, and all of SQL for the owner`

### Task 4: The owner's tools, and what is written about it

**Files:**
- Create: `relay/tools/sql.py`
- Modify: `relay/tools/publish.py`, `.gitignore`, `tools/dev/before_push.py`, `relay/README.md`, `docs/TODO.md`
- Test: `relay/tests/check_tables.py`

**Interfaces:**
- Consumes: the two calls of Task 3; `relay/connection.txt`, two lines, address and key.
- Produces: `sql.py "<query>" [--run]`, with the function `ask(url, key, query, admin=None) -> (status, answer)`; `publish.py <commit> --new-admin-key`, that writes `relay/admin-key.txt`, `sca_` and 43 characters.

- [ ] **Step 1: Write the failing checks,** section "tools": `sql.ask` against the server on this PC reads, and with the admin key writes; what it prints for an error has neither key; `git check-ignore relay/admin-key.txt` says yes; the shapes of `before_push.py` find `"sca_" + "a" * 43`.
- [ ] **Step 2: Run them.** Expected: FAIL, for there is no `sql.py`.
- [ ] **Step 3: Write it.** `--new-admin-key` works as `--new-key` does: by the standard input of `wrangler secret put RELAY_ADMIN_KEY`, never printed. Both can go together. `README.md`: the calls, the two keys, what the tables do not protect from.
- [ ] **Step 4: Run the four files of checks and the app's suite** (`tools/dev/run-suite-parallel.sh`). Expected: `FAILURES: none` in all. `publish.py HEAD --dry-run` goes well: it rehearses, and publishes nothing.
- [ ] **Step 5: Commit:** `The owner's SQL from this PC, with a key of its own`

### After the last task

- One fresh review of the whole branch, with the Review Focus above; its serious findings are mended with a check that failed first.
- `git rebase main` and `merge --ff-only`. Then **ask the user** before publishing on Cloudflare. After publishing: one row kept, read and deleted there, and the groups' list as before.
