// The rules of the groups, as one class with the object's SQL: no HTTP here,
// no sockets. index.js turns a call into one of these methods and a refusal
// (a Refusal, with its code) into its answer. This is the one place of the
// rules: what a name may be, what a password must be, what a member does.
//
// Nothing that comes is trusted: every value of the tables is bound, every
// name is counted in code points, and a name like "__proto__" is a name.
// What `await` lets in between is looked at again before writing, so twelve
// that make the same name at once make one group. Hashes are compared in
// constant time; a password is kept as pbkdf2$100000$<salt>$<hash>, SHA-256,
// 16 bytes of salt, with Web Crypto, and is written nowhere as it is.

// A refused call: the code is the message of the answer (400, P0001). The
// codes are bad_name, name_taken, short_password, bad_member,
// too_many_groups, no_group, wrong_password, not_owner, permanent and
// bad_orders_key — and bad_request for a field of a type the function does
// not know, which the door (index.js) raises.
export class Refusal extends Error {
  constructor(code) {
    super(code);
    this.name = "Refusal";
    this.code = code;
  }
}

// Everyone, whose id stays for good: it is never deleted and its channel is
// the shared realtime.channel of the settings (the answer of a JOIN or a
// beat with no group is null for it).
export const EVERYONE_ID = "00000000-0000-0000-0000-000000000000";

const NAME_MAX = 32; // a name is at most this many code points
const PASSWORD_MIN = 6; // code points
const MAX_GROUPS = 200; // Everyone among them
const HANDLE_MAX = 32; // code points: a longer handle is cut, not refused
const MEMBER_RE = /^[0-9a-f-]{8,64}$/; // a member id is 8 to 64 hex digits and dashes
const ORDERS_KEY_RE = /^[A-Za-z0-9+/]{43}=$/; // 32 bytes, in base64
const CONTROL_RE = /\p{Cc}/u; // no control character in a name, as in the app
// 60 s of silence put a member out; GROUPS_SILENT_MS shortens it for the
// checks. Looked at in list, create and join, never in a beat.
const SILENT_MS = 60000;
// A password is kept as pbkdf2$100000$<salt>$<hash>: SHA-256, 16 bytes of
// salt, the most rounds Cloudflare allows (it has no bcrypt).
const PBKDF2_ROUNDS = 100000;
const SALT_BYTES = 16;
const HASH_BYTES = 32;

function hex(bytes) {
  let out = "";
  for (const b of bytes) out += b.toString(16).padStart(2, "0");
  return out;
}

function unhex(text) {
  if (typeof text !== "string" || text.length % 2 !== 0 || !/^[0-9a-f]*$/.test(text)) return new Uint8Array(0);
  const out = new Uint8Array(text.length / 2);
  for (let i = 0; i < out.length; i += 1) out[i] = parseInt(text.slice(i * 2, i * 2 + 2), 16);
  return out;
}

// Spaces only, not the other whitespace: a tab in a name is refused, not cut.
function trimSpaces(text) {
  return text.replace(/^ +/, "").replace(/ +$/, "");
}

function codePoints(text) {
  return [...text].length;
}

function cutCodePoints(text, max) {
  const chars = [...text];
  return chars.length > max ? chars.slice(0, max).join("") : text;
}

async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return hex(new Uint8Array(digest));
}

// Constant time: the two byte sequences, or false when they are not of one
// length (a difference of length is not the secret).
function timingEquals(a, b) {
  if (a.length !== b.length) return false;
  return crypto.subtle.timingSafeEqual(a, b);
}

async function hashPassword(password) {
  const salt = crypto.getRandomValues(new Uint8Array(SALT_BYTES));
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", salt, iterations: PBKDF2_ROUNDS, hash: "SHA-256" }, base, HASH_BYTES * 8);
  return `pbkdf2$${PBKDF2_ROUNDS}$${hex(salt)}$${hex(new Uint8Array(bits))}`;
}

async function passwordMatches(password, stored) {
  if (typeof stored !== "string") return false;
  const parts = stored.split("$");
  if (parts.length !== 4 || parts[0] !== "pbkdf2") return false;
  const rounds = Number(parts[1]);
  if (!Number.isInteger(rounds) || rounds < 1) return false;
  const salt = unhex(parts[2]);
  const want = unhex(parts[3]);
  if (salt.length !== SALT_BYTES || want.length !== HASH_BYTES) return false;
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: rounds, hash: "SHA-256" }, base, want.length * 8);
  return timingEquals(new Uint8Array(bits), want);
}

// A private group's channel is a digest of its id and of its password as it is
// kept, whose salt never leaves this store: only a join with the right password
// learns it. Were it of the password itself, anybody with the key could work out
// the channel of each guess and see there whether somebody answers, as fast as
// they liked and with no join. A public one is the id alone. Everyone has no
// channel of its own: the app uses the shared one.
async function channelOf(group) {
  if (group.permanent) return null;
  if (group.private) return `grp-${await sha256Hex(`${group.id}:${group.pass_hash}`)}`;
  return `grp-${group.id}`;
}

