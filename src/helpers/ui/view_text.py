"""The main window's pure view helpers: the mission box lines, the clock,
the playback line, the time-bar maths, the version label, the balloons of
the game setup and what GROUPS says of a group made for orders.

Moved out of main_frame.py unchanged in behaviour (plan 4, Task 1): every
helper here is a plain function over dicts and numbers — no wx, no bus, no
window — so the new window and its tests use them without a frame. The time
bar is a fraction (0..1) of the capture's length: slider_fraction turns a
position into the fraction the bar shows, fraction_seconds turns the
fraction back into seconds.
"""

import re


def version_label(version: str) -> str:
    """The version with exactly one leading v: version.VERSION already has one
    (v0.1.2-a70692e-quartz), a bare "1.2.3" gets it; an empty version stays empty."""
    bare = (version or "").strip()
    if bare[:1] in ("v", "V"):
        bare = bare[1:]
    return f"v{bare}" if bare else ""


def change_text(commit: str) -> str:
    """What a commit says, of "77aa048: What the review found" (version.COMMIT_MESSAGES): without its number."""
    number, _, words = commit.partition(": ")
    return words if words and re.fullmatch(r"[0-9a-f]{7,40}", number) else commit


# Where the player finds the switch when the app could not turn it on.
BY_HAND = ("If the overlay gets no data, switch it on in the game: "
           "Options > Comms, FOIP, VR & Head Tracking > Game Telemetry.")


def setup_balloon(notice: dict):
    """(title, text) of the balloon for a notice of helpers.services.game_setup,
    or None for one that needs none. Windows shows 63 characters of the title
    and 255 of the text."""
    kind = notice.get("kind")
    if kind == "on":
        return ("Game telemetry is on",
                f"{', '.join(notice['names'])}: it works from your next game start (lines added to USER.cfg).")
    if kind == "failed":
        return "Game telemetry could not be switched on", f"{notice['name']}: {notice['reason']}. {BY_HAND}"
    return None


def join_question(name: str, keys: str) -> tuple:
    """(title, text) of what is asked before joining a group for orders; `keys` is what
    stops them, "" when no key does."""
    return (f"Join {name}?",
            "This group takes orders: while you follow it, what its creator presses in ACTIONS is done in your game by "
            "itself. Emotes, lights, landing gear and all the rest, but never self destruct, eject, the emergency exit or "
            f"dropping your cargo.\n\n{keys or 'The button in GROUPS'} stops it, and follows again.")


def orders_text(state) -> str:
    """What YOUR GROUP says of its orders, from the desk's state (helpers.services.orders_desk);
    "" for a group that takes none."""
    if state.role == "creator":
        return "Your ACTIONS are done in everybody's game."
    if state.role != "member":
        return ""
    if not state.following:
        return "You do not follow its orders now."
    number = "" if state.place is None else f" You are {state.place + 1} of {state.count}."
    return f"Its creator's orders are done in your game by themselves.{number}"


def mission_lines(mission, detailed=False):
    """The mission box lines, as plain strings.

    Telemetry encodes completed objectives as placeholder entries (the
    overlay only counts them); as text they would render as one identical
    "[x] done" line per completed objective, so without the detailed list
    they collapse to a single count line. With the Game.log objective list
    (detailed) every objective keeps its real text and its done mark.
    """
    if not mission:
        return []
    objectives = mission.get("objectives") or []
    if detailed:
        return [("[x] " if done else "[ ] ") + text for text, done in objectives]
    done = [text for text, flag in objectives if flag]
    lines = [f"{len(done)} done"] if done else []
    lines.extend("[ ] " + text for text, flag in objectives if not flag)
    return lines


def select_mission(log_mission, telemetry_mission):
    """(mission, detailed) for the mission box.

    The Game.log tracker follows the last accepted contract and telemetry
    the tracked one; when both exist and their titles disagree, the
    tracked contract wins. Without telemetry the log mission is what
    there is, so it shows: the box must not wipe it just because
    telemetry is off, and the wipe itself happens only on positive
    evidence that the tracked contract ended.
    """
    if log_mission is None:
        return telemetry_mission, False
    if telemetry_mission is not None:
        if log_mission.get("title") != telemetry_mission.get("title"):
            return telemetry_mission, False
        return log_mission, True
    return log_mission, True


def mission_progress(mission, detailed=False):
    """`done/total` for the mission box.

    Telemetry entries are N done placeholders plus at most the current
    objective, so the denominator is the game's objectives_total when it
    is known; the detailed Game.log list has no total field and uses its
    length.
    """
    if not mission:
        return ""
    entries = mission.get("objectives") or []
    done = sum(1 for _text, flag in entries if flag)
    total = len(entries) if detailed else (mission.get("total") or len(entries))
    return f"{done}/{total}"


def format_clock(seconds) -> str:
    """m:ss, or h:mm:ss past one hour."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def slider_fraction(position, duration) -> float:
    """The time bar's value for a position in a capture of `duration` seconds,
    as a fraction of the bar: 0..1, clamped, and 0 when the capture has no
    length (nothing over nothing is 0, not a division error)."""
    if duration <= 0:
        return 0.0
    return max(0.0, min(1.0, position / duration))


def fraction_seconds(value, duration) -> float:
    """The position in seconds the time bar's fraction stands for; a capture
    of no length maps every fraction to 0 seconds."""
    if duration <= 0:
        return 0.0
    return value * duration


def playback_text(status) -> str:
    """The playback line: file, position / duration, the speed when it is not
    1x, and whether the capture is paused or ended."""
    text = (f"{status.get('file') or '?'}  {format_clock(status.get('position_s') or 0)}"
            f" / {format_clock(status.get('duration_s') or 0)}")
    speed = float(status.get("speed") or 1.0)
    if speed != 1:
        text += f"  {speed:g}\u00d7"
    if status.get("ended"):
        text += "  ended"
    elif status.get("state") == "paused":
        text += "  paused"
    return text
