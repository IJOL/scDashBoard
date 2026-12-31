r"""What the pages of the web panel do while one uses them (src/web/pages): what a finger is on stays when a state comes, lists stay where they
were, what is being written too; and they read nothing that the app does not send.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_pages.py

Plan 2026-12-31-web-templates, Tasks 5 to 9. In the Edge that Windows brings, with no window and an invented game (tools/dev/web_panel.py).
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "dev"))

from web_panel import STATES  # noqa: E402
from web_shots import Panel, panels  # noqa: E402

failures = []


def same(name, got, wanted):
    print(("OK   " if got == wanted else "FAIL ") + name + ("" if got == wanted else f"  [{got!r}, not {wanted!r}]"))
    if got != wanted:
        failures.append(name)


# Each thing that is read of a state and is not in it, by its way there: `ship.on.gears`.
STRICT = """(() => {
  const real = JSON.parse, strict = (what, way) => what && typeof what === "object" ? new Proxy(what, { get(of, key) {
    if (typeof key === "string" && !Array.isArray(of) && !(key in of) && !["then", "toJSON"].includes(key)) (window.unknown ??= new Set()).add(`${way}.${key}`);
    return strict(of[key], Array.isArray(of) ? way : `${way}.${String(key)}`);
  } }) : what;
  JSON.parse = text => { const said = real(text); return said && "where" in said ? strict(said, "state") : said; };
})()"""

with panels(at_once=6) as desk:
    def panel(shape, page, state, language="en", mood="well"):
        one = Panel(desk, shape, language, page, mood)
        one.open(state)
        return one

    # --- what they read of a state is there, in every one, on every page
    def reads(what):
        shape, page = what
        one = panel(shape, page, "ship")
        one.run(STRICT + "&& 1")
        for name in STATES:
            one.give(name)
        return one.run("[...window.unknown || []]"), one.taken()[1]["wrong"]

    everywhere = [(shape, page) for shape in ("phone", "edge") for page in ("main", "actions", "mission", "group", "spots", "own")] + [("monitor", page) for page in ("group", "spots", "own")]
    with ThreadPoolExecutor(6) as several:
        found = dict(zip(everywhere, several.map(reads, everywhere)))
    same("they read nothing that the app does not send", {what: unknown for what, (unknown, _wrong) in found.items() if unknown}, {})
    same("... and nothing goes wrong in any state", {what: wrong for what, (_unknown, wrong) in found.items() if wrong}, {})

    # --- a finger that is down when a state comes
    def pressed(shape, page, first, words, then, look="button"):
        """What a press that takes some time sends, with a state in the middle of it; and whether it was the same element all the time."""
        one = panel(shape, page, first)
        at = one._found(words)
        one.run(f"(window.under = document.elementFromPoint({at[0]}, {at[1]}).closest({json.dumps(look)}), still.facts(), 1)")
        one._finger("down", *at)
        one.give(then)
        one._finger("up", *at)
        one.settle()
        return [what for what in one.run("still.facts().sent") if what[0] not in ("vibrate", "stream", "layout")], one.run(f"window.under === document.elementFromPoint({at[0]}, {at[1]}).closest({json.dumps(look)})")

    same("a button of the game", pressed("phone", "actions", "ship", "Gear", "broken"), ([["press", {"action": "v_toggle_landing_system"}]], True))
    same("... through the touches of the app", pressed("edge", "actions", "ship", "Gear", "broken"), ([["press", {"action": "v_toggle_landing_system"}]], True))
    same("... on MY PANEL", pressed("monitor", "own", "fleet", "Gear", "broken"), ([["press", {"action": "v_toggle_landing_system"}]], True))
    same("a place to go to, though the list changes", pressed("phone", "spots", "spots-many", "Spot 4", "spots-free"), ([["spots", {"do": "go", "id": 4}]], True))
    same("... through the touches of the app", pressed("edge", "spots", "spots-many", "Spot 4", "spots-free"), ([["spots", {"do": "go", "id": 4}]], True))
    same("the overlay's modes, on a monitor", pressed("monitor", "group", "fleet", "PVP", "fleet-later"), ([["mode", {"mode": "pvp"}]], True))
    one = panel("phone", "group", "fleet")
    one.step("Organize")
    at = one._found("Garza")
    one._finger("down", *at)
    one.give("fleet-later")  # somebody left, and somebody else came
    one._finger("up", *at)
    one.settle()
    same("somebody who is to be moved, when the list goes from under the finger: nobody else is taken", one.run("document.querySelectorAll('.person.picked').length"), 0)
    one = panel("phone", "actions", "ship")
    at = one._found("Power")
    one._finger("down", *at)
    one.give("nav")
    same("one that is held down goes on being so when a state comes", one.run("document.querySelector('.holding b')?.innerText.split('\\n')[0]"), "Power")
    one.run("still.pass(700)")
    same("... and is switched off once, at its time", [what for what in one.run("still.facts().sent") if what[0] == "press"], [["press", {"action": "v_power_set_off"}]])
    one._finger("up", *at)
    one.settle()
    same("... and not again when it is let go", [what for what in one.run("still.facts().sent") if what[0] == "press"], [])

    # --- a button answers wherever it is touched
    def deaf(shape, page, state):
        """The buttons that a finger touches in the middle, or near a corner, and something else takes it: [its words, what takes it]."""
        one = panel(shape, page, state)
        return one.run("""[...document.querySelectorAll('button')].flatMap(el => { const box = el.getBoundingClientRect(), out = [];
          if (box.width) for (const [x, y] of [[.5, .5], [.2, .25], [.8, .25], [.2, .75], [.8, .75]]) { const under = document.elementFromPoint(box.x + box.width * x, box.y + box.height * y);
            if (under && !el.contains(under) && !under.closest('button, nav') && under.closest('.page') === el.closest('.page') && !/auto|scroll/.test(getComputedStyle(el.parentElement).overflow)) out.push([el.innerText.split('\\n')[0], under.id || under.className]); }
          return out; })""")

    for shape, page, state in (("phone", "main", "foot"), ("phone", "actions", "ship"), ("phone", "actions", "foot"), ("edge", "main", "foot"), ("edge", "main", "ship"), ("monitor", "own", "foot")):
        same(f"every button answers wherever it is touched: {shape}, {page}, {state}", deaf(shape, page, state), [])

    # --- lists stay where they were
    for name, shape, page, first, steps, where, then in (("the pilots", "phone", "group", "fleet", [], "#pilots", "fleet-later"), ("a squad's cards", "phone", "group", "fleet", ["Fighters"], "#pilots", "fleet-later"), ("the saved places", "phone", "spots", "spots-many", [], "#spot-list", "spots-free"),
                                                        ("the places of a planet", "phone", "spots", "spots-many", ["Explore places", "Stanton", "Hurston", "Hurston"], "#spot-list", "spots-free"), ("the pilots, on MY PANEL", "edge", "own", "fleet", [], ".everybody .bit-list", "fleet-later"),
                                                        ("the contract, on the touch bar", "edge", "mission", "mission", [], "#contract .right", "mission")):
        one = panel(shape, page, first)
        for step in steps:
            one.step(step)
        one.run(f"document.querySelector({json.dumps(where)}).scrollTop = 40")
        one.give(then)
        same(f"a list stays where it was: {name}", one.run(f"document.querySelector({json.dumps(where)}).scrollTop > 0"), True)
    one = panel("monitor", "group", "talked")
    ends = "(() => { const el = document.querySelector('.talk-lines'); return [el.scrollHeight > el.clientHeight, el.scrollTop + el.clientHeight >= el.scrollHeight - 2]; })()"
    same("what is said is seen from its end", one.run(ends), [True, True])
    one.run("document.querySelector('.talk-lines').scrollTop = 0")
    one.give("talked")
    same("... unless one is reading what was said before", one.run("document.querySelector('.talk-lines').scrollTop"), 0)

    # --- what is being written, and where the cursor is
    CURSOR = "(() => { const el = document.activeElement; return [el.tagName, el.value, el.selectionStart]; })()"
    for name, shape, page, first, steps, then in (("a squad's name", "phone", "group", "fleet", ["Organize", "Names", "Casa Pepe"], "fleet-later"), ("the name of a place", "phone", "spots", "spots-many", ["\u22ef|6", "Rename"], "spots-many"),
                                                 ("what one looks for", "phone", "spots", "spots-many", ["Search"], "spots-free"), ("what one says to the group", "monitor", "group", "fleet", [":1"], "talked"), ("a group's name", "phone", "group", "group", ["Groups", "Create", ":1"], "fleet")):
        one = panel(shape, page, first)
        for step in steps:
            one.step(step)
        one.step("=pyro")
        one.run("document.activeElement.setSelectionRange(2, 2)")
        one.give(then)
        said = one.run(CURSOR)
        same(f"what is being written stays, and the cursor: {name}", (said[0], said[1].endswith("pyro"), said[2]), ("INPUT", True, 2))
    one = panel("edge", "group", "fleet")
    for step in ("Organize", "Names", "Squad 5", "A", "B"):
        one.step(step)
    one.give("fleet-later")
    same("... with the keys of the page", one.run("document.querySelector('.typed b').textContent"), "AB")

    # --- the PC goes and comes back, on every page
    for page in ("main", "actions", "mission", "group", "spots", "own"):
        one = panel("phone", page, "fleet")
        one.step("cut")
        gone = one.run("getComputedStyle(document.getElementById('waiting')).display")
        one.step("+2100")
        one.step(">fleet")
        same(f"lost and found again, on {page}", (gone, one.run("getComputedStyle(document.getElementById('waiting')).display"), one.taken()[1]["wrong"]), ("block", "none", []))
    one = panel("phone", "main", "ship")
    one.step(">menu")
    same("the game closes: it says so", one.run("[document.getElementById('waiting-for').innerText, getComputedStyle(document.getElementById('waiting')).display]"), ["Waiting for the game", "block"])
    one.step(">foot")
    same("... and opens, on foot", one.run("[document.getElementById('who').innerText, document.querySelector('#menu button').innerText]"), ["On foot", "Pilot"])

    # --- something that a page does not expect
    one = panel("edge", "group", "fleet")
    broken = json.loads(json.dumps(STATES["fleet-later"]))
    broken["ship"].update(hull=12, moving=None)  # the first page, that is beside the group's, cannot be drawn with it
    one.run(f"still.state({json.dumps(broken)})")
    one.settle()
    seen = "[document.getElementById('first-figure').innerText.replace(/\\s/g, ''), [...document.querySelectorAll('.line b')].some(el => el.innerText === 'Abeja')]"
    same("a state that one page cannot draw does not stop the others", one.run(seen), ["86%", True])
    one.step(">broken")
    same("... nor that page, with the next one", one.run(seen)[0], "12%")

    # --- the drawings of the game
    one = panel("phone", "main", "ship")
    mask = "getComputedStyle(document.querySelector('#around .full')).maskImage"
    first = one.run(mask)
    other = json.loads(json.dumps(STATES["ship"]))
    other["art"]["ship"] = "rsi_polaris"
    at_once = one.run(f"(still.state({json.dumps(other)}), {mask})")
    same("another ship: the one before never stays under its name", ("cutlass" in first, "cutlass" in at_once), (True, False))
    one.settle()
    same("... and its own comes", "rsi_polaris" in one.run(mask), True)
    other["art"] = {"build": "5.1.0", "ship": ""}
    one.run(f"still.state({json.dumps(other)})")
    one.settle()
    same("another version of the game: its own drawings, and a plain mark for a ship with none", one.run("[document.querySelector('#around').className, getComputedStyle(document.querySelector('.key .icon') || document.querySelector('.icon')).maskImage.includes('5.1.0')]"), ["ring plain", True])

    # --- names are not translated, though they are words of ours
    one = panel("phone", "group", "fleet", "es")
    said = one.run("[...document.querySelectorAll('.line b')].map(el => el.innerText)")
    same("in Spanish, pilots are called as they are", {"On", "Down", "Tuerca"} <= set(said), True)
    one = panel("monitor", "group", "fleet", "es")
    said = one.run("[...document.querySelectorAll('.row>b')].map(el => el.innerText)")
    same("... on a monitor too, and oneself is not among the others", ({"On", "Down"} <= set(said), "Kestrel" in said), (True, False))
    same("... and the field to write in is in Spanish", one.run("document.querySelector('.talk-form input').placeholder"), "Escribe al grupo")
    one = panel("phone", "spots", "spots-many", "es")
    same("a pilot called Power, and a place called Cave, that is a word of ours", one.run("[...document.querySelectorAll('.spot')].filter(el => el.innerText.includes('Power')).map(el => el.innerText.split('\\n').slice(0, 2))"), [["Cueva", "Daymar \u00b7 Compartido por Power"]])

    # --- the server where one is, by one's name (user, 2026-12-29)
    same("the server, on the first page, with no group too", panel("phone", "main", "ship").run("document.getElementById('shard').innerText"), "euw1b-230")
    same("... in one's own line of the group, and on a monitor in one's own block", (panel("phone", "group", "fleet").run("document.querySelector('.you .given').innerText"), panel("monitor", "group", "fleet").run("document.querySelector('.mine-me span').innerText")), ("euw1b-230", "euw1b-230"))

    # --- what is asked of the PC
    asked = "still.facts().sent.filter(([where]) => where === 'groups' || where === 'layout').length"
    one = panel("phone", "group", "group")
    one.step("Groups")
    one.run(asked)
    one.run("still.pass(31000)")
    looking = one.run(asked)
    one.step("Mission")
    one.run(asked)
    one.run("still.pass(65000)")
    same("the list of the groups is asked for again only while one looks at it: each time is one of the server's calls of the day", (looking, one.run(asked)), (1, 0))
    one = panel("phone", "own", "ship", mood="off")
    one.run(asked)
    one.give("broken")
    same("MY PANEL does not ask for its layout again and again when the PC refuses", one.run(asked) <= 1, True)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
