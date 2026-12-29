r"""Tests for the settings model: the SETTINGS tab generated from the template
and a schema (helpers.ui.settings_schema, helpers.ui.settings_model).

Run from the project root:  .venv\Scripts\python.exe tests\test_settings_model.py

Plan 4, Task 2. src/config.json.template says which settings exist and their
defaults; settings_schema.SCHEMA adds what the template cannot say (label,
help line, section, kind, choices, range, advanced, hidden). build_sections
turns both, with the current values, into the tab's five sections: every
template leaf exactly once unless its field is hidden, a key the schema
misses under ADVANCED of its group's section (kind inferred from its
template value, the key itself as its label), the group's shared keys
locked. parse_value checks what the user typed before anything is saved.

The plan does not say whether `values` is nested (as ConfigManager.all()
returns it) or flat (dotted keys); either shape is accepted. Plain data
only: no wx, and the real config.json is never read (nothing may build a
ConfigManager, and its path points into a temporary folder all the same).
"""

import copy
import dataclasses
import importlib
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


# The real config.json is never read nor written --------------------------------------
# The settings model gets the template and the values as arguments: nothing
# here may build a ConfigManager (it would read config.json).
import helpers.core.config_utils as config_utils  # noqa: E402

_TMP = tempfile.TemporaryDirectory()
config_utils.CONFIG_PATH = Path(_TMP.name) / "config.json"
CONFIG_MANAGERS = []


def _no_config_manager(*_args, **_kwargs):
    CONFIG_MANAGERS.append(True)
    raise RuntimeError("the settings model must not build a ConfigManager: it would read config.json")


config_utils.ConfigManager.__init__ = _no_config_manager
config_utils.ConfigManager.get_instance = classmethod(_no_config_manager)

from helpers.core.shared_config import SHARED_KEYS  # noqa: E402

# What the plan fixes --------------------------------------------------------------------
CHANNELS = ["LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX"]
SWITCH_KEYS = ("telemetry.auto_connect", "realtime.enabled", "gamelog.enabled", "overlay.enabled")
SECTION_TITLES = ["APPLICATION", "KEYS", "GAME", "OVERLAY", "WEB PANEL", "TELEMETRY AND GAME.LOG", "GROUP (REALTIME)"]
GROUP_SECTION = {
    "game": "GAME",
    "overlay": "OVERLAY",
    "telemetry": "TELEMETRY AND GAME.LOG",
    "gamelog": "TELEMETRY AND GAME.LOG",
    "realtime": "GROUP (REALTIME)",
}
KINDS = {"bool", "choice", "path", "secret", "text", "int", "float", "key"}
RANGES = {  # key -> (minimum, maximum)
    "realtime.broadcast_interval_s": (0.2, 10),
    "realtime.heartbeat_interval_s": (5, 300),
    "realtime.stale_after_s": (10, 3600),
    "overlay.refresh_hz": (1, 30),
}
FIELD_NAMES = ["label", "help", "section", "kind", "choices", "minimum", "maximum", "advanced", "hidden"]


def leaves(tree, prefix=""):
    """{dotted key: value} of every value that is not a dict, in order."""
    out = {}
    for name, value in tree.items():
        key = prefix + name
        if isinstance(value, dict):
            out.update(leaves(value, key + "."))
        else:
            out[key] = value
    return out


def put(tree, key, value):
    """Set a dotted key in a nested dict, making the groups on the way."""
    node = tree
    *parents, last = key.split(".")
    for part in parents:
        node = node.setdefault(part, {})
    node[last] = copy.deepcopy(value)


def nest(flat):
    tree = {}
    for key, value in flat.items():
        put(tree, key, value)
    return tree


