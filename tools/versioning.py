"""Version bookkeeping for scDashBoard, in SCLogAnalyzer's format.

The version lives in src/version.py as NAME = value lines:

    MAJOR = 0
    MINOR = 1
    RELEASE = 0
    MATURITY = "quartz"      # a mineral per MINOR, as in SCLogAnalyzer
    PATCH = "<commit hash>"

and reads vMAJOR.MINOR.RELEASE-PATCH-MATURITY, e.g. v0.1.0-1782d56-quartz.
These functions only transform text and read git through an injected
callable, so tools/build.py stays thin and everything here is testable.
"""

import ast
import json
import re
import subprocess

_INT_FIELDS = ("MAJOR", "MINOR", "RELEASE")
_STR_FIELDS = ("MATURITY", "PATCH")


def _get(text, name):
    match = re.search(rf"^{name}\s*=\s*(.+?)\s*$", text, re.MULTILINE)
    if not match:
        raise ValueError(f"{name} not found in version.py")
    raw = match.group(1)
    if name in _INT_FIELDS:
        return int(raw)
    return raw.strip("'\"")


def _set(text, name, value):
    literal = str(value) if name in _INT_FIELDS else json.dumps(str(value))
    new_text, count = re.subn(rf"^{name}\s*=\s*.+?\s*$", f"{name} = {literal}", text, count=1,
                              flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"{name} not found in version.py")
    return new_text


def read_fields(text: str) -> dict:
    """The version fields of a version.py text."""
    return {
        "major": _get(text, "MAJOR"),
        "minor": _get(text, "MINOR"),
        "release": _get(text, "RELEASE"),
        "maturity": _get(text, "MATURITY"),
        "patch": _get(text, "PATCH"),
    }


def format_version(fields: dict) -> str:
    return f"v{fields['major']}.{fields['minor']}.{fields['release']}-{fields['patch']}-{fields['maturity']}"


def bump(text: str, kind: str, commit_hash: str, maturity: str | None = None) -> tuple:
    """Bump a version.py text: "release", "minor" (needs maturity) or "major" (needs maturity).

    PATCH always becomes `commit_hash`. Returns (new_text, version).
    """
    fields = read_fields(text)
    if kind == "release":
        text = _set(text, "RELEASE", fields["release"] + 1)
    elif kind in ("minor", "major"):
        if not maturity:
            raise ValueError(f"a {kind} bump needs a maturity name")
        if kind == "minor":
            text = _set(text, "MINOR", fields["minor"] + 1)
        else:
            text = _set(text, "MAJOR", fields["major"] + 1)
            text = _set(text, "MINOR", 0)
        text = _set(text, "RELEASE", 0)
        text = _set(text, "MATURITY", maturity)
    else:
        raise ValueError(f"unknown bump kind: {kind}")
    text = _set(text, "PATCH", commit_hash)
    return text, format_version(read_fields(text))


def set_commit_messages(text: str, messages: list) -> str:
    """Replace the COMMIT_MESSAGES list literal (one quoted item per line).

    The assignment is located with ast (its exact line span), never with a
    regex: a "]" inside a message such as "[chore] ..." would otherwise end
    the match early and leave version.py broken for the next release.
    """
    body = "".join(f"    {json.dumps(message, ensure_ascii=False)},\n" for message in messages)
    literal = f"COMMIT_MESSAGES = [\n{body}]\n" if messages else "COMMIT_MESSAGES = []\n"
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "COMMIT_MESSAGES" for target in node.targets):
            lines = text.splitlines(keepends=True)
            return "".join(lines[:node.lineno - 1]) + literal + "".join(lines[node.end_lineno:])
    raise ValueError("COMMIT_MESSAGES not found in version.py")


def is_chore(subject: str) -> bool:
    lowered = subject.strip().lower()
    return lowered.startswith("[chore]") or lowered.startswith("chore:")


def should_increment(git) -> tuple:
    """(increment?, reason) from the history since the last tag.

    `git(args) -> str` runs a read-only git command. No tag at all means a
    first release; HEAD on the tag or only chore commits since it means
    there is nothing to release.
    """
    try:
        last_tag = git(["describe", "--tags", "--abbrev=0"]).strip()
    except subprocess.CalledProcessError:
        return True, "no tag yet: first release"
    if git(["rev-list", "-n", "1", last_tag]).strip() == git(["rev-parse", "HEAD"]).strip():
        return False, f"no commit since {last_tag}"
    subjects = [s for s in git(["log", f"{last_tag}..HEAD", "--pretty=format:%s"]).splitlines() if s.strip()]
    real = [s for s in subjects if not is_chore(s)]
    if not real:
        return False, f"only chore commits since {last_tag}"
    return True, f"{len(real)} commit(s) since {last_tag}"


def tag_name(version: str, test: bool = False) -> str:
    return f"test-{version}" if test else version
