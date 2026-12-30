r"""Tests for the GROUPS tab (helpers.ui.groups_page): list, join, create,
leave and delete groups, every network call off the wx thread.

Run from the project root:  .venv\Scripts\python.exe tests\test_groups_page.py

Headless: the page is built on a wxhud Surface and never shown. The groups
API is a fake with scripted answers, the runner is synchronous (or holds the
work, to see what happens while a call is out), the clock is a fake the test
moves, and the config and the services are fakes that record what they get.
"""

import copy
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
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
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud import Label, TextField  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, press, shortcut, type_text  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402

from helpers.realtime.groups import ERROR_TEXT, GroupInfo, GroupsError  # noqa: E402
from helpers.realtime.wings import Wings  # noqa: E402

try:
    from helpers.ui.groups_page import GroupsPage  # noqa: E402
except ImportError as exc:
    check("helpers.ui.groups_page imports", False, f"{type(exc).__name__}: {exc}")
    finish()

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
PASSWORD = "secret1"
TOKEN = "0c8a3f0e-6f4e-4b52-9a39-3c3a1e4c9b1f"
MEMBER = "a1b2c3d4e5f6"
EVERYONE = GroupInfo("e", "Everyone", False, True, 7)
MINING = GroupInfo("g2", "Mining Pyro", False, False, 3)
NIGHT = GroupInfo("g3", "Night Ops", True, False, 5)


# -- fakes --------------------------------------------------------------------------

class FakeConfig:
    def __init__(self, group=None):
        self.values = copy.deepcopy(TEMPLATE)
        self.values["realtime"]["server_url"] = "https://server.example.dev"
        self.values["realtime"]["server_key"] = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"
        self.values["realtime"]["member_id"] = MEMBER
        self.values["realtime"]["group"] = group
        self.sets = []

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.sets.append((key, copy.deepcopy(value)))
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = copy.deepcopy(value)


class FakeDesk:
    """The desk of the orders, as the page calls it; in the same list as the services' calls."""

    def __init__(self, calls):
        self.calls = calls

    def accept(self, group_id):
        self.calls.append(("accept", group_id))

    def follow(self, on):
        self.calls.append(("follow", on))


class FakeServices:
    def __init__(self, running=(), config=None):
        self.on = set(running)
        self.calls = []
        self.orders = FakeDesk(self.calls)
        self.wings = Wings(config or {}, lambda _group: False)
        self.config, self.known = config, None  # what was kept of the orders when the group went on

    def running(self, part):
        return part in self.on

    def start(self, part):
        self.calls.append(("start", part))
        self.on.add(part)

    def stop(self, part):
        self.calls.append(("stop", part))
        self.on.discard(part)

    def set_enabled(self, part, on):
        self.calls.append(("set_enabled", part, bool(on)))
        self.known = self.config.get("realtime.orders") if self.config is not None else None
        (self.on.add if on else self.on.discard)(part)


class FakeBus:
    """Remembers who listens to what; publish() calls them at once."""

    def __init__(self):
        self.listeners = []

    def subscribe(self, channel, callback):
        self.listeners.append((channel, callback))
        return channel, callback

    def unsubscribe(self, subscription):
        self.listeners.remove(subscription)

    def publish(self, channel, content):
        import types
        for name, callback in list(self.listeners):
            if name == channel:
                callback(types.SimpleNamespace(channel=channel, content=content))


class FakeApi:
    """Scripted answers per call name; an exception in the script is raised."""

    def __init__(self, lists=None, **answers):
        self.lists = list(lists or [[EVERYONE, MINING, NIGHT]])
        self.answers = {name: list(values) for name, values in answers.items()}
        self.calls = []

    def _answer(self, name, default=None):
        script = self.answers.get(name) or []
        answer = script.pop(0) if script else default
        if isinstance(answer, Exception):
            raise answer
        return answer

    def list(self):
        self.calls.append(("list",))
        answer = self.lists.pop(0) if len(self.lists) > 1 else self.lists[0]
        if isinstance(answer, Exception):
            raise answer
        return list(answer)

    def join(self, group_id, password, member, handle):
        self.calls.append(("join", group_id, password, member, handle))
        return self._answer("join", "grp-x")

    def create(self, name, private, password, member, handle, *orders_key):
        self.calls.append(("create", name, private, password, member, handle, *orders_key))
        return self._answer("create", ("g9", "grp-9", TOKEN))

    def leave(self, group_id, member):
        self.calls.append(("leave", group_id, member))
        return self._answer("leave")

    def delete(self, group_id, token):
        self.calls.append(("delete", group_id, token))
        return self._answer("delete")


