// A relay of our own: the whole server of scDashBoard, as one Cloudflare
// Worker with one SQLite-backed Durable Object. It answers the recording
// (tests/realtime-recording.txt) event for event and shape for shape, so
// the app's own bridge (helpers/realtime/bridge.py) and its realtime 2.34.3
// library meet it unchanged — and it keeps the groups and the shared
// settings too: the rules of the groups live in src/groups.js and stand by
// themselves there, and the door below turns a call into one of them
// (docs/superpowers/specs/2026-12-26-own-server-design.md).
//
// Plain JavaScript modules, no build step. Nothing here is logged but counts:
// never the key, never a topic of a private group, never what is said.
//
// No client leaves a ghost, whatever it does: a join replaced by another on
// the same socket gets its phx_close with the old join's join_ref and the
// rest are told what it leaves; a socket the relay decides is gone — bounded
// by rate, or with no sign of life for the stale bound — is told to the rest
// at the decision, and from then on nothing of it is listened to nor sent;
// names that are prototype properties (__proto__, constructor, toString) are
// keys and topics like any other.

import { DurableObject } from "cloudflare:workers";
import { Groups, Refusal } from "./groups.js";
import { Tables } from "./tables.js";

// The library's heartbeat is always this exact text (realtime 2.34.3 sends it
// with ref null), so the runtime answers it without waking the object and
// without billing it. The pair is far under the runtime's 2,048-character bound.
const HEARTBEAT_REQUEST =
  '{"event":"heartbeat","payload":{},"topic":"phoenix","ref":null,"join_ref":null}';
const HEARTBEAT_RESPONSE =
  '{"ref":null,"event":"phx_reply","payload":{"status":"ok","response":{}},"topic":"phoenix"}';

// The bounds, each with its reason in the design:
// - one message at most 64 KB: the app's largest frame is some 2-3 KB.
// - 25 messages a second from one socket (25 at once): the app sends some two
//   a second; one that passes is closed, and the bridge reconnects by itself.
// - 8 topics in one socket: the app uses exactly one.
// - a topic and a presence key at most 256 characters; one tracked meta at most
//   1,024 bytes and 8,192 bytes tracked in all: the attachment is 16,384 and
//   must leave room for the topics and keys themselves.
// - 64 metas in one topic: the app keeps at most 64 rows (MAX_STATE_ROWS).
const MAX_MESSAGE = 65536;
const RATE_BURST = 25;
const RATE_PER_SEC = 25;
const MAX_TOPICS = 8;
const MAX_TOPIC_LEN = 256;
const MAX_KEY_LEN = 256;
const MAX_META = 1024;
const MAX_TRACKED_TOTAL = 8192;
const MAX_METAS = 64;
// The stale bound: a socket with no sign of life for this long is gone. The
// library beats every 25 s; 75 s is three beats with nothing else. No timers
// keep it: the look happens when something wakes the object anyway. A Worker
// variable (RELAY_STALE_MS) shortens it for the checks; the production
// configuration does not have one.
const STALE_MS = 75000;
const SWEEP_EVERY_MS = 3000;

const KEY_MISSING_BODY = JSON.stringify({
  message: "No API key found in request",
});
const KEY_INVALID_BODY = JSON.stringify({
  message: "Invalid API key",
});

// The groups' bounds and the shared settings — the rules are in groups.js:
// a call's body of at most 4,096 bytes, over which it is refused without
// being read whole; 60 s of silence put a member out (GROUPS_SILENT_MS
// shortens it for the checks); ten wrong passwords in a minute from one
// address put every JOIN of it that brings a password on wait, the right
// one too, until the minute ends (GROUPS_GUESS_MS shortens it for the
// checks; in memory is enough).
// The shared settings — GET /rest/v1/config, whatever its query — are the
// variable SHARED of wrangler.jsonc; what is here is the fallback for a
// publish without one, and it is what src/config.json.template carries.
const MAX_BODY = 4096;
// The tables that make themselves (tables.js): a call's body is longer, for it
// may bring many rows.
const MAX_ROWS_BODY = 65536;
const TABLE_PATH = /^\/rest\/v1\/([^/]+)$/;
const SQL_PATHS = new Set(["/rest/v1/rpc/sql_read", "/rest/v1/rpc/sql_run"]);
const TABLE_METHODS = new Set(["GET", "POST", "PATCH", "DELETE"]);
const GUESS_LIMIT = 10;
const GUESS_WINDOW_MS = 60000;
const DEFAULT_SHARED = {
  "realtime.channel": "scdashboard",
  "realtime.event": "scdashboard-event",
  "realtime.broadcast_interval_s": 1.0,
  "realtime.heartbeat_interval_s": 30,
  "realtime.stale_after_s": 120,
};

