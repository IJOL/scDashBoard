# Tables in our server that make themselves, and a little SQL: design

Date: 2026-12-31. Size: small, in the relay only.

**Why:** our server is a clone of the parts of Supabase that the app used, and nothing else. Each new
thing to share needs code in the server and publishing it again. The user: it should "at least manage
the automatic creation of tables at the first reference, and a minimal execution of SQL". The first
one to use it will be the table of how each planet is turned, which is the same for everybody.

## Goals

- Whoever has the connection reads, filters, adds, changes and deletes rows, with the addresses that
  Supabase has, and asks with a `SELECT`.
- With the admin key, a table makes itself at the first row that is kept in it, and any SQL runs.

**Not in this piece:** the table of the planets and the app's side of it (the next piece); telling the
apps when a row changes; permissions for each table or person.

**It would be a failure if** the groups, the chat or the orders stopped working as they do today.

## Approaches

- **A. In the database that there is (the user's decision).** "One is enough: this is an application
  with no need of advanced security." The least code, and nothing new in Cloudflare.
- B. A second object with its own database. The groups would be out of reach of any SQL, and a slow
  query would not hold up the chat. More pieces for a group of people who trust each other.
- C. Cloudflare's D1. One more thing to make and to publish.

## Tables

| Call | What it does |
| --- | --- |
| `GET /rest/v1/<table>` | its rows. `?body=eq.Pyro4`, with `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in` and `is.null`; `select`, `order`, `limit`, `offset` |
| `POST /rest/v1/<table>` | adds a row, or a list of them. With `?on_conflict=body`, one that has the same `body` is changed instead |
| `PATCH /rest/v1/<table>?…` | changes the rows of the filter |
| `DELETE /rest/v1/<table>?…` | deletes the rows of the filter |

- **With the admin key, a `POST` makes what is missing:** the table, a new column, and the rule that
  the column of `on_conflict` is not repeated. Without it, the same `POST` is refused and says what is
  missing. Once the owner has made a table with a first row, everybody uses it.
- **Reading makes nothing:** a table or a column that does not exist gives no rows.
- **Every row has two columns of the server's:** `id`, a number, and `updated_at`, the server's time in
  milliseconds.
- **What goes in comes out the same:** text, numbers, true and false, null, and lists or objects. A
  column keeps the kind of its first value, and another kind is refused, for it is a mistake.
- **`PATCH` and `DELETE` with no filter are refused**, so that nobody empties a table by an oversight.
- `groups`, `members` and `config` are not reached by these calls: they have their own.

**Bounds:** 10,000 rows in a table; 64 KB in a call; 1,000 rows and 1 MiB in an answer.

## SQL

| Call | Who | What it does |
| --- | --- | --- |
| `POST /rest/v1/rpc/sql_read` `{"query": "select …"}` | whoever has the connection | the rows, 1,000 at most |
| `POST /rest/v1/rpc/sql_run` `{"query": "…"}` | with the admin key | runs it all or nothing: the rows, and how many it wrote |

**`sql_read` changes nothing**, for it runs inside a transaction that is always undone. Tried on
2026-12-31 on Cloudflare's server for this PC, with a `DELETE` behind a `WITH`, a `DROP` after a
`SELECT`, making a table and closing the transaction by hand.

**The admin key** is another secret of the Worker, `RELAY_ADMIN_KEY`, in the header `authorization`.
`publish.py --new-admin-key` makes it and keeps it in `relay/admin-key.txt`, which git ignores. The
players never have it. From the PC: `relay/tools/sql.py "select * from turns"`, and `--run` for what
changes things. `relay/tools/tables.py` lists the tables, makes one with the columns that it is told and adds
columns to one that there is (the user: "we need a utility to make tables").

## What comes with having one database

- A `SELECT` sees the tables of the groups too. Passwords are kept as a digest, but with that digest
  one can work out the channel of a private group, and so listen to it without the password.
- A slow query holds up the chat and the orders while it lasts, and a careless one can spend the day's
  quota of Cloudflare's free plan.
- An admin's wrong SQL can break the groups. They are made again by themselves, empty, on waking.

## Done when

Against the relay on this PC, unless it says otherwise:

- With the admin key, a row in a table that did not exist is kept, and it is read back the same after
  stopping the server and starting it again. Without the key it is refused, and nothing is made.
- Without the key, rows of a table that exists are added, changed and deleted; each filter works.
- `sql_read` changes nothing with the tricks above; `sql_run` without the admin key is refused.
- The checks of the groups and of the live channels go on passing, and v0.2.10 works with no change.
- On Cloudflare, published with the user's permission: one row kept, read, and deleted.