class Runner:
    """Synchronous unless `hold`: then the work waits in `held` until run()."""

    def __init__(self):
        self.hold = False
        self.held = []
        self.works = 0

    def __call__(self, work, done):
        self.works += 1
        if self.hold:
            self.held.append((work, done))
        else:
            done(work())

    def run(self):
        while self.held:
            work, done = self.held.pop(0)
            done(work())

    def run_one(self, index):
        """Land one held call out of order (an answer that overtakes another)."""
        work, done = self.held.pop(index)
        done(work())


class Env:
    def __init__(self, api=None, group=None, running=(), no_api=False, owned=None, orders=None, says=False, size=(900, 1600)):
        self.config = FakeConfig(group)
        self.config.values["realtime"]["owned"] = owned
        self.config.values["realtime"]["orders"] = orders
        self.services = FakeServices(running, self.config)
        self.asked, self.says = [], says  # the questions, and what is answered to them
        self.api = api if api is not None else FakeApi()
        self.runner = Runner()
        self.bus = FakeBus()
        self.now = [100.0]
        self.factory_calls = 0

        def factory(_config):
            self.factory_calls += 1
            return None if no_api else self.api

        def confirm(title, message):
            self.asked.append((title, message))
            return self.says

        self.page = GroupsPage(self.bus, self.config, self.services, api_factory=factory, runner=self.runner,
                               clock=lambda: self.now[0], handle=lambda: "Vexa", confirm=confirm)
        self.surface = Surface(self.page.widget)
        self.surface.resize(*size)

    def press(self, button):
        x, y, w, h = button.rect
        click(self.surface, x + w / 2, y + h / 2)

    def type_into(self, field, text):
        x, y, w, h = field.rect
        click(self.surface, x + w / 2, y + h / 2)
        shortcut(self.surface, "a", "ctrl")
        type_text(self.surface, text)

    def lists(self):
        return sum(1 for call in self.api.calls if call[0] == "list")


def walk(widget):
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(reversed(node.children))
    return out


def shown(label):
    return label.text if label.visible else ""


# -- checks -------------------------------------------------------------------------

def connection_checks():
    env = Env(no_api=True)
    env.page.show()
    check("no connection: the notice says to paste it first", shown(env.page.notice) == ERROR_TEXT["no_connection"],
          shown(env.page.notice))
    check("no connection: no API call, the sections hidden",
          env.api.calls == [] and not env.page.your_section.visible and not env.page.all_section.visible
          and not env.page.new_section.visible)
    check("... nor the chat: there is nobody to talk to", not env.page.chat.widget.visible)


def list_checks():
    env = Env()
    env.page.show()
    check("the list: the groups that are not yours", sorted(env.page.rows) == ["g2", "g3"], sorted(env.page.rows))
    night, mining = env.page.rows["g3"], env.page.rows["g2"]
    check("a private row has a masked password field, a public one none",
          isinstance(night.password, TextField) and night.password.masked and mining.password is None)
    check("the rows show tag and pilots",
          (night.tag.text, night.pilots.text, mining.tag.text, mining.pilots.text)
          == ("PRIVATE", "5 pilots", "PUBLIC", "3 pilots"),
          (night.tag.text, night.pilots.text, mining.tag.text, mining.pilots.text))
    check("your group on top: Everyone, DEFAULT, its pilots",
          (env.page.current_name.text, env.page.current_tag.text, env.page.current_pilots.text)
          == ("Everyone", "DEFAULT", "7 pilots"),
          (env.page.current_name.text, env.page.current_tag.text, env.page.current_pilots.text))
    check("in Everyone: no LEAVE, no DELETE", not env.page.leave_button.visible and not env.page.delete_button.visible)
    check("no notice when the list came", shown(env.page.notice) == "", shown(env.page.notice))


def join_checks():
    env = Env()
    env.page.show()
    env.press(env.page.rows["g2"].join)
    check("join a public group: the call", ("join", "g2", "", MEMBER, "Vexa") in env.api.calls, env.api.calls)
    check("join a public group: it becomes yours",
          env.config.get("realtime.group") == {"id": "g2", "name": "Mining Pyro", "private": False, "password": ""},
          env.config.get("realtime.group"))
    check("join a public group: the group switch goes on", env.services.calls == [("set_enabled", "realtime", True)],
          env.services.calls)
    check("join a public group: the list is read again", env.lists() == 2, env.lists())

    running = Env(running=("realtime",))
    running.page.show()
    running.press(running.page.rows["g2"].join)
    check("joining while the group runs restarts it once",
          running.services.calls == [("stop", "realtime"), ("set_enabled", "realtime", True)], running.services.calls)

    wrong = Env(api=FakeApi(join=[GroupsError("wrong_password")]))
    wrong.page.show()
    wrong.type_into(wrong.page.rows["g3"].password, "nope123")
    wrong.press(wrong.page.rows["g3"].join)
    check("join a private group with a wrong password: the reason",
          shown(wrong.page.join_error) == "Not joined: wrong password", shown(wrong.page.join_error))
    check("join a private group with a wrong password: nothing stored, no switch",
          wrong.config.get("realtime.group") is None and wrong.services.calls == [], wrong.config.sets)
    check("the typed password went to the server",
          ("join", "g3", "nope123", MEMBER, "Vexa") in wrong.api.calls, wrong.api.calls)

    empty = Env()
    empty.page.show()
    empty.press(empty.page.rows["g3"].join)
    check("a private group without a typed password: refused before the network",
          shown(empty.page.join_error).startswith("Not joined:")
          and not any(c[0] == "join" for c in empty.api.calls), (shown(empty.page.join_error), empty.api.calls))


