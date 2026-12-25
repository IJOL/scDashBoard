r"""Tests for helpers.core.game_cfg: the app's telemetry lines in the game's USER.cfg.

Run from the project root:  .venv\Scripts\python.exe tests\test_game_cfg.py

Zero setup (2026-12-25). USER.cfg is the player's own file, so every byte that is
not the app's must stay. Every file here is invented, in a temporary folder: the
real game's is never read or written. The passphrases are invented too, and no
check prints one.
"""

import os
import re
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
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
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {hidden(str(exc))}")


SECRET, OTHER = "secret-words-here", "other-words-here"


def hidden(text):
    """A check's detail without the passphrases."""
    return text.replace(SECRET, "***").replace(OTHER, "+++")


def shown(data):
    return hidden(repr(data))[-300:]


try:
    from helpers.core.game_cfg import (
        COMMENT, NOT_TEXT, PASSPHRASE, SWITCHES, UNREADABLE, UNWRITABLE, CfgError, cfg_passphrase, new_passphrase,
        take_out, turn_on_telemetry, usable_passphrase,
    )
except ImportError as exc:
    check("game_cfg imports", False, f"{type(exc).__name__}: {exc}")
    finish()


def block(passphrase=SECRET, newline="\r\n"):
    """The five lines, spelled out: the plan's exact copy."""
    return newline.join((
        "; scDashBoard put these lines here for its overlay; its SETTINGS take them out. Do not share the passphrase.",
        "server.game.telemetry.enabled = 1",
        "server.game.telemetry.debug.displayinfo = 1",
        "server.game.telemetry.trigger.actions.enabled = 1",
        f"server.game.telemetry.passphrase = {passphrase}",
        "",
    )).encode("ascii")


