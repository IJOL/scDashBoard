#!/usr/bin/env bash
# The same as run-suite.sh (every test file of the app and of wxhud in the tree
# given as $1, with main's venv, each file's output in $2), several files at a
# time. $3: how many at once (default 6). Prints a line per failing file and
# the total; a file that fails is run once more on its own, so a failure that
# only comes from running side by side is told apart. A file that has not ended
# in LIMIT_S seconds (120) is stopped, and fails. Exits non-zero when any file
# fails on its own too.
ROOT="$(cd "$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -W)"  # the main checkout has the .venv
W="$1"; OUT="$2"; JOBS="${3:-6}"
export PY="$ROOT/.venv/Scripts/python.exe" OUT PYTHONDONTWRITEBYTECODE=1 LIMIT_S="${LIMIT_S:-120}"
unset PYTHONIOENCODING PYTHONUTF8  # as in a plain Windows console: a test that prints a sign it does not have fails there
mkdir -p "$OUT" && OUT="$(cd "$OUT" && pwd)" || exit 2  # also when it is given relative to here
cd "$W" || exit 2

run_one() {
  local log="$OUT/$(echo "$1" | tr '/' '_').txt" code last
  timeout "$LIMIT_S" "$PY" -B "$1" > "$log" 2>&1; code=$?
  last=$(tail -1 "$log")
  [ $code -eq 124 ] && last="stopped after $LIMIT_S s; its last line: $last"
  if [ $code -ne 0 ] || [ "$last" != "FAILURES: none" ]; then echo "$1|$code|$(printf '%.300s' "$last")"; fi
}
export -f run_one

started=$(date +%s)
files=()
for f in tests/test_*.py tests/agent_*.py packages/wxhud/tests/test_*.py packages/wxhud/tests/agent_*.py; do
  [ -f "$f" ] && files+=("$f")
done
failed=$(printf '%s\n' "${files[@]}" | xargs -P "$JOBS" -I{} bash -c 'run_one "$1"' _ {})
bad=0
while IFS='|' read -r f code last; do
  [ -n "$f" ] || continue
  again=$(run_one "$f")
  if [ -n "$again" ]; then bad=$((bad + 1)); echo "FAILED $f (exit $code): $last"
  else echo "ok on its own, failed side by side: $f ($last)"; fi
done <<< "$failed"
took="$(( $(date +%s) - started )) s, $JOBS at a time"
if [ $bad -eq 0 ] && [ ${#files[@]} -gt 0 ]; then echo "${#files[@]}/${#files[@]} files: FAILURES none ($took)"
else echo "$bad of ${#files[@]} files FAILED ($took)"; exit 1; fi
