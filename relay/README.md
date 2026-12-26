# The relay — putting it on Cloudflare

A functional clone of Supabase Realtime: one Worker, one Durable Object
(`src/index.js`), no build step. The design is
`docs/superpowers/specs/2026-12-25-relay-design.md`; the checks are
`tests/check_relay.py`.

The commands, one after another, and what each one asks for:

1. `npm install` — in this folder. Downloads wrangler (it needs Node 22.19 or
   newer); asks for nothing else.
2. `npx wrangler dev --var RELAY_KEY:test-key` — runs it locally on
   http://127.0.0.1:8787. Asks for nothing: no account, no deploy. The relay
   refuses everything while `RELAY_KEY` is unset, so development and
   production both need the key. To see that it works, run the checks from the
   repository root with the app's environment:
   `.venv\Scripts\python.exe relay\tests\check_relay.py` — its last line is
   `FAILURES: none`. They start their own local server and stop it by its id.
3. `npx wrangler login` — asks for your Cloudflare account: it opens the
   browser, you authorise, it comes back.
4. `npx wrangler secret put RELAY_KEY` — asks for the value of the key: paste
   the secret the app will use as its `realtime.supabase_key`. It is never
   logged, and it is the whole door: without it every request is refused.
5. `npx wrangler deploy` — asks for nothing more; it prints the worker's
   address, `https://relay.<your-subdomain>.workers.dev`.

To see that it works in production: that address answers the protocol. The
app will have a setting of its own for the relay's address — a later step, not
this worker's — and it must NOT be pointed here with `realtime.supabase_url`:
the groups, their passwords and the shared settings live in Supabase and are
asked for at that same address, so the app would lose them. `RELAY_KEY` is the
project's publishable key, the one the app already sends. A smoke test without
the app: ask the address for a socket without a key —
`https://<address>/realtime/v1/websocket?vsn=1.0.0` must answer HTTP 401
"No API key found in request", and with a wrong key, "Invalid API key".
