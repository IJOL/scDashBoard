r"""The changes of the player's money, in a file of this PC (helpers.services.money).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_money.py
"""

import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.services.money import FILE, KEY, MoneyLog  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


with tempfile.TemporaryDirectory() as folder:
    config, path = {KEY: False}, Path(folder) / FILE
    purse = MoneyLog(None, config, folder, clock=lambda: 1798463836.25)

    def frame(balance=None, **more):
        state = {} if balance is None else {"uec_balance": balance}
        purse._on_frame(types.SimpleNamespace(content={"actor": {"state": state}, **more}))

    def rows():
        return [line.split(";")[1:] for line in path.read_text(encoding="utf-8-sig").splitlines()[1:]]

    frame("100"), frame("200")
    check("switched off, nothing is written", not path.exists())
    config[KEY] = True
    frame("5000000")
    check("the first balance is no change", not path.exists())
    for balance in ("7020425", "9040850", "9040850"):
        frame(balance)
    check("each change, once", rows() == [["2026-12-28 13:17:16", "2020425", "7020425"], ["2026-12-28 13:17:16", "2020425", "9040850"]], rows())
    frame()
    frame("9040843")
    check("a frame that does not say it changes nothing", rows()[-1][1:] == ["-7", "9040843"], rows()[-1])
    frame("1", **{REPLAY_KEY: True})
    frame("9040843")
    check("a capture that plays is not the player's money", len(rows()) == 3, rows())
    purse._on_frame(types.SimpleNamespace(content=None))

print("FAILURES: " + (f"{len(failures)}: " + "; ".join(failures) if failures else "none"))
sys.exit(1 if failures else 0)
