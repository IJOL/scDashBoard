r"""Prepare and update scDashBoard's Supabase project (run by the project owner).

    .venv\Scripts\python.exe tools\supabase_setup.py

Run it once to prepare a new project, and again whenever a shared (group)
setting must change. Every step is skipped when it is already done:

1. checks that npx (Node.js 20+) is available;
2. logs in to the Supabase CLI if needed (the owner's account; the CLI keeps
   the token in the OS keyring);
3. links this repository to the project if needed (the CLI asks for the
   project and the database password itself);
4. applies the migrations in supabase/migrations with ``db push --remote``;
   the CLI shows its plan and asks you to confirm;
5. shows each shared setting with its current value and asks for a new one
   (Enter keeps it), then writes the changes;
6. runs the CLI's security advisors;
7. prints two bare lines, the project URL then the publishable key, to post
   in the group's Discord: participants copy the message and press PASTE
   CONNECTION in the app.

App users never authenticate: they only use the publishable key, as the
anonymous ``anon`` role, which can read public.config and nothing else.
Nothing secret is printed or saved here: no database password, no access
token, no secret key (``projects api-keys`` is never called with --reveal).

On Windows npx is a .cmd shim run by cmd.exe, so no CLI argument may carry
text typed by the user: the upsert goes through ``db query --file``.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from helpers.core.shared_config import SHARED_KEYS, shared_defaults, validate_shared  # noqa: E402

CLI = ("npx", "--yes", "supabase@3.7.0")
QUERY_ARGS = ["db", "query", "--remote", "--read-only", "--output-format", "json"]
READ_SQL = "select key, value::text as value from public.config"
UPSERT_FILE = Path("supabase") / ".temp" / "shared_config_upsert.sql"
PUBLISHABLE_PREFIX = "sb_publishable_"


# SUPABASE_YES would skip the CLI's confirmation of hosted changes, and
# SUPABASE_PROJECT_ID would retarget it away from the linked project.
STRIPPED_ENV = ("SUPABASE_YES", "SUPABASE_PROJECT_ID")


def run_cli(args, runner=subprocess.run, capture=False, root=REPO_ROOT):
    """Run the pinned CLI. Interactive (terminal kept) unless capture is set."""
    env = {name: value for name, value in os.environ.items() if name.upper() not in STRIPPED_ENV}
    return runner(
        [*CLI, *args],
        cwd=str(root),
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
        shell=(os.name == "nt"),  # npx is npx.cmd on Windows
    )


def linked_ref(root):
    """The linked project ref (supabase/.temp/project-ref), or None."""
    try:
        ref = (Path(root) / "supabase" / ".temp" / "project-ref").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return ref or None


def is_logged_in(runner, root=REPO_ROOT):
    return run_cli(["projects", "list", "--output-format", "json"], runner, capture=True, root=root).returncode == 0


def parse_rows(text):
    """Rows from the CLI's JSON: a bare list, or a list under rows/data/result/keys.

    Seen with CLI 3.7.0: `db query` prints a bare list (a {"rows": [...]}
    wrapper in agent mode) and `projects api-keys` prints {"keys": [...]}.
    Anything else raises ValueError carrying the raw text, never silently.
    """
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        raise ValueError(f"unexpected CLI output (not JSON):\n{text}") from None
    if isinstance(data, dict):
        for wrapper in ("rows", "data", "result", "keys"):
            if isinstance(data.get(wrapper), list):
                data = data[wrapper]
                break
    if isinstance(data, list) and all(isinstance(row, dict) for row in data):
        return data
    raise ValueError(f"unexpected CLI output shape:\n{text}")


def read_shared(runner, root=REPO_ROOT):
    """The current shared values in the project, as {key: value}."""
    result = run_cli([*QUERY_ARGS, READ_SQL], runner, capture=True, root=root)
    if result.returncode != 0:
        raise ValueError(f"could not read public.config:\n{result.stderr or result.stdout}")
    values = {}
    for row in parse_rows(result.stdout):
        if "key" not in row:
            continue
        value = row.get("value")
        if isinstance(value, str):
            value = json.loads(value)  # value::text is the JSON text of the jsonb
        values[row["key"]] = value
    return values


def _parse_as(text, default):
    if isinstance(default, float):
        return float(text)
    if isinstance(default, int):
        return int(text)
    return text


def prompt_values(current, defaults, ask=input, say=print):
    """Ask each shared setting (Enter keeps it); return the values to write.

    A key missing from the table, or stored with an invalid value, is
    written even on Enter: a fresh table must end up holding the shown
    defaults, or the group never shares anything.
    """
    changed = {}
    for key in SHARED_KEYS:
        if key not in defaults:
            continue
        stored = validate_shared({key: current[key]}, defaults) if key in current else {}
        shown = stored.get(key, defaults[key])
        while True:
            text = ask(f"  {key} [{shown}]: ").strip()
            if not text:
                if not stored:
                    changed[key] = shown
                break
            try:
                value = _parse_as(text, defaults[key])
            except ValueError:
                value = None
            if value is None or not validate_shared({key: value}, defaults):
                kind = "number above 0" if isinstance(defaults[key], (int, float)) else type(defaults[key]).__name__
                say(f"    {key} needs a {kind}; try again")
                continue
            if value != shown or not stored:
                changed[key] = value
            break
    return changed


def upsert_sql(values):
    """One upsert of the given shared values into public.config.

    Values are JSON (json.dumps) inside SQL literals with ' doubled; keys
    must be shared keys. standard_conforming_strings keeps backslashes.
    """
    rows = []
    for key, value in values.items():
        if key not in SHARED_KEYS:
            raise ValueError(f"not a shared setting: {key}")
        literal = json.dumps(value, ensure_ascii=False).replace("'", "''")
        rows.append(f"('{key}', '{literal}'::jsonb)")
    return ("insert into public.config (key, value) values " + ", ".join(rows)
            + " on conflict (key) do update set value = excluded.value, updated_at = now();")


def publishable_key(runner, root=REPO_ROOT):
    """The project's publishable key, or None.

    Never asks for secret keys (no --reveal). The listing still carries the
    legacy service_role key in full, so only an ``api_key`` that starts
    with sb_publishable_ is ever returned, and the output is never echoed.
    """
    result = run_cli(["projects", "api-keys", "--output-format", "json"], runner, capture=True, root=root)
    if result.returncode != 0:
        return None
    try:
        rows = parse_rows(result.stdout)
    except ValueError:
        return None
    candidates = sorted(rows, key=lambda row: row.get("type") != "publishable")
    for row in candidates:
        value = row.get("api_key")
        if isinstance(value, str) and value.startswith(PUBLISHABLE_PREFIX):
            return value
    return None


def main(runner=subprocess.run, ask=input, say=print, root=REPO_ROOT, which=shutil.which):
    root = Path(root)
    if not which("npx"):
        say("npx was not found: install Node.js 20 or later (https://nodejs.org) and run this again.")
        return 1

    if not is_logged_in(runner, root):
        say("Logging in to Supabase (the project owner only; app users never log in).")
        if run_cli(["login"], runner, root=root).returncode != 0:
            say("Login failed.")
            return 1

    ref = linked_ref(root)
    if not ref:
        say("Linking this repository to your scDashBoard Supabase project.")
        run_cli(["link"], runner, root=root)
        ref = linked_ref(root)
        if not ref:
            say("The project is not linked (no supabase/.temp/project-ref); nothing else was done.")
            return 1

    say("Applying the migrations: the CLI shows its plan and asks you to confirm.")
    if run_cli(["db", "push", "--remote"], runner, root=root).returncode != 0:
        say("db push did not finish; the shared values were not touched.")
        return 1

    template = json.loads((root / "src" / "config.json.template").read_text(encoding="utf-8"))
    defaults = shared_defaults(template)
    try:
        current = read_shared(runner, root)
    except ValueError as exc:
        say(str(exc))
        return 1
    say("Shared settings (the same for every participant). Enter keeps the value in brackets.")
    changed = validate_shared(prompt_values(current, defaults, ask, say), defaults)
    if changed:
        path = root / UPSERT_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(upsert_sql(changed), encoding="utf-8")
        try:
            result = run_cli(["db", "query", "--remote", "--file", str(path)], runner, root=root)
        finally:
            path.unlink(missing_ok=True)
        if result.returncode != 0:
            say("Writing the shared values failed.")
            return 1
        say(f"Updated: {', '.join(changed)}")
    else:
        say("No shared value changed.")

    say("Security check (Supabase advisors):")
    run_cli(["db", "advisors", "--remote", "--type", "security", "--level", "warn"], runner, root=root)

    key = publishable_key(runner, root)
    # Two bare lines, URL then key: participants copy the Discord message
    # and the app's PASTE CONNECTION finds both in it.
    say("")
    say("Post these two lines in the group's Discord, as they are (no account, no login):")
    say(f"https://{ref}.supabase.co")
    if key:
        say(key)
    else:
        say("Then add the publishable key on the next line: copy it from the dashboard, "
            "Project Settings > API Keys (sb_publishable_...).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