def create_checks():
    bounty = GroupInfo("g9", "Bounty", True, False, 1)
    env = Env(api=FakeApi(lists=[[EVERYONE, MINING, NIGHT], [EVERYONE, MINING, NIGHT, bounty]]))
    env.page.show()
    env.type_into(env.page.new_name, "Bounty")
    env.page.new_kind.set_index(1)
    env.type_into(env.page.new_password, PASSWORD)
    env.press(env.page.create_button)
    check("create: the call", ("create", "Bounty", True, PASSWORD, MEMBER, "Vexa") in env.api.calls, env.api.calls)
    check("create: stored with its password; the owner token kept apart, per group",
          env.config.get("realtime.group") == {"id": "g9", "name": "Bounty", "private": True, "password": PASSWORD}
          and env.config.get("realtime.owned") == {"g9": TOKEN},
          (env.config.get("realtime.group"), env.config.get("realtime.owned")))
    check("create: the group switch goes on", env.services.calls == [("set_enabled", "realtime", True)],
          env.services.calls)
    check("create: the form is cleared",
          (env.page.new_name.text, env.page.new_password.text, env.page.new_kind.index) == ("", "", 0))
    env.api.lists = [[EVERYONE, MINING, NIGHT, GroupInfo("g9", "Bounty", True, False, 1)]]
    env.page.show()
    check("your new group on top, with LEAVE and DELETE",
          env.page.current_name.text == "Bounty" and env.page.current_tag.text == "PRIVATE"
          and env.page.leave_button.visible and env.page.delete_button.visible and "g9" not in env.page.rows,
          (env.page.current_name.text, sorted(env.page.rows)))

    short = Env()
    short.page.show()
    short.type_into(short.page.new_name, "Bounty")
    short.page.new_kind.set_index(1)
    short.type_into(short.page.new_password, "12345")
    short.press(short.page.create_button)
    check("create refused before the network",
          shown(short.page.create_error) == "Not created: a private group's password needs at least 6 characters"
          and not any(c[0] == "create" for c in short.api.calls), shown(short.page.create_error))

    taken = Env(api=FakeApi(create=[GroupsError("name_taken")]))
    taken.page.show()
    taken.type_into(taken.page.new_name, "Night Ops")
    taken.press(taken.page.create_button)
    check("a taken name: the server's reason, nothing stored",
          shown(taken.page.create_error) == "Not created: that name is taken"
          and taken.config.get("realtime.group") is None, shown(taken.page.create_error))


def leave_delete_checks():
    mine = {"id": "g9", "name": "Bounty", "private": True, "password": PASSWORD}
    lists = [[EVERYONE, MINING, GroupInfo("g9", "Bounty", True, False, 2)]]
    env = Env(api=FakeApi(lists=lists), group=dict(mine), running=("realtime",))
    env.page.show()
    env.press(env.page.leave_button)
    check("LEAVE: the call", ("leave", "g9", MEMBER) in env.api.calls, env.api.calls)
    check("LEAVE: back in Everyone, the running group restarted",
          env.config.get("realtime.group") is None
          and env.services.calls == [("stop", "realtime"), ("start", "realtime")], env.services.calls)

    env = Env(api=FakeApi(lists=lists), group=dict(mine), running=("realtime",), owned={"g9": TOKEN})
    env.page.show()
    env.press(env.page.delete_button)
    check("DELETE: the call with the owner token", ("delete", "g9", TOKEN) in env.api.calls, env.api.calls)
    check("DELETE: back in Everyone, the running group restarted",
          env.config.get("realtime.group") is None
          and env.services.calls == [("stop", "realtime"), ("start", "realtime")], env.services.calls)

    env = Env(api=FakeApi(lists=lists), group=dict(mine))
    env.page.show()
    check("a group you joined but did not create: LEAVE, no DELETE",
          env.page.leave_button.visible and not env.page.delete_button.visible)


def busy_checks():
    env = Env()
    env.page.show()
    env.runner.hold = True
    env.press(env.page.rows["g2"].join)
    env.press(env.page.rows["g2"].join)
    joins = [c for c in env.runner.held]
    check("one action at a time: a second click makes no second call", len(joins) == 1, len(joins))
    check("while a call is out the buttons are off",
          not env.page.rows["g2"].join.enabled and not env.page.create_button.enabled)
    env.runner.run()
    check("the buttons come back when the answer lands",
          env.page.rows.get("g2") is None or env.page.rows["g2"].join.enabled, sorted(env.page.rows))
    check("and so does CREATE", env.page.create_button.enabled)


