"""The approved overlay panel: one compact window with everything.

Design decision of 2026-11-24 (user): "mucho más sucinto, un solo panel
para todo, nada de 3D y misiones de todos el que participe" — one panel,
own ship plus every participant with their mission, no 3D. The geometry
below is the approved one (372 px wide, ~241 px tall with four
participants on a 2560x1440 screen); it is a port of the spike design in
_archive/spike/overlays/hud/panel.py, redrawn here in the project style.

All coordinates are logical pixels at scale 1. The canvas is the
immediate-mode GDI+ canvas in canvas.py; the state is a PanelState from
state.py. `Changes` implements the coalescing required by revision.md:
the overlay redraws at a fixed rate only when the drawn values changed.
"""

import math

from .state import ANNUNCIATORS, FACE_NAMES

# --- geometry ----------------------------------------------------------------

W = 372
OWN_H = 84      # own ship block
MISSION_H = 19  # own mission line
ROW_H = 30      # one participant row
EVENT_H = 18    # event line
MAX_PARTICIPANTS = 8
HMAX = OWN_H + MISSION_H + ROW_H * MAX_PARTICIPANTS + EVENT_H

# --- palette -------------------------------------------------------------------

CYAN = (53, 224, 255)
AMBER = (255, 176, 0)
RED = (255, 59, 48)
GREEN = (60, 230, 138)
TEXT = (224, 238, 245)
DIM = (126, 152, 166)
DARK = (7, 11, 17)
WHITE = (255, 255, 255)

FACE_ANGLE = [0, 180, 270, 90]  # front, rear, left, right

SHORT_SHIPS = {"AVENGER TITAN": "TITAN", "CONSTELLATION TAURUS": "TAURUS"}

STATUS_COLORS = {
    "UNDER FIRE": RED, "DISABLED": RED, "DOWN": RED,
    "QUANTUM": CYAN, "FLYING": CYAN, "LANDED": GREEN, "ON FOOT": DIM,
}

# kind -> (prefix word, color); empty word means the text stands alone
EVENT_STYLES = {
    "downed": ("", RED), "respawn": ("", GREEN),
    "kill": ("Destroyed", RED), "payment": ("Payment", GREEN),
    "mission_complete": ("", GREEN), "objective_complete": ("Done:", GREEN),
    "contract_accepted": ("Accepted:", AMBER), "objective_new": ("New:", AMBER),
    "ship_destroyed": ("Lost", RED), "repair": ("", GREEN),
    "hangar_granted": ("", GREEN), "hangar_queue": ("", AMBER),
}
EVENT_LINE_MAX_AGE_S = 8.0


def A(color, alpha=1.0):
    """Clamped (r, g, b, a) with a in 0..1."""
    return (color[0], color[1], color[2], max(0.0, min(1.0, alpha)))


def blink(t, hz=2.0, duty=0.55):
    return (t * hz) % 1.0 < duty


def pulse(t, hz=1.6):
    return 0.5 + 0.5 * math.sin(t * hz * 2 * math.pi)


def polar(cx, cy, radius, deg):
    angle = math.radians(deg - 90)
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def level_color(value):
    return CYAN if value > 0.6 else (AMBER if value > 0.25 else RED)


def hull_color(value):
    return GREEN if value > 0.75 else (AMBER if value > 0.4 else RED)


def fit(canvas, s, size, width, weight=400):
    """Ellipsize `s` so it fits `width` pixels."""
    if canvas.text_width(s, size, weight) <= width:
        return s
    while s and canvas.text_width(s + "...", size, weight) > width:
        s = s[:-1]
    return s.rstrip() + "..."


# --- content derived from the state -------------------------------------------

def alarms(S):
    """Active alarms only. WPN and SHLD sit at "minor" whenever they are
    powered, and THR is "major" during every quantum jump: those are normal."""
    out = []
    for name in ANNUNCIATORS:
        level, flashing = S.ann[name]
        if level not in ("minor", "major"):
            continue
        if name in ("wpn", "shld") and level == "minor":
            continue
        if name == "thr" and S.in_quantum:
            continue
        out.append((name, level, flashing))
    return out


