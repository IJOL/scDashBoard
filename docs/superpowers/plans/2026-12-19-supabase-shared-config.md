# Supabase Shared Configuration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A dedicated Supabase project holds the group settings in a read-only `config` table. An idempotent install script on the pinned Supabase CLI prepares the project and updates the values. The app reads them with no user authentication, and the realtime bridge works with a new project's publishable key.

**Architecture:** The schema is a versioned CLI migration under `supabase/`. `tools/supabase_setup.py` wraps `npx --yes supabase@3.7.0` and is safe to re-run. In the app, `helpers/core/shared_config.py` fetches the table from PostgREST with the publishable key (anonymous `anon` role). `ConfigManager` gains a shared layer that wins over local values for the shared keys and is cached in `config.json`. The bridge refreshes the shared values at the start of every session.

**Tech Stack:** Python 3.12, supabase-py 2.34.3 (realtime), stdlib `urllib` for PostgREST, Supabase CLI 3.7.0 through `npx` (Node 24), dependency-free test scripts.

**Spec:** `docs/superpowers/specs/2026-12-19-supabase-shared-config-design.md`

## Global Constraints

- App users never authenticate: clients use only the publishable key, as role `anon`, with no login and no accounts. Only the project owner logs into the CLI, when running the install script.
- No function, policy or grant lets `anon` or `authenticated` run SQL or write `public.config`. No `run_sql`.
- No admin secret (database password, access token, `sb_secret_...`) is printed, saved, logged or committed. `projects api-keys` is never called with `--reveal`.
- `db push` is never called with `--yes`: the user confirms the CLI's own plan.
- Nobody edits `config.json` by hand. The app writes `shared_cache`; the script asks for values interactively.
- Supabase CLI only as `npx --yes supabase@3.7.0`; nothing installed globally.
- supabase-py pinned to exactly `supabase==2.34.3`.
- Shared keys, exactly: `realtime.channel`, `realtime.event`, `realtime.broadcast_interval_s`, `realtime.heartbeat_interval_s`, `realtime.stale_after_s`. Defaults are the template values.
- PostgREST requests send the key in the `apikey` header only, never `Authorization: Bearer`.
- The agent never runs the script or any `--remote` CLI command against the user's real project. Tests use fakes.
- Work in the worktree `C:\Users\nacho\git\scDashBoard-worktrees\supabase-shared-config` (branch `supabase-shared-config`), with absolute paths and `git -C`. Commit messages are in English and end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Rebase onto `main` after each commit.
- Tests are dependency-free scripts with the repo's `check(name, cond, detail)` pattern, run as `<worktree>\.venv\Scripts\python.exe -B tests\<file>.py`. Expected last line: `FAILURES: none`.

## Review Focus

1. **The JSON shape of the CLI's `--output-format json` for `db query` and `projects api-keys` is unverified** (no real project to try). The parsers must accept a bare list of row objects as well as an object wrapping them (`rows`, `data` or `result`). Anything else stops the script with the raw output shown, never silently.
2. **Bad or foreign rows in `public.config`**, for example an unknown key, or `"fast"` for an interval. The app keeps only the shared keys whose value has the default's type (`int` is accepted where the default is a `float`), and logs and skips the rest.
3. **Network down, wrong key (HTTP 401) or table missing (HTTP 404) at session start.** The app keeps running on the cache, or on the defaults when there is no cache, and publishes the failure on `realtime.status`. Nothing crashes.
4. **A publishable key without `realtime.supabase_url`.** The bridge reports `disabled` with the detail "set realtime.supabase_url (publishable keys carry no project URL)", not "missing key".
5. **A typed value containing a quote, a backslash or non-ASCII** (a channel name such as `o'neil-ñ`). The upsert SQL escapes it, and the stored JSON round-trips exactly.

Also check by hand at the user's first run: the new project allows public Realtime channels. Unauthenticated presence and broadcast depend on it.

