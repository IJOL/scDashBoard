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

from helpers.realtime.groups import ERROR_TEXT, GroupInfo, GroupsError  # noqa: E402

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
        self.values["realtime"]["supabase_url"] = "https://abcd.supabase.co"
        self.values["realtime"]["supabase_key"] = "sb_publishable_0123456789abcdef"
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


class FakeServices:
    def __init__(self, running=()):
        self.on = set(running)
        self.calls = []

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

    def create(self, name, private, password, member, handle):
        self.calls.append(("create", name, private, password, member, handle))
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
    def __init__(self, api=None, group=None, running=(), no_api=False, owned=None):
        self.config = FakeConfig(group)
        self.config.values["realtime"]["owned"] = owned
        self.services = FakeServices(running)
        self.api = api if api is not None else FakeApi()
        self.runner = Runner()
        self.bus = FakeBus()
        self.now = [100.0]
        self.factory_calls = 0

        def factory(_config):
            self.factory_calls += 1
            return None if no_api else self.api

        self.page = GroupsPage(self.bus, self.config, self.services, api_factory=factory, runner=self.runner,
                               clock=lambda: self.now[0], handle=lambda: "Vexa")
        self.surface = Surface(self.page.widget)
        self.surface.resize(900, 1600)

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
    env.page.tick(visible=True)
    env.now[0] += 4.9
    env.page.tick(visible=True)
    env.now[0] += 0.1
    env.page.tick(visible=True)
    check("refresh every 5 s while visible", env.lists() == 2, env.lists())
    env.now[0] += 20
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
    env.now[0] += 5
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
    env.now[0] += 5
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
    check("CHAT goes under YOUR GROUP", titles == ["YOUR GROUP", "CHAT", "ALL GROUPS", "NEW GROUP"], titles)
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

finish()