def event_line(S):
    """The newest event still worth showing, or None."""
    for age, kind, text in S.events:
        if kind in EVENT_STYLES and age < EVENT_LINE_MAX_AGE_S:
            word, color = EVENT_STYLES[kind]
            return f"{word} {text}".strip(), color, age
    return None


def height(S):
    """Panel height in logical pixels for the current state."""
    return (
        OWN_H + MISSION_H + ROW_H * len(S.participants)
        + (EVENT_H if event_line(S) else 3)
    )


def status_line(S):
    """The one sentence that matters right now, and its colour."""
    if S.dead:
        return "PILOT DOWN", RED
    if not S.ship:
        return {1: "ON FOOT", 2: "EVA"}.get(S.loco, "ON FOOT"), DIM
    if S.disabled:
        return "SHIP DISABLED - POWER PLANT OFFLINE", RED
    if S.under_fire and S.nav_shields_off:
        return "SHIELDS OFF IN NAV - SWITCH TO SCM", RED
    if S.under_fire:
        parts = [
            f"{FACE_NAMES[k]} DOWN"
            for k, face in enumerate(S.faces)
            if S.n == 4 and face <= 0.005
        ]
        if S.tz is not None and S.n == 4:
            parts.append(f"{FACE_NAMES[S.tz_face]} 0 IN {S.tz:.0f}s")
        elif S.hit_face is not None and S.n == 4 and S.faces[S.hit_face] > 0.005:
            parts.append(f"HIT {FACE_NAMES[S.hit_face]} {S.faces[S.hit_face] * 100:.0f}")
        if not parts:
            parts = [f"UNDER FIRE - SHIELD {S.shield * 100:.0f}"]
        return " - ".join(parts[:2]), RED
    if S.in_quantum:
        qt = S.qt or {}
        parts = ["QT"] + ([qt["dest"]] if qt.get("dest") else [])
        distance = qt.get("dist")
        if distance is not None:
            if distance >= 1e9:
                parts.append(f"{distance / 1e9:.1f} Gm")
            elif distance >= 1e6:
                parts.append(f"{distance / 1e6:.0f} Mm")
            else:
                parts.append(f"{distance / 1e3:.0f} km")
        if qt.get("eta") is not None:
            parts.append(f"{int(qt['eta'] // 60)}:{int(qt['eta'] % 60):02d}")
        return " - ".join(parts) if len(parts) > 1 else "QUANTUM TRAVEL", CYAN
    if S.ship and S.qt and S.qt["state"] == "QUANTUM_TRAVEL_STATE_ALIGNING":
        return f"QT ALIGNING {S.qt['dest']}".strip(), CYAN
    if S.nav_shields_off:
        return "SHIELDS OFF (NAV)", AMBER
    if S.faces and min(S.faces) < 0.98 and max(S.rates[:len(S.faces)]) > 0.004:
        return f"SHIELDS RECHARGING {min(S.faces) * 100:.0f}", CYAN
    if S.hull < 0.6:
        return f"HULL DAMAGED {S.hull * 100:.0f}", AMBER
    return ("LANDED", GREEN) if S.landed else ("NOMINAL", DIM)


