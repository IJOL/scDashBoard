# Supabase shared configuration and install script — design

Piece 1 of 3 of the "never edit config.json by hand" work, in the order the
user chose: (1) Supabase install script and shared configuration, (2) the
new custom-drawn window with auto-generated settings, (3) moving the overlay
with keyboard and mouse. Pieces 2 and 3 get their own designs.

## Intent

The group settings of scDashBoard (the realtime channel and its rates) must
be the same for every participant, and nobody should ever edit
`config.json` by hand. The settings live in a dedicated Supabase project.
One install script prepares that project once and is re-run to change the
shared values. The app only reads them. This follows SCLogAnalyzer's
"dynamic config from the data provider" idea (`apply_dynamic_config`, a
key/value `Config` table), without its runtime SQL setup.

## Goals

- A new Supabase project used only by scDashBoard, prepared by a script that
  can be re-run safely (idempotent).
- Shared settings in a key/value table that every client reads at startup
  and on every realtime (re)connect.
- The realtime bridge works with a new project's publishable key.
- Changing a shared value means re-running the script. It shows each shared
  setting with its current value and asks for the new one. No file is
  edited by hand.
- At the end, the script prints the project URL and the publishable key
  that participants paste once into the app's settings.

## Non-goals

- The settings window (piece 2). Until it exists, the URL and the key still
  go in through the existing configuration path.
- Editing shared values from inside the app, or any admin role in the app.
- Supporting SCLogAnalyzer's project or its tables.

## Anti-goals (a failure even if it works)

- Any function or policy that lets the anon key run SQL or write the config
  table. SCLogAnalyzer's `run_sql` (`SECURITY DEFINER`, callable through
  RPC with the anon key that every client carries) lets anyone with the app
  run arbitrary SQL. Nothing like it may exist here.
- An admin secret (service_role key, database password, access token) stored
  on a player machine or in the repository.
- A seed or values file that has to be edited by hand to change a shared
  value.

## Constraints

- New project, only for scDashBoard (user decision).
- Supabase CLI, run through `npx` with a pinned version
  (`npx --yes supabase@3.7.0`). Nothing is installed globally. This machine
  has Node 24 and npm, and no scoop, no Docker, no global CLI.
- No Docker, so no local Supabase stack to test migrations against.
- The agent never runs anything against the user's real Supabase project.
  The first real run is the user's: it needs their access token and
  database password anyway.
- Realtime broadcast and presence need no tables.
- New projects use the new API keys: `sb_publishable_...` for clients and
  `sb_secret_...` for servers (CLI 3.7 `projects api-keys`). A publishable
  key is not a JWT, so the project URL cannot be derived from it.
  supabase-py 2.15.3 (the current pin) rejects it with "Invalid API key";
  2.34.3 accepts both formats, and its realtime API keeps every method the
  bridge uses with the same signatures (checked offline on 2026-12-19).
  Added after approval, with the user's OK: upgrade the pin to
  `supabase==2.34.3`.

## Approaches considered

- **A. Python script with the Postgres connection string.** It runs
  idempotent SQL from the project venv. No extra tools are needed, but
  there is no versioned migration history.
- **B. Supabase CLI with versioned migrations in the repo. The user picked
  this one.** It is the official tool: schema history lives in
  `supabase/migrations/`, `db push --remote` applies only new migrations,
  `db query --remote` runs SQL for the values, and `db advisors --remote`
  checks security.
- **C. REST API with the service_role key.** It can write rows but cannot
  create tables, so it is not enough for an install. Discarded.

## Design

### Repository layout

- `supabase/config.toml`, created by `supabase init`.
- `supabase/migrations/<timestamp>_shared_config.sql`, the schema below.
- `supabase/.temp/` (link state) is gitignored.
- `tools/supabase_setup.py` is the install and update script. It runs from
  the project venv and wraps the pinned CLI.

### Schema (first migration)

```sql
create table public.config (
  key        text primary key,
  value      jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.config enable row level security;
create policy "config is readable by clients"
  on public.config for select to anon, authenticated using (true);
revoke insert, update, delete, truncate on public.config from anon, authenticated;
```

There is no write policy and no write grant for client roles. Only the
script writes, through the CLI with the owner's credentials. Values are
JSON, so numbers stay numbers and strings stay strings.

### The install and update script

`tools/supabase_setup.py`, interactive, safe to re-run. Every step is
skipped when it is already done:

1. Check that `npx` exists. Tell the user to install Node.js if it is
   missing.
2. `supabase login`, if there is no token yet. The CLI stores it in the OS
   keyring.
3. `supabase link`, if the repo is not linked yet. The CLI asks for the
   project and the database password itself.
4. `supabase db push --remote`. Without `--yes`, so the user sees the CLI's
   own plan and confirms it.
5. Shared values. Read the current rows with
   `supabase db query --remote --read-only --output-format json "select key, value from public.config"`.
   For each shared key, show the current value (or the template default when
   absent) and ask for a new one: Enter keeps it. Validate the type against
   the default's type. Write all changes in one upsert through
   `supabase db query --remote`. Values reach SQL as JSON literals with
   proper quoting, never by string concatenation of raw input.
6. `supabase db advisors --remote`, then print what it finds, so a security
   regression (for example a write policy) shows up at install time.
7. Print what participants paste into the app: the project URL
   (`https://<ref>.supabase.co`, from the linked ref) and the publishable
   key, read from `supabase projects api-keys --output-format json`
   without `--reveal`. The publishable key is public by design. Nothing
   secret is printed or saved by the script.

### Shared keys

The `realtime` keys that must match across the group: `channel`, `event`,
`broadcast_interval_s`, `heartbeat_interval_s`, `stale_after_s`. Their
defaults are the template values. The list lives in one place in code and
is used by both the script and the app.

### App side

- A small `SharedConfig` component fetches `public.config` over HTTPS from
  PostgREST (`GET <url>/rest/v1/config?select=key,value`) at startup and on
  every realtime (re)connect, when `realtime.supabase_key` is set. It sends
  the key in the `apikey` header only: a publishable key is not a JWT, so
  it never goes in `Authorization: Bearer`.
- The project URL is `realtime.supabase_url` when set. Only a legacy JWT
  anon key can still be decoded for its `ref`. Both the bridge and
  `SharedConfig` resolve the URL the same way.
- supabase-py is pinned to 2.34.3, so the realtime bridge accepts
  publishable keys.
- Precedence for shared keys: template default, then local `config.json`,
  then shared. Shared wins, because the group must agree on the channel.
  Local keys are untouched.
- The last fetched values are cached in `config.json` under `shared_cache`,
  so an offline start still uses the group's values. The cache is written by
  the app, never by hand.
- The realtime bridge reads the merged values, as it does today through
  `ConfigManager`.
- Errors (no key, network down, table missing) are logged and published on
  the realtime status channel. The app keeps running on cache or defaults.

### Tests

- The script is tested against a fake `supabase` executable that records
  its arguments and returns canned JSON. The tests cover skip-when-done,
  keep-on-Enter, type validation and the shape of the upsert SQL.
- `SharedConfig` is tested with a fake client: precedence, cache write and
  read, and fallbacks on errors.
- The migration cannot run locally without Docker. It is reviewed by
  reading, and the first real `db push` plus `db advisors` is the user's
  run.

## Left to the builder

The exact prompt wording, how to detect "already logged in or linked" from
the CLI, how to render JSON values in the prompts, the timestamp of the
migration file name, and log and status messages.
