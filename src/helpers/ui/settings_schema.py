"""What the template cannot say about each setting.

The SETTINGS tab is generated from src/config.json.template: the template
says which settings exist and their defaults, and this sidecar adds the human
side of each key: its label, help line, kind, choices, range, and whether it
is advanced or hidden. A key the template gains without an entry here still
appears (settings_model infers its kind and files it under ADVANCED), so a
new setting never needs UI code.

`Field.section` is empty for every key today: a key goes to the section of
its template group (GROUP_SECTIONS). Set it only to move a key elsewhere.
"""

from dataclasses import dataclass

from ..core.game_cfg import usable_passphrase
from ..overlay.place import STEPS
from ..realtime.connection import usable_address, usable_key

KINDS = ("bool", "choice", "path", "secret", "text", "int", "float", "key")

# The five Star Citizen channels, in the template's order (user decision,
# 2026-12-19): each has an optional install folder, empty when not installed.
CHANNELS = ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX")

APPLICATION = "APPLICATION"
KEYS = "KEYS"
GAME = "GAME"
OVERLAY = "OVERLAY"
WEB_PANEL = "WEB PANEL"
TELEMETRY = "TELEMETRY AND GAME.LOG"
GROUP = "GROUP (REALTIME)"
SECTIONS = (APPLICATION, KEYS, GAME, OVERLAY, WEB_PANEL, TELEMETRY, GROUP)

# A template group's section; a group not listed here goes to APPLICATION.
GROUP_SECTIONS = {
    "keys": KEYS,
    "game": GAME,
    "overlay": OVERLAY,
    "web": WEB_PANEL,
    "telemetry": TELEMETRY,
    "gamelog": TELEMETRY,
    "realtime": GROUP,
    "ui": APPLICATION,
}


@dataclass(frozen=True)
class Field:
    """One setting's human side. An empty `kind` is inferred from the
    template value; `minimum` and `maximum` bound an int or a float; `accepts`
    says whether a typed text will do (an empty one always does), and `refusal`
    is the message when it does not; `unit` is written after each choice."""

    label: str
    help: str = ""
    section: str = ""
    kind: str = ""
    choices: tuple = ()
    minimum: object = None
    maximum: object = None
    advanced: bool = False
    hidden: bool = False
    accepts: object = None
    refusal: str = ""
    unit: str = ""


def _install(channel):
    return Field(f"{channel} folder", "The folder that holds this channel's Game.log. scDashBoard fills it when it "
                                      "finds the game; empty means not found.", kind="path")