class Changes:
    """Tells whether the panel would look any different from the last time
    it was drawn.

    Values are rounded to what the eye can see; noisy numbers (speed, g)
    refresh five times per second instead of every frame. This is the
    coalescing the overlay requires: redraw from the latest frame at a
    fixed rate, and only when the drawn values change.
    """

    def __init__(self):
        self.last = None
        self.held = None
        self.held_at = -1e9

    def visible(self, S):
        t = S.t
        if t - self.held_at >= 0.2 or t < self.held_at:
            self.held = (
                round(S.speed), round(S.g, 1),
                round(S.boost * 100), round(S.h2 * 100),
            )
            self.held_at = t
        any_fire = any(p["status"] == "UNDER FIRE" for p in S.participants)
        flashing = S.ship and any(
            on_flash and level in ("minor", "major")
            for level, on_flash in S.ann.values()
        )
        hot = (S.ship and S.under_fire) or S.dead or S.disabled
        event = event_line(S)
        signature = (
            S.ship, S.dead, S.name, S.mode, S.in_quantum, S.boost_on,
            S.hit_face, S.hit_face is not None and S.hit_age < 0.35,
            round(S.hull * 100),
            tuple(round(v * 50) for v in S.faces),
            self.held, round(S.health), S.decoy, S.noise,
            status_line(S),
            tuple(alarms(S)) if S.ship else (
                round(S.o2 * 100), round(min(S.hunger, S.thirst))
            ),
            (blink(t, 2.2), blink(t, 2.2, 0.75)) if hot or any_fire or flashing else 0,
            blink(t, 4) if S.under_fire else 0,
            round(pulse(t, 2) * 4) if S.under_fire and any(v <= 0.01 for v in S.faces) else 0,
            (event[0], round(min(1.0, event[2] / 0.25) * 4),
             round(max(0.0, event[2] - 7) * 4)) if event else None,
            str(S.mission),
            tuple(
                (p["handle"], p["ship"],
                 tuple(round(v * 20) for v in p["faces"]),
                 round(p["hull"] * 42), round(p["health"]),
                 p["status"], p["mission"])
                for p in S.participants
            ),
        )
        if signature == self.last:
            return False
        self.last = signature
        return True


# --- drawing --------------------------------------------------------------------

def _compass(c, S, cx, cy):
    """Shield compass around the hull number; health ring on foot."""
    t = S.t
    radius, stroke = 27, 6
    if not S.ship:
        c.arc(cx, cy, radius, 0, 359.9, A(GREEN, 0.15), stroke)
        value = S.health / 100
        if value > 0:
            c.arc(cx, cy, radius, 0, min(359.9, 360 * value), A(hull_color(value)), stroke)
        c.text(cx, cy + 6, f"{S.health:.0f}", 17, A(WHITE if value else RED), "c", 700)
        return

    shields_off = S.nav_shields_off or S.disabled
    if S.n == 4:
        sectors = [(FACE_ANGLE[k], 76, S.faces[k], k) for k in range(4)]
    elif S.n == 1:
        sectors = [(0, 350, S.faces[0], 0)]
    else:
        sectors = []
    for angle, span, level, face_index in sectors:
        hit = S.hit_face == face_index and S.hit_age < 0.35
        c.arc(cx, cy, radius, angle - span / 2, span, A(CYAN, 0.16), stroke)
        if level > 0.01:
            color = WHITE if hit else (DIM if shields_off else level_color(level))
            c.arc(
                cx, cy, radius, angle - span * level / 2, span * level,
                A(color), stroke,
                glow=(5, A(RED if hit else level_color(level), 0.6)),
            )
        else:
            color = A(AMBER, 0.7) if shields_off and not S.under_fire else \
                A(RED, 0.45 + 0.55 * pulse(t, 2))
            segments = 3 if S.n == 4 else 9
            for q in range(segments):
                step = span / segments
                c.arc(cx, cy, radius,
                      angle - span / 2 + (q + 0.22) * step, step * 0.56, color, 3)
        if S.under_fire and (S.hit_face == face_index or S.n == 1):
            bases = [angle] if S.n == 4 else [0, 90, 180, 270]
            for base in bases:
                p0 = polar(cx, cy, 38, base - 8)
                p1 = polar(cx, cy, 33, base)
                p2 = polar(cx, cy, 38, base + 8)
                c.poly([p0, p1, p2], A(RED, 0.95 if blink(t, 4) else 0.5), None, 0, True)

    hull_color_value = (
        RED if S.disabled else (TEXT if S.hull > 0.9 else hull_color(S.hull))
    )
    c.text(cx, cy + 6, f"{S.hull * 100:.0f}", 17, A(hull_color_value), "c", 700)


