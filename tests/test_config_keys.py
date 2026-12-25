r"""Every key the app saves in config.json is in config.json.template.

Run from the project root:  .venv\Scripts\python.exe tests\test_config_keys.py

With each new version ConfigManager.renew drops what the template does not have. A key
that is saved and is not in the template would work until the next release and then be
lost: the player's groups, favourites or window. This reads the source only.
"""

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TEMPLATE = json.loads((SRC / "config.json.template").read_text(encoding="utf-8"))

# Saved through a name this reading cannot follow, and where its values come from.
FOLLOWED_BY_HAND = {
    "SWITCH_KEYS[part]": ("helpers/core/app_services.py", "SWITCH_KEYS"),  # a dict of keys, checked below
    "key": ("helpers/ui/settings_page.py", None),                          # the rows are made from the template
}

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def in_template(key):
    """The template has the key, or a null above it: renew keeps whatever is under a null."""
    node = TEMPLATE
    for part in key.split("."):
        if node is None:
            return True
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


trees = {path.relative_to(SRC).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
         for path in sorted((SRC / "helpers").rglob("*.py"))}
names, dicts = {}, {}
for where, tree in trees.items():
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                names.setdefault(node.targets[0].id, set()).add(node.value.value)
            elif isinstance(node.value, ast.Dict):
                dicts[(where, node.targets[0].id)] = [getattr(value, "value", None) for value in node.value.values]


def saved_keys(arg):
    """The keys a first argument of config.set can be; an f-string gives what comes before its first value."""
    if isinstance(arg, ast.Constant):
        return {arg.value}
    if isinstance(arg, (ast.Name, ast.Attribute)):
        return names.get(arg.id if isinstance(arg, ast.Name) else arg.attr, set())
    if isinstance(arg, ast.JoinedStr) and isinstance(arg.values[0], ast.FormattedValue):
        return saved_keys(arg.values[0].value)  # f"{INSTALLS_KEY}.{channel}": the group it writes in
    return set()


saves, followed = 0, set()
for where, tree in trees.items():
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "set"
                and node.args and "config" in ast.unparse(node.func.value).lower()):
            continue
        saves += 1
        spelled, keys = ast.unparse(node.args[0]), saved_keys(node.args[0])
        by_hand = FOLLOWED_BY_HAND.get(spelled)
        if by_hand and by_hand[0] == where:
            followed.add(spelled)
            keys = set(dicts.get((where, by_hand[1]), [])) if by_hand[1] else set()
            if not by_hand[1]:
                continue
        lost = sorted(key for key in keys if not in_template(key)) if keys else [f"cannot tell what {spelled} is"]
        check(f"{where}:{node.lineno} saves a key the template has", not lost, lost)

check("the reading found where the app saves", saves >= 8, saves)
check("the ones followed by hand are still there", followed == set(FOLLOWED_BY_HAND), followed)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
