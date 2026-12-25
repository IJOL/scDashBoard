r"""Regression tests for the game-profile passphrase (review item 35).

Run from the project root:  .venv\Scripts\python.exe tests\test_game_profile.py

The profile sample is synthetic; the real one is a secret and never
enters the repository. Covers reading the stored passphrase, the
environment-variable override, the silent re-read on UNAUTHENTICATED, and
switching the game's telemetry on in the profile (zero setup, 2026-12-25).
"""

import os
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import record_telemetry  # noqa: E402
from helpers.core.game_profile import read_passphrase  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.core.telemetry_client import TelemetryClient  # noqa: E402
from helpers.services.telemetry_service import TelemetryService  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


PROFILE = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Profile>\n'
    '  <Attr name="GameTelemetryEnabled" value="1"/>\n'
    '  <Attr name="GameTelemetryPassphrase" value="test-pass"/>\n'
    '  <Attr name="GameTelemetryDebugInfo" value="1"/>\n'
    '</Profile>\n'
)


class FakeConfig:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


PROFILE_IN_INSTALL = Path("user", "client", "0", "Profiles", "default", "attributes.xml")


def make_install(root, passphrase):
    """A fake install dir whose profile holds `passphrase`."""
    profile = Path(root) / PROFILE_IN_INSTALL
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text(PROFILE.replace("test-pass", passphrase), encoding="utf-8")
    return profile


with tempfile.TemporaryDirectory() as tmp:
    install = Path(tmp) / "LIVE"
    profile = make_install(install, "test-pass")

    check("passphrase read from the profile", read_passphrase(profile) == "test-pass")
    check("missing file gives none", read_passphrase(Path(tmp) / "nope.xml") is None)

    empty = Path(tmp) / "empty.xml"
    empty.write_text('<Profile><Attr name="GameTelemetryPassphrase" value=""/></Profile>',
                     encoding="utf-8")
    check("empty value gives none", read_passphrase(empty) is None)

    broken = Path(tmp) / "broken.xml"
    broken.write_text("<Profile>", encoding="utf-8")
    check("broken xml gives none", read_passphrase(broken) is None)

    values = {"telemetry.passphrase_env": "SCDASH_TEST_PASS",
              "game.installs": {"LIVE": str(install)}}
    service = TelemetryService(MessageBus(), FakeConfig(values))
    os.environ["SCDASH_TEST_PASS"] = "env-pass"
    check("env var overrides the profile", service._resolve_passphrase() == "env-pass")
    del os.environ["SCDASH_TEST_PASS"]
    check("profile of the configured install used when no env var",
          service._resolve_passphrase() == "test-pass")

    bare = Path(tmp) / "bare"
    bare.mkdir()
    unreadable = TelemetryService(MessageBus(), FakeConfig(
        {"telemetry.passphrase_env": "SCDASH_TEST_PASS", "game.installs": {"LIVE": str(bare)}}))
    check("nothing readable gives none", unreadable._resolve_passphrase() is None)

    client = TelemetryClient(target="127.0.0.1:1", passphrase="old-pass")
    service._client = client
    service._refresh_passphrase()
    check("UNAUTHENTICATED re-read replaces the passphrase", client.passphrase == "test-pass")
    service._refresh_passphrase()
    check("re-read is idempotent", client.passphrase == "test-pass")

    # Switching game (LIVE -> PTU) changes the profile: the re-read on
    # UNAUTHENTICATED must follow the install in use.
    ptu = Path(tmp) / "PTU"
    make_install(ptu, "ptu-pass")
    (install / "Game.log").write_text("live\n", encoding="utf-8")
    os.utime(install / "Game.log", (1000, 1000))
    (ptu / "Game.log").write_text("ptu\n", encoding="utf-8")
    os.utime(ptu / "Game.log", (2000, 2000))
    switching = TelemetryService(MessageBus(), FakeConfig(
        {"telemetry.passphrase_env": "SCDASH_TEST_PASS",
         "game.installs": {"LIVE": str(install), "PTU": str(ptu)}}))
    switching._client = TelemetryClient(target="127.0.0.1:1", passphrase="test-pass")
    switching._refresh_passphrase()
    check("re-read follows the install whose game runs",
          switching._client.passphrase == "ptu-pass")

    # Review item 39: the recorder resolves the same chain.
    os.environ.pop("SCDASH_TEST_PASS", None)
    check("recorder falls back to the profile",
          record_telemetry.resolve_passphrase(None, "SCDASH_TEST_PASS", str(profile)) == "test-pass")
    os.environ["SCDASH_TEST_PASS"] = "env-pass"
    check("recorder prefers the env var over the profile",
          record_telemetry.resolve_passphrase(None, "SCDASH_TEST_PASS", str(profile)) == "env-pass")
    check("recorder prefers --passphrase over everything",
          record_telemetry.resolve_passphrase("cli-pass", "SCDASH_TEST_PASS", str(profile)) == "cli-pass")
    del os.environ["SCDASH_TEST_PASS"]


