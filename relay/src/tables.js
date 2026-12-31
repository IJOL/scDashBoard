// The tables that make themselves, as one class with the object's storage: no
// HTTP here. index.js turns a call into one of these methods, says whether the
// admin key came with it, and turns a refusal into its answer
// (docs/superpowers/specs/2026-12-31-server-tables-design.md).
//
// Only the admin makes something: a table, a column, or the rule that a column
// is not repeated. Every value is bound, and every name is looked at and
// quoted. Each call that writes is one transaction: refused, it leaves nothing.

import { Refusal } from "./groups.js";

const NAME_RE = /^(?!sqlite)[a-z][a-z0-9_]{0,47}$/;
const THEIRS = new Set(["groups", "members", "config", "rpc"]); // they have calls of their own
const RESERVED = new Set(["id", "updated_at"]); // the server's, in every table
const MAX_ROWS = 10000; // in a table
const MAX_ANSWER_ROWS = 1000;
const MAX_ANSWER = 1048576; // bytes
const MAX_LIST = 90; // values in one filter: a statement takes 100 in all

// What a column is of is its declared type, so nothing else has to remember
// it. A table that the admin made by SQL may have others: those take anything.
const KINDS = new Map([["text", "text"], ["number", "number"], ["integer", "number"], ["real", "number"],
                       ["bool", "bool"], ["json", "json"]]);

export function kindOf(value) {
  if (value === null) return null;
  if (typeof value === "string") return "text";
  if (typeof value === "boolean") return "bool";
  return typeof value === "number" ? "number" : "json";
}

function kept(value) {
  const kind = kindOf(value);
  return kind === "bool" ? Number(value) : kind === "json" ? JSON.stringify(value) : value;
}

function isRow(value) {
  return !!value && typeof value === "object" && !Array.isArray(value) && Object.keys(value).length > 0
    && !Object.values(value).some((one) => typeof one === "number" && !Number.isFinite(one)); // 1e999 is JSON
}

function named(name) {
  if (typeof name !== "string" || !NAME_RE.test(name)) throw new Refusal("bad_name");
  return name;
}

// The rows of an answer, which is of a length that both ends can take.
function short(cursor, out) {
  const rows = [];
  let length = 0;
  for (const row of cursor) {
    rows.push(out(row));
    length += new TextEncoder().encode(JSON.stringify(rows.at(-1))).length + 1;
    if (length > MAX_ANSWER) throw new Refusal("too_long");
    if (rows.length === MAX_ANSWER_ROWS) break;
  }
  return rows;
}

const SAYS = { eq: "is", neq: "is not", gt: ">", gte: ">=", lt: "<", lte: "<=" };
const OTHERS = new Set(["select", "order", "limit", "offset", "on_conflict"]); // in an address, what is no filter

// What a filter compares with, as the column keeps it.
function meant(kind, text) {
  if (kind === "bool" && (text === "true" || text === "false")) return Number(text === "true");
  if (kind === "number" && text.trim() !== "" && Number.isFinite(Number(text))) return Number(text);
  if (kind === "text" || kind === "any") return text;
  throw new Refusal("bad_filter");
}

// The values of in.(a,"b,c"): what is between quotes may have commas.
function listed(text) {
  if (!/^\(.*\)$/s.test(text)) throw new Refusal("bad_filter");
  const inside = text.slice(1, -1);
  if (inside === "") return [];
  const out = [];
  const one = /(?:"((?:[^"\\]|\\.)*)"|([^",]*))(,|$)/sy;
  for (;;) {
    const found = one.exec(inside);
    if (!found) throw new Refusal("bad_filter");
    out.push(found[1] === undefined ? found[2] : found[1].replace(/\\(.)/gs, "$1"));
    if (found[3] === "") return out;
  }
}

function whole(text, otherwise) {
  if (text === null) return otherwise;
  if (!/^\d{1,9}$/.test(text)) throw new Refusal("bad_filter");
  return Number(text);
}

