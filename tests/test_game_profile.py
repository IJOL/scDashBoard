r"""Regression tests for the game-profile passphrase (review item 35).

Run from the project root:  .venv\Scripts\python.exe tests\test_game_profile.py

The profile sample is synthetic; the real one is a secret and never
enters the repository. Covers reading the stored passphrase, the
environment-variable override and the silent re-read on UNAUTHENTICATED.
"""

import os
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


with tempfile.TemporaryDirectory() as tmp:
    profile = Path(tmp) / "attributes.xml"
    profile.write_text(PROFILE, encoding="utf-8")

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
              "telemetry.profile_path": str(profile)}
    service = TelemetryService(MessageBus(), FakeConfig(values))
    os.environ["SCDASH_TEST_PASS"] = "env-pass"
    check("env var overrides the profile", service._resolve_passphrase() == "env-pass")
    del os.environ["SCDASH_TEST_PASS"]
    check("profile used when no env var", service._resolve_passphrase() == "test-pass")

    service._profile_path = str(Path(tmp) / "nope.xml")
    check("nothing readable gives none", service._resolve_passphrase() is None)
    service._profile_path = str(profile)

    client = TelemetryClient(target="127.0.0.1:1", passphrase="old-pass")
    service._client = client
    service._refresh_passphrase()
    check("UNAUTHENTICATED re-read replaces the passphrase", client.passphrase == "test-pass")
    service._refresh_passphrase()
    check("re-read is idempotent", client.passphrase == "test-pass")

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

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")