def refresh_checks():
    env = Env()
    counts = []
    for later in (0, 15, 14.9, 0.1):
        env.now[0] += later
        env.page.tick(visible=True)
        counts.append(env.lists())
    check("the list again every half a minute while it is in view: each time is one of everybody's calls of the day", counts == [1, 1, 1, 2], counts)
    env.now[0] += 60
    env.page.tick(visible=False)
    check("no refresh while hidden", env.lists() == 2, env.lists())

    kept = Env()
    kept.page.show()
    kept.type_into(kept.page.rows["g3"].password, "half")
    kept.page.show()
    check("a typed password survives a refresh", kept.page.rows["g3"].password.text == "half",
          kept.page.rows["g3"].password.text)

    failing = Env(api=FakeApi(lists=[[EVERYONE, MINING, NIGHT], GroupsError("network")]))
    failing.page.show()
    failing.page.show()
    check("network failure keeps the list", sorted(failing.page.rows) == ["g2", "g3"], sorted(failing.page.rows))
    check("network failure says so",
          shown(failing.page.notice) == "Could not refresh: the server cannot be reached", shown(failing.page.notice))

    refused = Env(api=FakeApi(lists=[[EVERYONE, MINING, NIGHT], GroupsError("wrong_key"), [EVERYONE, MINING]]))
    refused.page.show()
    refused.page.show()
    check("a key that the server does not take: it says so, whole", shown(refused.page.notice) == ERROR_TEXT["wrong_key"], shown(refused.page.notice))
    refused.now[0] += 599
    refused.page.tick(visible=True)
    check("... and does not go on asking", refused.lists() == 2, refused.lists())
    refused.now[0] += 1
    refused.page.tick(visible=True)
    check("... but in ten minutes, for it may be good again", refused.lists() == 3 and shown(refused.page.notice) == "", (refused.lists(), shown(refused.page.notice)))

    missing = Env(api=FakeApi(lists=[GroupsError("missing")]))
    missing.page.show()
    check("missing functions say so", shown(missing.page.notice) == ERROR_TEXT["missing"], shown(missing.page.notice))
    check("... and the chat stays: everybody is on the shared channel", missing.page.chat.widget.visible)


def secret_checks():
    messages = []

    class Grab(logging.Handler):
        def emit(self, record):
            messages.append(record.getMessage())

    root = logging.getLogger()
    grab, level = Grab(logging.DEBUG), root.level
    root.addHandler(grab)
    root.setLevel(logging.DEBUG)
    try:
        mine = {"id": "g9", "name": "Bounty", "private": True, "password": PASSWORD}
        env = Env(api=FakeApi(lists=[[EVERYONE, GroupInfo("g9", "Bounty", True, False, 2)]],
                              delete=[GroupsError("network")]), group=mine, owned={"g9": TOKEN})
        env.page.show()
        env.press(env.page.delete_button)
        texts = [node.text for node in walk(env.page.widget)
                 if isinstance(node, Label) and isinstance(getattr(node, "text", None), str)]
    finally:
        root.removeHandler(grab)
        root.setLevel(level)
    check("no secret on screen", not any(PASSWORD in t or TOKEN in t for t in texts), texts)
    check("no secret in the log", not any(PASSWORD in m or TOKEN in m for m in messages), messages)
    check("a failed delete says why", "Not deleted: the server cannot be reached" in texts, texts)


