"""Prints a line whenever the coding agent's work on an inbox item moves. It only reads.

usage: watch_agent.py <branch> <item number>
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the main checkout: the inbox is there
BRANCH, ITEM = sys.argv[1], sys.argv[2]
TREE = ROOT.parent / "scDashBoard-worktrees" / BRANCH


def git(*args, tree=ROOT):
    done = subprocess.run(["git", "--no-optional-locks", "-C", str(tree), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return done.stdout.strip() if done.returncode == 0 else ""


before = None
while True:
    inbox = (ROOT / "review-inbox.md").read_text(encoding="utf-8")
    files = git("status", "--porcelain", tree=TREE) if TREE.is_dir() else None
    now = (f"branch {git('log', '-1', '--format=%h %s', BRANCH) or 'not there yet'}",
           "no worktree" if files is None else ("editing" if files else "nothing uncommitted"),
           f"item {ITEM} " + ("waiting in the inbox" if f"**{ITEM}." in inbox else "taken"),
           f"main {git('rev-parse', '--short', 'main')}")
    if now != before:
        print(" | ".join(now), flush=True)
        before = now
    time.sleep(20)
