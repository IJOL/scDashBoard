#!/usr/bin/env bash
# The packaged exe's own check, with no window: check-exe.sh <path of scDashBoard.exe>
# Never call the exe with `--self-test` alone: without the file for its answer it starts
# as the app, and with the player's app open that is a message box on their screen
# (2026-12-25, 17:18).
EXE="$1"; [ -f "$EXE" ] || { echo "no exe at $EXE"; exit 2; }
OUT="$(cd "$(dirname "$EXE")" && pwd -W)/self-test.txt"; rm -f "$OUT"
timeout 60 "$EXE" --self-test "$OUT"; code=$?
echo "exit $code: $(cat "$OUT" 2>/dev/null || echo 'no answer')"
[ $code -eq 0 ] && grep -q '^ok ' "$OUT"