def review_checks():
    """The final review's findings on this page (2026-12-22)."""
    # M1: the way back to Everyone is its row's JOIN: it stores no group
    env = Env(api=FakeApi(lists=[[EVERYONE, MINING, GroupInfo("g9", "Bounty", True, False, 2)]]),
              group={"id": "g9", "name": "Bounty", "private": True, "password": PASSWORD})
    env.page.show()
    env.press(env.page.rows["e"].join)
    check("JOIN on Everyone stores no group: Everyone is the default",
          env.config.get("realtime.group") is None, env.config.get("realtime.group"))
    env.page.show()
    check("back in Everyone: no LEAVE", not env.page.leave_button.visible
          and env.page.current_name.text == "Everyone", env.page.current_name.text)

    # I5: the creator keeps DELETE after hopping away and back
    lists = [[EVERYONE, GroupInfo("g9", "Bounty", False, False, 2)]]
    env = Env(api=FakeApi(lists=lists), owned={"g9": TOKEN})
    env.page.show()
    env.press(env.page.rows["g9"].join)
    env.page.show()
    check("a creator who comes back keeps DELETE", env.page.delete_button.visible
          and env.config.get("realtime.owned") == {"g9": TOKEN}, env.config.get("realtime.owned"))
    gone = Env(api=FakeApi(lists=[[EVERYONE]]), owned={"g9": TOKEN, "gX": "other"})
    gone.page.show()
    check("tokens of groups no longer listed are dropped", not gone.config.get("realtime.owned"),
          gone.config.get("realtime.owned"))

    # a list sent before a CREATE that lands after it must not drop the new token
    env = Env()
    env.page.show()
    env.runner.hold = True
    env.now[0] += 30
    env.page.tick(visible=True)  # a list goes out (held)
    env.type_into(env.page.new_name, "Bounty")
    env.press(env.page.create_button)  # the create goes out (held)
    env.runner.run_one(1)  # the create lands first...
    env.runner.run_one(0)  # ...then the older list, without the new group
    check("an older list landing after a CREATE keeps the new owner token",
          env.config.get("realtime.owned") == {"g9": TOKEN}, env.config.get("realtime.owned"))
    env.runner.run()

    # M7: a password typed with PUBLIC chosen is refused, never silently dropped
    env = Env()
    env.page.show()
    env.type_into(env.page.new_name, "Bounty")
    env.type_into(env.page.new_password, PASSWORD)
    env.press(env.page.create_button)
    check("a password with PUBLIC chosen: refused before the network",
          shown(env.page.create_error) == "Not created: a public group takes no password: choose PRIVATE or clear it"
          and not any(c[0] == "create" for c in env.api.calls), shown(env.page.create_error))

    # I4: no flicker on a project without the groups functions
    env = Env(api=FakeApi(lists=[GroupsError("missing")]))
    env.page.show()
    env.runner.hold = True
    env.now[0] += 30
    env.page.tick(visible=True)
    check("missing functions: the sections stay hidden while the next list is out",
          not env.page.your_section.visible and not env.page.all_section.visible
          and not env.page.new_section.visible and env.runner.held)
    env.runner.run()


section("connection", connection_checks)
section("list", list_checks)
section("join", join_checks)
section("create", create_checks)
section("leave and delete", leave_delete_checks)
section("one at a time", busy_checks)
section("refresh", refresh_checks)
section("secrets", secret_checks)
section("review fixes", review_checks)

# The chat (2026-12-25, user): the conversation of the session, under YOUR GROUP -------------------

def chat_checks():
    env = Env()
    env.page.show()
    titles = [node.title for node in walk(env.page.widget) if hasattr(node, "title") and hasattr(node, "expanded")]
    check("under YOUR GROUP, who is in it, and then the CHAT", titles == ["YOUR GROUP", "PILOTS", "CHAT", "ALL GROUPS", "NEW GROUP"], titles)
    from helpers.core.channels import CHAT_CHANNEL
    real, wx.CallAfter = wx.CallAfter, lambda call, *args: call(*args)
    try:
        env.bus.publish(CHAT_CHANNEL, {"handle": "Ana", "text": "hello", "own": False, "lost": False})
    finally:
        wx.CallAfter = real
    check("what the group says is there", len(env.page.chat.lines) == 1, env.page.chat.lines)
    env.page.close()
    check("closing the page stops listening", env.bus.listeners == [], env.bus.listeners)


