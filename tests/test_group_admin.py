r"""The groups from the web panel (helpers.services.group_admin): what it calls, keeps and refuses.

Run from the repository root:  .venv\Scripts\python.exe -B tests\test_group_admin.py

A made-up server; relay/tests are the ones that have a real one.
"""

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.realtime.groups import GroupInfo, GroupsError, current_group, owned_token  # noqa: E402
from helpers.services.group_admin import GroupAdmin  # noqa: E402

failures, said = [], []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail!a}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


class Lines(logging.Handler):
    def emit(self, record):
        said.append(record.getMessage())


logging.getLogger().addHandler(Lines())


class Config(dict):
    def set(self, key, value, save=True):
        self[key] = value


class Api:
    def __init__(self):
        self.calls, self.fails = [], None
        self.groups = [GroupInfo("e", "Everyone", False, True, 3), GroupInfo("p", "Night Ops", True, False, 2), GroupInfo("o", "Parade", False, False, 1, True),
                       GroupInfo("q", "Miners", False, False, 1)]

    def _call(self, *what):
        self.calls.append(what)
        if self.fails:
            raise self.fails

    def list(self):
        return self.groups

    def join(self, *what):
        self._call("join", *what)

    def create(self, *what):
        self._call("create", *what)
        return "new", "grp-new", "TOKEN"

    def leave(self, *what):
        self._call("leave", *what)

    def delete(self, *what):
        self._call("delete", *what)


class Services:
    def __init__(self):
        self.done, self.on = [], True

    def running(self, _part):
        return self.on

    def stop(self, part):
        self.done.append(("stop", part))

    def start(self, part):
        self.done.append(("start", part))

    def set_enabled(self, part, on):
        self.done.append(("on", part, on))


api, services, hops, config = Api(), Services(), [], Config({"realtime.username": "Ana"})
admin = GroupAdmin(config, services, lambda call: (hops.append(1), call()), lambda _config: api)
listed = admin.do({"do": "list"})
check("the list: one's own first, and it says which", [(g["id"], g["mine"]) for g in listed["groups"]][0] == ("e", True) and len(listed["groups"]) == 4, listed)
check("private with no password: not asked", admin.do({"do": "join", "id": "p"})["why"] != "" and not api.calls)
check("for orders: only in the window", "window" in admin.do({"do": "join", "id": "o"})["why"] and not api.calls)
check("one that is not there", admin.do({"do": "join", "id": "zz"})["why"] != "" and not api.calls)
api.fails = GroupsError("wrong_password")
check("a wrong password: it says so, and one stays where one was", admin.do({"do": "join", "id": "p", "password": "SECRET1"})["why"] == "wrong password" and current_group(config) is None and not services.done)
api.fails = None
check("joined: kept, and the group goes on in the window's thread", admin.do({"do": "join", "id": "p", "password": "SECRET1"})["why"] == "" and current_group(config).id == "p"
      and services.done == [("stop", "realtime"), ("on", "realtime", True)] and hops == [1], services.done)
check("left: Everyone again", admin.do({"do": "leave"})["why"] == "" and current_group(config) is None and services.done[-1] == ("start", "realtime"))
before = len(api.calls)
for bad in ({"name": "", "private": False}, {"name": "x", "private": True, "password": "123"}, {"name": 7}, {"name": "x", "private": True, "password": 7}):
    check(f"not created: {bad}", admin.do({"do": "create", **bad})["why"] != "" and len(api.calls) == before)
check("created: it is yours", admin.do({"do": "create", "name": " DZ ", "private": True, "password": "SECRET2"})["why"] == "" and current_group(config).name == "DZ" and owned_token(config, "new") == "TOKEN")
check("deleted with its token", admin.do({"do": "delete"})["why"] == "" and api.calls[-1] == ("delete", "new", "TOKEN") and current_group(config) is None)
admin.do({"do": "join", "id": "q"})
api.fails = GroupsError("no_group")
check("left one that is gone: the same as done", admin.do({"do": "leave"})["why"] == "" and current_group(config) is None)
admin.do({"do": "join", "id": "q"})
api.fails = RuntimeError("SECRET3")
check("a bug of ours breaks nothing", admin.do({"do": "join", "id": "q"})["why"] != "" and admin.do({"do": "x"})["why"] != "" and admin.do({})["why"] != "")
api.fails = None
check("and the next one goes", admin.do({"do": "join", "id": "q"})["why"] == "")
check("no secret in the list nor in the log", not any(word in json.dumps(admin.do({"do": "list"})) + "".join(said) for word in ("SECRET", "TOKEN")), said)
check("without a connection it says what to do", "PASTE" in GroupAdmin(config, services, lambda call: call(), lambda _config: None).do({"do": "list"})["why"])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
