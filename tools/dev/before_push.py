"""Looks for what must not be public in all that is not pushed yet: the messages and the added lines of every commit.

usage: before_push.py [<range>] [--also <word> ...]          (origin/main..main when no range is given)

It knows this PC's own words: the server's address and key (relay/connection.txt), the passphrase of the telemetry
(src/config.json), the names of git's user and of the Windows one, and anybody's folder, key or address of a server. It says
where and never what, and leaves with 1 when there is something. The name of whoever signs the commits is public already.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHAPES = {"a whole key of a server": re.compile(r"sc[da]_[A-Za-z0-9_-]{43}"), "somebody's folder": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<|Public|you\b)\w"),
          "the address of a server": re.compile(r"[\w-]+\.[\w-]+\.workers\.dev"), "an e-mail": re.compile(r"[\w.+-]+@(?!anthropic\.com|localhost|v\d)[\w-]+\.\w{2,}")}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def own_words(also):
    """{what it is: the word}, of the ones that this PC has."""
    words = {f"the word {n + 1} of --also": word for n, word in enumerate(also)}
    main = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()).parent  # its files are not in a worktree
    try:
        address, key = (main / "relay" / "connection.txt").read_text(encoding="utf-8").split()
        words |= {"the address of our server": address.split("//")[-1], "the key of our server": key}
    except (OSError, ValueError):
        print("note: there is no relay/connection.txt to look for")
    try:
        words["the telemetry's passphrase"] = json.loads((main / "src" / "config.json").read_text(encoding="utf-8")).get("telemetry", {}).get("passphrase") or ""
    except (OSError, ValueError):
        print("note: there is no src/config.json to look for")
    names = re.findall(r"\w{4,}", f"{git('config', 'user.name')} {git('config', 'user.email').split('@')[0]} {os.environ.get('USERNAME', '')}")
    return words | {f"a name of this PC's ({n + 1})": name for n, name in enumerate(dict.fromkeys(name.lower() for name in names))}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("range", nargs="?", default="origin/main..main")
    parser.add_argument("--also", nargs="*", default=[])
    args = parser.parse_args()
    words = {what: word.lower() for what, word in own_words(args.also).items() if len(word) > 3}
    found, commit, file, lines = {}, "", "(its message)", 0
    for line in git("log", "-p", "--no-color", "--format=commit %h%n%B", args.range).splitlines():
        if re.fullmatch(r"commit [0-9a-f]{7,}", line):
            commit, file = line[7:], "(its message)"
        elif line.startswith("+++ "):
            file = line[6:]
        elif line.startswith("+") or file == "(its message)":
            line, lines = line.removeprefix("+"), lines + 1
            for what in [what for what, word in words.items() if word in line.lower()] + [what for what, shape in SHAPES.items() if shape.search(line)]:
                found.setdefault((what, file), []).append(commit)
    print(f"{args.range}: {lines} lines looked at, for {len(words)} words of this PC and {len(SHAPES)} shapes")
    for (what, where), commits in sorted(found.items()):
        print(f"!! {what} | {where} | {', '.join(dict.fromkeys(commits))}")
    print("nothing" if not found else f"{len(found)} to look at")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