def moved_checks():
    """The group is deleted, or expires, and the app goes to Everyone by itself: the page
    said the old one for up to five seconds, and the words in the chat's field went to
    everybody (2026-12-25, final review)."""
    from helpers.core.channels import REALTIME_STATUS_CHANNEL
    real, wx.CallAfter = wx.CallAfter, lambda call, *args: call(*args)
    try:
        night = {"id": "g3", "name": "Night Ops", "private": True, "password": PASSWORD}
        env = Env(group=dict(night), running=("realtime",))
        said = []
        env.services.say = lambda text, group=None: said.append((text, group)) or ""
        field = env.page.chat.field
        check("before the first list it says already which group is yours, and the chat for whom it is",
              (env.page.current_name.text, env.page.current_tag.text, field.placeholder) == ("Night Ops", "PRIVATE", "Write to Night Ops") and env.page.leave_button.visible,
              (env.page.current_name.text, env.page.current_tag.text, field.placeholder))
        env.page.show()
        env.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected", "group": "Night Ops", "handle": "Vexa", "channel": "grp-x"})
        env.type_into(field, "the code is 4512")
        env.config.values["realtime"]["group"] = None  # what the membership does
        env.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "group_gone", "group": "Night Ops"})
        check("the group is gone: YOUR GROUP says Everyone at once", (env.page.current_name.text, env.page.current_tag.text) == ("Everyone", "DEFAULT")
              and not env.page.leave_button.visible, (env.page.current_name.text, env.page.current_tag.text))
        check("... and what was being written for it is not for Everyone", field.text == "" and field.placeholder == "Write to Everyone"
              and [(line.text, line.lost) for line in env.page.chat.lines] == [("the code is 4512", True)], (field.text, field.placeholder, env.page.chat.lines))
        before = env.lists()
        env.page.tick(visible=True)
        check("... and the list is read again at the next tick", env.lists() == before + 1, env.lists())
        env.type_into(field, "hi all")
        press(env.surface, "enter")
        check("what is written then goes to Everyone", said == [("hi all", "")], said)

        env = Env()
        env.page.show()
        env.services.say = lambda text, group=None: said.append((text, group)) or "not connected to the group"
        field = env.page.chat.field
        env.type_into(field, "hello everybody")
        env.runner.hold = True
        env.press(env.page.rows["g2"].join)
        check("while JOIN is on its way one is still where one was", field.text == "hello everybody" and env.page.current_name.text == "Everyone")
        env.runner.run_one(0)
        check("joined: the page and the field are for the new group at once, before its list", (env.page.current_name.text, field.placeholder, field.text)
              == ("Mining Pyro", "Write to Mining Pyro", ""), (env.page.current_name.text, field.placeholder, field.text))
        env.type_into(field, "hi miners")
        press(env.surface, "enter")
        env.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected", "group": "Mining Pyro", "handle": "Vexa", "channel": "grp-y"})
        check("... and what is written while it connects waits there", said[-1] == ("hi miners", "g2") and field.text == "hi miners", (said[-1:], field.text))
        env.runner.hold = False
        env.runner.run()
        env.press(env.page.leave_button)
        check("LEAVE: back in Everyone, field and all", (env.page.current_name.text, field.placeholder, field.text) == ("Everyone", "Write to Everyone", ""),
              (env.page.current_name.text, field.placeholder, field.text))
    finally:
        wx.CallAfter = real

    # a connection pasted, after none, on a project without the groups functions
    env = Env(no_api=True)
    env.page.show()
    check("without a connection there is nobody to talk to", not env.page.chat.widget.visible)
    env.page._api_factory = lambda _config: FakeApi(lists=[GroupsError("missing")])
    env.page.show()
    check("on a project without groups there is the chat of the shared channel", env.page.chat.widget.visible and not env.page.your_section.visible
          and env.page.chat.field.placeholder == "Write to your group", (env.page.chat.widget.visible, env.page.chat.field.placeholder))


def walk(widget):
    yield widget
    for child in widget.children:
        yield from walk(child)


section("the chat", chat_checks)
section("the group moves", moved_checks)


# The groups made for orders (2026-12-25, user) ------------------------------------------------------------------

PLAIN = GroupInfo("g2", "Mining Pyro", False, False, 3, False)
PARADE = GroupInfo("g4", "Parade Unit", False, False, 2, True)
OPS = GroupInfo("g5", "Night Ops", True, False, 6, True)
ALL = GroupInfo("e", "Everyone", False, True, 7, False)
WITH_ORDERS = [ALL, PLAIN, PARADE, OPS]
QUESTION = ("This group takes orders: while you follow it, what its creator presses in ACTIONS is done in your game by itself. "
            "Emotes, lights, landing gear and all the rest, but never self destruct, eject, the emergency exit or dropping your cargo.")


def texts(widget):
    """What a row says, from left to right, with nothing of what is hidden in it."""
    if not widget.visible:
        return []
    own = [widget.text] if isinstance(getattr(widget, "text", None), str) and widget.text else []
    return own + [text for child in widget.children for text in texts(child)]


def orders_env(**how):
    lists = [list(WITH_ORDERS), *([WITH_ORDERS + [how.pop("made")]] if "made" in how else [])]
    env = Env(api=FakeApi(lists=lists, **how.pop("answers", {})), **how)
    env.page.show()
    return env


def tag_checks():
    env = orders_env()
    rows = {group_id: texts(row.widget) for group_id, row in env.page.rows.items()}
    check("the list says which groups take orders, before PUBLIC or PRIVATE",
          rows["g4"][:4] == ["Parade Unit", "ORDERS", "PUBLIC", "2 pilots"] and rows["g5"][:4] == ["Night Ops", "ORDERS", "PRIVATE", "6 pilots"]
          and "ORDERS" not in rows["g2"], rows)
    check("... in the colour of the app", next(node for node in walk(env.page.rows["g4"].widget) if getattr(node, "text", "") == "ORDERS").color == T.cyan)
    check("Everyone takes none", "ORDERS" not in texts(env.page.your_section), texts(env.page.your_section))
    mine = {"id": "g5", "name": "Night Ops", "private": True, "password": PASSWORD}
    env = orders_env(group=mine)
    check("nor does it hide on one's own", texts(env.page.your_section) == ["Night Ops", "ORDERS", "PRIVATE", "6 pilots", "LEAVE"], texts(env.page.your_section))
    env.page._groups = []
    env.config.values["realtime"]["group"] = None
    env.page._show_current()
    check("... and it goes with it", "ORDERS" not in texts(env.page.your_section), texts(env.page.your_section))


