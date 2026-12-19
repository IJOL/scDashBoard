"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 1
RELEASE = 1
MATURITY = "quartz"
PATCH = "8ba63b5"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "8ba63b5: Fix the final review findings of the exe, build and updater piece",
    "b37e27b: Add the release script, the icon, the exe self-test and the build-on-tag workflow",
    "4c3d794: Add the in-app updater: find, download and stage a release, then swap the exe safely",
    "19f3f89: Read the template from the exe bundle and keep config.json next to the exe",
    "c819bc9: Adopt SCLogAnalyzer's version format and add the pure versioning functions",
    "1782d56: Design and plan the exe, build, versioning and updater piece",
    "67d9b78: Parse the real projects api-keys output: the list sits under \"keys\"",
    "2d30423: Fix the final review findings of the Supabase shared configuration",
    "387ca71: Add the Supabase project, the read-only config table and the idempotent install script",
    "fb0b092: Fetch the group settings from Supabase at the start of every realtime session",
    "d28f356: Add the shared configuration layer: five group keys that win over local values, cached locally",
    "51aeb81: Accept publishable Supabase keys: pin supabase 2.34.3 and resolve the project URL",
    "ca60581: Plan piece 1 and adapt its design to publishable Supabase keys",
    "671c6d2: Add the design of the Supabase shared configuration and install script",
    "0abaa9e: Keep one backup per edited game file instead of none",
    "0300e37: Stop listing user.cfg backups in the docs",
    "b8d3680: Record that the PTU user.cfg workarounds were removed",
    "0cab64a: Drop the GRPC_CLIENT_SERVER_ENABLED env var from the docs",
    "64a70d4: Keep game install paths only in the configuration and pick LIVE or PTU automatically",
    "0099d54: Move review item 41 into revision.md as fixed",
    "5c95154: Seed the first replayed frame with the contract details seen before the offset (review item 41)",
    "cb8322d: Add --start-seconds to the replay server to skip menu and loading frames",
    "37458a1: Move review item 40 into revision.md as fixed",
    "acbd6b5: Test the overlay timer through its real call path: _Tick.Notify with no arguments (review item 40)",
    "a5f0a6c: Create static box children under their wx.StaticBox to silence wx warnings",
    "f15b891: Make the overlay tick callable without an event argument (ownerless _Tick calls it with none)",
    "cdd5f50: Record review item 39 and the reviewer confirmations in revision.md",
    "712b265: Resolve the recorder passphrase through the game profile like the app does (review item 39)",
    "7125cc3: Mark the live-window task DONE and record item 38 plus the window closure in revision.md",
    "c321d04: Make wreck killers readable: debris collapses, collision reads as crash, no entity names in event lines (review item 38)",
    "d63a475: Move review items 31-37 into revision.md as resolved",
    "cb576c9: Narrow the live-window task to the basalt stack after the user's decision",
    "39a72a8: Flush the recorder at least every second so a kill stop loses no tail (review item 37)",
    "8dba7df: Read the telemetry passphrase from the game profile, env var as override, re-read on UNAUTHENTICATED (review item 35)",
    "d5489ff: Record the first live capture facts: anonymized real wreck fixtures and the measured debug/shard answers (review items 31, 32)",
    "913ef76: Add REVIEWER-TASK.md: the first live window delegated to the reviewer, user-authorized",
    "c96aecd: Move review item 30 into revision.md as fixed",
    "bd34f96: Treat a frame without the actor sub-frame as unknown, not contract ended (review item 30)",
    "8c9e45a: Move review items 28-29 into revision.md as fixed",
    "d0ffc47: Fix review items 28-29: the mission box keeps the log mission without telemetry and prefers the tracked contract on disagreement",
    "14adf03: Move review items 22-27 into revision.md as fixed",
    "4e9aa57: Add the targeted-edit rule for review-inbox.md after the lost findings incident (review item 25)",
    "2efa1f7: Keep the shard cache across frames without player name (review item 27)",
    "a2becda: Use the game's objectives total for mission progress (review item 26)",
    "8baa257: Main window mission box prefers the Game.log objective list, telemetry as fallback",
    "90019a8: Parse mission notifications from Game.log with re-notification dedup and publish the mission snapshot",
    "152f0e8: Cache the shard within a session and clear it on session change (review item 24)",
    "e98a557: Collapse completed objective placeholders to one count line in the mission box (review item 22)",
    "b7771a6: Move message bus channel names to helpers/core/channels.py (review item 23)",
    "d55c9bb: Broadcast the shard with each player state (GameDebugInfo, needs Debug Info on)",
    "e53be89: Record the evidence caveat and move review items 18-21 into revision.md",
    "d450b2c: Add tests for startup priming, bad lines, cp1252 decoding, restart detection and crash-not-kill",
    "11f3270: Fix review items 19 and 21: ownership checked before kill, and the evidence caveat recorded in the docstring",
    "29567d3: Fix review items 18 and 20: startup priming without replay, per-line error recovery, cp1252 fallback, head-line rotation detection",
    "e5b5473: Document the main window mission tracker and participants list",
    "676018f: Add MissionCache revision-gating tests",
    "380af7f: Add mission tracker and participants list to the main window, sharing the revision-gated MissionCache",
    "a605e23: Add dependency-free Game.log residual tests with anonymized verified shapes",
    "920cc42: Wire Game.log events into the overlay event line, configuration and docs",
    "2ac965b: Add Game.log residual analyzer: patterns verified against 5.0 PTU logs and a tailing service",
    "fc4ad56: Move review items 14-17 into revision.md as fixed",
    "d21d133: Add peer-silence test and replace the real key fragment in the fixture with fake values (items 14, 17)",
    "1009991: Fix review items 14-16: presence-gated peer silence, clean session close via realtime.close(), backoff reset after connected sessions",
    "fffa71f: Add dependency-free realtime payload tests",
    "3dddcd8: Wire realtime participants into the overlay, configuration and README",
    "35d3fed: Add Supabase realtime bridge: payload shaping and a broadcast/presence session thread ported from SCLogAnalyzer",
    "3ac8b56: Move review item 8 into revision.md: outdated by user decision, verified against SDK docs",
    "bb5d198: Update HANDOVER section 7 machine setup: verified SDK config paths and CVar table",
    "959427c: Move review item 7 into revision.md: resolved by user decision, capture deleted",
    "4bf8490: Correct HANDOVER section 11: the 2026-11-22 capture was deleted by user decision, nothing migrates",
    "57d47e5: Track REVIEW-PROTOCOL.md; point HANDOVER sections 4 and 9 at it",
    "2ab3053: Track review items 10-13 as fixed in cea7271 and 90fb354",
    "90fb354: Fix review item 13: Win32/GDI argtypes, DIB cleanup on destroy, CreateDIBSection check, vehicle display name preference",
    "cea7271: Fix review items 10-12: ownerless overlay timer, per-frame tracking with sequence dedupe, stale-data hide; primary display for placement",
    "68e13fb: Add dependency-free overlay tests: state mapping, coalescing, geometry and a headless GDI+ smoke test",
    "3753727: Wire the overlay into the app entry point and configuration",
    "b0a5efc: Add in-game overlay: native layered window, direct GDI+ canvas, approved compact panel and telemetry state model",
    "1057aef: Move review item 9 into revision.md and mark it fixed in 30dda95",
    "30dda95: Mention review-inbox.md in HANDOVER section 9, gitignore it, drop stale commit count from section 5",
    "5379a60: Add HANDOVER.md for the deepseek-harness transition",
    "f1a033d: Track revision.md; mark review items 1-6 fixed",
    "143af1b: Fix review item 6: clamp no-data floats before ParseDict in the replay server",
    "f70318e: Fix review item 5: cancel the open telemetry stream in stop()",
    "59c58fa: Fix review item 4: treat the game's FLT_MAX no-data floats as missing",
    "70514cd: Fix review item 3: key GAME_STATES and LOCOMOTION by enum names",
    "c82cfa6: Fix review item 2: set per-monitor V2 DPI awareness through user32",
    "cd6beaf: Fix review item 1: boost lives in VehicleFlightInstruments, not VehicleFlight",
    "db10e3f: Add record/replay tools for development without the game",
    "3c1d1c5: Add scDashBoard scaffold: wx main window, telemetry client, message bus",
]
