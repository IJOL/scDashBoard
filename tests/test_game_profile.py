r"""Regression tests for the game-profile passphrase (review item 35).

Run from the project root:  .venv\Scripts\python.exe tests\test_game_profile.py

The profile sample is synthetic; the real one is a secret and never
enters the repository. Which passphrase each call uses, and when it is read
again, is in test_telemetry_passphrase.py.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core.game_profile import read_passphrase  # noqa: E402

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

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")