export class Groups {
  // `sql` is the object's ctx.storage.sql; `env` the Worker's variables.
  constructor(sql, env) {
    this.sql = sql;
    this.env = env || {};
  }

  // The tables, made when they are not there, with Everyone, whose id stays
  // for good. `last_seen` is a number of milliseconds in members, and no
  // index on it: a beat writes that one row. It runs at every waking, so it
  // writes only the first time: the free plan has a number of writes for each
  // day, and once they are spent the rest must still wake up.
  ensure() {
    const made = [...this.sql.exec(`select name from sqlite_master where type = 'table' and name in ('groups', 'members')`)];
    if (made.length === 2 && this._group(EVERYONE_ID)) return;
    this.sql.exec(`create table if not exists "groups" (
      id          text primary key,
      name        text not null,
      name_key    text not null unique,
      private     integer not null default 0,
      pass_hash   text,
      owner_hash  text,
      permanent   integer not null default 0,
      orders_key  text,
      created_at  integer not null
    )`);
    this.sql.exec(`create table if not exists "members" (
      group_id   text not null,
      member     text not null,
      handle     text not null default '',
      last_seen  integer not null,
      primary key (group_id, member)
    )`);
    this.sql.exec(
      `insert or ignore into "groups" (id, name, name_key, private, permanent, created_at)
       values (?, 'Everyone', 'everyone', 0, 1, ?)`,
      EVERYONE_ID, Date.now());
  }

  silentMs() {
    const n = Number(this.env.GROUPS_SILENT_MS);
    return Number.isFinite(n) && n > 0 ? n : SILENT_MS;
  }

  // Who has been silent is out, and the groups left empty go (Everyone
  // stays). Looked at in list, create and join, never in a beat; with nobody
  // silent there is nothing to write.
  prune(now) {
    const silent = [...this.sql.exec(`select 1 from "members" where last_seen < ? limit 1`, now - this.silentMs())];
    if (!silent.length) return;
    this.sql.exec(`delete from "members" where last_seen < ?`, now - this.silentMs());
    this.sql.exec(`delete from "groups" where permanent = 0
                    and not exists (select 1 from "members" m where m.group_id = "groups".id)`);
  }

  _group(id) {
    const rows = [...this.sql.exec(`select id, name, private, permanent, pass_hash, owner_hash, orders_key
                                      from "groups" where id = ?`, id)];
    return rows.length ? rows[0] : null;
  }

  _count() {
    return [...this.sql.exec(`select count(*) as n from "groups"`)][0].n;
  }

  // Put a member in one group: out of every other one (a group left empty
  // and not permanent goes), in or renewed in this one.
  _move(groupId, member, handle, now) {
    const kept = cutCodePoints(trimSpaces(handle ?? ""), HANDLE_MAX);
    this.sql.exec(`delete from "members" where member = ? and group_id <> ?`, member, groupId);
    this.sql.exec(`delete from "groups" where permanent = 0 and id <> ?
                    and not exists (select 1 from "members" m where m.group_id = "groups".id)`, groupId);
    this.sql.exec(`insert into "members" (group_id, member, handle, last_seen) values (?, ?, ?, ?)
                   on conflict (group_id, member)
                   do update set handle = excluded.handle, last_seen = excluded.last_seen`,
                  groupId, member, kept, now);
  }

  // Every group, Everyone first then by name, with how many pilots are in it
  // and whether it takes orders.
  async list() {
    this.prune(Date.now());
    const rows = [...this.sql.exec(`select g.id, g.name, g.private, g.permanent, g.orders_key,
                                           (select count(*) from "members" m where m.group_id = g.id) as pilots
                                      from "groups" g`)].map((r) => ({
      id: r.id,
      name: r.name,
      private: !!r.private,
      permanent: !!r.permanent,
      pilots: r.pilots,
      orders: r.orders_key !== null,
    }));
    rows.sort((a, b) => {
      if (a.permanent !== b.permanent) return a.permanent ? -1 : 1;
      const x = a.name.toLowerCase();
      const y = b.name.toLowerCase();
      return x < y ? -1 : x > y ? 1 : 0;
    });
    return rows;
  }

