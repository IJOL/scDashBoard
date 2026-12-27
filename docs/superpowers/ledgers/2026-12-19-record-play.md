# SDD ledger — plan: scDashBoard-worktrees/record-play/docs/superpowers/plans/2026-12-19-record-play.md
Spec: docs/superpowers/specs/2026-12-19-record-play-design.md (read)

Pre-flight (shared interfaces):
- T1 -> T2: capture module (load/seed/first_in_game, CaptureRecorder, CapturePlayer, REPLAY_KEY, PLAYBACK_CHANNEL). T2 adds the controller on top. Match.
- T2 -> T3: CaptureController(record, stop_recording, play, stop_playback, recording, playing) + player controls (pause, resume, set_speed, seek). T3 consumes these. Match.
Task 1: Ruling: the shared load_capture skips broken JSON lines and records without a numeric t (the tool used to raise on them) — an app recording cut by a crash ends with a half-written line and must still play — cost if wrong: a damaged capture plays without its broken lines instead of failing loudly.
Task 1: complete (commits edb92d8..68524f2, tests: bash -c 'for f in tests/test_*.py; do scDashBoard/.venv/Scripts/python.exe -B "$f" > /dev/null 2>&1 || { echo "FAILED: $f"; exit 1; }; done; echo "all 16 test files: FAILURES none"' → all 16 test files: FAILURES none)
Task 2: Ruling: Play ends a recording in progress instead of refusing — the spec only says recording is off while a capture plays, and a recorder ignores replayed frames anyway — cost if wrong: pressing Play closes the current recording.
Task 2: Ruling: the overlay holds a replay while its capture plays, not only while paused (the plan said paused) — a gap in a capture (loading, a stall) is not the game going quiet, and the telemetry status would read "stopped" — cost if wrong: if the player thread died silently, its last frame stays on screen until Stop.
Task 2: Ruling: the bridge never takes the presence handle from a replayed frame (not in the plan) — a capture's player_name is whoever recorded it, and a session that reconnects during playback would join under that name — cost if wrong: a reconnect during playback waits for live data or joins with realtime.username after FIRST_FRAME_WAIT_S.
Task 2: Ruling: the pause is drawn as two bars, not the "❚❚" glyph of the plan — GDI+ DrawString does not fall back to a symbol font, so the glyph may draw as boxes — cost if wrong: none.
Task 2: complete (commits 9f4518f..8063a89, tests: bash -c 'for f in tests/test_*.py; do scDashBoard/.venv/Scripts/python.exe -B "$f" > /dev/null 2>&1 || { echo "FAILED: $f"; exit 1; }; done; echo "all 17 test files: FAILURES none"' → all 17 test files: FAILURES none)
Task 3: Ruling: CaptureController.close() (not in the plan) ends a recording and a playback on exit without restarting the live client — stop_playback would restart it on the way out — cost if wrong: none.
Task 3: Ruling: at the end of a capture Resume is off until the time bar seeks back — the player refuses resume at the end (Task 1) and a seek clears the end — cost if wrong: one drag to replay a capture.
Task 3: Ruling: the pause button reads "Pause" / "▶ Resume" instead of "❚❚" — cost if wrong: none.
Task 3: Ruling: test_main_window's check() escapes non-ASCII when printing — the labels carry ●/▶/× and a redirected cp1252 console raised UnicodeEncodeError on them — cost if wrong: none.
Task 3: complete (commits 8063a89..b91513c, tests: bash -c 'for f in tests/test_*.py; do scDashBoard/.venv/Scripts/python.exe -B "$f" > /dev/null 2>&1 || { echo "FAILED: $f"; exit 1; }; done; echo "all 17 test files: FAILURES none"' → all 17 test files: FAILURES none)
Final review: fresh opus reviewer, verdict "With fixes"; 0 Critical, 2 Important, 9 Minor. Probes in scDashBoard\_archive\work\review-record-play\.
Final: re-graded to Important by effect: #3 empty capture stops live and shows nothing (the tool's .sent.jsonl is in captures\), #4 non-UTF-8 file raises into wx, #5 replay mission replaces the live one and drops the Game.log list, #6 reconnect during a replay joins as the fallback and broadcasts under it after Stop, #8 two recordings in one second overwrite the first (data loss).
Final: fixed #1 Record after a disk error double-writes — "Record again after a disk error writes each frame once" + "... and stop leaves no frame subscription behind" RED→GREEN, suite 17/17 (dbc0fb3)
Final: fixed #8 same-second recordings overwrite — "two recordings in the same second get two files, the first one kept" + "the second one is named with -2" RED→GREEN, suite 17/17 (dbc0fb3)
Final: fixed #3 and #4 capture without frames / not text — "a capture without frames is refused before anything changes", "a file that is not text is refused before anything changes", "a refused capture is said in the window, never raised" RED→GREEN, suite 17/17 (dbc0fb3)
Final: fixed #2 track click lost while playing — "a click on the time bar's track seeks there, even with a playback state before the mouse is let go" RED→GREEN, suite 17/17 (dbc0fb3)
Final: fixed #5 replay state carries into live — overlay "after a replay the live mission comes back, not the replayed one"; window "after a replay the live mission comes back, Game.log list included", "a live frame without details keeps the live mission, not the replayed one" RED→GREEN, suite 17/17 (dbc0fb3)
Final: fixed #6 reconnect during a replay loses the handle — "a reconnect during a replay keeps the handle already known" RED→GREEN ("with no handle known yet, a replay names nobody" guards the first connect), suite 17/17 (dbc0fb3)
Final: minor (deferred): #7 pause can end showing "playing" when pause() publishes before the player thread's own "playing" (narrow race; decide and publish under self._cond).
Final: minor (deferred): #9 a failed final flush on Stop is swallowed; the window says "Saved" (store it in recorder.error).
Final: minor (deferred): #10 loading a capture runs on the wx main thread: 0.9-1.4 s freeze for the 66 MiB session-02 (load in a worker).
Final: Ruling: #11 CapturePlayer has no injectable clock/wait (the plan's Task 1 interface named them); the player tests run on real time with millisecond gaps — cost if wrong: timing-flaky player tests on a loaded machine.
Final: Ruling: REPLAY + ARMISTICE + CS + a long shard on the compact location line may crowd it — the location text is fitted first and the tags keep their widths — cost if wrong: a shortened location in compact mode during a replay.
Final: Ruling: recorded timestamps going backwards are not handled — the format is unix seconds from the recorder's clock and session-02 has none — cost if wrong: a seek lands on the wrong frame in such a capture.
Final: Ruling: hand-made frames with non-dict parts or a NaN/Infinity t are not validated — the recorder never writes them — cost if wrong: an exception after the live client stopped, for a hand-edited capture only.
Final: Ruling: a backward seek may flash a false hit through the tracker's shield history — cosmetic: the tracker's t stays monotonic across a seek, so the history is not cleared and one flash can show — cost if wrong: one false hit flash after a seek.
Final: Ruling: the main window's live-values box keeps the last replayed values after Stop when live telemetry was off — the existing pattern for any stopped stream — cost if wrong: stale numbers until the next frame.
Final: Ruling: wx.CallAfter calls pending when the main window is destroyed at exit are not guarded — existing pattern across the window — cost if wrong: a logged wx error on exit.
Final: Ruling: _sync_capture_controls sets labels up to 4 times a second during playback — the repaint cost on MSW was not measured — cost if wrong: slight flicker on the Pause button.
Final: Ruling: a whole capture is held in memory while it plays — not measured — cost if wrong: hundreds of MB for very long captures.
Final: Ruling: whether the game resends contract details on a new stream is moot after the #5 fix (replays never touch the live caches) — cost if wrong: none.
Final: rebased onto main 8d5a847 (the coding agent's items 42-47); the replay tests followed the Overlay input -> inputs rename; suite 17/17.