def merged(base, extra):
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merged(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def same(a, b):
    """Equal, and a bool only ever equals a bool (True == 1 in Python)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return a == b


try:
    TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
    if not isinstance(TEMPLATE, dict):
        raise ValueError("the template is not a JSON object")
except Exception as exc:
    TEMPLATE = {}
    check("the template reads as a JSON object", False, f"{type(exc).__name__}: {exc}")
TEMPLATE_LEAVES = leaves(TEMPLATE)


# 1. The template ---------------------------------------------------------------------------

def template_installs():
    game = TEMPLATE.get("game") if isinstance(TEMPLATE.get("game"), dict) else {}
    return game.get("installs") if isinstance(game.get("installs"), dict) else {}


def template_checks():
    installs = template_installs()
    check("the template's game.installs holds exactly LIVE, PTU, EPTU, TECH-PREVIEW and HOTFIX, in that order",
          list(installs) == CHANNELS, list(installs))
    check("the template's five folders are empty: the app finds the installs (zero setup)",
          all(folder == "" for folder in installs.values()), installs)
    gamelog = TEMPLATE.get("gamelog") if isinstance(TEMPLATE.get("gamelog"), dict) else {}
    check("Game.log is read from the first start (user, 2026-12-25)", gamelog.get("enabled") is True, gamelog)
    stale = [key for key in TEMPLATE_LEAVES if key.split(".")[-1] == "frame_log_max_lines"]
    check("ui.frame_log_max_lines is gone from the template", not stale, stale)


section("the template", template_checks)


# 2. game_env with five channels: AUTO skips the empty folders -----------------------------

class FakeConfig:
    """get() over a flat dict of dotted keys, as GameEnvironment reads it."""

    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


def game_env_checks():
    from helpers.core.game_env import GameEnvironment

    names = list(GameEnvironment(FakeConfig({"game.installs": dict(template_installs())})).installs())
    check("with the template's empty folders no install is known", names == [], names)
    with tempfile.TemporaryDirectory() as tmp:
        live, eptu = Path(tmp) / "LIVE", Path(tmp) / "EPTU"
        for folder, mtime in ((live, 1000), (eptu, 2000)):
            folder.mkdir()
            (folder / "Game.log").write_text("x", encoding="utf-8")
            os.utime(folder / "Game.log", (mtime, mtime))
        five = {"LIVE": str(live), "PTU": "", "EPTU": str(eptu), "TECH-PREVIEW": "", "HOTFIX": ""}
        auto = GameEnvironment(FakeConfig({"game.installs": five, "game.environment": "auto"})).active()
        check("with five channels AUTO takes the newest Game.log among the channels with a folder",
              auto == ("EPTU", eptu), auto)
        logging.disable(logging.WARNING)  # game_env warns that HOTFIX is not installed
        try:
            forced = GameEnvironment(FakeConfig({"game.installs": five, "game.environment": "HOTFIX"})).active()
        finally:
            logging.disable(logging.NOTSET)
        check("a channel with an empty folder is never taken, even when chosen (AUTO instead)",
              forced == ("EPTU", eptu), forced)


section("game_env", game_env_checks)


# 3. The new modules ------------------------------------------------------------------------

def load(module_name, names):
    """The module when it imports with every name, else None (reported as FAIL lines)."""
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:  # reported, never a traceback
        check(f"{module_name} imports", False, f"{type(exc).__name__}: {exc}")
        return None
    missing = [name for name in names if not hasattr(module, name)]
    check(f"{module_name} imports with {', '.join(names)}", not missing,
          f"missing: {', '.join(missing)}" if missing else "")
    return None if missing else module


schema = load("helpers.ui.settings_schema", ["Field", "SCHEMA"])
model = load("helpers.ui.settings_model",
             ["Setting", "SettingsSection", "build_sections", "parse_value", "environment_choices"])


def placements(sections):
    """{key: [(section title, "settings" or "advanced", Setting), ...]} over every section."""
    found = {}
    for sec in sections:
        for part in ("settings", "advanced"):
            for setting in getattr(sec, part):
                found.setdefault(setting.key, []).append((sec.title, part, setting))
    return found


def by_key(sections):
    """{key: Setting}: the first place a key shows."""
    return {key: spots[0][2] for key, spots in placements(sections).items()}


def hidden_in(schema_map, keys):
    return {key for key in keys if key in schema_map and getattr(schema_map[key], "hidden", False)}


def exactly_once(spots, expected):
    """(passed, detail): every expected key once, nothing else."""
    missing = sorted(set(expected) - set(spots))
    twice = sorted(key for key, places in spots.items() if len(places) > 1)
    extra = sorted(set(spots) - set(expected))
    return not (missing or twice or extra), f"missing {missing}; more than once {twice}; not expected {extra}"


def variant(field, **changes):
    """A copy of a schema Field with some attributes changed."""
    if dataclasses.is_dataclass(field):
        return dataclasses.replace(field, **changes)
    return schema.Field(**{**{name: getattr(field, name) for name in FIELD_NAMES}, **changes})


def shows(sections, flat):
    shown = by_key(sections)
    return all(key in shown and same(shown[key].value, value) for key, value in flat.items())


def build_with(template, flat, extra_nested=None, extra_flat=None, **kwargs):
    """build_sections with `flat` as the values: nested (as ConfigManager.all()
    returns them) or, when that build does not show them, as dotted keys. The
    plan does not say which shape; either is accepted. Returns (sections,
    shape): "nested", "flat", or "neither" (then the nested build, so the
    checks after it fail with details)."""
    nested_sections, error = None, None
    try:
        nested_sections = model.build_sections(copy.deepcopy(template), merged(nest(flat), extra_nested or {}),
                                               **kwargs)
        if shows(nested_sections, flat):
            return nested_sections, "nested"
    except Exception as exc:
        error = exc
    try:
        flat_sections = model.build_sections(copy.deepcopy(template), {**flat, **(extra_flat or {})}, **kwargs)
        if shows(flat_sections, flat):
            return flat_sections, "flat"
    except Exception:
        pass
    if nested_sections is None:
        raise error
    return nested_sections, "neither"


# 4. Field and SCHEMA -----------------------------------------------------------------------

def schema_checks():
    Field, SCHEMA = schema.Field, schema.SCHEMA
    check("settings_schema.Field is a dataclass", dataclasses.is_dataclass(Field))
    names = [field.name for field in dataclasses.fields(Field)] if dataclasses.is_dataclass(Field) else []
    check("Field's fields are label, help, section, kind, choices, minimum, maximum, advanced, hidden, in that order",
          names[:len(FIELD_NAMES)] == FIELD_NAMES, names)
    plain = Field("Some label")
    got = {name: getattr(plain, name, "<missing>") for name in FIELD_NAMES}
    check("Field(label) has no help, section, kind, choices or range and is neither advanced nor hidden",
          got == {"label": "Some label", "help": "", "section": "", "kind": "", "choices": (),
                  "minimum": None, "maximum": None, "advanced": False, "hidden": False}, got)
    entries = SCHEMA.items() if isinstance(SCHEMA, dict) else []
    odd = [key for key, field in entries if not (isinstance(key, str) and "." in key and isinstance(field, Field))]
    check("SCHEMA is a dict of Field keyed by dotted config path", isinstance(SCHEMA, dict) and bool(SCHEMA) and not odd,
          odd if isinstance(SCHEMA, dict) else type(SCHEMA).__name__)
    kinds = {key: field.kind for key, field in entries if field.kind not in KINDS | {""}}
    check("every kind in SCHEMA is bool, choice, path, secret, text, int or float (empty: inferred)", not kinds, kinds)
    stale = [key for key in SCHEMA if key.split(".")[-1] == "frame_log_max_lines"]
    check("ui.frame_log_max_lines is gone from the schema", not stale, stale)
    for key, (low, high) in RANGES.items():
        field = SCHEMA.get(key)
        got = (field.minimum, field.maximum) if field is not None else "not in SCHEMA"
        check(f"{key} has the range {low} to {high}", got == (low, high), got)


# 5. The sections of the real template -----------------------------------------------------

def structure_checks():
    SCHEMA = schema.SCHEMA
    sections = model.build_sections(copy.deepcopy(TEMPLATE), {})
    check("build_sections gives a list of SettingsSection",
          isinstance(sections, list) and all(isinstance(sec, model.SettingsSection) for sec in sections),
          type(sections).__name__)
    titles = [sec.title for sec in sections]
    check("the sections are APPLICATION, KEYS, GAME, OVERLAY, WEB PANEL, TELEMETRY AND GAME.LOG, GROUP (REALTIME), in that order",
          titles == SECTION_TITLES, titles)
    application = [sec for sec in sections if sec.title == "APPLICATION"]
    held = [setting.key for sec in application for setting in list(sec.settings) + list(sec.advanced)]
    check("APPLICATION holds no config key", len(application) == 1 and not held, held)

    spots = placements(sections)
    entries = [place[2] for places in spots.values() for place in places]
    check("every entry is a Setting", entries and all(isinstance(entry, model.Setting) for entry in entries))
    expected = set(TEMPLATE_LEAVES) - hidden_in(SCHEMA, TEMPLATE_LEAVES)
    missing = sorted(expected - set(spots))
    twice = sorted(key for key, places in spots.items() if len(places) > 1)
    check("every template leaf appears exactly once (hidden fields left out)", not missing and not twice,
          f"missing {missing}; more than once {twice}")
    extra = sorted(set(spots) - expected)
    check("nothing appears that is not a template leaf", not extra, extra)
    elsewhere = {key: places[0][0] for key, places in spots.items()
                 if key.split(".")[0] in GROUP_SECTION and places[0][0] != GROUP_SECTION[key.split(".")[0]]}
    check("each key sits in its group's section (game, overlay, telemetry and gamelog, realtime)",
          not elsewhere, elsewhere)
    misplaced = {key: places[0][1] for key, places in spots.items()
                 if key in SCHEMA and (places[0][1] == "advanced") != bool(SCHEMA[key].advanced)}
    check("a schema field marked advanced sits under ADVANCED, the others in the section's main list",
          not misplaced, misplaced)

    shown = by_key(sections)
    unlike = {key: (setting.field.label, setting.field.kind) for key, setting in shown.items()
              if key in SCHEMA and (setting.field.label != SCHEMA[key].label
                                    or (SCHEMA[key].kind and setting.field.kind != SCHEMA[key].kind))}
    check("a key in the schema shows the schema's label and kind", not unlike, unlike)
    defaults = {key: setting.value for key, setting in shown.items() if not same(setting.value, TEMPLATE_LEAVES.get(key))}
    check("with no values every setting shows the template's default", not defaults, defaults)
    kinds = {key: setting.field.kind for key, setting in shown.items() if setting.field.kind not in KINDS}
    check("every setting has one of the seven kinds", not kinds, kinds)

    def kind(key):
        return shown[key].field.kind if key in shown else "<missing>"

    installs = {name: kind(f"game.installs.{name}") for name in CHANNELS}
    check("each of the five installs is a path field", all(k == "path" for k in installs.values()), installs)
    check("realtime.server_key is a secret", kind("realtime.server_key") == "secret", kind("realtime.server_key"))
    # 2026-12-25 (user): the app sets the game's telemetry passphrase, and shows it here.
    order = [setting.key for sec in sections if sec.title == "TELEMETRY AND GAME.LOG" for setting in sec.settings]
    spot = order.index("telemetry.passphrase") if "telemetry.passphrase" in order else 0
    check("telemetry.passphrase is a secret, right after the switch that writes it",
          kind("telemetry.passphrase") == "secret" and order[spot - 1] == "telemetry.auto_enable", order)
    check("the template ships no passphrase: it is public, and one there would be everybody's",
          TEMPLATE_LEAVES.get("telemetry.passphrase") == "")
    check("game.environment is a choice", kind("game.environment") == "choice", kind("game.environment"))
    mode = shown.get("overlay.mode")
    order = [setting.key for sec in sections if sec.title == "OVERLAY" for setting in sec.settings]
    check("overlay.mode is a choice of PVE and PVP, after the position, and PVE to begin with",
          mode is not None and (mode.field.kind, tuple(mode.field.choices), mode.value) == ("choice", ("pve", "pvp"), "pve")
          and order.index("overlay.mode") == order.index("overlay.position") + 1, (mode, order))
    zoom = shown.get("overlay.zoom")
    check("overlay.zoom is a choice of numbers, after the mode, written with their sign, and 1 to begin with",
          zoom is not None and (zoom.field.kind, tuple(zoom.field.choices), zoom.field.unit, zoom.value)
          == ("choice", (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4), "\u00d7", 1) and order.index("overlay.zoom") == order.index("overlay.mode") + 1, (zoom, order))
    check("what is chosen is a number, also when it comes as a text", [model.parse_value(zoom, value)[:2] for value in (1.5, "2", 3)]
          == [(True, 1.5), (True, 2), (True, 3)] and not isinstance(model.parse_value(zoom, "2")[1], str))
    switches = {key: kind(key) for key in SWITCH_KEYS}
    check("the four switch keys are bool", all(k == "bool" for k in switches.values()), switches)
    check("realtime.broadcast_interval_s is a float field", kind("realtime.broadcast_interval_s") == "float",
          kind("realtime.broadcast_interval_s"))
    numeric = {key: kind(key) for key in ("realtime.heartbeat_interval_s", "realtime.stale_after_s",
                                          "overlay.refresh_hz", "gamelog.poll_interval_s")}
    check("the heartbeat, stale-after, overlay refresh and Game.log poll settings are int or float fields",
          all(k in ("int", "float") for k in numeric.values()), numeric)
    locked = sorted(key for key, setting in shown.items() if setting.locked)
    check("the group's shared keys are locked and no other key is", locked == sorted(SHARED_KEYS), locked)
    environment = shown.get("game.environment")
    choices = list(environment.field.choices) if environment is not None else None
    check("before any install is found game.environment offers only auto (the template names no folder)",
          choices == ["auto"], choices)


# 6. Values win over the template's defaults -----------------------------------------------

VALUES = {  # each differs from the template's default
    "overlay.enabled": False,
    "overlay.refresh_hz": 17,
    "overlay.position": "2140,600",
    "telemetry.auto_connect": False,
    "gamelog.poll_interval_s": 1.5,
    "game.environment": "PTU",
    "game.installs.EPTU": "D:\\Games\\StarCitizen\\EPTU",
    "realtime.username": "Nacho_Ortega",
    "realtime.server_key": "scd_test_key",
    "realtime.channel": "another-group",       # shared: locked, and shown as given
    "realtime.heartbeat_interval_s": 45,        # shared
}
# What config.json and ConfigManager.all() may hold besides the template's keys.
EXTRA_NESTED = {"shared_cache": {"realtime.channel": "cached-group"}, "ui": {"frame_log_max_lines": 300},
                "telemetry": {"profile_path": "C:\\old\\attributes.xml"}}
EXTRA_FLAT = {"shared_cache": {"realtime.channel": "cached-group"}, "ui.frame_log_max_lines": 300,
              "telemetry.profile_path": "C:\\old\\attributes.xml"}


def values_checks():
    sections, shape = build_with(copy.deepcopy(TEMPLATE), VALUES, EXTRA_NESTED, EXTRA_FLAT)
    shown = by_key(sections)
    got = {key: (shown[key].value if key in shown else "<missing>") for key in VALUES}
    check("values win over the template's defaults (nested as ConfigManager.all() gives them, or flat)",
          shape != "neither", f"shape {shape}; shown {got}")
    others = {key: setting.value for key, setting in shown.items()
              if key not in VALUES and not same(setting.value, TEMPLATE_LEAVES.get(key))}
    check("a key the values do not hold shows the template's default", not others, others)
    channel = shown.get("realtime.channel")
    check("a shared key shows the value it was given and stays locked",
          channel is not None and channel.value == "another-group" and bool(channel.locked),
          channel and (channel.value, channel.locked))
    extra = sorted(set(placements(sections)) - set(TEMPLATE_LEAVES))
    check("keys only in the values (shared_cache, the removed ui.frame_log_max_lines, an obsolete key) do not appear",
          not extra, extra)


# 7. The environment choices ----------------------------------------------------------------

FOLDERS = {"LIVE": "C:\\Games\\StarCitizen\\LIVE", "PTU": "", "EPTU": "D:\\Games\\StarCitizen\\EPTU",
           "TECH-PREVIEW": "", "HOTFIX": "D:\\Games\\StarCitizen\\HOTFIX"}


def environment_function_checks():
    choices = model.environment_choices
    every = {name: f"D:\\Games\\StarCitizen\\{name}" for name in CHANNELS}
    got = list(choices(every))
    check("environment_choices is auto plus every channel with a folder, in the template's order",
          got == ["auto"] + CHANNELS, got)
    got = list(choices(dict(FOLDERS)))
    check("environment_choices skips the channels with an empty folder", got == ["auto", "LIVE", "EPTU", "HOTFIX"], got)
    got = (list(choices({name: "" for name in CHANNELS})), list(choices({})))
    check("environment_choices with no folder at all is only auto", got == (["auto"], ["auto"]), got)
    got = list(choices(copy.deepcopy(template_installs())))
    check("environment_choices of the template's empty installs is only auto", got == ["auto"], got)


def environment_setting_checks():
    first, shape = build_with(copy.deepcopy(TEMPLATE), {f"game.installs.{n}": f for n, f in FOLDERS.items()})
    environment = by_key(first).get("game.environment")
    got = list(environment.field.choices) if environment is not None else None
    check("game.environment's choices follow the install folders given (auto, LIVE, EPTU, HOTFIX)",
          got == ["auto", "LIVE", "EPTU", "HOTFIX"], f"shape {shape}; {got}")
    second, shape = build_with(copy.deepcopy(TEMPLATE), {f"game.installs.{n}": "" for n in CHANNELS})
    later = by_key(second).get("game.environment")
    got = list(later.field.choices) if later is not None else None
    check("with every folder empty game.environment offers only auto", got == ["auto"], f"shape {shape}; {got}")
    got = list(environment.field.choices) if environment is not None else None
    check("a later build leaves the choices of an earlier one alone", got == ["auto", "LIVE", "EPTU", "HOTFIX"], got)


# 8. Keys the schema misses -----------------------------------------------------------------

UNKNOWN = {  # key -> (template value, inferred kind, section)
    "overlay.new_flag": (True, "bool", "OVERLAY"),
    "gamelog.new_count": (3, "int", "TELEMETRY AND GAME.LOG"),
    "telemetry.new_ratio": (0.25, "float", "TELEMETRY AND GAME.LOG"),
    "realtime.new_rate": (2.0, "float", "GROUP (REALTIME)"),
    "realtime.new_name": ("abc", "text", "GROUP (REALTIME)"),
    "game.new_list": (["a", "b"], "text", "GAME"),
    "game.new_none": (None, "text", "GAME"),
    "overlay.colors.accent": ("cyan", "text", "OVERLAY"),
}


def grown_template():
    grown = copy.deepcopy(TEMPLATE)
    for key, (value, _kind, _title) in UNKNOWN.items():
        put(grown, key, value)
    return grown


def unknown_key_checks():
    SCHEMA = schema.SCHEMA
    grown = grown_template()
    sections = model.build_sections(grown, {})
    spots = placements(sections)
    grown_leaves = leaves(grown)
    passed, detail = exactly_once(spots, set(grown_leaves) - hidden_in(SCHEMA, grown_leaves))
    check("a template that gains keys the schema misses still shows every leaf exactly once", passed, detail)
    titles = [sec.title for sec in sections]
    check("the sections stay the six when a known group gains keys", titles == SECTION_TITLES, titles)
    where = {key: (spots[key][0][0], spots[key][0][1]) if key in spots else "<missing>" for key in UNKNOWN}
    wrong = {key: place for key, place in where.items() if place != (UNKNOWN[key][2], "advanced")}
    check("a key the schema misses goes under ADVANCED of its group's section", not wrong, wrong)
    shown = by_key(sections)

    def kinds(keys):
        return {key: (shown[key].field.kind if key in shown else "<missing>") for key in keys}

    got = kinds(["overlay.new_flag"])
    check("a key the schema misses with a bool value is a bool (not an int)", got == {"overlay.new_flag": "bool"}, got)
    got = kinds(["gamelog.new_count"])
    check("a key the schema misses with an int value is an int", got == {"gamelog.new_count": "int"}, got)
    got = kinds(["telemetry.new_ratio", "realtime.new_rate"])
    check("a key the schema misses with a float value is a float, 2.0 included",
          set(got.values()) == {"float"}, got)
    got = kinds(["realtime.new_name", "game.new_list", "game.new_none", "overlay.colors.accent"])
    check("a key the schema misses with any other value (text, a list, null) is text", set(got.values()) == {"text"},
          got)
    labels = {key: shown[key].field.label for key in UNKNOWN if key in shown and shown[key].field.label != key}
    check("a key the schema misses is labelled with the key itself", not labels, labels)
    scalars = ("overlay.new_flag", "gamelog.new_count", "telemetry.new_ratio", "realtime.new_rate",
               "realtime.new_name", "overlay.colors.accent")
    values = {key: shown[key].value for key in scalars if key in shown and not same(shown[key].value, UNKNOWN[key][0])}
    check("a key the schema misses shows its template value", not values, values)

    fresh = grown_template()
    fresh["newgroup"] = {"setting": 5}
    places = placements(model.build_sections(fresh, {})).get("newgroup.setting", [])
    got = [(title, part, setting.field.kind, setting.field.label) for title, part, setting in places]
    check("a leaf of a brand-new template group still appears once, under ADVANCED, an int labelled with its key",
          len(got) == 1 and got[0][1:] == ("advanced", "int", "newgroup.setting"), got)

    thin_out = {"overlay.compact": ("OVERLAY", "bool"), "realtime.server_key": ("GROUP (REALTIME)", "text"),
                "realtime.channel": ("GROUP (REALTIME)", "text")}
    thin = {key: field for key, field in SCHEMA.items() if key not in thin_out}
    spots = placements(model.build_sections(copy.deepcopy(TEMPLATE), {}, schema=thin))
    passed, detail = exactly_once(spots, set(TEMPLATE_LEAVES) - hidden_in(thin, TEMPLATE_LEAVES))
    got = {key: ((spots[key][0][0], spots[key][0][1], spots[key][0][2].field.kind, spots[key][0][2].field.label)
                 if key in spots else "<missing>") for key in thin_out}
    wrong = {key: place for key, place in got.items()
             if place != (thin_out[key][0], "advanced", thin_out[key][1], key)}
    check("with a schema that misses overlay.compact, realtime.server_key and realtime.channel, each still "
          "appears once, under ADVANCED of its section, kind inferred, labelled with its key",
          passed and not wrong, f"{detail}; {wrong}" if (not passed or wrong) else "")
    channel = spots.get("realtime.channel")
    check("a shared key the schema misses is still locked", bool(channel) and bool(channel[0][2].locked),
          channel and channel[0][2].locked)


# 9. Hidden fields, the advanced flag and shared_keys ---------------------------------------

def hidden_and_flag_checks():
    Field, SCHEMA = schema.Field, schema.SCHEMA
    grown = copy.deepcopy(TEMPLATE)
    put(grown, "ui.window", [120, 80, 820, 640])  # as Task 6 adds it: hidden
    custom = dict(SCHEMA)
    for key in ("overlay.position", "game.installs.HOTFIX"):
        custom[key] = variant(SCHEMA[key], hidden=True) if key in SCHEMA else Field(key, hidden=True)
    custom["ui.window"] = Field("Window", hidden=True)
    spots = placements(model.build_sections(grown, {}, schema=custom))
    hidden = ("overlay.position", "game.installs.HOTFIX", "ui.window")
    shown_hidden = sorted(key for key in hidden if key in spots)
    check("a hidden field never appears (overlay.position, game.installs.HOTFIX, a hidden ui.window)",
          not shown_hidden, shown_hidden)
    # every field the schema hides (the app's own state, such as the group
    # this PC is in) is left out too, not only the three hidden here
    all_hidden = set(hidden) | {key for key in leaves(grown) if key in custom and custom[key].hidden}
    passed, detail = exactly_once(spots, set(leaves(grown)) - all_hidden)
    check("every other leaf still appears exactly once next to hidden fields", passed, detail)

    custom = dict(SCHEMA)
    custom["overlay.enabled"] = variant(SCHEMA.get("overlay.enabled") or Field("overlay.enabled", kind="bool"),
                                        advanced=True)
    demoted = next((key for key in TEMPLATE_LEAVES
                    if key in SCHEMA and SCHEMA[key].advanced and not SCHEMA[key].hidden), None)
    if demoted:
        custom[demoted] = variant(SCHEMA[demoted], advanced=False)
    spots = placements(model.build_sections(copy.deepcopy(TEMPLATE), {}, schema=custom))
    got = {key: (spots[key][0][1] if key in spots else "<missing>") for key in ("overlay.enabled", demoted) if key}
    want = {"overlay.enabled": "advanced", **({demoted: "settings"} if demoted else {})}
    check("the schema's advanced flag moves a key under ADVANCED and back", got == want, got)

    one = by_key(model.build_sections(copy.deepcopy(TEMPLATE), {}, shared_keys=("overlay.compact",)))
    locked = sorted(key for key, setting in one.items() if setting.locked)
    check("shared_keys decides what is locked (only overlay.compact here)", locked == ["overlay.compact"], locked)


# 10. build_sections leaves its inputs alone ------------------------------------------------

def schema_snapshot():
    return {key: repr(field) for key, field in schema.SCHEMA.items()}


def purity_checks():
    template = copy.deepcopy(TEMPLATE)
    nested_values = merged(nest(VALUES), EXTRA_NESTED)
    flat_values = {**VALUES, **EXTRA_FLAT}
    before = (copy.deepcopy(template), copy.deepcopy(nested_values), copy.deepcopy(flat_values), schema_snapshot())
    model.build_sections(template, nested_values)
    model.build_sections(template, flat_values)
    model.build_sections(template, {f"game.installs.{n}": "" for n in CHANNELS})
    after = (template, nested_values, flat_values, schema_snapshot())
    changed = [name for name, old, new in zip(("template", "nested values", "flat values", "SCHEMA"), before, after)
               if old != new]
    check("build_sections changes neither the template, the values nor the schema", not changed, changed)


# 11. parse_value ---------------------------------------------------------------------------

def accepted(setting, raw, expected, types=None):
    """(passed, detail): ok, the expected value (of one of `types`), no message."""
    try:
        result = model.parse_value(setting, raw)
    except Exception as exc:
        return False, f"{raw!r} raised {type(exc).__name__}: {exc}"
    if not (isinstance(result, tuple) and len(result) == 3):
        return False, f"{raw!r} -> {result!r} is not (ok, value, message)"
    ok, value, message = result
    passed = bool(ok) and same(value, expected) and not message and (types is None or type(value) in types)
    return passed, f"{raw!r} -> {result!r}"


def refused(setting, raw):
    """(passed, detail): not ok, with a message saying why."""
    try:
        result = model.parse_value(setting, raw)
    except Exception as exc:
        return False, f"{raw!r} raised {type(exc).__name__}: {exc}"
    if not (isinstance(result, tuple) and len(result) == 3):
        return False, f"{raw!r} -> {result!r} is not (ok, value, message)"
    ok, _value, message = result
    return (not ok) and isinstance(message, str) and bool(message.strip()), f"{raw!r} -> {result!r}"


def every(name, outcomes):
    bad = [detail for passed, detail in outcomes if not passed]
    check(name, not bad, "; ".join(bad))


def parse_checks():
    base = by_key(model.build_sections(copy.deepcopy(TEMPLATE), {}))

    def unlocked(key):
        """The template's setting, unlocked (None when it is missing: its checks then fail)."""
        setting = base.get(key)
        if setting is None:
            return None
        return model.Setting(key=setting.key, field=setting.field, value=setting.value, locked=False)

    def made(kind, value, **field):
        """A setting of one kind, built from a Field the test makes."""
        return model.Setting(key=f"test.{kind}", field=schema.Field(f"A {kind}", kind=kind, **field), value=value,
                             locked=False)

    whole = made("int", 10)
    every("an int field parses digits to an int, padded or not, and takes an int as it is",
          [accepted(whole, "15", 15, (int,)), accepted(whole, " 15 ", 15, (int,)), accepted(whole, 15, 15, (int,))])
    every("an int field refuses letters, an empty text and a fraction, with a message",
          [refused(whole, "abc"), refused(whole, ""), refused(whole, "12.5")])
    ranged = made("int", 10, minimum=1, maximum=30)
    every("an int field with a range takes both ends and refuses a number past either, with a message",
          [accepted(ranged, "1", 1, (int,)), accepted(ranged, "30", 30, (int,)),
           refused(ranged, "0"), refused(ranged, "31")])
    number = made("float", 1.0)
    every("a float field parses a decimal to a float, padded or not",
          [accepted(number, "2.5", 2.5, (float,)), accepted(number, " 2.5 ", 2.5, (float,))])
    every("a float field gives a float for a whole number and takes a number as it is",
          [accepted(number, "10", 10.0, (float,)), accepted(number, 2, 2.0), accepted(number, 0.5, 0.5)])
    every("a float field refuses letters and an empty text, with a message",
          [refused(number, "abc"), refused(number, "")])

    refresh = unlocked("overlay.refresh_hz")
    every("overlay.refresh_hz takes 1 and 30 and refuses 0 and 31, with a message",
          [accepted(refresh, "1", 1, (int, float)), accepted(refresh, "30", 30, (int, float)),
           refused(refresh, "0"), refused(refresh, "31")])
    broadcast = unlocked("realtime.broadcast_interval_s")
    every("realtime.broadcast_interval_s takes 0.2 and 10 and refuses 0.19, 10.01, 0 and nan",
          [accepted(broadcast, "0.2", 0.2), accepted(broadcast, "10", 10.0), refused(broadcast, "0.19"),
           refused(broadcast, "10.01"), refused(broadcast, "0"), refused(broadcast, "nan")])
    heartbeat = unlocked("realtime.heartbeat_interval_s")
    every("realtime.heartbeat_interval_s takes 5 and 300 and refuses 4 and 301",
          [accepted(heartbeat, "5", 5, (int, float)), accepted(heartbeat, "300", 300, (int, float)),
           refused(heartbeat, "4"), refused(heartbeat, "301")])
    stale = unlocked("realtime.stale_after_s")
    every("realtime.stale_after_s takes 10 and 3600 and refuses 9 and 3601",
          [accepted(stale, "10", 10, (int, float)), accepted(stale, "3600", 3600, (int, float)),
           refused(stale, "9"), refused(stale, "3601")])

    switch = unlocked("overlay.enabled")
    every("a bool field takes True and False as they are",
          [accepted(switch, True, True, (bool,)), accepted(switch, False, False, (bool,))])
    every("a bool field refuses a value that is not a bool, with a message", [refused(switch, "maybe")])

    with_folders = {"game.installs.LIVE": "C:\\Games\\LIVE", "game.installs.PTU": "D:\\Games\\PTU"}
    environment = by_key(model.build_sections(copy.deepcopy(TEMPLATE), with_folders)).get("game.environment")
    every("game.environment takes auto and the channels with a folder",
          [accepted(environment, "auto", "auto"), accepted(environment, "LIVE", "LIVE"),
           accepted(environment, "PTU", "PTU")])
    every("game.environment refuses a channel with no folder and an unknown name, with a message",
          [refused(environment, "HOTFIX"), refused(environment, "STAGING")])

    folder = unlocked("game.installs.EPTU")
    every("a path is kept as given, trimmed, even one that does not exist",
          [accepted(folder, "  Z:\\Nowhere\\Star Citizen\\EPTU  ", "Z:\\Nowhere\\Star Citizen\\EPTU", (str,))])
    every("an empty path is accepted (the channel is not installed)", [accepted(folder, "", "", (str,))])
    key, whole_key = unlocked("realtime.server_key"), "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"
    every("a secret is kept as given, trimmed",
          [accepted(key, f"  {whole_key}  ", whole_key, (str,)), accepted(key, "", "", (str,))])
    every("the server's key is refused when it is not whole, or is another thing",
          [refused(key, text) for text in (whole_key[:-1], whole_key + "x", "sb_publishable_0123456789abcdef", "scd_")])
    server = unlocked("realtime.server_url")
    every("the server's address is an https:// one, or this PC's own",
          [accepted(server, text, text, (str,)) for text in ("https://server.example.dev", "https://server.example.dev/", "https://server.example.dev:8443/relay", "http://127.0.0.1:8787", "")])
    every("... and what the app would never call is refused, not saved and forgotten",
          [refused(server, text) for text in ("server.example.dev", "http://server.example.dev", "https://", "https://server.example.dev/#", "https://ana@server.example.dev", "https://x y")])
    said = [model.parse_value(setting, "x")[2] if setting else "" for setting in (server, key)]
    check("... saying what each one is", said == ["An address like https://name.example.dev, and nothing after it.", "scd_ and 43 characters more: copy it whole."], said)
    name, target = unlocked("realtime.username"), unlocked("telemetry.target")
    every("text is kept as given, trimmed",
          [accepted(name, "  Nacho_Ortega  ", "Nacho_Ortega", (str,)),
           accepted(target, " 127.0.0.1:2942 ", "127.0.0.1:2942", (str,))])
    every("an empty text is accepted", [accepted(name, "", "", (str,))])
    passphrase = unlocked("telemetry.passphrase")
    every("the telemetry passphrase takes letters and digits with single hyphens between them, and nothing at all",
          [accepted(passphrase, " One-two-3 ", "One-two-3", (str,)), accepted(passphrase, "x" * 128, "x" * 128, (str,)),
           accepted(passphrase, "", "", (str,))])
    every("... and refuses the rest, with a message",
          [refused(passphrase, text) for text in ("a b", "a;b", "a--b", "-a", "\u00f1", "x" * 129)])
    said = model.parse_value(passphrase, "a b")[2] if passphrase else ""
    check("... that says what it takes",
          said == "Letters and digits, with single hyphens between them; 128 at most.", said)
    picky = made("text", "kept", accepts=lambda text: text == "yes", refusal="Only yes.")
    every("a field with a check of its own takes what the check takes", [accepted(picky, "yes", "yes", (str,))])
    check("... and refuses the rest with its message, keeping the value", model.parse_value(picky, "no") == (False, "kept", "Only yes."),
          model.parse_value(picky, "no"))

    grown = by_key(model.build_sections(grown_template(), {}))  # a missing key gives None: its checks fail
    count, ratio = grown.get("gamelog.new_count"), grown.get("telemetry.new_ratio")
    every("a key the schema misses parses by its inferred kind",
          [accepted(count, " 12 ", 12, (int,)), refused(count, "abc"), accepted(ratio, "0.75", 0.75, (float,)),
           accepted(grown.get("realtime.new_name"), "  hi  ", "hi", (str,)),
           accepted(grown.get("overlay.new_flag"), False, False, (bool,))])
    every("an int or a float with no range takes any value of its kind",
          [accepted(count, "100000", 100000, (int,)), accepted(ratio, "1000.5", 1000.5, (float,))])


if schema is not None:
    section("Field and SCHEMA", schema_checks)
if model is not None:
    section("environment_choices", environment_function_checks)
if schema is not None and model is not None:
    section("the sections of the template", structure_checks)
    section("values", values_checks)
    section("the environment setting", environment_setting_checks)
    section("keys the schema misses", unknown_key_checks)
    section("hidden, advanced and shared keys", hidden_and_flag_checks)
    section("build_sections leaves its inputs alone", purity_checks)
    section("parse_value", parse_checks)

check("nothing built a ConfigManager (the real config.json is never read)", not CONFIG_MANAGERS, len(CONFIG_MANAGERS))

finish()
