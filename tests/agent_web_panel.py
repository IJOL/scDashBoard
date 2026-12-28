"""The web panel's readers of Game.log, with invented lines, and its page against its source."""

import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
PANEL = os.path.join(ROOT, "web_panel")
sys.path.insert(0, PANEL)

from casco import Casco  # noqa: E402
from misiones import Misiones  # noqa: E402

failures = []


def check(what, got, wanted):
    if got != wanted:
        failures.append("%s: %r, not %r" % (what, got, wanted))


def piece(port, item="made_helmet_01", ident=700):
    return ("<2026-12-28T10:00:00.000Z> [Notice] <AttachmentReceived> Player[Demo_Pilot] Attachment[%s_%d, %s, %d] "
            "Status[persistent] Port[%s] Elapsed[1.0]" % (item, ident, item, ident, port)).encode()


CONTRACT = "11111111-2222-3333-4444-555555555555"


def notice(words, objective="", tail='" [7] to queue. '):
    return ('<2026-12-28T10:00:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "%s%sNew queue size: 1, '
            'MissionId: [%s], ObjectiveId: [%s]' % (words, tail, CONTRACT, objective)).encode()


# --- helmet
helmet = Casco()
check("nothing read yet", helmet.foto(), None)
for port, wanted in (("Armor_Helmet", {"puesto": True, "donde": ""}),
                     ("weapon_attach_hand_left", {"puesto": False, "donde": "mano"}),
                     ("helmethook_attach", {"puesto": False, "donde": "cinturon"}),
                     ("Armor_Helmet", {"puesto": True, "donde": ""})):
    helmet.linea(piece(port))
    check("helmet at " + port, helmet.foto(), wanted)
helmet.linea(piece("weapon_attach_hand_right", "made_rifle", 9))
check("a rifle in the hand", helmet.foto()["puesto"], True)
helmet.linea(piece("Body_ItemPort", "body", 1), ahora=10)
check("a new body", helmet.foto(), None)
helmet.repasar(ahora=14)
check("a new body with no helmet", helmet.foto(), {"puesto": False, "donde": ""})

# --- contracts
contracts = Misiones()
contracts.linea(notice("Contract Accepted:  Made-up Delivery: "))
contracts.linea(notice("New Objective: Collect the crate: ", "a"))
contracts.linea(notice("New Objective: OPTIONAL: Look around: ", "b"))
active = contracts.foto()["activas"][0]
check("title", active["titulo"], "Made-up Delivery")
check("objectives", [(o["texto"], o["opcional"], o["estado"]) for o in active["objetivos"]],
      [("Collect the crate", False, "pendiente"), ("Look around", True, "pendiente")])
whole = notice("Objective Complete: Collect the crate: ", "a").decode()
cut = whole.index('" [7]')
contracts.linea(whole[:cut].encode())           # the game breaks some notices in two lines
contracts.linea(whole[cut:].encode())
check("done, in two lines", contracts.foto()["activas"][0]["objetivos"][0]["estado"], "hecho")
contracts.linea(("<2026-12-28T10:05:00.000Z> [Notice] <MissionEnded> Received: mission_id %s - mission_state "
                 "MISSION_STATE_COMPLETED" % CONTRACT).encode())
check("no active contract left", contracts.foto()["activas"], [])
check("how it ended", contracts.foto()["ultima"]["como"], "completada")

# --- the page is the one that its source builds
with open(os.path.join(PANEL, "web", "dz.html"), encoding="utf-8") as fh:
    page = fh.read()
with open(os.path.join(PANEL, "source", "panel.html"), encoding="utf-8") as fh:
    source = fh.read()
check("marks left in the page", re.findall(r"/\*(?:FUENTES|NAVE|ICONOS|VERSION)\*/", page), [])
last = source[source.rindex("function conectar"):].strip()
check("the page ends as its source", page.strip().endswith(last), True)

for line in failures:
    print("FAIL", line)
print("FAILURES: %s" % (len(failures) or "none"))
sys.exit(1 if failures else 0)