class Install:
    """A temporary install folder, with a USER.cfg holding `data` (None: no file)."""

    def __init__(self, data=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.cfg = self.folder / "USER.cfg"
        self.backup = self.folder / "USER.cfg.scdashboard-bak"
        if data is not None:
            self.cfg.write_bytes(data)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for file in self.folder.iterdir():
            os.chmod(file, stat.S_IWRITE | stat.S_IREAD)
        self._tmp.cleanup()

    @property
    def names(self):
        return sorted(file.name for file in self.folder.iterdir())


def refusal(call, *args):
    """The CfgError `call` raises, or None when it raises none."""
    try:
        call(*args)
    except CfgError as exc:
        return exc
    return None


# 1. Passphrases ------------------------------------------------------------------------------

def passphrase_checks():
    good = ("one-two-three", "MySecret123", "a", "0", "x" * 128)
    check("letters and digits with single hyphens between them are usable",
          all(usable_passphrase(text) for text in good), [usable_passphrase(text) for text in good])
    bad = ("", None, "x" * 129, "a b", " a", "a;b", "a--b", "-a", "a-", "a=b", 'a"b', "\u00f1", "a\n", 12)
    check("anything else is not", not any(usable_passphrase(text) for text in bad),
          [text for text in bad if usable_passphrase(text)])
    one, two = new_passphrase(), new_passphrase()
    check("a new one is scdash- and 32 random hex digits",
          one != two and all(re.fullmatch("scdash-[0-9a-f]{32}", text) and usable_passphrase(text) for text in (one, two)))
    check("the variables are the SDK's",
          (*SWITCHES, PASSPHRASE) == ("server.game.telemetry.enabled", "server.game.telemetry.debug.displayinfo",
                                      "server.game.telemetry.trigger.actions.enabled",
                                      "server.game.telemetry.passphrase")
          and block().decode().startswith(COMMENT + "\r\n"), (SWITCHES, PASSPHRASE))


section("passphrases", passphrase_checks)


# 2. The lines go at the end, and nothing else changes ----------------------------------------

def writing_checks():
    with Install() as install:
        on = turn_on_telemetry(install.folder, SECRET)
        check("no USER.cfg: it is created with exactly the five lines, and telemetry was off",
              on is True and install.cfg.read_bytes() == block(), (on, shown(install.cfg.read_bytes())))
        check("... and there is nothing to back up", install.names == ["USER.cfg"], install.names)
    for label, before, after in (
        ("without a final newline: it gets one, then the lines", b"g_language = english",
         b"g_language = english\r\n" + block()),
        ("with one: the lines right after it", b"g_language = english\r\n", b"g_language = english\r\n" + block()),
        ("a file with LF gets LF", b"r_vsync = 0\ng_language = english",
         b"r_vsync = 0\ng_language = english\n" + block(newline="\n")),
        ("an empty file gets no blank line", b"", block()),
        ("a BOM, a Latin-1 letter, a comment and blank lines stay byte for byte",
         b"\xef\xbb\xbf; Mu\xf1oz\r\n\r\n  r_vsync=0  \r\n\r\n", b"\xef\xbb\xbf; Mu\xf1oz\r\n\r\n  r_vsync=0  \r\n\r\n" + block()),
        ("a byte that only looks like a line break to str.splitlines stays", b"con_name = a\x85b\x0cc\r\n",
         b"con_name = a\x85b\x0cc\r\n" + block()),
    ):
        with Install(before) as install:
            on = turn_on_telemetry(install.folder, SECRET)
            got = install.cfg.read_bytes()
            check(label, on is True and got == after, (on, shown(got)))
            check("... with the file from before as its only neighbour",
                  install.names == ["USER.cfg", install.backup.name] and install.backup.read_bytes() == before, install.names)


section("writing", writing_checks)


# 3. A file that already says it is left alone --------------------------------------------------

def settled_checks():
    mine = (b'Server.Game.Telemetry.Passphrase = "' + SECRET.encode() + b'"\r\n'
            b"server.game.telemetry.trigger.actions.enabled=1\r\n"
            b"  SERVER.GAME.TELEMETRY.ENABLED  =  1  \r\n"
            b"server.game.telemetry.debug.displayinfo = 0\r\n"
            b"server.game.telemetry.debug.displayinfo = 1\r\n")
    for label, data in (("the app's own lines", b"g_language = english\r\n" + block()),
                        ("a comment below with a byte that is a line break only in a str",
                         block() + b"; before\x85server.game.telemetry.enabled = 0\r\n"),
                        ("the player's own, in another order, case and spacing, one of them corrected below", mine)):
        with Install(data) as install:
            os.utime(install.cfg, (1000, 1000))
            on = turn_on_telemetry(install.folder, SECRET)
            check(f"{label}: nothing to do",
                  on is False and install.cfg.read_bytes() == data and install.cfg.stat().st_mtime == 1000
                  and install.names == ["USER.cfg"], (on, install.names))
    before = b"g_language = english\r\n" + block(OTHER) + b"r_vsync = 0\r\n"
    with Install(before) as install:
        on = turn_on_telemetry(install.folder, SECRET)
        got = install.cfg.read_bytes()
        check("another passphrase: the lines are written again, and telemetry was already on",
              on is False and got == b"g_language = english\r\nr_vsync = 0\r\n" + block(), (on, shown(got)))
        check("... the old one is only in the backup",
              OTHER.encode() not in got and install.backup.read_bytes() == before)


section("already there", settled_checks)


# 4. A later line of the player's ---------------------------------------------------------------

def later_line_checks():
    off = b"server.game.telemetry.enabled = 0\r\n"
    with Install(block() + off + b"r_vsync = 0\r\n") as install:
        on = turn_on_telemetry(install.folder, SECRET)
        got = install.cfg.read_bytes()
        check("a line below that switches telemetry off: the app's go under it, once, and that line stays",
              on is True and got == off + b"r_vsync = 0\r\n" + block(), (on, shown(got)))
    edited = block(OTHER).replace(b"displayinfo = 1", b"displayinfo = 0")
    with Install(edited + b"r_vsync = 0\r\n") as install:
        on = turn_on_telemetry(install.folder, SECRET)
        got = install.cfg.read_bytes()
        check("a value edited by hand inside the app's lines: they are written again, with nothing left behind",
              on is True and got == b"r_vsync = 0\r\n" + block(), (on, shown(got)))
    with Install(b"".join(b"; " + line for line in block().splitlines(keepends=True))) as install:
        before = install.cfg.read_bytes()
        on = turn_on_telemetry(install.folder, SECRET)
        check("lines inside comments switch nothing on",
              on is True and install.cfg.read_bytes() == before + block(), shown(install.cfg.read_bytes()))
    with Install(block() + b"server.game.telemetry.passphrase =\r\n") as install:
        turn_on_telemetry(install.folder, SECRET)
        check("an empty passphrase below: the app's go under it",
              install.cfg.read_bytes() == b"server.game.telemetry.passphrase =\r\n" + block(),
              shown(install.cfg.read_bytes()))


section("a later line", later_line_checks)


# 5. The passphrase the game reads there ----------------------------------------------------------

def reading_checks():
    line = b"server.game.telemetry.passphrase = "
    for label, data, expected in (
        ("no file", None, None),
        ("no line", b"g_language = english\r\n", None),
        ("an empty one", line + b"\r\n", None),
        ("one in a comment", b"; " + line + SECRET.encode(), None),
        ("the app's", block(), SECRET),
        ("the last of two", block(OTHER) + line + SECRET.encode(), SECRET),
        ("one in quotes", line + b'"' + SECRET.encode() + b'"\r\n', SECRET),
        ("the player's, with characters SETTINGS would refuse", line + b"My secret_1!\r\n", "My secret_1!"),
        ("one the SDK does not allow, which no call could carry", line + "contrase\u00f1a\r\n".encode("latin-1"), None),
        ("a file that is not plain text", block().decode().encode("utf-16"), None),
    ):
        with Install(data) as install:
            check(f"the passphrase of USER.cfg: {label}", cfg_passphrase(install.folder) == expected)
    with Install() as install:
        install.cfg.mkdir()
        check("the passphrase of USER.cfg: a folder with that name", cfg_passphrase(install.folder) is None)
    with Install() as install:
        turn_on_telemetry(install.folder, "My secret_1!")
        check("one taken from another file goes out as it came in", cfg_passphrase(install.folder) == "My secret_1!")


section("reading the passphrase", reading_checks)


# 6. Taking the lines out ---------------------------------------------------------------------------

def take_out_checks():
    before = b"; Mu\xf1oz\r\nserver.game.telemetry.enabled = 1\r\ng_language = english\r\n"
    with Install(before) as install:
        turn_on_telemetry(install.folder, OTHER)
        turn_on_telemetry(install.folder, SECRET)
        out = take_out(install.folder)
        check("the file is as it was before the app touched it, also after a change of passphrase",
              out is True and install.cfg.read_bytes() == before, (out, shown(install.cfg.read_bytes())))
        out, names = take_out(install.folder), install.names
        check("a second time there is nothing to take out", out is False and install.cfg.read_bytes() == before, names)
    theirs = b"server.game.telemetry.enabled = 0\r\n"
    with Install(b"r_vsync = 0\r\n" + block() + theirs + b"g_language = english\r\n") as install:
        take_out(install.folder)
        check("the player's telemetry line right under the app's stays",
              install.cfg.read_bytes() == b"r_vsync = 0\r\n" + theirs + b"g_language = english\r\n",
              shown(install.cfg.read_bytes()))
    again = b"server.game.telemetry.enabled = 1\r\n"
    with Install(block() + again) as install:
        take_out(install.folder)
        check("... also when it says what the app's said", install.cfg.read_bytes() == again, shown(install.cfg.read_bytes()))
    rest = b"r_vsync = 0\r\n" + theirs
    with Install(block().replace(b"server.game.telemetry.enabled = 1\r\n", b"") + rest) as install:
        take_out(install.folder)
        check("... and one further down is not taken for a line that is missing from the app's",
              install.cfg.read_bytes() == rest, shown(install.cfg.read_bytes()))
    with Install(block(OTHER) + b"r_vsync = 0\r\n" + block()) as install:
        take_out(install.folder)
        check("two copies of the app's lines both go", install.cfg.read_bytes() == b"r_vsync = 0\r\n",
              shown(install.cfg.read_bytes()))
    for label, data in (("no app's lines", again), ("no file", None)):
        with Install(data) as install:
            out = take_out(install.folder)
            check(f"{label}: nothing is written",
                  out is False and install.names == ([] if data is None else ["USER.cfg"]), (out, install.names))


section("taking them out", take_out_checks)


# 7. Files the app leaves alone -----------------------------------------------------------------------

def refusal_checks():
    said = []
    with Install(b"g_language = english\r\n") as install:
        os.chmod(install.cfg, stat.S_IREAD)
        exc = refusal(turn_on_telemetry, install.folder, SECRET)
        said.append(str(exc))
        check("a read-only file is left alone, without even a backup",
              str(exc) == UNWRITABLE and install.names == ["USER.cfg"]
              and install.cfg.read_bytes() == b"g_language = english\r\n", (exc, install.names))
        os.chmod(install.cfg, stat.S_IWRITE | stat.S_IREAD)
        check("... and is written once it can be", turn_on_telemetry(install.folder, SECRET) is True)
        os.chmod(install.cfg, stat.S_IREAD)
        exc = refusal(take_out, install.folder)
        said.append(str(exc))
        check("... nor are the lines taken out of a read-only one",
              str(exc) == UNWRITABLE and cfg_passphrase(install.folder) == SECRET, exc)
    with Install(b"g_language = english\r\n") as install:
        with open(install.cfg, "rb"):  # Windows refuses to replace an open file
            exc = refusal(turn_on_telemetry, install.folder, SECRET)
        said.append(str(exc))
        check("a file another program holds open is left alone, with no half-written one beside it",
              str(exc) == UNWRITABLE and install.cfg.read_bytes() == b"g_language = english\r\n"
              and set(install.names) <= {"USER.cfg", install.backup.name}, (exc, install.names))
    wide = "g_language = english\r\n".encode("utf-16")
    with Install(wide) as install:
        reasons = {str(refusal(turn_on_telemetry, install.folder, SECRET)), str(refusal(take_out, install.folder))}
        said.extend(reasons)
        check("a file that is not plain text is left alone",
              reasons == {NOT_TEXT} and install.cfg.read_bytes() == wide and install.names == ["USER.cfg"],
              (reasons, install.names))
    with Install() as install:
        install.cfg.mkdir()
        reasons = {str(refusal(turn_on_telemetry, install.folder, SECRET)), str(refusal(take_out, install.folder))}
        said.extend(reasons)
        check("a USER.cfg that cannot be read is said", reasons == {UNREADABLE}, reasons)
    check("the reasons are the ones the balloon shows",
          (UNREADABLE, NOT_TEXT, UNWRITABLE) == ("its USER.cfg could not be read", "its USER.cfg is not plain text",
                                                 "its USER.cfg could not be written: read-only, or in use"))
    check("no reason names the passphrase", not [text for text in said if SECRET in text])


section("refusals", refusal_checks)


# 8. A linked USER.cfg (one file for every channel) ----------------------------------------------------

def link_checks():
    with Install() as install:
        shared = install.folder / "shared.cfg"
        shared.write_bytes(b"g_language = english\r\n")
        try:
            os.symlink(shared, install.cfg)
        except OSError as exc:
            print(f"--   symbolic links are not allowed here, not checked ({type(exc).__name__})")
            return
        turn_on_telemetry(install.folder, SECRET)
        check("a link stays a link, and its target gets the lines",
              install.cfg.is_symlink() and not shared.is_symlink()
              and shared.read_bytes() == b"g_language = english\r\n" + block(), install.names)


section("links", link_checks)
finish()
