r"""The PILOTS section of the GROUPS tab (helpers.ui.pilots_section): who is in the group, and moving them from squad to squad.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_pilots_section.py

Headless: the section is drawn on a wxhud Surface and never shown. The squads are the real ones
(helpers.realtime.wings) over a false config; the bus calls at once. The rows' checks came from
STATUS with the list (2026-12-29, user).
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box
wx.CallAfter = lambda call, *args: call(*args)

from wxhud import Tabs  # noqa: E402
from wxhud.chrome import Chrome  # noqa: E402
from wxhud.painter import Painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, paint, press, shortcut, type_text  # noqa: E402

from helpers.core.channels import PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL  # noqa: E402
from helpers.overlay.panel import STATUS_COLORS  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from helpers.realtime.wings import Wings  # noqa: E402
from helpers.ui.main_window import MIN_SIZE, SIZE  # noqa: E402
from helpers.ui.pilots_section import COLOURS, CONNECTING, HOW, IN_EVERYONE, LIST_H, NOBODY, NOT_YOURS, OFF, PilotsSection, SquadTitle, pilot_rows  # noqa: E402

failures = []
AMBER, DIM = (255, 176, 0), (126, 152, 166)
HERE, THERE = "pub_euw1b_13459838_230", "pub_euw1b_13459838_117"


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def participant(handle, shard=HERE, ship="TAURUS", status="FLYING", mission=None, location="Nyx \u203a Levski", crime_stat=0, armistice=False, hull=0.85, **more):
    return {"handle": handle, "ship": ship, "faces": [0.9, 0.8, 1.0, 0.7], "hull": hull, "health": 100.0, "status": status, "mission": mission, "location": location,
            "shard": shard, "crime_stat": crime_stat, "armistice": armistice, **more}


def value(cell):
    return cell[0] if isinstance(cell, tuple) else cell


class Config(dict):
    def set(self, key, value, save=True):
        self[key] = value


class Bus:
    def __init__(self):
        self.listeners = {}

    def subscribe(self, channel, callback):
        self.listeners[len(self.listeners)] = channel, callback
        return len(self.listeners) - 1

    def unsubscribe(self, number):
        del self.listeners[number]

    def say(self, channel, content):
        for name, callback in list(self.listeners.values()):
            if name == channel:
                callback(types.SimpleNamespace(content=content))


class Env:
    """The section on a surface as wide as the window; `mine` is whether this PC created the group."""

    def __init__(self, mine=True, group="g1", running=True, width=SIZE[0], connected=True):
        self.bus, self.on = Bus(), running
        self.wings = Wings(Config(), lambda _group: mine)
        self.wings.entered(group)
        self.services = types.SimpleNamespace(wings=self.wings, running=lambda part: self.on)
        self.group = group
        self.page = PilotsSection(self.bus, self.services, shard=lambda: HERE)
        self.surface = Surface(Chrome("SCDASHBOARD", Tabs([("Groups", ScrollView(self.page.widget))])))
        self.surface.resize(width, 1400)
        if connected:
            self.bus.say(REALTIME_STATUS_CHANNEL, {"state": "connected", "handle": "Me", "group": "Night Ops"})
        self.tick()

    def tick(self):
        self.page.tick(everyone=not self.group)
        self.drawn = []
        real = Painter.text

        def recording(painter, x, y, text, *args, **kwargs):
            self.drawn.append(text)
            return real(painter, x, y, text, *args, **kwargs)
        Painter.text = recording
        try:
            paint(self.surface)
        finally:
            Painter.text = real

    def there(self, *handles, **more):
        self.bus.say(PARTICIPANTS_CHANNEL, [one if isinstance(one, dict) else participant(one, **more) for one in handles])
        self.tick()

    def click(self, widget):
        x, y, w, h = widget.rect
        click(self.surface, x + w / 2, y + h / 2)
        self.tick()

    def click_pilot(self, handle):
        for table in self.page.tables.values():
            if handle in table.keys:
                x, y, w, h = table._row_rect(table.keys.index(handle))
                click(self.surface, x + 30, y + h / 2)
                self.tick()
                return
        raise LookupError(handle)

    def squad(self, wing):
        return self.page.squads[wing - 1 if wing else 6]

    def listed(self):
        """[(the squad's name, or None without titles, its pilots)], from top to bottom."""
        out, title = [], None
        for widget in self.page.stack.children:
            if isinstance(widget, SquadTitle):
                title = widget.text
            else:
                out.append((title, widget.keys))
        return out


def cells():
    pepe, ana = (dict(pilot_rows([participant("Pepe", mission=("Patrol", "Go to Levski")), participant("Ana", THERE, status="LANDED", crime_stat=3, armistice=True, hull=0.5)], HERE))[name] for name in ("Pepe", "Ana"))
    check("the pilot, the ship and what they are doing", [value(cell) for cell in pepe[:3]] == ["Pepe", "TAURUS", "FLYING"], pepe[:3])
    check("the hull is a bar", ana[3] == 0.5, ana[3])
    check("the mission and the place", (value(pepe[4]), value(pepe[5])) == ("Patrol \u203a Go to Levski", "Nyx \u203a Levski"), pepe[4:6])
    check("the shard is short, and in amber when it is not mine", (value(pepe[6]), ana[6], tuple(pepe[6][1]) != AMBER) == ("euw1b-230", ("euw1b-117", AMBER), True), (pepe[6], ana[6]))
    check("the tags", value(ana[7]) == "ARM  CS 3", ana[7])
    walker = dict(pilot_rows([participant("Orca", ship="", status="ON FOOT", health=64.0)]))["Orca"]
    check("on foot the bar is the health", abs(walker[3] - 0.64) < 1e-9, walker[3])
    commander, plain = (dict(pilot_rows([participant("A", game_mode=mode)]))["A"][7] for mode in ("EA_SquadronBattle", "SC_Default"))
    check("in Arena Commander there is a tag, and none in the PU", (commander, plain) == ("AC", ""), (commander, plain))
    menu = dict(pilot_rows([participant("Ana", ship="", status="MENU", location="", hull=0.0, game_mode="SC_Frontend")]))["Ana"]
    check("at the main menu: MENU in grey, an empty bar, no tag, and the shard not in amber for I have none", (menu[2][0], tuple(menu[2][1]), menu[3], menu[7], tuple(menu[6][1]) != AMBER) == ("MENU", DIM, 0.0, "", True), menu)
    old = participant_from_envelope("Old", {"type": "player_state", "status": "DOWN", "shard": "local_shard", "game_mode": "SC_Frontend", "health": 0.0})
    check("a v0.1.2 friend at the menu has no local_shard", dict(pilot_rows([old], HERE))["Old"][6] == "")
    check("two who are called alike are two rows", [key for key, _cells in pilot_rows([participant("Unknown"), participant("Unknown")])] == ["Unknown", "Unknown#2"])


def widths():
    """What the table lives on is read whole in the window that the app opens, and in its smallest."""
    statuses = list(STATUS_COLORS)
    for size in (SIZE, MIN_SIZE):
        env = Env(width=size[0])
        env.there(*(participant(f"P{n}", "pub_apse2b_13459838_120", status=status) for n, status in enumerate(statuses)))
        check(f"at {size[0]} px every status and the shard are read whole", not [one for one in (*statuses, "apse2b-120", "PILOT", "TAGS") if one not in env.drawn], [one for one in statuses if one not in env.drawn])
        env.there(participant("Vexa_Nova", armistice=True, crime_stat=5))
        check(f"at {size[0]} px the tags and a name of nine letters are read whole", {"ARM  CS 5", "Vexa_Nova"} <= set(env.drawn), env.drawn[-14:])
        env.click_pilot("Vexa_Nova")
        check(f"at {size[0]} px the squads are read whole", {"SQUAD 1", "SQUAD 6", "NO SQUAD", "CLEAR", "YOU"} <= set(env.drawn), env.drawn[-14:])
    env = Env()
    env.there(participant("A_twenty_char_handle", ship="STARLANCER MAX"))
    check("in the window that the app opens a name of twenty letters and a long ship are read whole", {"A_twenty_char_handle", "STARLANCER MAX"} <= set(env.drawn), env.drawn[-14:])


def squads():
    env = Env()
    env.there("Ann", "Bob", "Cid")
    check("a group of one's own, with nobody in a squad", env.listed() == [("No squad", ["Ann", "Bob", "Cid"])], env.listed())
    env.wings.put(["Bob", "Me"], 2)
    env.wings.put(["Cid"], 1)
    env.wings.name(2, "Cargo")
    env.tick()
    check("each one under their squad, those in none the last", env.listed() == [("Squad 1", ["Cid"]), ("Cargo", ["Bob"]), ("No squad", ["Ann"])], env.listed())
    check("one is not among them: it is said apart", "You are in Cargo" in env.drawn and not any("Me" in keys for _title, keys in env.listed()), env.drawn[:20])
    check("only the first has the titles of the columns", env.drawn.count("PILOT") == 1, env.drawn.count("PILOT"))
    check("a colour for each squad, as on the web panel", len(set(COLOURS)) == 7 and [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in COLOURS]
          == __import__("re").findall(r'"(#[0-9a-f]{6})"', (ROOT / "src" / "web" / "facts" / "group.js").read_text(encoding="utf-8").split("const COLOURS = [")[1].split("]")[0]))
    env.there("Ann")
    check("whoever goes takes their squad's title", env.listed() == [("No squad", ["Ann"])], env.listed())


def moving():
    env = Env()
    env.there("Ann", "Bob", "Cid")
    check("nobody picked: how it is done", env.page.how.text == HOW and env.page.squads_row.visible and not env.page.clear.visible, env.page.how.text)
    env.click_pilot("Ann")
    env.click_pilot("Cid")
    check("two picked", (env.page.picked, env.page.how.text) == (["Ann", "Cid"], "2 pilots: now the squad."), (env.page.picked, env.page.how.text))
    env.click(env.squad(3))
    check("the squad: they are in it, at once, and nobody is picked", (env.wings.who, env.listed(), env.page.picked) == ({"Ann": 3, "Cid": 3}, [("Squad 3", ["Ann", "Cid"]), ("No squad", ["Bob"])], []), (env.wings.who, env.listed()))
    env.click_pilot("Ann")
    env.click_pilot("Ann")
    check("a second click lets them go", env.page.picked == [])
    env.click(env.page.titles[3])
    check("a squad's title picks all of it", env.page.picked == ["Ann", "Cid"], env.page.picked)
    env.click(env.page.titles[3])
    check("... and lets it go", env.page.picked == [])
    env.click(env.page.titles[3])
    env.click(env.squad(0))
    check("NO SQUAD takes them out", env.wings.who == {}, env.wings.who)
    env.click(env.page.you)
    check("YOU picks oneself", (env.page.picked, env.page.how.text) == (["Me"], "You: now the squad."), (env.page.picked, env.page.how.text))
    env.click_pilot("Bob")
    check("... with others", env.page.how.text == "You and 1 pilot: now the squad.", env.page.how.text)
    env.click(env.squad(1))
    check("... and there they go", env.wings.who == {"Me": 1, "Bob": 1} and "You are in Squad 1" in env.drawn, env.wings.who)
    env.click_pilot("Ann")
    env.click(env.page.clear)
    check("CLEAR lets everybody go", env.page.picked == [] and env.wings.who == {"Me": 1, "Bob": 1})
    env.click_pilot("Ann")
    env.there("Bob")
    check("who goes away while picked is picked no more", env.page.picked == [] and env.page.how.text == HOW, env.page.how.text)


def naming():
    env = Env()
    env.there("Ann")
    env.click(env.squad(2))
    check("a squad with nobody picked: its name is asked", env.page.name_row.visible and not env.page.squads_row.visible and "Name of Squad 2" in env.drawn, env.drawn[-10:])
    type_text(env.surface, "Cargo")
    press(env.surface, "enter")
    env.tick()
    check("written, with Enter", (env.wings.names[1], env.page.name_row.visible, "CARGO" in env.drawn) == ("Cargo", False, True), env.wings.names)
    env.click(env.squad(2))
    shortcut(env.surface, "a", "ctrl")
    type_text(env.surface, "Other")
    press(env.surface, "escape")
    env.tick()
    check("Escape leaves it as it was", (env.wings.names[1], env.page.name_row.visible) == ("Cargo", False), env.wings.names)
    env.click(env.squad(0))
    check("NO SQUAD has no name to give", not env.page.name_row.visible)


def not_mine():
    env = Env(mine=False)
    env.there("Ann", "Bob")
    env.wings.hear("Boss", {"who": {"Ann": 1, "Me": 1}, "names": ["Fighters"]}, {"Boss", "Ann", "Bob"})
    env.tick()
    check("in a group of somebody else its squads are there", env.listed() == [("Fighters", ["Ann"]), ("No squad", ["Bob"])] and "You are in Fighters" in env.drawn, env.listed())
    env.click_pilot("Bob")
    env.click(env.page.titles[1])
    check("... and nobody can be picked nor moved: only who created it does", env.page.picked == [] and not env.page.squads_row.visible and not env.page.you.visible and env.page.how.text == NOT_YOURS, (env.page.picked, env.page.how.text))
    everyone = Env(mine=True, group="")
    everyone.there("Ann", "Bob")
    check("Everyone has no squads: the list alone, and why", everyone.listed() == [(None, ["Ann", "Bob"])] and not everyone.page.squads_row.visible and everyone.page.how.text == IN_EVERYONE, (everyone.listed(), everyone.page.how.text))
    moved = Env()
    moved.there("Ann")
    moved.click_pilot("Ann")
    moved.wings.entered("")
    moved.group = ""
    moved.tick()
    check("one goes to Everyone with somebody picked: nobody is", moved.page.picked == [] and not moved.page.squads_row.visible, moved.page.picked)


def without_anybody():
    env = Env()
    check("nobody else", env.page.empty.visible and env.page.empty.text == NOBODY and env.page.squads_row.visible, env.page.empty.text)
    env = Env(connected=False)
    check("connecting", (env.page.empty.text, env.page.lead_row.visible) == (CONNECTING, False), env.page.empty.text)
    env = Env()
    env.there("Ann")
    env.on = False
    env.tick()
    check("switched off: nobody, and why", (env.page.empty.text, env.listed(), env.page.lead_row.visible) == (OFF, [], False), (env.page.empty.text, env.listed()))
    env = Env()
    env.there("Ann")
    env.bus.say(REALTIME_STATUS_CHANNEL, {"state": "shared_config", "result": "ok"})
    env.tick()
    check("a word about the settings changes nothing", env.listed() == [("No squad", ["Ann"])], env.listed())
    env.bus.say(REALTIME_STATUS_CHANNEL, {"state": "stale"})
    env.tick()
    check("the connection lost: nobody is shown with old figures", env.listed() == [], env.listed())


def many():
    env = Env()
    env.there(*(f"P{n:02}" for n in range(40)))
    check("a large group scrolls inside, and does not push the chat out of the window", env.page.view.rect[3] == LIST_H and env.page.view.max_offset() > 0, env.page.view.rect)
    env.there("Ann")
    check("... and a small one takes no more than it needs", env.page.view.rect[3] < 90, env.page.view.rect)


def still():
    env = Env()
    env.there("Ann")
    seen, real = [], env.page._show
    env.page._show = lambda *args: (seen.append(1), real(*args))
    for _ in range(5):
        env.page.tick(everyone=False)
    check("with nothing new nothing is made again", seen == [], seen)
    env.page.close()
    env.page.close()
    check("closed: it hears nobody", env.bus.listeners == {}, env.bus.listeners)


for name, body in (("cells", cells), ("widths", widths), ("squads", squads), ("moving", moving), ("naming", naming), ("not mine", not_mine),
                   ("without anybody", without_anybody), ("many", many), ("still", still)):
    section(name, body)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
