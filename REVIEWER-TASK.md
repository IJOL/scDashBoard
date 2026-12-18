# Reviewer task: the first live window

**Status: DONE.** Executed 2026-12-18 by the reviewer under the user's
authorization; results in revision.md (window-followups) and the capture
in `captures/session-02.jsonl` (gitignored). Kept as the procedure for
future live windows. The window's exceptions ended with it: the reviewer
is read-only again, and the basalt stack was restored with
`~/git/llm-local/serve.sh qwen4`.

Delegated by the user on 2026-12-18. This file is the task handoff the
review protocol has no channel for; the reviewer's monitor picks it up
from the commit that adds it.

**Authorization:** the user explicitly delegated execution of this task
to the reviewer. That is a bounded exception to the reviewer's
read-only rule (REVIEW-PROTOCOL.md): the reviewer MAY stop and start
local LLM processes, launch the game, launch the recorder and the app,
and write into `captures/`. Every other reviewer rule stands, and the
exceptions end with this task.

**Background:** the game cannot run alongside a local AI session
(HANDOVER §2). The local stack on this machine is `ollama` (+
`ollama app`), the `basalt` processes and the python process listening
on 127.0.0.1:8088 — the route that also serves the coding agent's
session, which therefore goes offline for the duration of the window.
That is expected and authorized. The window is the first opportunity
to verify telemetry communication and configuration against the real
game (HANDOVER §10.1, revision.md item 8).

## Steps

1. Prepare: read HANDOVER.md (§2, §7), REVIEW-PROTOCOL.md and
   revision.md item 8. Confirm the repo tree is clean and no other
   session holds worktrees.
2. Stop ONLY the basalt stack BEFORE launching the PTU (user narrowing
   of the first window, 2026-12-18): the `serve.sh qwen4` bash wrappers,
   `basalt.exe serve`, `python -m serve.server` (the 127.0.0.1:8088
   listener, part of the basalt tree), the `basalt.exe` engine and the
   `tee` writing `llm-local/logs/llm-local.log`. Verify each PID and
   name before stopping. Do NOT touch `ollama` / `ollama app`, the
   `node` process of `llm-local.cordis.patch.yml`, or any Claude
   session.
3. Keep the window free of local LLMs: the reviewer session itself must
   run on a non-local model for the duration.
4. Launch Star Citizen PTU (RSI Launcher, usual route) and wait until
   loaded into the game.
5. Verify communication: the service listens on 127.0.0.1:2942. Run the
   recorder (step 6) and read its status line: `connected` (good),
   `UNAUTHENTICATED` (missing/wrong passphrase), or `UNAVAILABLE` (the
   game has no passphrase yet, or the service never started). Record
   which one happened and on which build.
6. Activate the session recorder: set `SCDASH_PASSPHRASE` from the game
   (Options > Comms, FOIP, VR & Head Tracking > Game Telemetry
   Passphrase), then from the project root:
   `.venv\Scripts\python.exe tools\record_telemetry.py --out captures\session-02.jsonl`
   Record a flight, stop with Ctrl+C. Captures are gitignored: never
   commit them.
7. Verify configuration: compare the PTU `user.cfg`
   (`E:\Roberts Space Industries\StarCitizen\PTU\user.cfg`) and the
   Windows user env var `GRPC_CLIENT_SERVER_ENABLED` against the
   official SDK CVar table (SDK `docs/telemetry-service.md`; item 8 of
   revision.md lists the known workarounds). Record discrepancies in
   `review-inbox.md`. Do NOT change `user.cfg` or the env var without
   the user's explicit OK (item 8 rule); backups exist
   (`user.cfg.bak-2026-11-26`, `user.cfg.bak-2026-12-04`).
8. Optional: run the app (`.venv\Scripts\python.exe src\gui.py`, same
   passphrase) to see the overlay and the main window in game; the
   overlay is click-through and never takes focus.
9. Record the answers to the open evidence questions:
   - is `game.debug` present in every frame, or only in the frames that
     carry a refresh? (revision.md item 24 — put the answer in the code
     comment it points at);
   - did the kill path appear (a `Vehicle Destroyed` line whose killer
     GEID is the local player)? (item 21);
   - re-run the repo's `LogParser` / `MissionTracker` over the NEW
     Game.log lines of this session and check the patterns still match
     (README caveat: the log evidence must be re-verified).
10. Restore: after the window, bring the basalt stack back with
    `~/git/llm-local/serve.sh qwen4` (the command that started it); the
    coding agent resumes once port 8088 answers again. Record in
    `review-inbox.md` what was stopped and what was restored.

## Forbidden

- Committing `captures/` or `_archive/`; pushing to any remote.
- Changing `user.cfg` or environment variables without the user's OK.
- Leaving the game running after the recording is stopped.

## Deliverables

A short report to the user; findings and observations in
`review-inbox.md`; the capture stays in `captures/` (gitignored).