# Zero setup (2026-12-25): the app switches the game's telemetry on in this file. It
# also holds the player's other game options, so every other byte must stay.
def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


SECRET = "secret-words-here"
FRESH = (
    '<Attributes Version="38">\r\n'
    ' <Attr name="AudioNote" value="1 &gt; 0"/>\r\n'
    ' <Attr name="CharacterName" value="Mu\u00f1oz"/>\r\n'
    f' <Attr name="GameTelemetryPassphrase" value="{SECRET}"/>\r\n'
    '</Attributes>\r\n'
).encode("utf-8")
ADDED = (b' <Attr name="GameTelemetryEnabled" value="1"/>\r\n'
         b' <Attr name="GameTelemetryDebugInfo" value="1"/>\r\n'
         b' <Attr name="GameTelemetryTriggerActions" value="1"/>\r\n')
CLOSING = b"</Attributes>"
ENABLED_OFF = b' <Attr name="GameTelemetryEnabled" value="0"/>\r\n'


def with_lines(lines):
    """The fresh profile with `lines` before its closing tag."""
    return FRESH.replace(CLOSING, lines + CLOSING)


class Folder:
    """A temporary folder with an attributes.xml holding `data`."""

    def __init__(self, data):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "attributes.xml"
        if data is not None:
            self.path.write_bytes(data)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for file in Path(self._tmp.name).iterdir():
            os.chmod(file, stat.S_IWRITE | stat.S_IREAD)
        self._tmp.cleanup()

    @property
    def names(self):
        return sorted(file.name for file in Path(self._tmp.name).iterdir())


def shown(data):
    """The end of a file for a check's detail, never the passphrase."""
    return data.replace(SECRET.encode(), b"***")[-200:]


def refusal(call, *args):
    """The ProfileError `call` raises, or None when it raises none."""
    try:
        call(*args)
    except ProfileError as exc:
        return exc
    return None


try:
    from helpers.core.game_profile import (
        SWITCHES, UNEXPECTED, UNREADABLE, UNWRITABLE, ProfileError, switches_off, turn_on_telemetry,
    )
except ImportError as exc:
    check("the telemetry switches import", False, f"{type(exc).__name__}: {exc}")