---

### Task 1: supabase-py 2.34.3 and URL resolution for publishable keys

**Files:**
- Create: `C:\Users\nacho\git\scDashBoard-worktrees\supabase-shared-config\.venv\` (worktree venv; gitignored)
- Modify: `requirements.txt` (pin and its comment)
- Modify: `src/helpers/realtime/payload.py` (add `resolve_supabase_url`)
- Modify: `src/helpers/realtime/bridge.py:144-156` (use it; clear disabled detail)
- Test: `tests/test_realtime.py` (new section)

**Interfaces:**
- Produces: `resolve_supabase_url(api_key: str, url_override: str = "") -> str | None` in `helpers.realtime.payload`: returns the stripped override with no trailing `/` when set, else `supabase_url_from_key(api_key)`, which yields None for non-JWT keys.
- Produces: `is_publishable_key(api_key: str) -> bool`, true for the `sb_publishable_` prefix.

- [ ] **Step 1: Create the worktree venv and install the pins with the new supabase version**

Change `requirements.txt` to `supabase==2.34.3` and update its comment ("new API keys (sb_publishable_) need ≥ 2.34; verified 2026-12-19"). Then:
Run: `py -3 -m venv C:\Users\nacho\git\scDashBoard-worktrees\supabase-shared-config\.venv` and `C:\Users\nacho\git\scDashBoard-worktrees\supabase-shared-config\.venv\Scripts\python.exe -m pip install -r C:\Users\nacho\git\scDashBoard-worktrees\supabase-shared-config\requirements.txt`
Expected: `pip show supabase` reports `Version: 2.34.3`.

- [ ] **Step 2: Write the failing tests** (new section in `tests/test_realtime.py`)

```python
check("override wins and loses its trailing slash",
      resolve_supabase_url("sb_publishable_x", " https://abc.supabase.co/ ") == "https://abc.supabase.co")
check("publishable key alone has no URL", resolve_supabase_url("sb_publishable_x") is None)
check("legacy JWT still yields its URL", resolve_supabase_url(LEGACY_KEY) == "https://abcdefghijklmnopqrst.supabase.co")
check("publishable prefix detected", is_publishable_key("sb_publishable_x") and not is_publishable_key(LEGACY_KEY))
# 2.34 delivers broadcasts as a TypedDict {"event", "payload", "meta"}
bridge = RealtimeBridge(FakeBus(), FakeConfig({"realtime.supabase_key": "sb_publishable_x"}))
bridge._handle = "Me"
bridge._on_broadcast({"event": "scdashboard-event", "meta": {"id": "1"},
                      "payload": {"username": "Other", "event_data": {"type": PLAYER_STATE_TYPE}}})
check("TypedDict broadcast reaches the participant table", "Other" in bridge._states)
# Review Focus 4
statuses = []
quiet = RealtimeBridge(StatusBus(statuses), FakeConfig({"realtime.supabase_key": "sb_publishable_x"}))
check("publishable key without URL disables with a clear detail",
      asyncio.run(quiet._session()) == (False, False)
      and statuses[-1]["state"] == "disabled" and "realtime.supabase_url" in statuses[-1]["detail"])