// -- the answers of the groups' calls ----------------------------------------

function jsonReply(value, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
}

// A refusal: the code as the message, as PostgREST raises P0001.
function refusalReply(code, status = 400) {
  return jsonReply({ code: "P0001", details: null, hint: null, message: code }, status);
}

// Anything else: 404, as PostgREST answers what it does not know.
function notFoundReply(what) {
  return jsonReply({ code: "PGRST202", details: null, hint: null,
                     message: `Could not find "${what}" in the schema cache` }, 404);
}

// The door's look at a field's type: what comes is never trusted. A field
// that is there with a type the function does not know ends in a refusal,
// never in a 5xx; one that is not there, or is null, is the functions' own
// business (the rules say what each means: p_member null is
// bad_member, p_group null is Everyone, ...).
function asString(value) {
  if (typeof value !== "string") throw new Refusal("bad_request");
  return value;
}

function asBool(value) {
  if (typeof value !== "boolean") throw new Refusal("bad_request");
  return value;
}

// Whom the wrong passwords are counted for: an IPv4 address as it is, and of
// an IPv6 one its first half, which is what one line has; the other half is
// for whoever has the line to choose, at each call if they like.
function lineOf(address) {
  if (!address.includes(":")) return address;
  const [head, tail] = address.split("::");
  const parts = head ? head.split(":") : [];
  if (tail !== undefined) {
    const last = tail ? tail.split(":") : [];
    while (parts.length + last.length < 8) parts.push("0");
    parts.push(...last);
  }
  return parts.slice(0, 4).map((part) => parseInt(part, 16).toString(16)).join(":");
}

// Reads at most `max` bytes of a body; null when it is longer. Over the
// bound the body is not read whole: the stream is cut where the bound is.
async function readCapped(stream, max) {
  if (!stream) return "";
  const reader = stream.getReader();
  const chunks = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > max) {
      try { await reader.cancel(); } catch { /* the body is on its way out */ }
      return null;
    }
    chunks.push(value);
  }
  const all = new Uint8Array(total);
  let at = 0;
  for (const chunk of chunks) { all.set(chunk, at); at += chunk.byteLength; }
  // What is not valid UTF-8 becomes U+FFFD, and JSON.parse refuses it.
  return new TextDecoder().decode(all);
}

// The JSON of a call, read at most `max` bytes of it — over them, 413,
// without reading it whole: [what came, null], or [null, the answer].
async function bodyOf(request, max) {
  const declared = Number(request.headers.get("content-length"));
  if (Number.isFinite(declared) && declared > max) return [null, new Response(null, { status: 413 })];
  try {
    const text = await readCapped(request.body, max);
    return text === null ? [null, new Response(null, { status: 413 })] : [JSON.parse(text), null];
  } catch {
    return [null, refusalReply("bad_request")]; // cut short, or not JSON
  }
}

// Whether the owner's own key came. With none set, or with the players' for
// both, nobody is the owner.
function isAdmin(request, env) {
  const key = env && env.RELAY_ADMIN_KEY;
  return !!key && key !== env.RELAY_KEY && request.headers.get("authorization") === `Bearer ${key}`;
}