SCHEMA = {
    # GAME
    "game.environment": Field(
        "Game in use", "AUTO follows the newest Game.log among the installed channels.", kind="choice"),
    **{f"game.installs.{channel}": _install(channel) for channel in CHANNELS},

    # WEB PANEL
    "web.enabled": Field(
        "Web panel", "A panel for a phone, a tablet or a touch screen of your home network. Windows may ask once: allow it on "
                     "private networks.", kind="bool"),
    "web.actions": Field("Buttons act on the game", "Off, the panel only shows.", kind="bool"),
    "web.port": Field("Port", "The number at the end of the address.", kind="int", minimum=1024, maximum=65535, advanced=True),
    "keys.window": Field("This window", "Opens it over the game, and puts it away.", kind="key"),
    "keys.overlay": Field("Overlay", "Shows and hides it.", kind="key"),
    "keys.panel": Field("Web panel", "Opens it on the screen that you chose for it and closes it, or else opens it in your browser.", kind="key"),
    "keys.save_spot": Field("Save this spot", "On a planet: writes /showlocation in the game's chat, once, and keeps where you are.", kind="key"),
    "keys.locate": Field("Locate me", "Writes /showlocation in the game's chat, once: the map shows you there, and how to go back to a saved spot.", kind="key"),
    "web.screen": Field("Touch screen", "The screen of this PC where the panel opens.", hidden=True),  # with rows of their own: web_section.py
    "web.mouse_out": Field("Lock the mouse out", "The pointer cannot enter that screen.", hidden=True),
    "web.code": Field("Code", "What a device is asked once.", hidden=True),
    "web.layouts": Field("My panel", "What each device has on the page that it arranges.", hidden=True),
    "web.secret": Field("Secret", "What the devices that are in are known by.", hidden=True),

    # OVERLAY
    "overlay.enabled": Field(
        "Show the overlay", "The panel over the game; the tray menu switches it too.", kind="bool"),
    "overlay.compact": Field(
        "Compact layout", "The half-width panel; holding Alt+Shift over the overlay shows a button for it.",
        kind="bool"),
    "overlay.position": Field(
        "Position", "auto (bottom right), or the place of the corner that holds it; hold Alt+Shift and drag the overlay to move it.",
        kind="text"),
    "overlay.mode": Field(
        "Mode", "PVE shows everybody's missions; PVP how their ships and people are holding up. "
                "Alt+Shift over the overlay shows a button for it.", kind="choice", choices=("pve", "pvp")),
    "overlay.zoom": Field(
        "Zoom", "How large the overlay is drawn. Alt+Shift over it shows \u2212 and + for it; what does not fit the "
                "screen is drawn as large as it does.", kind="choice", choices=STEPS, unit="\u00d7"),
    "overlay.chat_key": Field(
        "Chat key", "With Alt+Shift it opens a line to write to your group. The game does not get your keys until Enter or Esc.",
        kind="choice", choices=("home", "end", "insert", "delete", "pageup", "pagedown", "off")),
    "overlay.orders_key": Field(
        "Orders key", "With Alt+Shift it stops or follows the orders of your group.",
        kind="choice", choices=("home", "end", "insert", "delete", "pageup", "pagedown", "off")),
    "overlay.map_key": Field(
        "Map key", "With Alt+Shift it opens and closes the map of the planet, under the pilots.",
        kind="choice", choices=("home", "end", "insert", "delete", "pageup", "pagedown", "off")),
    "overlay.map": Field("Map", "Whether the map is open.", hidden=True),
    "overlay.point": Field(
        "Find me with /showlocation", "Typed in the game's chat, it leaves your exact spot on the clipboard, and the map shows it. "
                                      "What you copy in other programs is not looked at, and the group does not get your spot.", kind="bool"),
    "overlay.refresh_hz": Field(
        "Refresh rate (Hz)", "How many times a second the overlay redraws at most, unless you move it or write on it. "
                             "Below 5 a quick chat key may be missed.", kind="int",
        minimum=1, maximum=30, advanced=True),
    "overlay.balance": Field(
        "Show my balance", "Your money, among the figures of the overlay when you are on foot. It is never sent to the group.",
        kind="bool"),

    # TELEMETRY AND GAME.LOG
    "telemetry.auto_connect": Field(
        "Read the game's telemetry", "Connects to the game on this PC; the game needs its telemetry on.",
        kind="bool"),
    "telemetry.auto_enable": Field(
        "Turn the game's telemetry on", "Keeps the game's telemetry lines (data, shard, actions) in its USER.cfg; "
                                        "they work from its next start. Off takes them out.", kind="bool"),
    "telemetry.money": Field(
        "Write down my money", "Every change of your balance, with its moment, in money.csv on this PC. It is never sent.", kind="bool"),
    "telemetry.passphrase": Field(
        "Telemetry passphrase", "The game and its telemetry programs share it; scDashBoard writes it in USER.cfg. "
                                "A change works from the next game start.", kind="secret", accepts=usable_passphrase,
        refusal="Letters and digits, with single hyphens between them; 128 at most."),
    "telemetry.target": Field(
        "Telemetry address", "The game's telemetry service, host:port.", kind="text", advanced=True),
    "telemetry.passphrase_env": Field(
        "Passphrase variable", "An environment variable that goes before the passphrase the game has.",
        kind="text", advanced=True),
    "gamelog.enabled": Field(
        "Read the Game.log", "Kills, ship losses, hangars and the mission's objectives from the game's log.",
        kind="bool"),
    "gamelog.poll_interval_s": Field(
        "Game.log read interval (s)", "How often the log is read for new lines.", kind="float",
        minimum=0.1, maximum=10, advanced=True),

    # GROUP (REALTIME)
    "realtime.enabled": Field(
        "Share with the group", "Sends your state, your ship's, your mission and its place, location, shard, tags, "
                                "chat and meetings to the group, and shows theirs.", kind="bool"),
    "realtime.server_url": Field(
        "Server", "The address of the group's server, https://...", kind="text", accepts=usable_address,
        refusal="An address like https://name.example.dev, and nothing after it."),
    "realtime.server_key": Field(
        "Key", "The key that opens it, scd_...", kind="secret", accepts=usable_key,
        refusal="scd_ and 43 characters more: copy it whole."),
    "realtime.username": Field(
        "Name in the group", "Shown to the others until the game tells the app your handle.", kind="text"),
    "realtime.channel": Field("Channel", "The group's realtime channel.", kind="text"),
    "realtime.event": Field("Event", "The broadcast event the group sends and listens to.", kind="text"),
    "realtime.broadcast_interval_s": Field(
        "Broadcast interval (s)", "The least time between two states of yours.",
        kind="float", minimum=0.2, maximum=10),
    "realtime.heartbeat_interval_s": Field(
        "Heartbeat interval (s)", "How often your presence is renewed.", kind="int", minimum=5, maximum=300),
    "realtime.stale_after_s": Field(
        "Stale after (s)", "A pilot silent for this long leaves the table.", kind="int", minimum=10, maximum=3600),
    # The group this PC is in and its member id: kept by the GROUPS tab, never shown.
    "realtime.group": Field("Group", "The group this PC is in.", hidden=True),
    "realtime.member_id": Field("Member id", "This install's id for the group counts.", hidden=True),
    "realtime.owned": Field("Owned groups", "The owner tokens of the groups this PC created.", hidden=True),
    "realtime.wings": Field("Wings", "Who is in each wing of the group that this PC leads.", hidden=True),
    "realtime.orders": Field("Groups for orders", "The keys and the numbers of the ones this PC created.", hidden=True),

    # The ACTIONS tab's own choices, kept there and never shown here.
    "actions.favourites": Field("Favourite actions", "The game's names of the actions marked.", hidden=True),
    "actions.hold_ms": Field("Hold lengths", "How long HOLD holds each action.", hidden=True),

    # APPLICATION (the app's own state, never shown)
    "ui.window": Field("Window", "The window's place and size, as the app last left it.", hidden=True),
}
