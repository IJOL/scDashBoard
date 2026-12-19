r"""Tests for tools/versioning.py: SCLogAnalyzer's version format and bumps.

Run from the project root:  .venv\Scripts\python.exe tests\test_versioning.py

Pure functions over version.py text and a fake git; nothing is committed.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from versioning import (  # noqa: E402
    bump,
    format_version,
    is_chore,
    read_fields,
    set_commit_messages,
    should_increment,
    tag_name,
)

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


class FakeGit:
    """Answers the read-only git calls should_increment makes."""

    def __init__(self, tags, head_is_tag=False, subjects=()):
        self.tags = list(tags)
        self.head_is_tag = head_is_tag
        self.subjects = list(subjects)

    def __call__(self, args):
        if args[:1] == ["describe"]:
            if not self.tags:
                raise subprocess.CalledProcessError(128, ["git", *args])
            return self.tags[-1] + "\n"
        if args[:1] == ["rev-list"]:
            return "tagcommit\n"
        if args[:1] == ["rev-parse"]:
            return ("tagcommit" if self.head_is_tag else "headcommit") + "\n"
        if args[:1] == ["log"]:
            return "\n".join(self.subjects)
        raise AssertionError(f"unexpected git call {args}")


SAMPLE = ('"""v"""\n\nMAJOR = 0\nMINOR = 1\nRELEASE = 0\nMATURITY = "quartz"\nPATCH = "abc1234"\n\n'
          'VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"\n\nCOMMIT_MESSAGES = []\n')

check("fields read", read_fields(SAMPLE) == {
    "major": 0, "minor": 1, "release": 0, "maturity": "quartz", "patch": "abc1234"})
check("format", format_version(read_fields(SAMPLE)) == "v0.1.0-abc1234-quartz")

text, version = bump(SAMPLE, "release", "def5678")
check("release bump", version == "v0.1.1-def5678-quartz"
      and read_fields(text) == {"major": 0, "minor": 1, "release": 1, "maturity": "quartz", "patch": "def5678"})
text, version = bump(SAMPLE, "minor", "def5678", "jade")
check("minor bump resets release, sets maturity",
      version == "v0.2.0-def5678-jade" and read_fields(text)["maturity"] == "jade")
text, version = bump(SAMPLE, "major", "def5678", "opal")
check("major bump resets minor and release", version == "v1.0.0-def5678-opal")
check("minor needs a maturity", raises(ValueError, lambda: bump(SAMPLE, "minor", "x")))
check("unknown kind refused", raises(ValueError, lambda: bump(SAMPLE, "patch", "x")))
check("a bumped file still evaluates", "VERSION" in bump(SAMPLE, "release", "x")[0])

messages = ['a1: "quoted" msg', "b2: plain"]
new_text = set_commit_messages(SAMPLE, messages)
check("commit messages replaced and valid Python",
      ast.literal_eval(new_text.split("COMMIT_MESSAGES = ", 1)[1].strip()) == messages)
check("replacing twice keeps one list",
      set_commit_messages(new_text, ["c3: x"]).count("COMMIT_MESSAGES = ") == 1)
# Final review: a "]" inside a message (the project's own [chore] subjects)
# must not cut the list short and corrupt version.py on the next release.
first = set_commit_messages(SAMPLE, ["aaa0000: Add feature X", "bbb0000: [chore] Update README"])
second = set_commit_messages(first, ["ccc0000: Add feature Y"])
for label, candidate in (("first", first), ("second", second)):
    try:
        ast.parse(candidate)
        parsed = True
    except SyntaxError:
        parsed = False
    check(f"a bracket inside a message keeps version.py valid ({label} release)", parsed, candidate)
check("the second release holds only its own messages",
      ast.literal_eval(second.split("COMMIT_MESSAGES = ", 1)[1].strip()) == ["ccc0000: Add feature Y"])

check("chore detection", is_chore("[chore] Increment version to v0.1.1") and is_chore("chore: x")
      and is_chore("[CHORE] y") and not is_chore("Fix chores list"))

check("no tag: increment", should_increment(FakeGit(tags=[]))[0])
check("HEAD at the tag: no increment",
      not should_increment(FakeGit(tags=["v0.1.0-a-quartz"], head_is_tag=True))[0])
check("only chores since the tag: no increment",
      not should_increment(FakeGit(tags=["t"], subjects=["[chore] Increment version to v0.1.1"]))[0])
check("a real commit since the tag: increment",
      should_increment(FakeGit(tags=["t"], subjects=["[chore] x", "Add updater"]))[0])

check("release tag", tag_name("v0.1.1-a-quartz") == "v0.1.1-a-quartz")
check("test tag", tag_name("v0.1.1-a-quartz", test=True) == "test-v0.1.1-a-quartz")

repo_version = (ROOT / "src" / "version.py").read_text(encoding="utf-8")
# The repo's version moves with every release: check its form, not its value.
check("the repo's version.py parses in the vM.m.r-hash-maturity form",
      re.fullmatch(r"v\d+\.\d+\.\d+-[0-9a-f]{4,40}-[a-z]+", format_version(read_fields(repo_version))) is not None,
      format_version(read_fields(repo_version)))
namespace = {}
exec(compile(repo_version, "version.py", "exec"), namespace)
check("the repo's version.py exposes VERSION and get_version",
      namespace["VERSION"] == format_version(read_fields(repo_version))
      and namespace["get_version"]() == namespace["VERSION"] and namespace["__version__"] == namespace["VERSION"])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
