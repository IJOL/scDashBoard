"""Message bus channel names.

One module so producers and consumers do not import each other's module
just for a constant (review item 23): the main window used to import the
realtime bridge only to learn the participants channel name.
"""

# Telemetry service: frames and connection lifecycle.
FRAME_CHANNEL = "telemetry.frame"
STATUS_CHANNEL = "telemetry.status"

# Realtime bridge: participant rows and connection lifecycle.
PARTICIPANTS_CHANNEL = "realtime.participants"
REALTIME_STATUS_CHANNEL = "realtime.status"

# Group chat (helpers.realtime.chat): one message per pilot a second.
CHAT_CHANNEL = "realtime.chat"

# The orders of a group's creator (helpers.services.orders_desk): a DeskState when it changes.
ORDERS_CHANNEL = "orders.state"

# Game.log residual analyzer: events and the mission snapshot.
GAMELOG_CHANNEL = "gamelog.event"
GAMELOG_MISSION_CHANNEL = "gamelog.mission"

# Capture player (helpers.services.capture): playing, paused, stopped,
# position and speed of the capture being replayed into FRAME_CHANNEL.
PLAYBACK_CHANNEL = "playback.status"

# Zero setup (helpers.services.game_setup): installs learned, another passphrase
# in SETTINGS, and the game's telemetry switched on or not.
GAME_SETUP_CHANNEL = "game.setup"

# The atlas of the game in use (helpers.services.atlas_keeper): being made, ready, failed.
ATLAS_CHANNEL = "atlas.state"

# The player's exact spot, from the game's /showlocation (helpers.services.point_watcher).
POINT_CHANNEL = "point.reading"