function phxRef() {
  // A short random presence reference, as the recording's metas carry.
  const bytes = crypto.getRandomValues(new Uint8Array(12));
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function reply(ref, status, response, topic) {
  return JSON.stringify({ ref: ref ?? null, event: "phx_reply", payload: { status, response }, topic });
}

function byteLen(value) {
  try {
    return new TextEncoder().encode(JSON.stringify(value)).length;
  } catch {
    return Infinity;
  }
}

function withoutRef(meta) {
  const { phx_ref, ...rest } = meta;
  return rest;
}

// A topic and a presence key are plain strings the client sends: they may be
// "__proto__", "constructor" or "toString". On a plain object those hit the
// prototype chain instead of being keys of their own, so every read asks with
// Object.hasOwn and the write of "__proto__" defines the property.
function topicGet(topics, topic) {
  return Object.hasOwn(topics, topic) ? topics[topic] : undefined;
}

function topicSet(topics, topic, entry) {
  if (topic === "__proto__") {
    Object.defineProperty(topics, topic, { value: entry, writable: true, enumerable: true, configurable: true });
  } else {
    topics[topic] = entry;
  }
}

export class Hub extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // The heartbeat is answered by the runtime, without waking the object.
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair(HEARTBEAT_REQUEST, HEARTBEAT_RESPONSE));
    // When the stale look last ran. In memory only: a wake starts it again.
    this._lastSweep = 0;
    // The constructor runs again after every hibernation, and a hibernation
    // loses every in-memory field: this one tells each life from the one
    // before (what the checks read to prove that the object really slept).
    this._life = crypto.randomUUID();
    // The minute of the wrong passwords, in memory: a hibernation loses it,
    // and in memory is enough.
    this._guess = new Map();
    this.groups = new Groups(ctx.storage.sql, env);
    this.groups.ensure();
    this.tables = new Tables(ctx.storage);
    console.log(`relay awake: sockets=${ctx.getWebSockets().length}`);
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/status") {
      return jsonReply({ life: this._life, sockets: this.ctx.getWebSockets().length });
    }
    // The WebSocket upgrade: accept it hibernating. The version gate is the
    // recording's: a version that is not 1.0.0 gets nothing, ever.
    if ((request.headers.get("upgrade") || "").toLowerCase() === "websocket") {
      const [client, server] = Object.values(new WebSocketPair());
      this.ctx.acceptWebSocket(server);
      const vsn = url.searchParams.get("vsn");
      server.serializeAttachment({
        sid: crypto.randomUUID(),
        topics: {},
        dead: false,
        silent: vsn !== null && vsn !== "1.0.0",
        rate: { tokens: RATE_BURST, last: Date.now() },
        // The connection itself is the first sign of life: the stale look reads
        // it when something wakes the object, and no timer does.
        lastSeen: Date.now(),
      });
      // A new socket wakes the object: the look at the others happens here too.
      this.maybeSweep(Date.now());
      return new Response(null, { status: 101, webSocket: client });
    }
    // The groups' calls and the shared settings: the same object, hub, for
    // everything. Anything else is nowhere.
    if (url.pathname === "/rest/v1/config" && request.method === "GET") return this.sharedConfig();
    if (url.pathname.startsWith("/rest/v1/rpc/groups_") && request.method === "POST") return this.rpcCall(request, url);
    if (SQL_PATHS.has(url.pathname) && request.method === "POST") return this.sqlCall(request, url);
    const table = TABLE_PATH.exec(url.pathname);
    if (table && TABLE_METHODS.has(request.method)) return this.tableCall(request, url, table[1]);
    return notFoundReply(url.pathname);
  }

  // One call to a table that makes itself; the rules are the Tables' own.
  async tableCall(request, url, table) {
    const admin = isAdmin(request, this.env);
    const params = url.searchParams;
    let body = null;
    if (request.method === "POST" || request.method === "PATCH") {
      let wrong;
      [body, wrong] = await bodyOf(request, MAX_ROWS_BODY);
      if (wrong) return wrong;
    }
    return this.answered(() => {
      switch (request.method) {
        case "POST": return jsonReply(this.tables.add(table, body, params, admin), 201);
        case "PATCH": return jsonReply(this.tables.change(table, body, params, admin));
        case "DELETE": return jsonReply(this.tables.remove(table, params));
        default: return jsonReply(this.tables.read(table, params));
      }
    });
  }

  // SQL: whoever has the connection reads, and the admin does anything.
  async sqlCall(request, url) {
    const runs = url.pathname.endsWith("/sql_run");
    if (runs && !isAdmin(request, this.env)) return refusalReply("not_admin", 401);
    const [body, wrong] = await bodyOf(request, MAX_ROWS_BODY);
    if (wrong) return wrong;
    return this.answered(() => jsonReply(runs ? this.tables.sqlRun(body?.query) : this.tables.sqlRead(body?.query)));
  }

  // What the call gives, or why not: a refusal, or what SQLite says of it.
  answered(call) {
    try {
      return call();
    } catch (err) {
      if (err instanceof Refusal) return refusalReply(err.code);
      if (/SQLITE_/.test(String(err && err.message))) return refusalReply(String(err.message));
      console.log(`a call to the tables broke: ${err && err.name}`);
      return refusalReply("broken", 500);
    }
  }

  // -- the groups and the shared settings ------------------------------------

  // The shared settings: the variable SHARED as the rows of a table, for any
  // query. A publish without one (or with a broken one) answers the
  // template's values: they are no secret.
  sharedConfig() {
    let shared = DEFAULT_SHARED;
    const raw = this.env && this.env.SHARED;
    if (typeof raw === "string") {
      try {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) shared = { ...DEFAULT_SHARED, ...parsed };
      } catch { /* a broken SHARED falls back to the template's values */ }
    } else if (raw && typeof raw === "object") {
      shared = { ...DEFAULT_SHARED, ...raw };
    }
    return jsonReply(Object.entries(shared).map(([key, value]) => ({ key, value })));
  }

  // The minute of the wrong passwords from one line (CF-Connecting-IP, as
  // lineOf has it): after GUESS_LIMIT wrongs in the window, every JOIN of it
  // that brings a password waits, the right one too, until the window ends.
  guessWindowMs() {
    const n = Number(this.env && this.env.GROUPS_GUESS_MS);
    return Number.isFinite(n) && n > 0 ? n : GUESS_WINDOW_MS;
  }

  guessBlocked(line) {
    const window = this._guess.get(line);
    return !!window && Date.now() - window.start < this.guessWindowMs() && window.count >= GUESS_LIMIT;
  }

  guessWrong(line) {
    const now = Date.now();
    for (const [other, window] of this._guess) {
      if (now - window.start >= this.guessWindowMs()) this._guess.delete(other);
    }
    const window = this._guess.get(line) || { start: now, count: 0 };
    window.count += 1;
    this._guess.set(line, window);
  }

  // One call of the app's client: POST /rest/v1/rpc/groups_<name>. The body
  // is read at most MAX_BODY bytes — over it, 413, without reading it whole
  // — and its shape is the door's; the rules are the Groups' own (groups.js)
  // and a refusal (a Refusal, with its code) becomes its answer.
  async rpcCall(request, url) {
    const name = url.pathname.slice("/rest/v1/rpc/groups_".length);
    const [body, wrong] = await bodyOf(request, MAX_BODY);
    if (wrong) return wrong;
    if (!body || typeof body !== "object" || Array.isArray(body)) return refusalReply("bad_request");
    const str = (field) => (body[field] === undefined || body[field] === null ? null : asString(body[field]));
    // A handle that is not there is the empty one.
    const handleOf = (field) => (body[field] === undefined || body[field] === null ? "" : asString(body[field]));
    try {
      switch (name) {
        case "list":
          return jsonReply(await this.groups.list());
        case "create":
          return jsonReply([await this.groups.create({
            name: body.p_name === undefined || body.p_name === null ? "" : asString(body.p_name),
            private: body.p_private === undefined || body.p_private === null ? false : asBool(body.p_private),
            password: str("p_password"),
            member: str("p_member"),
            handle: handleOf("p_handle"),
            ordersKey: str("p_orders_key"),
          })]);
        case "join": {
          const line = lineOf(request.headers.get("CF-Connecting-IP") || "");
          // A JOIN that brings a password waits while the minute is spent —
          // the right one too, or it would tell them apart.
          const brings = typeof body.p_password === "string" && body.p_password !== "";
          if (brings && this.guessBlocked(line)) return refusalReply("slow_down", 429);
          try {
            return jsonReply(await this.groups.join({ group: str("p_group"), password: str("p_password"),
                                                      member: str("p_member"), handle: handleOf("p_handle") }));
          } catch (err) {
            if (err instanceof Refusal && err.code === "wrong_password" && brings) this.guessWrong(line);
            throw err;
          }
        }
        case "heartbeat":
          return jsonReply(await this.groups.heartbeat({ group: str("p_group"), member: str("p_member"),
                                                         handle: handleOf("p_handle") }));
        case "leave":
          await this.groups.leave({ group: str("p_group"), member: str("p_member") });
          return new Response(null, { status: 204 });
        case "delete":
          await this.groups.delete({ group: str("p_group"), ownerToken: str("p_owner_token") });
          return new Response(null, { status: 204 });
        case "orders_key":
          return jsonReply(await this.groups.ordersKey({ group: str("p_group") }));
        default:
          return notFoundReply(url.pathname);
      }
    } catch (err) {
      if (err instanceof Refusal) return refusalReply(err.code);
      // Not of what came: a bug of ours, or a day whose writes are spent. The
      // app is told that it is the server's trouble, and the log by its name,
      // never with what the call carried.
      console.log(`relay: a groups call broke: ${err && err.name}`);
      return refusalReply("broken", 500);
    }
  }

  // -- the live sockets ------------------------------------------------------

  // Presence is the union of the live sockets' attachments: it survives a
  // hibernation because the attachments do. One pass over the sockets, reading
  // what each holds for `topic`.
  eachOnTopic(topic, fn, exceptSid = null) {
    for (const ws of this.ctx.getWebSockets()) {
      let att;
      try {
        att = ws.deserializeAttachment();
      } catch {
        continue;
      }
      // A socket the relay decided is gone is neither listened to nor sent to.
      if (!att || att.dead) continue;
      if (att.sid === exceptSid) continue;
      const t = att.topics ? topicGet(att.topics, topic) : undefined;
      if (t) fn(ws, att, t);
    }
  }

  topicState(topic) {
    // Null-prototype: a presence key may be "__proto__", "constructor" or
    // "toString" — on a plain object those would hit the prototype chain.
    const state = Object.create(null);
    this.eachOnTopic(topic, (_ws, att, t) => {
      if (!t.tracked) return;
      if (!Object.hasOwn(state, t.key)) state[t.key] = { metas: [] };
      state[t.key].metas.push(t.tracked);
    });
    return state;
  }

  broadcastDiff(topic, diff, exceptSid = null) {
    const text = JSON.stringify({ ref: null, event: "presence_diff", payload: diff, topic });
    this.eachOnTopic(topic, (ws) => {
      try {
        ws.send(text);
      } catch {
        // A socket that cannot take it is on its way out; its close cleans up.
      }
    }, exceptSid);
  }

  // The relay decides a socket is gone — bounded by rate, or with no sign of
  // life for the stale bound: the rest are told at the decision, not when the
  // socket happens to agree, and from then on nothing of it is listened to
  // nor sent.
  goesGone(ws, att, closeCode, closeReason) {
    att.dead = true;
    ws.serializeAttachment(att);
    if (att.topics) {
      for (const [topic, t] of Object.entries(att.topics)) {
        if (t.tracked) {
          this.broadcastDiff(topic, { joins: {}, leaves: { [t.key]: { metas: [t.tracked] } } });
        }
      }
    }
    try {
      ws.close(closeCode, closeReason);
    } catch {
      // The runtime answers the close for us at this compatibility date.
    }
  }

  // How many metas the topic holds among the live sockets, less the one the
  // given socket would replace.
  topicMetaCount(topic, exceptSid) {
    let n = 0;
    for (const ws of this.ctx.getWebSockets()) {
      let att;
      try {
        att = ws.deserializeAttachment();
      } catch {
        continue;
      }
      if (!att || att.dead || att.sid === exceptSid) continue;
      const t = att.topics ? topicGet(att.topics, topic) : undefined;
      if (t && t.tracked) n += 1;
    }
    return n;
  }

  // -- the stale look (no timers) -------------------------------------------

  // 75 s in production — three of the library's 25 s beats with nothing of
  // life. A Worker variable (RELAY_STALE_MS) shortens it for the checks; the
  // production configuration does not have one.
  staleAfterMs() {
    const n = Number(this.env && this.env.RELAY_STALE_MS);
    return Number.isFinite(n) && n > 0 ? n : STALE_MS;
  }

  // Not at every message: once every few seconds is enough.
  maybeSweep(now) {
    if (now - this._lastSweep < SWEEP_EVERY_MS) return;
    this._lastSweep = now;
    this.sweep(now);
  }

  // A PC that dies without closing stays as long as Cloudflare keeps the
  // connection — unless the relay looks. The look happens when something
  // wakes the object anyway (a message, a new socket): a socket with no sign
  // of life for the stale bound is gone. The signs are the socket's own
  // messages (att.lastSeen, in its attachment) and the beats the runtime
  // answered without waking the object (getWebSocketAutoResponseTimestamp).
  sweep(now) {
    const staleMs = this.staleAfterMs();
    const gone = [];
    for (const ws of this.ctx.getWebSockets()) {
      let att;
      try {
        att = ws.deserializeAttachment();
      } catch {
        continue;
      }
      if (!att || att.dead) continue;
      let life = att.lastSeen || 0;
      try {
        const beat = this.ctx.getWebSocketAutoResponseTimestamp(ws);
        if (beat instanceof Date) {
          const at = beat.getTime();
          if (at > life) life = at;
        }
      } catch {
        // No beat answered yet for this socket.
      }
      if (life > 0 && now - life > staleMs) gone.push([ws, att]);
    }
    for (const [ws, att] of gone) {
      this.goesGone(ws, att, 1001, "stale");
    }
  }

  // -- the messages ----------------------------------------------------------

  async webSocketMessage(ws, message) {
    let att;
    try {
      att = ws.deserializeAttachment();
    } catch {
      return;
    }
    if (!att || att.silent) return; // a version that is not 1.0.0: nothing
    // A socket the relay decided is gone is never listened to again.
    if (att.dead) return;

    // The rate bound: a bucket of RATE_BURST at once, refilled at RATE_PER_SEC.
    const now = Date.now();
    att.lastSeen = now; // a sign of life, kept in the attachment
    att.rate.tokens = Math.min(RATE_BURST, att.rate.tokens + ((now - att.rate.last) / 1000) * RATE_PER_SEC);
    att.rate.last = now;
    if (att.rate.tokens < 1) {
      // The relay decides it is gone: the rest are told at once — the
      // decision, not the socket's agreement.
      this.goesGone(ws, att, 1008, "rate");
      return;
    }
    att.rate.tokens -= 1;
    ws.serializeAttachment(att);
    // The look at the sockets: when something wakes the object, not at every
    // message.
    this.maybeSweep(now);

    // The size bound: larger than the app's largest frame by twenty times.
    if (typeof message !== "string" || message.length > MAX_MESSAGE) return;

    let msg;
    try {
      msg = JSON.parse(message);
    } catch {
      return; // text that is not JSON: nothing
    }
    if (!msg || typeof msg !== "object" || typeof msg.topic !== "string" || typeof msg.event !== "string") {
      return;
    }

    switch (msg.event) {
      case "phx_join":
        this.handleJoin(ws, att, msg);
        break;
      case "phx_leave":
        this.handleLeave(ws, att, msg);
        break;
      case "presence":
        this.handlePresence(ws, att, msg);
        break;
      case "broadcast":
        this.handleBroadcast(ws, att, msg);
        break;
      case "heartbeat":
        // The library's exact heartbeat never reaches here (the runtime answers
        // it); a heartbeat of any other shape is answered with its own ref.
        if (msg.topic === "phoenix") ws.send(reply(msg.ref, "ok", {}, "phoenix"));
        break;
      default:
        break; // an event nobody knows, access_token: nothing
    }
  }

  handleJoin(ws, att, msg) {
    const topic = msg.topic;
    const config = (msg.payload && msg.payload.config) || {};
    if (config.private === true) return; // a private topic without leave: nothing
    const presence = config.presence || {};
    const key = typeof presence.key === "string" ? presence.key : "";
    const broadcast = config.broadcast || {};
    if (topic.length > MAX_TOPIC_LEN) {
      ws.send(reply(msg.ref, "error", { reason: "topic too long" }, topic));
      return;
    }
    if (key.length > MAX_KEY_LEN) {
      ws.send(reply(msg.ref, "error", { reason: "key too long" }, topic));
      return;
    }
    const old = topicGet(att.topics, topic);
    if (!old && Object.keys(att.topics).length >= MAX_TOPICS) {
      ws.send(reply(msg.ref, "error", { reason: "topic limit" }, topic));
      return;
    }
    ws.send(reply(msg.ref, "ok", { postgres_changes: [] }, topic));
    if (old) {
      // The same topic joined twice on one socket: the old join ends. It gets
      // its phx_close with its own join_ref — so the library knows the one
      // that closes is the old join, not the new one — and if it had tracked,
      // the rest are told that it leaves: the ghost is gone at once, not when
      // the socket happens to close.
      ws.send(JSON.stringify({ ref: old.join_ref ?? null, event: "phx_close", payload: {}, topic }));
      if (old.tracked) {
        this.broadcastDiff(topic, { joins: {}, leaves: { [old.key]: { metas: [old.tracked] } } }, att.sid);
      }
    }
    topicSet(att.topics, topic, {
      key,
      self: broadcast.self === true,
      ack: broadcast.ack === true,
      join_ref: msg.join_ref ?? null,
      tracked: null,
    });
    ws.serializeAttachment(att);
    // Whoever comes in gets the presence of all that are there.
    ws.send(JSON.stringify({ ref: null, event: "presence_state", payload: this.topicState(topic), topic }));
  }

  handleLeave(ws, att, msg) {
    const topic = msg.topic;
    const t = topicGet(att.topics, topic);
    if (t) {
      if (t.tracked) {
        this.broadcastDiff(topic, { joins: {}, leaves: { [t.key]: { metas: [t.tracked] } } });
      }
      delete att.topics[topic];
      ws.serializeAttachment(att);
    }
    ws.send(reply(msg.ref, "ok", {}, topic));
    // The close carries the join_ref of the join that ends, as in the
    // recording: with it the library knows which join closes.
    ws.send(JSON.stringify({ ref: t ? (t.join_ref ?? null) : null, event: "phx_close", payload: {}, topic }));
  }

  handlePresence(ws, att, msg) {
    const topic = msg.topic;
    const t = topicGet(att.topics, topic);
    if (!t) return; // a track on a topic not joined: nothing
    const payload = msg.payload || {};
    if (payload.event === "track") {
      const metaPayload = payload.payload;
      if (!metaPayload || typeof metaPayload !== "object" || Array.isArray(metaPayload)) {
        ws.send(reply(msg.ref, "ok", {}, topic));
        return;
      }
      // The presence bound: an oversized meta is dropped without a sound, but
      // the track is still answered, as the recording answers every track.
      if (byteLen(metaPayload) > MAX_META) {
        ws.send(reply(msg.ref, "ok", {}, topic));
        return;
      }
      // The bound of the design: at most 64 metas in one topic (the app keeps
      // at most 64 rows). A track that would add a meta beyond it is dropped
      // without a sound — but answered, as every track is.
      if (!t.tracked && this.topicMetaCount(topic, att.sid) >= MAX_METAS) {
        ws.send(reply(msg.ref, "ok", {}, topic));
        return;
      }
      const old = t.tracked;
      // An identical re-track tells nothing, as in the recording: compare the
      // words without the reference, which is new every time.
      if (old && JSON.stringify(withoutRef(old)) === JSON.stringify(metaPayload)) {
        ws.send(reply(msg.ref, "ok", {}, topic));
        return;
      }
      const before = Object.values(att.topics).reduce((sum, x) => sum + (x.tracked ? byteLen(withoutRef(x.tracked)) : 0), 0);
      const meta = { phx_ref: phxRef(), ...metaPayload };
      if (before - (old ? byteLen(withoutRef(old)) : 0) + byteLen(metaPayload) > MAX_TRACKED_TOTAL) {
        ws.send(reply(msg.ref, "ok", {}, topic));
        return;
      }
      t.tracked = meta;
      ws.serializeAttachment(att);
      this.broadcastDiff(topic, { joins: { [t.key]: { metas: [meta] } }, leaves: {} });
      ws.send(reply(msg.ref, "ok", {}, topic));
    } else if (payload.event === "untrack") {
      if (t.tracked) {
        const old = t.tracked;
        t.tracked = null;
        ws.serializeAttachment(att);
        this.broadcastDiff(topic, { joins: {}, leaves: { [t.key]: { metas: [old] } } });
      }
      ws.send(reply(msg.ref, "ok", {}, topic));
    }
  }

  handleBroadcast(ws, att, msg) {
    const topic = msg.topic;
    const t = topicGet(att.topics, topic);
    if (!t) {
      ws.send(reply(msg.ref, "error", { reason: "unmatched topic" }, topic));
      return;
    }
    const payload = msg.payload || {};
    if (t.ack) ws.send(reply(msg.ref, "ok", {}, topic));
    const echo = JSON.stringify({
      ref: null,
      event: "broadcast",
      payload: { event: payload.event, payload: payload.payload, type: "broadcast" },
      topic,
    });
    this.eachOnTopic(topic, (other, oatt) => {
      if (oatt.sid === att.sid && !t.self) return; // self off: not back to the sender
      try {
        other.send(echo);
      } catch {
        // A socket that cannot take it is on its way out.
      }
    });
  }

  async webSocketClose(ws, code, reason, wasClean) {
    // One that goes is told to the rest, whether it left cleanly or not.
    let att;
    try {
      att = ws.deserializeAttachment();
    } catch {
      att = null;
    }
    // A socket the relay decided is gone was told to the rest at that
    // decision: nothing more is told now.
    if (att && att.topics && !att.dead) {
      for (const [topic, t] of Object.entries(att.topics)) {
        if (t.tracked) {
          this.broadcastDiff(topic, { joins: {}, leaves: { [t.key]: { metas: [t.tracked] } } });
        }
      }
    }
    try {
      ws.close(code, reason);
    } catch {
      // The runtime answers the close for us at this compatibility date.
    }
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    // The key before the socket: a wrong key, or none, is refused with 401
    // before anything opens. The key is never logged.
    let apikey = url.searchParams.get("apikey");
    if (apikey === null || apikey === "") apikey = request.headers.get("apikey");
    if (!apikey) {
      return new Response(KEY_MISSING_BODY, { status: 401, headers: { "content-type": "application/json" } });
    }
    if (!env.RELAY_KEY || apikey !== env.RELAY_KEY) {
      return new Response(KEY_INVALID_BODY, { status: 401, headers: { "content-type": "application/json" } });
    }
    // The time that they all go by, of 1970, is told here and not by the object.
    // On Cloudflare a clock stands still while its program works, and catches up
    // little by little afterwards; and looking at a password is work. The
    // object's was seen a whole second late while some entered a private group
    // (2026-12-26). This one does nothing that takes time.
    if (url.pathname === "/rest/v1/rpc/groups_clock" && request.method === "POST") return jsonReply(Date.now());
    const hub = env.HUB.get(env.HUB.idFromName("hub"));
    // One object for everything else: the socket, the status, the groups' calls
    // and the shared settings. What is none of them is nowhere, and the object
    // is not woken for it.
    if (url.pathname === "/status" && request.method === "GET") return hub.fetch(request);
    if ((request.headers.get("upgrade") || "").toLowerCase() === "websocket") return hub.fetch(request);
    if (url.pathname === "/rest/v1/config" && request.method === "GET") return hub.fetch(request);
    if (url.pathname.startsWith("/rest/v1/rpc/groups_") && request.method === "POST") return hub.fetch(request);
    if (SQL_PATHS.has(url.pathname) && request.method === "POST") return hub.fetch(request);
    if (TABLE_PATH.test(url.pathname) && TABLE_METHODS.has(request.method)) return hub.fetch(request);
    return notFoundReply(url.pathname);
  },
};
