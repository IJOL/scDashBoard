#!/usr/bin/env bash
# run_some.sh <tree> <out dir> <test names without .py>: side by side, as in a plain console
ROOT="$(cd "$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/.." && pwd)"  # the main checkout has the .venv
W="$1"; OUT="$(mkdir -p "$2" && cd "$2" && pwd)"; shift 2
export PYTHONDONTWRITEBYTECODE=1; unset PYTHONIOENCODING PYTHONUTF8
for f in "$@"; do (cd "$W" && timeout 100 "$ROOT"/.venv/Scripts/python.exe -B tests/$f.py > "$OUT/$f.txt" 2>&1) & done; wait
for f in "$@"; do echo "== $f: $(grep -c '^OK' "$OUT/$f.txt") ok, $(grep -c '^FAIL ' "$OUT/$f.txt") fail; last: $(tail -1 "$OUT/$f.txt" | cut -c1-90)"; grep '^FAIL ' "$OUT/$f.txt" | cut -c1-420; done
