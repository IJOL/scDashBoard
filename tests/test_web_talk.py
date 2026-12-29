r"""What is said in the group, on the web panel (helpers.web.talk).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_talk.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.web.talk import CHANGED, KEPT, NOBODY, Talk  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]"))
    if not ok:
        failures.append(name)


sent = []
talk = Talk(lambda text: (sent.append(text), "")[1], clock=lambda: 1000.4)
talk.entered("")
talk.heard({"handle": "Vexa", "text": "Two contacts", "own": False, "lost": False})
same("a line of somebody", talk.shown, [{"at": 1000, "who": "Vexa", "text": "Two contacts", "own": False, "lost": False}])
talk.heard({"handle": "Me", "text": "hello", "own": True, "lost": True})
same("one's own that never left", (talk.shown[-1]["own"], talk.shown[-1]["lost"]), (True, True))
for broken in (None, "text", {}, {"handle": "A"}, {"handle": "A", "text": ""}):
    talk.heard(broken)
same("what is no line is none", len(talk.shown), 2)

talk.entered("")
same("the same group says nothing", len(talk.shown), 2)
talk.entered("Night Ops")
same("another group: what comes next was said to other people", talk.shown[-1], {"at": 1000, "group": "Night Ops"})
same("a line for the group that the page shows", (talk.say({"text": "on my way", "group": "Night Ops"}), sent), ("", ["on my way"]))
same("... and none for the one of before", (talk.say({"text": "secret", "group": ""}), talk.say({"text": "secret"}), sent), (CHANGED, CHANGED, ["on my way"]))
same("what is no text is not sent", (talk.say({"text": 3, "group": "Night Ops"}), sent), (NOBODY, ["on my way"]))
same("the app says why not", Talk(lambda text: "not connected to the group").say({"text": "x", "group": None}), "not connected to the group")
same("with nobody to send it", Talk().say({"text": "x", "group": None}), NOBODY)
for number in range(KEPT + 5):
    talk.heard({"handle": "A", "text": str(number)})
same("the last ones are kept", (len(talk.shown), talk.shown[-1]["text"]), (KEPT, str(KEPT + 4)))

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