```

`LEGACY_KEY` is built in the test from `{"ref": "abcdefghijklmnopqrst"}` the way section 1 already builds one. `FakeBus`, `StatusBus` (it records `publish(channel, content)` contents) and `FakeConfig(values)` are small classes in the test file. `PLAYER_STATE_TYPE` is imported from `helpers.realtime.bridge`.

- [ ] **Step 3: Run the tests and verify they fail**

Run: `...\.venv\Scripts\python.exe -B tests\test_realtime.py`
Expected: `ImportError` for `resolve_supabase_url`.

- [ ] **Step 4: Implement `resolve_supabase_url` and `is_publishable_key` in `payload.py`; use them in `bridge._session`**

In `_session`: `url = resolve_supabase_url(self._key, self._url_override)`. With no key: keep "no supabase_key configured". With a key but no URL and `is_publishable_key(self._key)`: report `disabled` with the detail "set realtime.supabase_url (publishable keys carry no project URL)".

- [ ] **Step 5: Run every test file and verify they pass**

Run: each `tests\test_*.py` with the worktree venv.
Expected: `FAILURES: none` in all of them.

- [ ] **Step 6: Commit and rebase**

```bash
git -C <worktree> add requirements.txt src/helpers/realtime/payload.py src/helpers/realtime/bridge.py tests/test_realtime.py
git -C <worktree> commit -m "Accept publishable Supabase keys: pin supabase 2.34.3 and resolve the project URL"
git -C <worktree> rebase main
```

---

### Task 2: Shared keys and the shared layer in ConfigManager

**Files:**
- Create: `src/helpers/core/shared_config.py` (keys and validation; the fetch arrives in Task 3)
- Modify: `src/helpers/core/config_utils.py` (shared layer, cache)
- Test: `tests/test_shared_config.py` (new)

**Interfaces:**
- Produces in `helpers.core.shared_config`:
  - `SHARED_KEYS: tuple[str, ...]`, exactly the five keys of Global Constraints, in that order.
  - `shared_defaults(template: dict) -> dict[str, object]`: each shared key and its value in the nested template dict.
  - `validate_shared(values: dict, defaults: dict) -> dict[str, object]`: keeps only shared keys whose value has the default's type. `int` is accepted for a `float` default and converted to `float`; `bool` is never accepted as a number. Each dropped key is logged at WARNING with its name and no value.
- Produces in `ConfigManager`:
  - `apply_shared(values: dict, cache: bool = True) -> None`: replaces the shared layer with `validate_shared(values, shared_defaults(template))`. When `cache` is true, also stores it under the top-level `shared_cache` key and saves.
  - `get(path)` returns the shared layer's value for any path in `SHARED_KEYS` that the layer holds, else behaves as today.
  - On construction, the shared layer starts from the validated `shared_cache` in `config.json`, if present.

- [ ] **Step 1: Write the failing tests** (`tests/test_shared_config.py`)

Redirect `config_utils.CONFIG_PATH` and `config_utils.TEMPLATE_PATH` to temp files before building each `ConfigManager()`. The template's `realtime` holds `channel: "scdashboard"` and `broadcast_interval_s: 1.0`; the local file sets `realtime.channel: "mine"`.

```python
check("five shared keys in order", SHARED_KEYS == ("realtime.channel", "realtime.event",
      "realtime.broadcast_interval_s", "realtime.heartbeat_interval_s", "realtime.stale_after_s"))
check("local beats template before any shared value", cm.get("realtime.channel") == "mine")
cm.apply_shared({"realtime.channel": "group", "telemetry.target": "1.2.3.4:1"})
check("shared beats local", cm.get("realtime.channel") == "group")
check("non-shared keys are ignored", cm.get("telemetry.target") != "1.2.3.4:1")
cm.apply_shared({"realtime.broadcast_interval_s": "fast"})          # Review Focus 2
check("wrongly typed value dropped, default kept", cm.get("realtime.broadcast_interval_s") == 1.0)
cm.apply_shared({"realtime.broadcast_interval_s": 2})
check("int accepted for a float default", cm.get("realtime.broadcast_interval_s") == 2.0)
check("bool never accepted as a number",
      validate_shared({"realtime.stale_after_s": True}, {"realtime.stale_after_s": 120}) == {})