def _own(c, S):
    """Own ship block: compass, name, mode, speed, bars, alarms, status."""
    t = S.t
    x0 = 82
    x_right = W - 12
    _compass(c, S, 41, 42)
    c.text(x0, 21, S.name if S.ship else "PILOT", 13, A(TEXT), "l", 600)
    if S.ship:
        mode = "QT" if S.in_quantum else (S.mode or "-")
        mode_color = AMBER if S.mode == "NAV" and not S.in_quantum else CYAN
        c.rect(x_right - 31, 10, 31, 14, A(mode_color, 0.16), A(mode_color, 0.75), 1, 2)
        c.text(x_right - 15.5, 21, mode, 11, A(mode_color), "c", 600)
        c.text(
            x_right - 38, 21,
            "--" if S.in_quantum else f"{S.speed:.0f} m/s",
            12, A(AMBER if S.boost_on else TEXT), "r", 600,
        )
        bars = [
            ("HULL", S.hull, hull_color(S.hull)),
            ("BOOST", S.boost, AMBER if S.boost_on or S.boost < 0.3 else CYAN),
            ("H2", S.h2, CYAN if S.h2 > 0.25 else RED),
        ]
    else:
        bars = [
            ("HEALTH", S.health / 100, hull_color(S.health / 100)),
            ("O2", S.o2, CYAN if S.o2 > 0.3 else RED),
            ("FOOD", min(S.hunger, S.thirst) / 100, CYAN),
        ]
    for i, (label, value, color) in enumerate(bars):
        x = x0 + i * 95
        c.text(x, 36, label, 10, A(DIM), "l", 600)
        c.text(x + 86, 36, f"{value * 100:.0f}", 11, A(TEXT), "r", 600)
        c.rect(x, 40, 86, 3, A(color, 0.18))
        if value > 0.005:
            c.rect(x, 40, 86 * min(1, value), 3, A(color))
    x = x0
    if S.ship:
        for name, level, flashing in alarms(S):
            color = AMBER if level == "minor" else RED
            width = 29 if len(name) < 4 else 33
            if x + width > x_right - 92:
                break
            if not flashing or blink(t, 2.2):
                c.rect(x, 49, width, 13, A(color, 0.92), None, 0, 2)
                c.text(x + width / 2, 59, name.upper(), 10, A(DARK), "c", 700)
            else:
                c.rect(x, 49, width, 13, None, A(color, 0.7), 1, 2)
                c.text(x + width / 2, 59, name.upper(), 10, A(color, 0.7), "c", 700)
            x += width + 3
        c.text(
            x_right, 59, f"G {S.g:.1f}   CM {S.decoy}/{S.noise}", 11,
            A(DIM if S.decoy > 8 else AMBER), "r", 600,
        )
    text, color = status_line(S)
    urgent = color == RED
    c.text(
        x0, 77, text, 12.5,
        A(color, 1.0 if not urgent or blink(t, 2.2, 0.75) else 0.55),
        "l", 700 if urgent else 600,
    )


def _mission_text(c, x, y, title, objective, width, size, title_color, objective_color):
    """`title > objective` on one line; the title gives way first when space is short."""
    if not title:
        c.text(x, y, "No mission", size, A(DIM, 0.75), "l", 400)
        return
    separator = "  >  "
    objective_width = c.text_width(objective, size, 400) if objective else 0
    separator_width = c.text_width(separator, size, 400) if objective else 0
    title_max = min(
        c.text_width(title, size, 600),
        max(width * 0.45, width - objective_width - separator_width),
    )
    title = fit(c, title, size, title_max, 600)
    c.text(x, y, title, size, A(title_color), "l", 600)
    if objective:
        x2 = x + c.text_width(title, size, 600)
        c.text(x2, y, separator, size, A(DIM), "l", 400)
        c.text(
            x2 + separator_width, y,
            fit(c, objective, size, width - (x2 - x) - separator_width),
            size, A(objective_color), "l", 400,
        )