def new_checks():
    env = orders_env()
    page = env.page
    check("NEW GROUP has a switch, off, that says what it does", page.new_orders.value is False and page.new_orders_row.visible
          and page.new_orders_text.text == "ORDERS: whoever joins has to accept, and then your ACTIONS are done in their game too. It cannot be changed later.", page.new_orders_text.text)
    env.type_into(page.new_name, "Parade Two")
    env.press(page.create_button)
    created = [call for call in env.api.calls if call[0] == "create"]
    check("off, a group is made as always", created == [("create", "Parade Two", False, "", MEMBER, "Vexa")] and not env.config.get("realtime.orders"), (created, env.config.get("realtime.orders")))

    env = orders_env(made=GroupInfo("g9", "Parade Two", False, False, 1, True))
    page = env.page
    env.type_into(page.new_name, "Parade Two")
    env.press(page.new_orders)
    check("a click switches it on", page.new_orders.value is True)
    env.press(page.create_button)
    created = [call for call in env.api.calls if call[0] == "create"][0]
    kept = (env.config.get("realtime.orders") or {}).get("g9", {})
    check("on, the server gets a key, and this PC keeps the other half", created[:6] == ("create", "Parade Two", False, "", MEMBER, "Vexa")
          and len(created) == 7 and set(kept) == {"key"} and kept["key"] != created[6], (len(created), set(kept)))
    from helpers.realtime.orders import Order, Reader, signed
    trial = signed(Order("a", "g9", "Vexa", 5, "line", ()), kept["key"])
    check("... with which its orders are signed", Reader("g9", created[6]).read(trial, None) is not None)
    check("... kept before the group goes on, for the bridge has to find it", env.services.known == {"g9": kept} and env.services.calls == [("set_enabled", "realtime", True)], (env.services.known is not None, env.services.calls))
    check("nobody asks the creator, and the switch is off again", env.asked == [] and page.new_orders.value is False)

    env = orders_env(answers={"create": [GroupsError("name_taken")]})
    env.type_into(env.page.new_name, "Parade Two")
    env.press(env.page.new_orders)
    env.press(env.page.create_button)
    check("not created: no key is kept, and the switch stays as it was", not env.config.get("realtime.orders") and env.page.new_orders.value is True, env.config.get("realtime.orders"))
    env = Env()  # its list says nothing of orders: a server of before
    env.page.show()
    check("with a server that knows nothing of them there is no switch", not env.page.new_orders_row.visible)
    env.page._groups = []
    env.page._listed(([ALL], None), env.page._creates)
    check("... and there is with one that does, though no group takes any", env.page.new_orders_row.visible)
    env.page.new_orders.set_value(True)
    env.page._listed(([EVERYONE], None), env.page._creates)
    env.type_into(env.page.new_name, "Bounty")
    env.press(env.page.create_button)
    check("what is not on screen does not count", [call for call in env.api.calls if call[0] == "create"][0] == ("create", "Bounty", False, "", MEMBER, "Vexa"), env.api.calls[-2:])


def question_checks():
    env = orders_env()
    env.press(env.page.rows["g4"].join)
    check("JOIN asks first, in a group for orders", env.asked == [("Join Parade Unit?", QUESTION + "\n\nAlt+Shift+Delete stops it, and follows again.")], env.asked)
    check("CANCEL: nothing is joined, called nor stored", [call for call in env.api.calls if call[0] != "list"] == [] and env.services.calls == [] and env.config.get("realtime.group") is None
          and shown(env.page.join_error) == "" and env.page.rows["g4"].join.enabled, (env.api.calls, env.services.calls))
    env = orders_env(says=True, running=("realtime",))
    env.press(env.page.rows["g4"].join)
    check("ACCEPT AND JOIN: it follows from the start, told before the group goes on", env.services.calls == [("accept", "g4"), ("stop", "realtime"), ("set_enabled", "realtime", True)]
          and env.config.get("realtime.group")["id"] == "g4", (env.services.calls, env.config.get("realtime.group")))
    env = orders_env(says=True, answers={"join": [GroupsError("wrong_password")]})
    env.press(env.page.rows["g5"].join)
    check("a password is asked for before the question", env.asked == [] and shown(env.page.join_error).startswith("Not joined:"), (env.asked, shown(env.page.join_error)))
    env.type_into(env.page.rows["g5"].password, "nope123")
    env.press(env.page.rows["g5"].join)
    check("... and who does not get in follows nobody", len(env.asked) == 1 and env.services.calls == [], (env.asked, env.services.calls))
    env = orders_env()
    for group_id in ("g2",):
        env.press(env.page.rows[group_id].join)
    env.press(env.page.rows["e"].join)
    check("no question for a plain group, nor for Everyone", env.asked == [] and [call[1] for call in env.api.calls if call[0] == "join"] == ["g2", "e"], (env.asked, env.api.calls))
    env = orders_env(orders={"g4": {"key": "x"}})
    env.press(env.page.rows["g4"].join)
    check("nor for one's own", env.asked == [] and env.config.get("realtime.group")["id"] == "g4" and ("accept", "g4") not in env.services.calls, (env.asked, env.services.calls))
    for key, words in (("pageup", "Alt+Shift+Page Up stops it, and follows again."), ("off", "The button in GROUPS stops it, and follows again."), (None, "The button in GROUPS stops it, and follows again."),
                       ("insert", "The button in GROUPS stops it, and follows again.")):  # the chat's
        env = orders_env()
        env.config.values["overlay"]["orders_key"] = key
        env.press(env.page.rows["g4"].join)
        check(f"it says the key that there is ({key})", env.asked[0][1] == f"{QUESTION}\n\n{words}", env.asked)