  // A new group, with its creator in it: its id, its channel and the owner
  // token that later deletes it (only its digest is kept).
  async create({ name, private: isPrivate, password, member, handle, ordersKey }) {
    if (typeof member !== "string" || !MEMBER_RE.test(member)) throw new Refusal("bad_member");
    const keptName = trimSpaces(name ?? "");
    if (codePoints(keptName) < 1 || codePoints(keptName) > NAME_MAX || CONTROL_RE.test(keptName)) {
      throw new Refusal("bad_name");
    }
    if (isPrivate && codePoints(password ?? "") < PASSWORD_MIN) throw new Refusal("short_password");
    if (ordersKey !== null && ordersKey !== undefined && !ORDERS_KEY_RE.test(ordersKey)) {
      throw new Refusal("bad_orders_key");
    }
    const now = Date.now();
    this.prune(now);
    if (this._count() >= MAX_GROUPS) throw new Refusal("too_many_groups");
    const nameKey = keptName.toLowerCase();
    const taken = () => [...this.sql.exec(`select 1 from "groups" where name_key = ?`, nameKey)].length > 0;
    if (taken()) throw new Refusal("name_taken");
    const id = crypto.randomUUID();
    const token = crypto.randomUUID();
    // What `await` lets in between is looked at again before writing: the
    // room and the name are ours only until this very line.
    const ownerHash = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token))));
    const passHash = isPrivate ? await hashPassword(password) : null;
    if (this._count() >= MAX_GROUPS) throw new Refusal("too_many_groups");
    if (taken()) throw new Refusal("name_taken");
    this.sql.exec(`insert into "groups" (id, name, name_key, private, pass_hash, owner_hash, permanent, orders_key, created_at)
                   values (?, ?, ?, ?, ?, ?, 0, ?, ?)`,
                  id, keptName, nameKey, isPrivate ? 1 : 0, passHash, ownerHash, ordersKey ?? null, now);
    this._move(id, member, handle, now);
    const channel = await channelOf({ id, permanent: false, private: isPrivate, pass_hash: passHash });
    return { id, channel, owner_token: token };
  }

  // Into a group (null: Everyone), out of any other: its channel, null for
  // Everyone. A private group asks the password; one left out is a wrong one.
  async join({ group, password, member, handle }) {
    if (typeof member !== "string" || !MEMBER_RE.test(member)) throw new Refusal("bad_member");
    const now = Date.now();
    this.prune(now);
    const found = group === null || group === undefined
      ? [...this.sql.exec(`select id, name, private, permanent, pass_hash, owner_hash, orders_key
                             from "groups" where permanent = 1 order by created_at limit 1`)]
      : [this._group(group)].filter(Boolean);
    if (!found.length) throw new Refusal("no_group");
    const foundGroup = found[0];
    if (foundGroup.private) {
      // A password that is not there, or that does not open it: the same
      // refusal, or it would tell them apart.
      const right = typeof password === "string" && foundGroup.pass_hash !== null
        && await passwordMatches(password, foundGroup.pass_hash);
      if (!right) throw new Refusal("wrong_password");
      // What `await` lets in between is looked at again before writing: the
      // group may have gone (been deleted) in the meantime.
      if (!this._group(foundGroup.id)) throw new Refusal("no_group");
    }
    this._move(foundGroup.id, member, handle, now);
    return channelOf(foundGroup);
  }

  // Still here (null: Everyone). True: renewed; false: the group no longer
  // exists; null: the group exists but this member is not in it (it was
  // pruned, or it moved elsewhere). It only renews, never moves a member,
  // and it never looks at the silence: a beat puts nobody out by itself.
  async heartbeat({ group, member, handle }) {
    if (typeof member !== "string" || !MEMBER_RE.test(member)) throw new Refusal("bad_member");
    const found = group === null || group === undefined
      ? [...this.sql.exec(`select id from "groups" where permanent = 1 order by created_at limit 1`)]
      : [this._group(group)].filter(Boolean);
    if (!found.length) return false;
    const kept = cutCodePoints(trimSpaces(handle ?? ""), HANDLE_MAX);
    const now = Date.now();
    const inIt = [...this.sql.exec(`select 1 from "members" where group_id = ? and member = ?`,
                                   found[0].id, member)].length > 0;
    if (!inIt) return null;
    this.sql.exec(`update "members" set last_seen = ?, handle = ? where group_id = ? and member = ?`,
                  now, kept, found[0].id, member);
    return true;
  }

  // Out of a group (null: Everyone); the group goes when that leaves it
  // empty (Everyone stays). One who was not in it changes nothing.
  async leave({ group, member }) {
    if (typeof member !== "string" || !MEMBER_RE.test(member)) throw new Refusal("bad_member");
    const target = group === null || group === undefined ? EVERYONE_ID : group;
    this.sql.exec(`delete from "members" where group_id = ? and member = ?`, target, member);
    this.sql.exec(`delete from "groups" where id = ? and permanent = 0
                    and not exists (select 1 from "members" m where m.group_id = "groups".id)`, target);
  }

  // The creator deletes a group, with whoever is in it (they go back to
  // Everyone at their next heartbeat). Everyone itself cannot be deleted.
  // Only the digest of the owner token is kept.
  async delete({ group, ownerToken }) {
    const found = group === null || group === undefined ? null : this._group(group);
    if (!found) throw new Refusal("no_group");
    if (found.permanent) throw new Refusal("permanent");
    const right = typeof ownerToken === "string" && found.owner_hash !== null
      && timingEquals(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ownerToken))),
                      unhex(found.owner_hash));
    if (!right) throw new Refusal("not_owner");
    this.sql.exec(`delete from "members" where group_id = ?`, found.id);
    this.sql.exec(`delete from "groups" where id = ?`, found.id);
  }

  // The key that checks a group's orders; null when it takes none, or is
  // gone: not a refusal.
  async ordersKey({ group }) {
    if (group === null || group === undefined) return null;
    const rows = [...this.sql.exec(`select orders_key from "groups" where id = ?`, group)];
    return rows.length ? rows[0].orders_key : null;
  }
}