cm.apply_shared({"realtime.channel": "group"})
check("cache persisted", json.loads(CONFIG.read_text())["shared_cache"] == {"realtime.channel": "group"})
check("a fresh instance starts from the cache", ConfigManager().get("realtime.channel") == "group")
```

- [ ] **Step 2: Run and verify they fail**

Run: `...\.venv\Scripts\python.exe -B tests\test_shared_config.py`
Expected: `ModuleNotFoundError: helpers.core.shared_config`.

- [ ] **Step 3: Implement `shared_config.py` (keys, defaults, validation) and the `ConfigManager` shared layer**

`shared_config.py` must not import `config_utils`, which avoids a cycle. `config_utils` imports from it. The shared layer is a plain dict guarded by the existing lock.

- [ ] **Step 4: Run all test files and verify they pass**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/helpers/core/shared_config.py src/helpers/core/config_utils.py tests/test_shared_config.py
git -C <worktree> commit -m "Add the shared configuration layer: five group keys that win over local values, cached locally"
git -C <worktree> rebase main
```

---

### Task 3: Fetch the shared values from PostgREST at every realtime session

**Files:**
- Modify: `src/helpers/core/shared_config.py` (fetch and refresh)
- Modify: `src/helpers/realtime/bridge.py` (`_load_settings`, refresh at session start)
- Test: `tests/test_shared_config.py` (new section)

**Interfaces:**
- Consumes: `resolve_supabase_url` (Task 1); `ConfigManager.apply_shared`, `SHARED_KEYS` (Task 2).
- Produces in `helpers.core.shared_config`:
  - `class SharedConfigError(Exception)`.
  - `fetch_shared(url: str, key: str, opener=urllib.request.urlopen, timeout: float = 10.0) -> dict[str, object]`: `GET {url}/rest/v1/config?select=key,value` with headers `apikey: <key>` and `Accept: application/json`, and no `Authorization`. Returns `{row["key"]: row["value"]}` over the JSON list. Any `urllib.error.URLError`, non-JSON body or non-list body raises `SharedConfigError` with a message that never contains the key.
  - `refresh_shared(config, opener=urllib.request.urlopen) -> str`: reads `realtime.supabase_key` and `realtime.supabase_url` from `config` and resolves the URL. Returns `"no-key"` without a request when the key or URL is missing. Otherwise fetches and calls `config.apply_shared(values)`, returning `"ok"`. On `SharedConfigError` it returns `"cached"` when a shared layer already exists, else `"defaults"`, and the layer stays as it was.
- Produces in `RealtimeBridge`:
  - `_load_settings()`: the existing `__init__` reads of channel, event, rates, key and URL, moved verbatim and called from `__init__`.
  - At the start of `_session`, before any connect: `result = await asyncio.to_thread(refresh_shared, self._config)`, then `self._load_settings()`, then `self._status("shared_config", result=result)`. The bridge keeps its `config` as `self._config`.

- [ ] **Step 1: Write the failing tests**

A `FakeOpener(response=None, error=None)` records the `urllib.request.Request` it receives and returns an object with `read()` and context-manager methods, or raises `error`.

```python
req_rows = [{"key": "realtime.channel", "value": "group"}, {"key": "x.y", "value": 1}]
opener = FakeOpener(json.dumps(req_rows).encode())
check("rows fetched as a dict", fetch_shared("https://p.supabase.co", "sb_publishable_k", opener) == {"realtime.channel": "group", "x.y": 1})
check("GET on the config table", opener.request.full_url == "https://p.supabase.co/rest/v1/config?select=key,value")
check("apikey header only", opener.request.get_header("Apikey") == "sb_publishable_k" and opener.request.get_header("Authorization") is None)
for name, err in (("401", HTTPError(url, 401, "Unauthorized", {}, None)),     # Review Focus 3
                  ("404", HTTPError(url, 404, "Not Found", {}, None)),
                  ("offline", URLError("down"))):
    check(f"{name} keeps defaults", refresh_shared(cm_without_cache, FakeOpener(error=err)) == "defaults")
check("failure with a cache keeps the cache", refresh_shared(cm_with_cache, FakeOpener(error=URLError("down"))) == "cached"
      and cm_with_cache.get("realtime.channel") == "cached-group")
check("error text never contains the key", "sb_publishable_k" not in str(caught_error))
check("no key, no request", refresh_shared(cm_no_key, FakeOpener(error=AssertionError())) == "no-key")
check("ok applies the values", refresh_shared(cm, opener) == "ok" and cm.get("realtime.channel") == "group")
```

