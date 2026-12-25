"""The game's profile: read the telemetry passphrase, switch telemetry on.

The game generates the passphrase when Game Telemetry is on and the
options-menu field is empty, and stores it in the profile XML next to the
other telemetry flags:

    <Attr name="GameTelemetryPassphrase" value="..."/>

Verified on PTU build 13461600 (2026-12-18, review item 35) and on LIVE
5.0.205.33738 (2026-12-19): the stored value is the same passphrase the
user reads in Options. On a fresh install telemetry is off and there is no
passphrase until it is switched on. Regenerate changes it, so callers
re-read on UNAUTHENTICATED. Each install (PTU, LIVE) has its own profile;
GameEnvironment.profile_path() gives the one in use.

Switching it on (zero setup, 2026-12-25, verified live on LIVE 5.0): the
switches of the Options menu are three more attributes of this file, and the
game obeys them when they are written from outside while it is closed (it
rewrites the file when it exits). GameTelemetryEnabled gives the data, and the
game then makes the passphrase itself; GameTelemetryDebugInfo gives the shard;
GameTelemetryTriggerActions lets a client trigger actions (user's choice: the
three). The file also holds the player's other game options, so only those three
lines are touched, as text, and a file that is not as expected is left alone.

The passphrase is a secret: never log it and never broadcast it. No error of
this module carries any of the file's text.
"""

import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ATTR_NAME = "GameTelemetryPassphrase"
SWITCHES = ("GameTelemetryEnabled", "GameTelemetryDebugInfo", "GameTelemetryTriggerActions")
ON = "1"
ROOT_TAG = "Attributes"
CLOSING_TAG = f"</{ROOT_TAG}>".encode()

BACKUP_SUFFIX = ".scdashboard-bak"  # the file before the last write; only one is kept
NEW_SUFFIX = ".scdashboard-new"     # the new file until it takes the profile's place

# Why a profile was left alone; the balloon shows it after the install's name.
UNREADABLE = "its profile could not be read"
UNEXPECTED = "its profile is not laid out as expected"
UNWRITABLE = "its profile could not be written: read-only, or in use"


class ProfileError(Exception):
    """The profile was left as it was; the text is one of the reasons above."""


def read_passphrase(profile_path):
    """The stored passphrase, or None when absent or unreadable."""
    try:
        tree = ET.parse(str(profile_path))
    except (OSError, ET.ParseError):
        return None
    for attr in tree.iter("Attr"):
        if attr.get("name") == ATTR_NAME:
            value = (attr.get("value") or "").strip()
            return value or None
    return None


def switches_off(profile_path):
    """The telemetry switches that are missing or not on, in SWITCHES order;
    None when there is no profile yet. Raises ProfileError."""
    data = _read(Path(profile_path))
    return None if data is None else _off(_parse(data))


def turn_on_telemetry(profile_path) -> tuple:
    """Switch the game's telemetry on; the game must be closed. Returns the
    switches it changed, () when all were on or there is no profile. The file
    is replaced in one step, after a check of the new one and with the old one
    kept beside it. Raises ProfileError, and then the file is as it was."""
    path = Path(profile_path)
    data = _read(path)
    if data is None:
        return ()
    root = _parse(data)
    off = _off(root)
    if off:
        _replace(path, _switched_on(data, root))
    return off


def _read(path: Path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ProfileError(UNREADABLE) from exc


def _parse(data: bytes):
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, ValueError, LookupError):  # not XML, or in an encoding it does not know
        raise ProfileError(UNREADABLE) from None
    if root.tag != ROOT_TAG:
        raise ProfileError(UNEXPECTED)
    return root


def _values(root, name: str) -> list:
    return [attr.get("value") for attr in root.iter("Attr") if attr.get("name") == name]


def _off(root) -> tuple:
    return tuple(name for name in SWITCHES if _values(root, name) != [ON])


def _others(root) -> list:
    return [sorted(attr.items()) for attr in root.iter("Attr") if attr.get("name") not in SWITCHES]


def _switched_on(data: bytes, root) -> bytes:
    """The file's bytes with the three switches on and every other byte as it
    was. The parser is the truth and the text has to agree with it: a switch
    that is there twice, commented out or written another way is not ours to
    guess about."""
    new, missing = data, []
    for name in SWITCHES:
        pattern = re.compile(rb'(<Attr\s+name="' + name.encode() + rb'"\s+value=")([^"]*)("\s*/>)')
        in_text = [match.group(2).decode("utf-8", "replace") for match in pattern.finditer(new)]
        if in_text != _values(root, name):
            raise ProfileError(UNEXPECTED)
        if in_text:
            new = pattern.sub(rb"\g<1>" + ON.encode() + rb"\g<3>", new)
        else:
            missing.append(f'<Attr name="{name}" value="{ON}"/>'.encode())
    new = _with_elements(new, missing)
    check = _parse(new)
    if _off(check) or check.attrib != root.attrib or _others(check) != _others(root):
        raise ProfileError(UNEXPECTED)
    return new


def _with_elements(data: bytes, elements: list) -> bytes:
    """`elements` before the root's closing tag, each on a line like the
    others' (same indentation and newline), or in a row in a one-line file."""
    closing = data.rfind(CLOSING_TAG)
    if closing < 0:
        raise ProfileError(UNEXPECTED)
    start = data.rfind(b"\n", 0, closing) + 1
    if start == 0 or data[start:closing].strip(b" \t"):
        return data[:closing] + b"".join(elements) + data[closing:]
    newline = b"\r\n" if data[:start].endswith(b"\r\n") else b"\n"
    indents = re.findall(rb"(?m)^([ \t]*)<Attr\b", data)
    indent = indents[-1] if indents else b" "
    return data[:start] + b"".join(indent + element + newline for element in elements) + data[start:]


def _replace(path: Path, data: bytes):
    """Put `data` in the profile's place in one step: the old file is kept as
    the backup, and the new one is whole on the disk before it takes the name."""
    if not os.access(path, os.W_OK):  # the player locked it on purpose: not even a backup
        raise ProfileError(UNWRITABLE)
    new = path.with_name(path.name + NEW_SUFFIX)
    try:
        shutil.copyfile(path, path.with_name(path.name + BACKUP_SUFFIX))
        with open(new, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(new, path)
    except OSError as exc:
        raise ProfileError(UNWRITABLE) from exc
    finally:
        try:
            new.unlink(missing_ok=True)  # gone already when it took the profile's place
        except OSError:
            pass
