"""Publishes the relay of a commit on Cloudflare, and gives it a new key when asked.

usage: publish.py <commit> [--new-key] [--new-admin-key]

`npm ci` in relay/ brings wrangler, and `npx wrangler login` there opens the account, once. The address and the key
are the two lines of relay/connection.txt, the ones that PASTE CONNECTION reads. Git ignores that file: this
repository is public, and the key is the server's whole door. --new-key makes one, gives it to the Worker by its
standard input and keeps it there; it is never printed. --new-admin-key does the same with the owner's own, which makes
tables and runs any SQL (relay/tools/sql.py): it stays in relay/admin-key.txt, that git ignores too, and the players
never have it.
"""
import base64
import io
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

RELAY = Path(__file__).resolve().parents[1]
CONNECTION = RELAY / "connection.txt"
ADMIN = RELAY / "admin-key.txt"
WRANGLER = RELAY / "node_modules" / "wrangler" / "bin" / "wrangler.js"
HIDDEN = re.compile(r"\b[0-9a-f]{32}\b")  # the account's id


def wrangler(config, *args, given=None):
    """What wrangler said, once it went well; it is printed without the account's id."""
    done = subprocess.run(["node", str(WRANGLER), *args, "--config", str(config)], input=given, text=True, encoding="utf-8",
                          capture_output=True, cwd=RELAY, env=dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_HIDE_BANNER="true", CI="1"))
    said = done.stdout + done.stderr
    assert not given or given not in said, "the key showed in what wrangler said"
    print(HIDDEN.sub("(id)", said).strip())
    if done.returncode:
        sys.exit(f"wrangler {args[0]}: exit {done.returncode}")
    return said


def new_secret(prefix):
    return prefix + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


def main(commit, new_key, new_admin):
    if not WRANGLER.is_file():
        sys.exit("wrangler is not here: npm ci in relay/ brings it")
    packed = subprocess.run(["git", "-C", str(RELAY.parent), "archive", f"{commit}:relay"], capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory(prefix="publish-") as folder:
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            tar.extractall(folder, filter="data")
        config = Path(folder) / "wrangler.jsonc"
        print("== publishing the relay of", subprocess.run(["git", "-C", str(RELAY), "log", "-1", "--format=%h %s", commit],
                                                           capture_output=True, text=True, encoding="utf-8").stdout.strip())
        said = wrangler(config, "deploy", *(["--dry-run"] if "--dry-run" in sys.argv else []))
        if "--dry-run" in sys.argv:
            return
        if new_admin:
            key = new_secret("sca_")
            wrangler(config, "secret", "put", "RELAY_ADMIN_KEY", given=key)
            ADMIN.write_text(f"{key}\n", encoding="utf-8", newline="\n")
            print("a new admin key is in place, and kept in relay/admin-key.txt")
        if not new_key:
            return
        address = re.search(r"https://[a-z0-9.-]+\.workers\.dev", said)
        if address is None:
            sys.exit("no address in what wrangler said: the key was not changed")
        key = new_secret("scd_")
        wrangler(config, "secret", "put", "RELAY_KEY", given=key)
        CONNECTION.write_text(f"{address.group(0)}\n{key}\n", encoding="utf-8", newline="\n")
        print("a new key is in place, and kept with the address in relay/connection.txt")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # wrangler writes signs that a plain console has not
    main(sys.argv[1], "--new-key" in sys.argv, "--new-admin-key" in sys.argv)
