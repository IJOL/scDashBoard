"""The SETTINGS tab's model: every template leaf with its schema field and
current value, grouped into the tab's sections, and the check of a typed
value before anything is saved.

Plain data, no wx and no ConfigManager: the page hands in the template and
the values. `values` may be nested (as ConfigManager.all() returns them) or
flat (dotted keys). Mind that ConfigManager.all() does not hold the group's
shared layer, so the page puts the shared values in itself. Keys that exist
only in the values (shared_cache, a removed setting) never appear: the
template decides what the tab shows.
"""

import copy
import dataclasses
import math
from dataclasses import dataclass, field

from ..core.hotkeys import parse as parse_keys
from ..core.shared_config import SHARED_KEYS
from .settings_schema import APPLICATION, GROUP_SECTIONS, SCHEMA, SECTIONS, Field

_MISSING = object()


@dataclass
class Setting:
    """One row of the tab: the dotted key, its field (kind known), the value
    shown, and whether the group sets it (locked: shown, never edited)."""

    key: str
    field: Field
    value: object
    locked: bool = False


@dataclass
class SettingsSection:
    """A section of the tab: its title, its rows, and the rows under ADVANCED."""

    title: str
    settings: list = field(default_factory=list)
    advanced: list = field(default_factory=list)


def infer_kind(value) -> str:
    """The kind of a key the schema misses, from its template value."""
    if isinstance(value, bool):  # before int: a bool is an int in Python
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    return "text"


def _leaves(tree, prefix=""):
    """[(dotted key, value)] of every value that is not a dict, in order."""
    out = []
    for name, value in tree.items():
        key = f"{prefix}{name}"
        if isinstance(value, dict):
            out.extend(_leaves(value, key + "."))
        else:
            out.append((key, value))
    return out


def _lookup(values, key):
    """The value of a dotted key in flat or nested values, or _MISSING."""
    if key in values:
        return values[key]
    node = values
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return _MISSING
        node = node[part]
    return node


def _value(values, key, default):
    found = _lookup(values, key)
    if found is _MISSING or (isinstance(found, dict) and not isinstance(default, dict)):
        return copy.deepcopy(default)  # absent, or a group where a value belongs
    return copy.deepcopy(found)


def environment_choices(installs: dict) -> list:
    """"auto" plus the channels whose folder is not empty, in the order given
    (the template's order)."""
    return ["auto"] + [name for name, folder in installs.items() if str(folder or "").strip()]


def build_sections(template: dict, values: dict, schema=SCHEMA, shared_keys=SHARED_KEYS) -> list:
    """The tab's sections, in order: every template leaf exactly once unless
    its field is hidden; a key the schema misses goes under ADVANCED of its
    group's section, with its kind inferred and the key as its label; the
    shared keys are locked; game.environment offers environment_choices of
    the install folders shown."""
    values = values or {}
    sections = {title: SettingsSection(title) for title in SECTIONS}
    leaves = _leaves(template)
    installs = {key.rsplit(".", 1)[1]: _value(values, key, default)
                for key, default in leaves if key.startswith("game.installs.")}
    for key, default in leaves:
        known = schema.get(key)
        if known is not None and known.hidden:
            continue
        if known is None:
            spec = Field(key, kind=infer_kind(default), advanced=True)
        elif not known.kind:
            spec = dataclasses.replace(known, kind=infer_kind(default))
        else:
            spec = known
        if key == "game.environment":
            spec = dataclasses.replace(spec, choices=tuple(environment_choices(installs)))
        title = spec.section or GROUP_SECTIONS.get(key.split(".", 1)[0], APPLICATION)
        home = sections.get(title) or sections[APPLICATION]
        setting = Setting(key=key, field=spec, value=_value(values, key, default), locked=key in shared_keys)
        (home.advanced if spec.advanced else home.settings).append(setting)
    return [sections[title] for title in SECTIONS]


def _range_message(low, high):
    if low is not None and high is not None:
        return f"Must be between {low:g} and {high:g}."
    if low is not None:
        return f"Must be at least {low:g}."
    return f"Must be at most {high:g}."


def parse_value(setting: Setting, text_or_value):
    """(ok, value, message) for what the user typed or chose. A refused
    value comes back with the setting's current value and a message saying
    why; nothing is saved then."""
    spec = setting.field
    kind = spec.kind or infer_kind(setting.value)
    raw = text_or_value
    if kind == "bool":
        if isinstance(raw, bool):
            return True, raw, ""
        return False, setting.value, "Must be on or off."
    if kind in ("int", "float"):
        whole = kind == "int"
        if isinstance(raw, bool):
            return False, setting.value, "Must be a whole number." if whole else "Must be a number."
        if isinstance(raw, (int, float)):
            number = raw
        else:
            text = str(raw if raw is not None else "").strip()
            if not text:
                return False, setting.value, "A number is needed."
            try:
                number = int(text) if whole else float(text)
            except ValueError:
                return False, setting.value, "Must be a whole number." if whole else "Must be a number."
        if whole:
            if isinstance(number, float):
                if not number.is_integer():
                    return False, setting.value, "Must be a whole number."
                number = int(number)
        else:
            number = float(number)
            if not math.isfinite(number):
                return False, setting.value, "Must be a number."
        low, high = spec.minimum, spec.maximum
        if (low is not None and number < low) or (high is not None and number > high):
            return False, setting.value, _range_message(low, high)
        return True, number, ""
    if kind == "choice":
        text = str(raw if raw is not None else "").strip()
        for choice in spec.choices:
            if str(choice).lower() == text.lower():
                return True, choice, ""
        return False, setting.value, "Must be one of: " + ", ".join(str(c) for c in spec.choices) + "."
    if kind == "key":
        try:
            return True, parse_keys(raw), ""
        except ValueError as exc:
            return False, setting.value, str(exc)
    # path, secret and text are kept as typed, trimmed; empty is allowed
    text = str(raw if raw is not None else "").strip()
    if text and spec.accepts is not None and not spec.accepts(text):
        return False, setting.value, spec.refusal
    return True, text, ""