def panel(c, S, region=None):
    """Draw the whole panel at the origin; `region` is unused (kept for
    compatibility with the spike's concept signature)."""
    t = S.t
    panel_height = height(S)
    hot = (S.ship and S.under_fire) or S.dead or S.disabled
    edge = RED if hot else CYAN
    edge_alpha = (0.95 if blink(t, 2.2) else 0.45) if hot else 0.4
    cut = 9
    points = [
        (cut, 0.5), (W - 0.5, 0.5), (W - 0.5, panel_height - cut),
        (W - cut, panel_height - 0.5), (0.5, panel_height - 0.5), (0.5, cut),
    ]
    c.poly(
        points, A(DARK, 0.68), A(edge, edge_alpha), 1, True,
        glow=(6, A(RED, 0.55)) if hot and edge_alpha > 0.9 else None,
    )
    _own(c, S)

    # Own mission line.
    y = OWN_H
    c.line(10, y, W - 10, y, A(CYAN, 0.22), 1)
    c.poly(
        [(14, y + 5.5), (18, y + 9.5), (14, y + 13.5), (10, y + 9.5)],
        A(AMBER if S.mission else DIM, 1 if S.mission else 0.6), None, 0, True,
    )
    title = objective = progress = ""
    if S.mission:
        objectives = S.mission["objectives"]
        todo = [o for o in objectives if not o[1]]
        title = S.mission["title"]
        objective = todo[-1][0] if todo else (objectives[-1][0] if objectives else "")
        if objectives:
            done = sum(1 for o in objectives if o[1])
            progress = f"{done}/{S.mission.get('total') or len(objectives)}"
    if progress:
        c.text(W - 12, y + 13.5, progress, 11, A(DIM), "r", 600)
    _mission_text(
        c, 25, y + 13.5, title, objective,
        W - 25 - (40 if progress else 12), 12, AMBER, TEXT,
    )
    y += MISSION_H
    c.line(10, y, W - 10, y, A(CYAN, 0.22), 1)

    # Participant rows.
    for p in S.participants:
        color = STATUS_COLORS.get(p["status"], DIM)
        firing = p["status"] == "UNDER FIRE"
        gone = p["status"] in ("DOWN", "DISABLED")
        if firing:
            c.rect(1, y + 1, W - 2, ROW_H - 1, A(RED, 0.16 if blink(t, 2.2) else 0.06))
        c.circle(
            14, y + 9.5, 3.5,
            A(color, 1 if not firing or blink(t, 2.2) else 0.35),
        )
        c.text(25, y + 13.5, fit(c, p["handle"], 12.5, 92, 600), 12.5,
               A(DIM if gone else TEXT), "l", 600)
        c.text(120, y + 13.5, fit(c, SHORT_SHIPS.get(p["ship"], p["ship"]), 11, 78, 600),
               11, A(DIM), "l", 600)
        if p["ship"]:
            face_count = max(1, len(p["faces"]))
            segment = (84 - 2 * (face_count - 1)) / face_count
            for k in range(face_count):
                value = p["faces"][k] if p["faces"] else 0.0
                x = 200 + k * (segment + 2)
                c.rect(x, y + 5, segment, 4,
                       A(CYAN, 0.18) if value > 0.01 or not (firing or gone)
                       else A(RED, 0.25 + 0.5 * pulse(t, 2)))
                if value > 0.01:
                    c.rect(x, y + 5, segment * value, 4, A(level_color(value)))
            c.rect(200, y + 11, 84, 3, A(GREEN, 0.18))
            c.rect(200, y + 11, 84 * p["hull"], 3, A(hull_color(p["hull"])))
        else:
            c.rect(200, y + 8, 84, 4, A(GREEN, 0.18))
            c.rect(200, y + 8, 84 * p["health"] / 100, 4, A(GREEN))
        c.text(W - 12, y + 13.5, p["status"], 10.5, A(color), "r", 700)
        mission = p["mission"]
        _mission_text(
            c, 25, y + 26,
            mission[0] if mission else "", mission[1] if mission else "",
            W - 37, 11.5, (214, 170, 84), (182, 200, 210),
        )
        y += ROW_H

    # Event line.
    event = event_line(S)
    if event:
        text, color, age = event
        fade = min(1.0, age / 0.25) * (1.0 if age < 7 else 8 - age)
        c.line(10, y + 1, W - 10, y + 1, A(CYAN, 0.22), 1)
        c.rect(10, y + 6, 3, 8, A(color, fade))
        c.text(20, y + 14, fit(c, text, 11.5, W - 34, 600), 11.5, A(color, fade), "l", 600)