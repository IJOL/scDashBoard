"""Break the code on purpose, one change at a time, and see that a test notices.

Usage: python mutants.py <tree> <mutants.json> [jobs]
The JSON is a list of {"name", "file", "old", "new", "tests": [...]}. Each mutant
runs in its own temporary copy of the tree (which is never touched), several at
a time. A mutant is caught when one of its tests fails; the ones that survive are
listed at the end (exit 1). First of all every test runs on a copy with nothing
broken: one that fails there would "catch" everything, and stops the run
(2026-12-26: requirements.txt was not copied, and eight were caught by nothing).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKIP = shutil.ignore_patterns("__pycache__", ".git", ".superpowers", "node_modules", "config.json", "*.jsonl")


def copied(tree: Path, copy: Path):
    for part in ("src", "tests", "tools", "packages", "docs", "relay", ".github"):
        if (tree / part).is_dir():
            shutil.copytree(tree / part, copy / part, ignore=SKIP)
    for file in tree.iterdir():
        if file.is_file() and file.suffix in (".md", ".txt", ".in"):
            shutil.copy(file, copy / file.name)


def passes(tree: Path, test: str) -> tuple:
    """Whether that test passes with nothing broken."""
    with tempfile.TemporaryDirectory(prefix="mutant-") as tmp:
        copied(tree, Path(tmp))
        done = subprocess.run([sys.executable, "-B", test], cwd=tmp, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        last = (done.stdout.strip().splitlines() or [""])[-1]
        return done.returncode == 0 and last == "FAILURES: none", test, (last + " " + done.stderr.strip()[-200:]).strip()


def run(tree: Path, mutant: dict) -> tuple:
    with tempfile.TemporaryDirectory(prefix="mutant-") as tmp:
        copy = Path(tmp)
        copied(tree, copy)
        target = copy / mutant["file"]
        text = target.read_text(encoding="utf-8")
        if text.count(mutant["old"]) != 1:
            return mutant["name"], f"BAD MUTANT: the text is there {text.count(mutant['old'])} times"
        target.write_text(text.replace(mutant["old"], mutant["new"]), encoding="utf-8", newline="\n")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        for test in mutant["tests"]:
            try:
                done = subprocess.run([sys.executable, "-B", test], cwd=copy, env=env, capture_output=True,
                                      text=True, encoding="utf-8", errors="replace", timeout=90)
            except subprocess.TimeoutExpired:
                return mutant["name"], f"caught by {test} (it never ends)"
            last = (done.stdout.strip().splitlines() or [""])[-1]
            if done.returncode != 0 or last != "FAILURES: none":
                return mutant["name"], f"caught by {test}: {last[:150]}"
        return mutant["name"], "SURVIVED"


def main(tree, mutants_file, jobs="6"):
    mutants = json.loads(Path(mutants_file).read_text(encoding="utf-8"))
    with ThreadPoolExecutor(int(jobs)) as pool:
        bad = [(test, said) for good, test, said in pool.map(lambda test: passes(Path(tree), test), sorted({test for mutant in mutants for test in mutant["tests"]})) if not good]
        for test, said in bad:
            print(f"!! {test} fails with nothing broken: {said}")
        if bad:
            return 2
        results = list(pool.map(lambda mutant: run(Path(tree), mutant), mutants))
    alive = [name for name, verdict in results if not verdict.startswith("caught")]
    for name, verdict in results:
        print(f"{'  ' if verdict.startswith('caught') else '!!'} {name}: {verdict}")
    print(f"{len(results) - len(alive)}/{len(results)} caught")
    return 1 if alive else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