- [ ] **Step 2: Run and verify they fail**

Expected: `ImportError: cannot import name 'fetch_shared'`.

- [ ] **Step 3: Implement `SharedConfigError`, `fetch_shared`, `refresh_shared`; refactor the bridge to `_load_settings` and refresh at session start**

- [ ] **Step 4: Run all test files and verify they pass**

Expected: `FAILURES: none` everywhere, `test_realtime.py` included.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/helpers/core/shared_config.py src/helpers/realtime/bridge.py tests/test_shared_config.py
git -C <worktree> commit -m "Fetch the group settings from Supabase at the start of every realtime session"
git -C <worktree> rebase main
```

---

### Task 4: Supabase project files and the install script

**Files:**
- Create: `supabase/` via `npx --yes supabase@3.7.0 init` run in the worktree (local only; CLI 3.7 writes `supabase/config.jsonc`)
- Create: `supabase/migrations/20261219000000_shared_config.sql` (the spec's SQL, verbatim)
- Modify: `.gitignore` (add `supabase/.temp/` and `supabase/.branches/` if `init` did not)
- Create: `tools/supabase_setup.py`
- Modify: `README.md` (section "Group settings (Supabase)") and `HANDOVER.md` (machine setup: the script, no user auth)
- Test: `tests/test_supabase_setup.py` (new)

**Interfaces:**
- Consumes: `SHARED_KEYS`, `shared_defaults` (Task 2).
- Produces in `tools/supabase_setup.py`:
  - `CLI = ("npx", "--yes", "supabase@3.7.0")`.
  - `run_cli(args: list[str], runner=subprocess.run, capture: bool = False) -> subprocess.CompletedProcess`: calls `runner([*CLI, *args], cwd=REPO_ROOT, text=True, capture_output=capture)`, with `shell=True` on Windows so `npx.cmd` resolves.
  - `linked_ref(root: Path) -> str | None`: the stripped content of `supabase/.temp/project-ref`, or None.
  - `is_logged_in(runner) -> bool`: `projects list --output-format json` exits 0.
  - `parse_rows(text: str) -> list[dict]`: a JSON list of objects, or an object wrapping one under `rows`, `data` or `result`. Anything else raises `ValueError` carrying the raw text.
  - `read_shared(runner) -> dict[str, object]`: `db query --remote --read-only --output-format json "select key, value from public.config"` turned into a dict with `parse_rows`. A `value` that arrives as a JSON string is decoded.
  - `prompt_values(current: dict, defaults: dict, ask=input, say=print) -> dict[str, object]`: for each `SHARED_KEYS` entry, shows the current value or the default and asks. Empty input keeps it. Otherwise it parses to the default's type (`float(...)` for floats, `int(...)` for ints, raw text for strings) and asks again on a parse error. Returns only the changed keys.
  - `upsert_sql(values: dict) -> str`: one `insert into public.config (key, value) values (...), ... on conflict (key) do update set value = excluded.value, updated_at = now();`. Each value is `json.dumps(value, ensure_ascii=False)` inside a SQL literal with `'` doubled, cast `::jsonb`. Keys must be in `SHARED_KEYS`, otherwise `ValueError`.
  - `publishable_key(runner) -> str | None`: `projects api-keys --output-format json`, with no `--reveal`. It returns the first string value, in any row from `parse_rows`, that starts with `sb_publishable_`.
  - `main(runner=subprocess.run, ask=input, say=print) -> int`: the spec's steps 1-7, each skipped when done. `db push --remote` runs without `--yes`, and the script stops with exit 1 if it returns non-zero. Advisors run as `db advisors --remote --type security --level warn`. The end prints `https://<ref>.supabase.co` and the publishable key, labelled as the values participants paste.

