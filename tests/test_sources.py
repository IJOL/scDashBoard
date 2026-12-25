r"""Every Python file of the project compiles without a warning.

Run from the project root:  .venv\Scripts\python.exe tests\test_sources.py

Python 3.12 only warns about a backslash that escapes nothing ("\S" in a text that
is not raw), once, when it compiles the file: nobody sees it, and a later Python
refuses to run it.
"""

import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

files = [path for folder in ("src", "packages", "tools", "tests") for path in sorted((ROOT / folder).rglob("*.py"))
         if "__pycache__" not in path.parts]
bad = []
for path in files:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as exc:  # a warning about the source comes as one
            bad.append(f"{path.relative_to(ROOT).as_posix()}:{exc.lineno}: {exc.msg}")

print(f"{'OK  ' if len(files) > 100 and not bad else 'FAIL'} {len(files)} files compile without a warning  {bad}")
print()
if bad or len(files) <= 100:
    print(f"FAILURES: {max(1, len(bad))}: {', '.join(bad) or 'the files were not found'}")
    sys.exit(1)
print("FAILURES: none")