// What an address asks for, as pieces of SQL and the values that go in it.
// `none`: it filters by a column that there is not, so no row is meant.
export function parseQuery(params, columns) {
  const tests = [];
  const values = [];
  let none = false;
  for (const [name, text] of params) {
    if (OTHERS.has(name) || name === "apikey") continue;
    if (!columns.has(name)) {
      named(name);
      none = true;
      continue;
    }
    const kind = columns.get(name);
    const [, how, value] = /^([a-z]+)\.(.*)$/s.exec(text) ?? [];
    if (Object.hasOwn(SAYS, how ?? "")) {
      tests.push(`"${name}" ${SAYS[how]} ?`);
      values.push(meant(kind, value));
    } else if (how === "in") {
      const list = listed(value).map((one) => meant(kind, one));
      if (list.length > MAX_LIST) throw new Refusal("bad_filter");
      tests.push(`"${name}" in (${list.map(() => "?")})`);
      values.push(...list);
    } else if (how === "is" && value === "null") {
      tests.push(`"${name}" is null`);
    } else {
      throw new Refusal("bad_filter");
    }
  }
  const order = (params.get("order") || "").split(",").filter(Boolean).map((one) => {
    const [, name, , down] = /^([a-z0-9_]+)(\.(?:asc|(desc)))?$/.exec(one) ?? [];
    if (name === undefined) throw new Refusal("bad_filter");
    return columns.has(name) ? `"${name}"${down ? " desc" : ""}` : null;
  }).filter(Boolean);
  const wanted = params.get("select") || "*";
  const select = wanted.split(",").includes("*") ? [] : wanted.split(",").filter((name) => columns.has(named(name))).map((name) => `"${name}"`);
  return {
    where: tests.length ? `where ${tests.join(" and ")}` : "",
    values,
    none,
    select: select.length ? select.join() : "*",
    order: [...order, "rowid"].join(),
    limit: Math.min(whole(params.get("limit"), MAX_ANSWER_ROWS), MAX_ANSWER_ROWS),
    offset: whole(params.get("offset"), 0),
  };
}

// The same, for what changes or deletes: with no filter it would be all of them.
function filtered(params, columns) {
  const query = parseQuery(params, columns);
  if (query.none || !query.where) throw new Refusal("no_filter");
  return query;
}

export class Tables {
  constructor(storage) {
    this.storage = storage;
    this.sql = storage.sql;
  }

  // {column: what it is of}, or null when there is no such table.
  _columns(table) {
    if (THEIRS.has(named(table))) throw new Refusal("bad_name");
    const found = [...this.sql.exec(`select name, lower(type) as type from pragma_table_info(?)`, table)];
    return found.length ? new Map(found.map((one) => [one.name, KINDS.get(one.type) ?? "any"])) : null;
  }

  // A row as it came, out of how SQLite keeps it.
  _out(columns, row) {
    const out = {};
    for (const [name, value] of Object.entries(row)) {
      const kind = value === null ? null : columns.get(name);
      out[name] = kind === "bool" ? !!value : kind === "json" ? JSON.parse(value) : value;
    }
    return out;
  }

  // Looks at the values of a row, and makes the columns that are missing.
  // What is only null says of what kind it is not: it makes none.
  _fit(table, columns, row, admin) {
    const values = new Map();
    for (const [name, value] of Object.entries(row)) {
      if (RESERVED.has(name)) throw new Refusal("reserved");
      named(name);
      const kind = kindOf(value);
      if (!columns.has(name)) {
        if (kind === null) continue;
        if (!admin) throw new Refusal("no_column");
        this.sql.exec(`alter table "${table}" add column "${name}" ${kind}`);
        columns.set(name, kind);
      }
      const wants = columns.get(name);
      if (kind !== null && wants !== "any" && wants !== kind) throw new Refusal("bad_kind");
      values.set(name, kept(value));
    }
    return values;
  }

  // The columns, for one who is about to write in them.
  _open(table, admin) {
    const columns = this._columns(table);
    if (columns !== null) return columns;
    if (!admin) throw new Refusal("no_table");
    this.sql.exec(`create table "${table}" (id integer primary key, updated_at integer)`);
    return this._columns(table);
  }

  // The rule that a column is not repeated, which on_conflict needs.
  _unique(table, column, admin) {
    const there = this.sql.exec(`select 1 from pragma_index_list(?) l, pragma_index_info(l.name) i where l."unique" = 1
                                  group by l.name having count(*) = 1 and max(i.name) = ?`, table, column).toArray();
    if (there.length) return;
    if (!admin) throw new Refusal("not_unique");
    try {
      this.sql.exec(`create unique index "one_${column}_in_${table}" on "${table}" ("${column}")`);
    } catch {
      throw new Refusal("not_unique"); // some are repeated already
    }
  }