- [ ] **Step 1: Generate the CLI project and write the migration**

Run in the worktree: `npx --yes supabase@3.7.0 init`
Expected: `supabase/config.jsonc` exists. Write the migration file with the spec's SQL exactly.

- [ ] **Step 2: Write the failing tests** (`tests/test_supabase_setup.py`)

`FakeRunner(script)` maps a key (the CLI args after `CLI`, joined) to `(returncode, stdout)` and records every call.

```python
check("rows from a bare list", parse_rows('[{"key":"a","value":1}]') == [{"key": "a", "value": 1}])   # Review Focus 1
check("rows from a wrapper", parse_rows('{"rows":[{"key":"a","value":1}]}') == [{"key": "a", "value": 1}])
check("unknown shape raises with the raw text", raises_value_error_containing('{"weird":1}', "weird"))
answers = iter(["", "fast", "2", ""])                                   # keep, bad, then 2, keep
check("Enter keeps, bad input re-asks, typed value parsed",
      prompt_values({"realtime.channel": "g"}, DEFAULTS, ask=lambda _: next(answers), say=lambda *_: None)
      == {"realtime.broadcast_interval_s": 2.0})
sql = upsert_sql({"realtime.channel": "o'neil-ñ\\x"})                    # Review Focus 5
check("quote doubled, non-ASCII kept, backslash kept",
      "'\"o''neil-ñ\\\\x\"'::jsonb" in sql and "on conflict (key) do update" in sql)
check("foreign key refused", raises_value_error(lambda: upsert_sql({"x.y": 1})))
check("publishable key picked, secrets never requested",
      publishable_key(runner_with_keys) == "sb_publishable_abc" and not any("--reveal" in c for c in runner_with_keys.calls))
check("login and link skipped when done", not called(full_run, "login") and not called(full_run, "link"))
check("db push never gets --yes", any(c.startswith("db push --remote") and "--yes" not in c for c in full_run.calls))
check("unchanged values send no upsert", not any("insert into public.config" in c for c in keep_all_run.calls))
```

`full_run` drives `main()` with a temp `supabase/.temp/project-ref` present, `projects list` returning 0, empty prompts, and canned query, api-keys and advisors output.

- [ ] **Step 3: Run and verify they fail**

Expected: `ModuleNotFoundError: supabase_setup`.

- [ ] **Step 4: Implement `tools/supabase_setup.py`**

Validate each changed value with `validate_shared` from Task 2 before building the SQL. The upsert goes through `run_cli(["db", "query", "--remote", sql])`, so the CLI asks the user to confirm the hosted write.

- [ ] **Step 5: Run all test files and verify they pass**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 6: Document and commit**

README section "Group settings (Supabase)": a new project; the owner runs `.venv\Scripts\python.exe tools\supabase_setup.py` once, and again to change a shared value; participants paste the printed URL and publishable key, with no account or login; the five shared keys. HANDOVER: one line under Machine setup pointing to that section.

```bash
git -C <worktree> add supabase tools/supabase_setup.py tests/test_supabase_setup.py .gitignore README.md HANDOVER.md
git -C <worktree> commit -m "Add the Supabase project, the read-only config table and the idempotent install script"
git -C <worktree> rebase main
```

---

### Finish

- [ ] Run every `tests\test_*.py` with the worktree venv: `FAILURES: none` everywhere.
- [ ] `git -C <worktree> rebase main`, then from the main checkout `git merge --ff-only supabase-shared-config`, `git worktree remove <worktree>` and `git branch -d supabase-shared-config`.
- [ ] Tell the user that main's `.venv` needs `.venv\Scripts\python.exe -m pip install -r requirements.txt` for supabase 2.34.3. The first real run of `tools\supabase_setup.py` is theirs. At that run, check that the project allows public Realtime channels.
