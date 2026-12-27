"""Rebuild the source of a CPython 3.13 .pyc and prove it. The .pyc is read, never run.

    python3.13 tools/decompile/decompile.py <file.pyc> <out.py>

Exit code 0 only if every code object compiled from the result matches the original.
"""
import marshal
import os
import re
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MAGIC = 3571  # every final 3.13


def rebuild(code):
    """The source of a module's code object, with the original line over each function."""
    import posdec

    where = iter([(k.co_name, k.co_firstlineno) for k in code.co_consts if isinstance(k, types.CodeType) and not k.co_name.startswith("<")])
    nxt, out = next(where, None), []
    for line in posdec.source(posdec.Fn(code).body()).split("\n"):
        m = re.match(r"(?:def|class) (\w+)", line)
        if m and nxt and nxt[0] == m.group(1):
            out.append(f"# original line {nxt[1]}")
            nxt = next(where, None)
        if line.strip() or not (out and out[-1].endswith(":")):
            out.append(line)
    return "\n".join(out).strip() + "\n"


def prove(code, src):
    """(place, what differs) for every code object that does not match."""
    import proof

    res = proof.compare(code, compile(src, "recovered.py", "exec", dont_inherit=True))
    return len(res), [(line, name, why) for line, name, why in res if why]


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    if sys.version_info[:2] != (3, 13):
        print("this needs Python 3.13, the version of the .pyc")
        return 2
    sys.setrecursionlimit(8000)
    raw = open(argv[1], "rb").read()
    if int.from_bytes(raw[:2], "little") != MAGIC:
        print("not a .pyc of Python 3.13")
        return 2
    code = marshal.loads(raw[16:])
    src = rebuild(code)
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    total, bad = prove(code, src)
    print(f"{total - len(bad)} of {total} code objects match")
    for line, name, why in bad[:20]:
        print(f"  line {line} {name}: {why}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