def follow_checks():
    from helpers.core.channels import ORDERS_CHANNEL
    from helpers.services.orders_desk import DeskState
    real, wx.CallAfter = wx.CallAfter, lambda call, *args: call(*args)
    try:
        mine = {"id": "g5", "name": "Night Ops", "private": True, "password": PASSWORD}
        env = orders_env(group=mine, running=("realtime",))
        page = env.page
        says = lambda: (page.orders_line.text, page.follow_button.text if page.follow_button.visible else "") if page.orders_row.visible else None  # noqa: E731
        tell = lambda **what: env.bus.publish(ORDERS_CHANNEL, DeskState(**what))  # noqa: E731
        check("until the group says it, there is no line", says() is None, says())
        tell(role="member", group="Night Ops", following=True, place=2, count=6)
        check("a member that follows, with their number", says() == ("Its creator's orders are done in your game by themselves. You are 3 of 6.", "STOP FOLLOWING"), says())
        env.press(page.follow_button)
        check("... and the button stops", env.services.calls == [("follow", False)], env.services.calls)
        tell(role="member", group="Night Ops", following=True, place=None, count=0)
        check("... with no number yet", says() == ("Its creator's orders are done in your game by themselves.", "STOP FOLLOWING"), says())
        tell(role="member", group="Night Ops", following=False, place=2, count=6)
        check("one that does not", says() == ("You do not follow its orders now.", "FOLLOW"), says())
        env.services.calls.clear()
        env.press(page.follow_button)
        check("... and the button follows", env.services.calls == [("follow", True)], env.services.calls)
        tell(role="creator", group="Night Ops", following=True, place=0, count=6)
        check("its creator has no button", says() == ("Your ACTIONS are done in everybody's game.", ""), says())
        tell()
        check("out of it there is no line", says() is None, says())
        page.close()
        tell(role="creator", group="Night Ops")
        check("closed, nothing lands", says() is None and env.bus.listeners == [], (says(), env.bus.listeners))
    finally:
        wx.CallAfter = real


def widths_checks():
    """Nothing is cut, in the window as it opens and in the smallest."""
    from helpers.core.channels import ORDERS_CHANNEL
    from helpers.services.orders_desk import DeskState
    from wxhud.painter import measuring_painter
    real, wx.CallAfter = wx.CallAfter, lambda call, *args: call(*args)
    painter = measuring_painter(T)
    try:
        for width in (818, 558):
            env = orders_env(group={"id": "g5", "name": "Night Ops", "private": True, "password": PASSWORD}, owned={"g5": TOKEN}, size=(width, 1600))
            env.bus.publish(ORDERS_CHANNEL, DeskState(role="member", group="Night Ops", following=True, place=62, count=64))
            env.surface.relayout()
            page = env.page
            cut = [node.text for node in walk(page.widget) if isinstance(node, Label) and node.visible and node.text and node.rect[2] > 0 and type(node) is Label
                   and painter.fit(node.text, node.size or T.size_body, node.rect[2], node.weight) != node.text]
            check(f"at {width} px every text is whole", cut == [], cut)
            x, y, w, h = page.new_orders_text.rect
            lines = page.new_orders_text.lines(painter, w)
            check(f"... and the long one takes the lines that it needs ({len(lines)})", " ".join(lines) == page.new_orders_text.text and len(lines) == (1 if width > 800 else 2)
                  and all(painter.text_width(line, page.new_orders_text.size, 400) <= w for line in lines) and h >= 14 * len(lines), (lines, page.new_orders_text.rect))
            sx, _sy, sw, _sh = page.new_section.rect
            check("... inside the page", x + w <= sx + sw and page.follow_button.rect[0] + page.follow_button.rect[2] <= sx + sw, (page.new_orders_text.rect, page.follow_button.rect, page.new_section.rect))
            from wxhud.testing import paint
            paint(env.surface)
    finally:
        wx.CallAfter = real


section("orders: which groups", tag_checks)
section("orders: a new one", new_checks)
section("orders: the question", question_checks)
section("orders: following", follow_checks)
section("orders: the widths", widths_checks)

finish()