else:
    def reading_checks():
        check("the three switches of the game's Options",
              SWITCHES == ("GameTelemetryEnabled", "GameTelemetryDebugInfo", "GameTelemetryTriggerActions"), SWITCHES)
        with Folder(None) as folder:
            check("no profile yet: None", switches_off(folder.path) is None)
            check("... and nothing is written", turn_on_telemetry(folder.path) == () and folder.names == [], folder.names)
        for label, data, expected in (
            ("a fresh profile has the three off", FRESH, SWITCHES),
            ("only the first one on: the other two are off",
             with_lines(b' <Attr name="GameTelemetryEnabled" value="1"/>\r\n'), SWITCHES[1:]),
            ("a switch at 0 is off", with_lines(ADDED.replace(b'Info" value="1"', b'Info" value="0"')), SWITCHES[1:2]),
            ("the three on: none is off", with_lines(ADDED), ()),
        ):
            with Folder(data) as folder:
                got = switches_off(folder.path)
                check(label, got == expected, got)

    def writing_checks():
        with Folder(FRESH) as folder:
            changed = turn_on_telemetry(folder.path)
            check("a fresh profile gets exactly three lines, before the closing tag, and says which",
                  changed == SWITCHES and folder.path.read_bytes() == with_lines(ADDED),
                  (changed, shown(folder.path.read_bytes())))
            check("the passphrase stays where it was", read_passphrase(folder.path) == SECRET)
            backup = folder.path.with_name("attributes.xml.scdashboard-bak")
            check("one backup beside it, with the bytes from before",
                  folder.names == ["attributes.xml", backup.name] and backup.read_bytes() == FRESH, folder.names)
            again = with_lines(ENABLED_OFF)
            folder.path.write_bytes(again)
            turn_on_telemetry(folder.path)
            check("a second write replaces the backup", folder.names == ["attributes.xml", backup.name]
                  and backup.read_bytes() == again, folder.names)
        with Folder(with_lines(ENABLED_OFF + ADDED.split(b"\r\n", 1)[1])) as folder:
            changed = turn_on_telemetry(folder.path)
            check("a switch at 0 becomes 1 in its place and nothing else changes",
                  changed == SWITCHES[:1] and folder.path.read_bytes() == with_lines(ADDED), changed)
        with Folder(with_lines(ADDED)) as folder:
            os.utime(folder.path, (1000, 1000))
            changed = turn_on_telemetry(folder.path)
            check("with the three on nothing is written: same bytes, same time, no backup",
                  changed == () and folder.path.read_bytes() == with_lines(ADDED)
                  and folder.path.stat().st_mtime == 1000 and folder.names == ["attributes.xml"],
                  (changed, folder.path.stat().st_mtime, folder.names))

    def layout_checks():
        one_line = FRESH.replace(b"\r\n", b"").replace(b" <Attr", b"<Attr")
        for label, data, expected in (
            ("LF newlines", FRESH.replace(b"\r\n", b"\n"), with_lines(ADDED).replace(b"\r\n", b"\n")),
            ("a UTF-8 byte order mark", b"\xef\xbb\xbf" + FRESH, b"\xef\xbb\xbf" + with_lines(ADDED)),
            ("an XML declaration", b'<?xml version="1.0" encoding="utf-8"?>\r\n' + FRESH,
             b'<?xml version="1.0" encoding="utf-8"?>\r\n' + with_lines(ADDED)),
            ("no newline at the end", FRESH.rstrip(), with_lines(ADDED).rstrip()),
            ("tab indentation", FRESH.replace(b" <Attr", b"\t<Attr"), with_lines(ADDED).replace(b" <Attr", b"\t<Attr")),
            ("everything on one line", one_line,
             one_line.replace(CLOSING, ADDED.replace(b"\r\n", b"").replace(b" <Attr", b"<Attr") + CLOSING)),
        ):
            with Folder(data) as folder:
                turn_on_telemetry(folder.path)
                got = folder.path.read_bytes()
                check(f"{label}: every other byte stays", got == expected, shown(got))

    def refusal_checks():
        said = []
        for label, data, reasons in (
            ("an empty file", b"", (UNREADABLE,)),
            ("a file cut short", FRESH[: FRESH.index(CLOSING)], (UNREADABLE,)),
            ("another root", FRESH.replace(b"Attributes", b"Profile"), (UNEXPECTED,)),
            ("another root around the usual one", b"<Profile>\r\n" + FRESH + b"</Profile>\r\n", (UNEXPECTED,)),
            ("a closing tag inside a comment at the end", FRESH + b"<!-- </Attributes> -->\r\n", (UNEXPECTED,)),
            ("a switch twice", with_lines(ENABLED_OFF * 2), (UNEXPECTED,)),
            ("a switch only inside a comment", with_lines(b" <!--" + ENABLED_OFF.strip() + b"-->\r\n"), (UNEXPECTED,)),
            ("a switch and the same one in a comment",
             with_lines(ENABLED_OFF + b" <!--" + ENABLED_OFF.strip() + b"-->\r\n"), (UNEXPECTED,)),
            ("a switch in single quotes", with_lines(ENABLED_OFF.replace(b'"', b"'")), (UNEXPECTED,)),
            ("a switch with an attribute more", with_lines(ENABLED_OFF.replace(b"/>", b' x="1"/>')), (UNEXPECTED,)),
        ):
            with Folder(data) as folder:
                exc = refusal(turn_on_telemetry, folder.path)
                said.append(str(exc))
                check(f"{label} is refused, unchanged, with nothing left beside it",
                      exc is not None and str(exc) in reasons and folder.path.read_bytes() == data
                      and folder.names == ["attributes.xml"], (exc, folder.names))
        with Folder(FRESH) as folder:
            os.chmod(folder.path, stat.S_IREAD)
            exc = refusal(turn_on_telemetry, folder.path)
            said.append(str(exc))
            check("a read-only profile is refused, unchanged, with nothing left beside it",
                  str(exc) == UNWRITABLE and folder.path.read_bytes() == FRESH and folder.names == ["attributes.xml"],
                  (exc, folder.names))
            os.chmod(folder.path, stat.S_IWRITE | stat.S_IREAD)
            check("... and written once it can be", turn_on_telemetry(folder.path) == SWITCHES
                  and folder.path.read_bytes() == with_lines(ADDED))
        with Folder(FRESH) as folder:
            with open(folder.path, "rb"):  # held open, as by another program
                exc = refusal(turn_on_telemetry, folder.path)
            said.append(str(exc))
            check("a profile another program holds is refused, unchanged, with no half-written file",
                  str(exc) == UNWRITABLE and folder.path.read_bytes() == FRESH
                  and not [name for name in folder.names if name.endswith("-new")], (exc, folder.names))
            check("... and written afterwards, over the backup already there",
                  turn_on_telemetry(folder.path) == SWITCHES and folder.path.read_bytes() == with_lines(ADDED)
                  and folder.names == ["attributes.xml", "attributes.xml.scdashboard-bak"], folder.names)
        check("no refusal names the passphrase", not [text for text in said if SECRET in text], said)

    section("reading the switches", reading_checks)
    section("writing the switches", writing_checks)
    section("other layouts", layout_checks)
    section("refusals", refusal_checks)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
