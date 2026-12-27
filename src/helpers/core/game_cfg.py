"""The game's USER.cfg: the lines that switch its telemetry on.

Zero setup (2026-12-25, user): nobody has to switch telemetry on in the game's
Options. The official SDK documents four console variables for the `user.cfg`
file of the game's folder, and the app keeps them there, at the end of the file
and under a comment that says whose they are:

    server.game.telemetry.enabled                    the data
    server.game.telemetry.debug.displayinfo          the shard
    server.game.telemetry.trigger.actions.enabled    actions (user's choice)
    server.game.telemetry.passphrase                 what every call must send

Verified on LIVE 5.0 the same day: the game reads the file when it starts, the
last line of a variable wins, over an earlier one and over the game's profile,
and the game neither rewrites the file nor copies that passphrase anywhere. The
file can be written while the game runs; it counts from the next start.

It is the player's own file. It is handled as bytes, only the app's lines come
and go, and a file that is read-only or not plain text is left alone. The
passphrase is a secret: no error of this module carries any of the file's text.
"""

import os
import re
import secrets
import shutil
from pathlib import Path

USER_CFG = "USER.cfg"
SWITCHES = ("server.game.telemetry.enabled",
            "server.game.telemetry.debug.displayinfo",
            "server.game.telemetry.trigger.actions.enabled")
PASSPHRASE = "server.game.telemetry.passphrase"
ON = "1"

MARK = b"; scDashBoard put these lines"  # how the app knows its own comment again
COMMENT = ("; scDashBoard put these lines here for its overlay; its SETTINGS take them out. "
           "Do not share the passphrase.")

BACKUP_SUFFIX = ".scdashboard-bak"  # the file before the last write; only one is kept
NEW_SUFFIX = ".scdashboard-new"     # the new file until it takes the old one's place
REPLACED = USER_CFG + BACKUP_SUFFIX

# Why a file was left alone; the balloon shows it after the install's name.
UNREADABLE = "its USER.cfg could not be read"
NOT_TEXT = "its USER.cfg is not plain text"
UNWRITABLE = "its USER.cfg could not be written: read-only, or in use"

MAX_PASSPHRASE = 128  # the SDK's limit
_USABLE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
_LINE = re.compile(rb"\s*([\w.]+)\s*=\s*(.*?)\s*", re.DOTALL)


class CfgError(Exception):
    """The file was left as it was; the text is one of the reasons above."""


def usable_passphrase(text) -> bool:
    """Whether the app would write it: what was tried in the game, letters and
    digits with single hyphens between them (the SDK allows more)."""
    return isinstance(text, str) and len(text) <= MAX_PASSPHRASE and _USABLE.fullmatch(text) is not None


def new_passphrase() -> str:
    return f"scdash-{secrets.token_hex(16)}"


def sendable(passphrase) -> bool:
    """Whether a call to the game could carry it: printable ASCII, as the SDK says."""
    return isinstance(passphrase, str) and passphrase != "" and passphrase.isascii() and passphrase.isprintable()


def cfg_passphrase(install, file=USER_CFG):
    """The passphrase the game takes from the install's USER.cfg when it starts,
    or None when the file has none or cannot be read. With REPLACED, the one
    the file had before the app's last change."""
    found = _saved(install, file).get(PASSPHRASE)
    return found if sendable(found) else None


def telemetry_on(install) -> bool:
    """Whether the install's USER.cfg switches the data on as it is; the other
    two switches only add to it."""
    return _saved(install, USER_CFG).get(SWITCHES[0]) == ON


def language(install) -> str:
    """The language of the game as its USER.cfg chooses it, which is how the game's own files
    call it: "english", "spanish_(spain)"... English when it chooses none."""
    return _saved(install, USER_CFG).get("g_language", "").strip().lower() or "english"


def _saved(install, file) -> dict:
    try:
        data = _read(Path(install) / file)
    except CfgError:
        return {}
    return _values((data or b"").splitlines(keepends=True))


def turn_on_telemetry(install, passphrase: str) -> bool:
    """Make the install's USER.cfg switch telemetry on, with this passphrase.
    True when a switch was missing or off there; a file that already says it all
    is not touched, whoever wrote it. Raises CfgError, and then nothing changed."""
    path = Path(install) / USER_CFG
    data = _read(path)
    before = data or b""
    lines = before.splitlines(keepends=True)
    values = _values(lines)
    was_on = all(values.get(name) == ON for name in SWITCHES)
    if not was_on or values.get(PASSPHRASE) != passphrase:
        newline = b"\n" if b"\n" in before and b"\r\n" not in before else b"\r\n"
        others = b"".join(_without_ours(lines))
        if others and not others.endswith((b"\n", b"\r")):
            others += newline
        ours = (COMMENT, *(f"{name} = {ON}" for name in SWITCHES), f"{PASSPHRASE} = {passphrase}")
        _write(path, data, others + b"".join(line.encode("latin-1") + newline for line in ours))
    return not was_on


def take_out(install) -> bool:
    """Take the app's own lines out of the install's USER.cfg, and only those.
    True when there were any. Raises CfgError, and then nothing changed."""
    path = Path(install) / USER_CFG
    data = _read(path)
    lines = (data or b"").splitlines(keepends=True)
    others = _without_ours(lines)
    if len(others) == len(lines):
        return False
    _write(path, data, b"".join(others))
    return True


def _read(path: Path):
    """The file's bytes, or None when there is no file."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CfgError(UNREADABLE) from exc
    if b"\0" in data:  # UTF-16, or not a text at all
        raise CfgError(NOT_TEXT)
    return data


def _setting(line: bytes):
    """(variable in lower case, value without quotes) of a line that sets one."""
    found = _LINE.fullmatch(line)
    if found is None:
        return None, None
    value = found[2]
    if len(value) >= 2 and value[:1] == value[-1:] == b'"':
        value = value[1:-1]
    return found[1].decode("ascii").lower(), value.decode("latin-1")


def _values(lines) -> dict:
    """{variable: value}; as in the game, the last line of a variable wins."""
    return dict(_setting(line) for line in lines)


def _without_ours(lines) -> list:
    """The lines but the app's: its comment, and right under it the four
    variables, once each and whatever they say now. Any other line ends them."""
    others, ours_left = [], set()
    for line in lines:
        name = _setting(line)[0]
        if line.lstrip().startswith(MARK):
            ours_left = {*SWITCHES, PASSPHRASE}
        elif name in ours_left:
            ours_left.remove(name)
        else:
            ours_left = set()
            others.append(line)
    return others


def _write(path: Path, before, after: bytes):
    """Put `after` in the file's place in one step: the old file is kept as the
    backup, and the new one is whole on the disk before it takes the name. A
    link (one USER.cfg for every channel) stays a link."""
    target = Path(os.path.realpath(path))
    if before is not None and not os.access(target, os.W_OK):  # locked on purpose: not even a backup
        raise CfgError(UNWRITABLE)
    new = target.with_name(target.name + NEW_SUFFIX)
    try:
        if before is not None:
            shutil.copyfile(target, target.with_name(target.name + BACKUP_SUFFIX))
        with open(new, "wb") as handle:
            handle.write(after)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(new, target)
    except OSError as exc:
        raise CfgError(UNWRITABLE) from exc
    finally:
        try:
            new.unlink(missing_ok=True)  # gone already when it took the file's place
        except OSError:
            pass
