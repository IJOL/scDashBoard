# Tables in our server that make themselves, and a little SQL: design

Date: 2026-12-31. Size: a small project, in the relay only.

**Why:** our server is a clone of the parts of Supabase that the app used, and nothing else. Each new
thing to share needs code in the server and publishing it again. The user: it should "at least manage
the automatic creation of tables at the first reference, and a minimal execution of SQL". The first
one to use it will be the table of how each planet is turned, which is the same for everybody.

## Goals

- The app keeps rows in a table that nobody made before.
- It reads, filters, changes and deletes them with the addresses that Supabase has.
- Anybody with the connection can ask with a `SELECT`. Changing by SQL takes the owner's own key.
- Nothing here can reach the groups, their passwords or the keys of their orders.

**Not in this piece:** the table of the planets and the app's side of it (the next piece); telling the
apps when a row changes; permissions for each table or person; relations, views and functions.

**It would be a failure if** somebody with the connection could read or change the groups, or if a slow
query stopped the chat and the orders.

## Approaches

- **A. A second object with its own database (recommended).** The tables live in another Durable
  Object, `Tables`. The groups are in another file, so no SQL reaches them, and a slow query holds up
  only the tables. It costs a new class, and its migration, in `wrangler.jsonc`.
- B. In the object of the groups. Less to write, but any SQL would see `groups` and `members`, and
  would have to be read to forbid it.
- C. Cloudflare's D1, a database apart. It has its own console for SQL, but it is one more thing to
  make and to publish, and making tables by themselves is as much work.

## Tables

| Call | What it does |
| --- | --- |
| `GET /rest/v1/<table>` | its rows. `?body=eq.Pyro4`, with `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in` and `is.null`; `select`, `order`, `limit`, `offset` |
| `POST /rest/v1/<table>` | adds a row, or a list of them. With `?on_conflict=body`, one that has the same `body` is changed instead |
| `PATCH /rest/v1/<table>?…` | changes the rows of the filter |
| `DELETE /rest/v1/<table>?…` | deletes the rows of the filter |

- **A table is made at its first `POST`**, with the columns of what comes. A column that comes later is
  added. The first `on_conflict` makes that column unique; if there are repeated values already, it is
  refused.
- **Reading makes nothing:** a table or a column that does not exist gives no rows, so a wrong name
  leaves nothing behind. `PATCH` and `DELETE` with no table do nothing either.
- **Every row has two columns of the server's:** `id`, a number, and `updated_at`, the server's time in
  milliseconds. What the app sends in them is refused.
- **What goes in comes out the same:** text, numbers, true and false, null, and lists or objects. A
  column keeps the kind of its first value; another kind is refused, for it is a mistake. A column
  that has only had null does not exist yet, and is not in the rows.
- **`PATCH` and `DELETE` with no filter are refused**, so that nobody empties a table by an oversight.
- `config` goes on being the shared settings, and nobody can write in it. Names starting with `_` or
  `sqlite` are refused.

**Bounds:** a name of up to 48 small letters, digits and `_`; 50 tables; 40 columns; 10,000 rows in a
table; 64 KB in a call; 1,000 rows and 1 MiB in an answer.

## SQL

| Call | Who | What it does |
| --- | --- | --- |
| `POST /rest/v1/rpc/sql_read` `{"query": "select …"}` | whoever has the connection | the rows, 1,000 at most |
| `POST /rest/v1/rpc/sql_run` `{"query": "…"}` | the owner, with the admin key as well | runs it all or nothing: the rows, and how many it wrote |

**How `sql_read` stays read-only.** It does not look for forbidden words, which can always be got
round. The query runs inside a transaction that is **always undone**, whatever it says. Tried on
2026-12-31 on Cloudflare's server for this PC: a `DELETE` behind a `WITH`, a `DROP` hidden after a
`SELECT`, making a table, and closing the transaction by hand. None of them left anything changed.

**The admin key** is another secret of the Worker, `RELAY_ADMIN_KEY`, in the header `authorization`.
With none, `sql_run` is shut. `publish.py --new-admin-key` makes it, never prints it, and keeps it in
`relay/admin-key.txt`, which git ignores. It is not in the two lines that are given to the players.

**From the PC:** `relay/tools/sql.py "select * from turns"`, and `--run` for what changes things.

## What it does not protect from

- Whoever has the connection can add, change and delete rows through the tables, as in a group of
  people who trust each other. The admin key only guards the SQL that changes things.
- Cloudflare's free plan has a daily quota of rows read and written, for the whole account. A
  careless `SELECT` that crosses big tables could spend it, and then the groups would fail too until
  the next day. The bound on rows makes it hard by accident, and does not stop somebody who wants to.
- There is no copy of the tables. What matters has to be able to be made again: each PC keeps its own
  of the planets.

## Left to the builder

How the code is divided (the tables go in a file of their own, as `groups.js`), the text of each
refusal, in the shape that PostgREST gives them, and how the kinds of the columns are remembered.

## Done when

Against the relay on this PC, unless it says otherwise:

- A row in a table that did not exist is kept and read back the same, also after stopping the server
  and starting it again; every kind of value comes back as it went.
- A new column, `on_conflict`, each filter, the order and the limits work; each bound refuses what
  passes it, and a `GET` of what does not exist makes no table.
- `sql_read` changes nothing with any of the tricks above. `sql_run` without the admin key, or with
  the players' one, is refused.
- `select name from sqlite_master` shows no `groups` nor `members`.
- While a slow query runs, a message of the chat goes from one app to another as fast as before.
- The checks of the groups and of the live channels go on passing.
- v0.2.10 works with it with no change, so publishing it asks nothing of the players.
- On Cloudflare, published with the user's permission: one row kept, read, and deleted.
