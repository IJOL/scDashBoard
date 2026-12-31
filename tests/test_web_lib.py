r"""What the pages of the web panel lean on (src/web/lib): how they talk to the PC, what they remember, and that they find it again.

Run from the project root:  .venv\\Scripts\\python.exe -B tests\\test_web_lib.py

Plan 2026-12-31-web-templates, Task 3. In the Edge that Windows brings, with no window (tools/dev/browser.py).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "dev"))

from web_shots import Panel, panels  # noqa: E402

failures = []


def same(name, got, wanted):
    print(("OK   " if got == wanted else "FAIL ") + name + ("" if got == wanted else f"  [{got!r}, not {wanted!r}]"))
    if got != wanted:
        failures.append(name)


SAID = "document.getElementById('note').style.display === 'block' ? document.getElementById('note').textContent : ''"
LOST = "Cannot reach the PC"
with panels() as desk:
    def panel(mood, page="main", state="ship"):
        one = Panel(desk, "phone", "en", page, mood)
        one.open(state)
        return one

    # --- each way in which the PC answers: whether it was done, what is said and for how long; and what `ask` gives
    for mood, done, words, ms, answer in (("well", True, "", 0, {"why": ""}), ("refuses", False, "the group has changed", 4000, {"why": "the group has changed"}),
                                          ("off", False, LOST, 2500, None), ("faulty", False, LOST, 2500, None), ("out", False, LOST, 2500, None), ("gone", False, LOST, 2500, None)):
        page = panel(mood)
        same(f"{mood}: whether it was done, and what is said", page.run(f"import('./files/lib/pc.js').then(async pc => [await pc.tell('spots', {{ do: 'ask' }}), {SAID}])"), [done, words])
        same(f"{mood}: ... for how long", page.run("still.noted()"), ms)
        same(f"{mood}: ... or the answer itself, and nothing is said", page.run(f"import('./files/lib/pc.js').then(async pc => [await pc.ask('spots', {{ do: 'ask' }}), {SAID}])"), [answer, ""])
        if mood == "refuses":
            same("words of ours in the place of why not", page.run(f"import('./files/lib/pc.js').then(async pc => [await pc.tell('wing', {{}}, 'Only who leads'), {SAID}])"), [False, "Only who leads"])
            same("... for less time", page.run("still.noted()"), 2500)
    for mood, word in (("well", "OK"), ("refuses", "FILTERED"), ("off", "OFF"), ("faulty", "FAILED"), ("gone", "")):
        same(f"a press in the game, {mood}", panel(mood).run("import('./files/lib/pc.js').then(pc => pc.press('v_lights_on'))"), word)
    page = panel("out", "actions")
    page.step("Gear")
    same("a press, when this browser is not let in any more: to the door", page.gone(), True)
    page = panel("out", "actions")
    page.run("location.replace('/?late') || 1")
    page.settle()
    same("... and it is waited for, though the door takes its time", page.gone(), True)

    # --- what is remembered
    page = panel("well")
    page.run("import('./files/lib/keep.js').then(one => { window.one = one; }) && 1")
    page.settle()
    same("kept, and until it is closed only, apart", page.run("[one.kept('a', 'none'), one.keep('a', 7), one.kept('a'), one.kept('a', 'none', { session: true })]"), ["none", True, "7", "none"])
    page.run("Object.defineProperty(window, 'localStorage', { get() { throw new Error('private'); } }) && 1")
    same("a browser that keeps nothing: nothing breaks", page.run("[one.kept('a', 'none'), one.keep('a', 7)]"), ["none", False])

    # --- the PC goes and comes back
    page = panel("well", "group", "fleet")
    page.step("cut")
    same("lost: it says so", page.run("[document.body.classList.contains('lost'), document.getElementById('waiting-for').textContent]"), [True, LOST])
    page.step("+2100")
    page.step(">ship")
    same("... and it comes back by itself", page.run("[document.body.classList.contains('lost'), document.getElementById('who').textContent]"), [False, "Cutlass Black"])
    page.step("+3600")
    same("a line that dies says nothing: lost too", page.run("document.body.classList.contains('lost')"), True)
    same("nothing went wrong in the page", page.taken()[1]["wrong"], [])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
