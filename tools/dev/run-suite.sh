#!/usr/bin/env bash
# Run every test file of the app (tests/) and of wxhud (packages/wxhud/tests/)
# in the tree given as $1, with main's venv; each file's output goes to $2.
# Prints a line per failing file and the total; exits non-zero on a failure.
ROOT="$(cd "$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -W)"  # the main checkout has the .venv
W="$1"; OUT="$2"; PY="$ROOT/.venv/Scripts/python.exe"
mkdir -p "$OUT"; cd "$W" || exit 2
total=0; bad=0
for f in tests/test_*.py tests/agent_*.py packages/wxhud/tests/test_*.py packages/wxhud/tests/agent_*.py; do
  [ -f "$f" ] || continue
  total=$((total + 1))
  log="$OUT/$(echo "$f" | tr '/' '_').txt"
  PYTHONDONTWRITEBYTECODE=1 "$PY" -B "$f" > "$log" 2>&1; code=$?
  last=$(tail -1 "$log")
  if [ $code -ne 0 ] || [ "$last" != "FAILURES: none" ]; then
    bad=$((bad + 1)); echo "FAILED $f (exit $code): $last"
  fi
done
echo "$((total - bad))/$total files: FAILURES none"
[ $bad -eq 0 ]