  add(table, body, params, admin) {
    const rows = Array.isArray(body) ? body : [body];
    const one = params.get("on_conflict");
    return this.storage.transactionSync(() => {
      this._columns(table); // a wrong name is said before anything else
      if (!rows.length || !rows.every(isRow)) throw new Refusal("bad_request");
      if (one !== null && !rows.every((row) => Object.hasOwn(row, named(one)) && row[one] !== null)) throw new Refusal("bad_request");
      const columns = this._open(table, admin);
      const now = Date.now();
      const fitted = rows.map((row) => this._fit(table, columns, row, admin));
      if (one !== null) this._unique(table, one, admin);
      const out = fitted.map((values) => {
        if (columns.has("updated_at")) values.set("updated_at", now);
        const names = [...values.keys()].map((name) => `"${name}"`);
        const instead = one === null ? "" : ` on conflict ("${one}") do update set ${names.map((name) => `${name} = excluded.${name}`)}`;
        return this.sql.exec(`insert into "${table}" (${names}) values (${names.map(() => "?")})${instead} returning *`, ...values.values()).one();
      });
      // Counting reads them all, and Cloudflare counts what is read: only when it may be full.
      if (this.sql.exec(`select max(rowid) as top from "${table}"`).one().top > MAX_ROWS
          && this.sql.exec(`select count(*) as n from "${table}"`).one().n > MAX_ROWS) throw new Refusal("table_full");
      return out.map((row) => this._out(columns, row));
    });
  }

  read(table, params) {
    const columns = this._columns(table);
    if (columns === null) return [];
    const { where, values, none, select, order, limit, offset } = parseQuery(params, columns);
    if (none) return [];
    return short(this.sql.exec(`select ${select} from "${table}" ${where} order by ${order} limit ? offset ?`, ...values, limit, offset),
                 (row) => this._out(columns, row));
  }

  change(table, body, params, admin) {
    return this.storage.transactionSync(() => {
      const columns = this._columns(table);
      if (!isRow(body)) throw new Refusal("bad_request");
      if (columns === null) return [];
      const { where, values } = filtered(params, columns);
      const set = this._fit(table, columns, body, admin);
      if (columns.has("updated_at")) set.set("updated_at", Date.now());
      return this.sql.exec(`update "${table}" set ${[...set.keys()].map((name) => `"${name}" = ?`)} ${where} returning *`, ...set.values(), ...values)
        .toArray().map((row) => this._out(columns, row));
    });
  }

  remove(table, params) {
    const columns = this._columns(table);
    if (columns === null) return [];
    const { where, values } = filtered(params, columns);
    return this.sql.exec(`delete from "${table}" ${where} returning *`, ...values).toArray().map((row) => this._out(columns, row));
  }
  // What tells whether something was changed: the cursor knows only of the last
  // statement of a query, and says nothing of a table that went.
  _marks() {
    return JSON.stringify(this.sql.exec(`select total_changes() as changes, (select group_concat(type || name || ifnull(sql, ''), ';')
                                           from sqlite_master) as made`).one());
  }

  // The rows of somebody's SQL, and how many it changed; what SQLite or Cloudflare says of it is the answer.
  _exec(query) {
    if (typeof query !== "string" || query.trim() === "") throw new Refusal("bad_request");
    const changes = () => this.sql.exec(`select total_changes() as n`).one().n;
    try {
      const before = changes();
      const rows = short(this.sql.exec(query), (row) => row);
      return { rows, written: changes() - before };
    } catch (err) {
      throw err instanceof Refusal ? err : new Refusal(String(err.message));
    }
  }

  // A query that changes nothing, whatever it says: all that it does is
  // undone. Words are not looked for, for there is always a way round them.
  sqlRead(query) {
    const undone = {};
    let rows;
    try {
      this.storage.transactionSync(() => {
        const before = this._marks();
        rows = this._exec(query).rows;
        if (this._marks() !== before) throw new Refusal("read_only");
        throw undone;
      });
    } catch (err) {
      if (err !== undone) throw err;
    }
    return rows;
  }

  // Any SQL, all of it or nothing: for the admin, as the door looks at.
  sqlRun(query) {
    return this.storage.transactionSync(() => this._exec(query));
  }
}
