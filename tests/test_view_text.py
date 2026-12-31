r"""Tests for the main window's pure helpers (helpers.ui.view_text): the
mission box lines, the clock, the playback line and the time-bar maths.

Run from the project root:  .venv\Scripts\python.exe tests\test_view_text.py

Plan 4, Task 1: the helpers move out of main_frame.py unchanged in
behaviour; the time bar becomes a fraction (0..1) of the capture's length.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    # The playback line carries the x sign; a redirected Windows console
    # encodes cp1252 and would raise on other symbols.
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


try:
    from helpers.ui.view_text import (
        format_clock,
        fraction_seconds,
        mission_lines,
        mission_progress,
        playback_text,
        select_mission,
        slider_fraction,
    )
except ImportError as exc:
    check("helpers.ui.view_text imports with every helper", False, f"{type(exc).__name__}: {exc}")
    finish()

check("helpers.ui.view_text imports with every helper", True)


def safe(fn, *args, **kwargs):
    """The helper's result, or the exception it raised (so a check fails
    with a reason instead of the script stopping)."""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # a check reports it
        return exc


# 1. The mission box ------------------------------------------------------------

telemetry_mission = {
    "title": "A Chance to Impress",
    "objectives": [("done", True)] * 3 + [("Go to Glaciem Ring", False)],
    "total": 4,
}
got = safe(mission_lines, telemetry_mission)
check("completed placeholders collapse to one count line",
      got == ["3 done", "[ ] Go to Glaciem Ring"], got)
got = safe(mission_lines, {"title": "T", "objectives": [("A", True), ("B", False)]}, detailed=True)
check("detailed list keeps every real text", got == ["[x] A", "[ ] B"], got)
check("no mission, no lines", safe(mission_lines, None) == [] and safe(mission_lines, {}) == [],
      (safe(mission_lines, None), safe(mission_lines, {})))
got = safe(mission_lines, {"objectives": [("Go", False)]})
check("open only", got == ["[ ] Go"], got)
got = safe(mission_progress, {"objectives": [("done", True)] * 3 + [("Go", False)], "total": 5})
check("progress uses the game total for telemetry missions", got == "3/5", got)
got = safe(mission_progress, {"objectives": [("a", True), ("b", False)]}, detailed=True)
check("progress uses the list length for detailed log missions", got == "1/2", got)
check("no mission, no progress", safe(mission_progress, None) == "", safe(mission_progress, None))

log_mission = {"title": "Cease and Desist", "objectives": [("A", True), ("B", False)]}
telemetry_same = {"title": "Cease and Desist", "objectives": [("done", True), ("B", False)], "total": 2}
telemetry_other = {"title": "Other Contract", "objectives": [("done", True)], "total": 1}
got = safe(select_mission, log_mission, None)
check("the log mission shows when telemetry has nothing", got == (log_mission, True), got)
got = safe(select_mission, log_mission, telemetry_same)
check("same title: the log list wins", got == (log_mission, True), got)
got = safe(select_mission, log_mission, telemetry_other)
check("disagreeing titles: the tracked contract wins", got == (telemetry_other, False), got)
got = safe(select_mission, None, telemetry_same)
check("no log: telemetry", got == (telemetry_same, False), got)
got = safe(select_mission, None, None)
check("nothing: no mission", got == (None, False), got)

# 2. The clock and the playback line ------------------------------------------------

check("the clock shows minutes and seconds",
      safe(format_clock, 0) == "0:00" and safe(format_clock, 83) == "1:23",
      (safe(format_clock, 0), safe(format_clock, 83)))
check("the clock shows hours past one hour", safe(format_clock, 3725) == "1:02:05", safe(format_clock, 3725))
check("the clock never goes negative", safe(format_clock, -4) == "0:00", safe(format_clock, -4))

STATUS = {"state": "playing", "file": "a.jsonl", "position_s": 83.0, "duration_s": 1308.0, "speed": 1.0, "ended": False}
got = safe(playback_text, STATUS)
check("the playback line names the file and the time", got == "a.jsonl  1:23 / 21:48", got)
got = safe(playback_text, dict(STATUS, state="paused", speed=2.0))
check("it adds the speed when it is not 1x, and the pause", got == "a.jsonl  1:23 / 21:48  2\u00d7  paused", got)
got = safe(playback_text, dict(STATUS, state="paused", ended=True))
check("it says when the capture ended", isinstance(got, str) and got.endswith("  ended"), got)

# 3. The time bar as a fraction of the capture ------------------------------------------


def close_to(value, expected):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and abs(value - expected) < 1e-9)


got = safe(slider_fraction, 30, 120)
check("the time bar is the position over the duration", close_to(got, 0.25), got)
got = safe(slider_fraction, 45.0, 180.0)
check("the time bar takes float seconds", close_to(got, 0.25), got)
got = safe(slider_fraction, 120, 120)
check("the end of the capture is the end of the bar", close_to(got, 1.0), got)
got = safe(slider_fraction, 0, 120)
check("the start of the capture is the start of the bar", close_to(got, 0.0), got)
got = safe(slider_fraction, 30, 0)
check("a capture of no length puts the bar at 0", close_to(got, 0.0), got)
got = safe(slider_fraction, 0, 0)
check("nothing over nothing is 0, not a division error", close_to(got, 0.0), got)
got = safe(slider_fraction, 200, 120)
check("a position past the end stays at 1 (clamped)", close_to(got, 1.0), got)
got = safe(slider_fraction, -5, 120)
check("a position before the start stays at 0 (clamped)", close_to(got, 0.0), got)

got = safe(fraction_seconds, 0.25, 120)
check("a fraction of the bar maps back to seconds", close_to(got, 30.0), got)
got = safe(fraction_seconds, 0.5, 120.0)
check("half the bar is half the capture", close_to(got, 60.0), got)
got = safe(fraction_seconds, 1.0, 1308.0)
check("the whole bar is the whole capture", close_to(got, 1308.0), got)
got = safe(fraction_seconds, 0.0, 1308.0)
check("the start of the bar is second 0", close_to(got, 0.0), got)
got = safe(fraction_seconds, 0.5, 0)
check("a capture of no length maps every fraction to 0 seconds", close_to(got, 0.0), got)
fraction = safe(slider_fraction, 83.0, 1308.0)
back = safe(fraction_seconds, fraction, 1308.0) if isinstance(fraction, (int, float)) else fraction
check("position -> fraction -> seconds gives the position back", close_to(back, 83.0), back)

# One v in the version (2026-12-21, user: "en el título de la ventana se ve vv0.1.2").
# version.VERSION already starts with v (v0.1.2-a70692e-quartz).
try:
    from helpers.ui.view_text import version_label
except ImportError as exc:
    check("version_label imports", False, f"{type(exc).__name__}: {exc}")
else:
    labels = [version_label(text) for text in ("v0.1.2-a70692e-quartz", "1.2.3", "V1.2.3", "")]
    check("the version with exactly one leading v, an empty one stays empty",
          labels == ["v0.1.2-a70692e-quartz", "v1.2.3", "v1.2.3", ""], labels)
    from helpers.ui.view_text import change_text
    said = [change_text(text) for text in ("77aa048: What the review found", "1d9a3aa: LOCATIONS: a page", "The spots: without a number", "77aa048: ", "")]
    check("what a commit says, without its number", said == ["What the review found", "LOCATIONS: a page", "The spots: without a number", "77aa048: ", ""], said)

# Zero setup (2026-12-25): the app turns the game's telemetry on by itself and says so
# in a tray balloon ("sola, avisando").
try:
    from helpers.core.game_cfg import NOT_TEXT, UNREADABLE, UNWRITABLE
    from helpers.ui.view_text import setup_balloon
except ImportError as exc:
    check("setup_balloon imports", False, f"{type(exc).__name__}: {exc}")
else:
    got = setup_balloon({"kind": "on", "names": ["LIVE", "PTU"]})
    check("balloon: switched on, with the installs", got == (
        "Game telemetry is on", "LIVE, PTU: it works from your next game start (lines added to USER.cfg)."), got)
    got = setup_balloon({"kind": "failed", "name": "LIVE", "reason": UNWRITABLE})
    check("balloon: left as it was, why, and how to do it by hand", got == (
        "Game telemetry could not be switched on",
        "LIVE: its USER.cfg could not be written: read-only, or in use. If the overlay gets no data, switch it on "
        "in the game: Options > Comms, FOIP, VR & Head Tracking > Game Telemetry."), got)
    got = [setup_balloon(notice) for notice in ({"kind": "installs", "names": ["LIVE"]}, {"kind": "passphrase"},
                                                {"kind": "new"}, {})]
    check("no balloon for a folder learned, another passphrase or a notice it does not know", got == [None] * 4, got)
    longest = [setup_balloon({"kind": "on", "names": ["LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX"]})] + [
        setup_balloon({"kind": "failed", "name": "TECH-PREVIEW", "reason": reason})
        for reason in (UNREADABLE, NOT_TEXT, UNWRITABLE)]
    check("every balloon fits what Windows shows: 63 characters of title and 255 of text",
          all(len(title) <= 63 and len(text) <= 255 for title, text in longest), [len(text) for _title, text in longest])

finish()
